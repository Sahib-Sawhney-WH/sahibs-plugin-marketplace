# Production Blueprints: Entra ID v2.0 OBO, WebAuthn Passkeys & PostgreSQL RLS

Complete, copy-paste-ready reference implementations for:
1. **Python (`FastAPI` + `PyJWT` + `msal`)** Microsoft Entra ID v2.0 On-Behalf-Of (`OBO`) with `tid` allowlist, distributed Redis token cache, and Workload Identity assertion.
2. **.NET 8/9 (`Microsoft.Identity.Web`)** `ITokenAcquisition` OBO with distributed Redis cache, `tid` validation, and Continuous Access Evaluation (`CAE`) claims challenges.
3. **TypeScript (`@simplewebauthn/server`)** WebAuthn / Passkey registration and authentication ceremonies with atomic single-use challenge binding and `signCount` clone detection.
4. **PostgreSQL 15-17 Row-Level Security (`RLS`)** with `FORCE ROW LEVEL SECURITY` and transaction-scoped `SET LOCAL app.current_tenant_id` for `/auth-zerotrust:multitenant`.

---

## 1. Python MSAL `acquire_token_on_behalf_of` + `tid` Allowlist + Distributed Cache

### Microsoft Graph App Manifest (`api.requestedAccessTokenVersion: 2`)
In Microsoft Graph's application resource schema (`PATCH https://graph.microsoft.com/v1.0/applications/{id}`), set `api.requestedAccessTokenVersion` to `2` (note: `accessTokenAcceptedVersion: 2` was the retired legacy Azure AD Graph manifest property):

```json
{
  "signInAudience": "AzureADMultipleOrgs",
  "identifierUris": ["api://orders-middle-tier"],
  "api": {
    "requestedAccessTokenVersion": 2,
    "oauth2PermissionScopes": [
      {
        "id": "8f7e6d5c-4b3a-2c1d-9e8f-7a6b5c4d3e2f",
        "adminConsentDescription": "Access Orders API on behalf of the signed-in user",
        "adminConsentDisplayName": "Access Orders API",
        "isEnabled": true,
        "type": "User",
        "value": "Orders.ReadWrite"
      }
    ]
  }
}
```

### FastAPI + Singleton Cached MSAL OBO Implementation (`obo_entra.py`)

```python
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Dict

import jwt
import msal
import redis
from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from jwt import PyJWKClient

CLIENT_ID = os.environ["ENTRA_CLIENT_ID"]
AUDIENCE = f"api://{CLIENT_ID}"
DOWNSTREAM_SCOPES = ["api://billing-downstream/Invoices.Read"]
ALLOWED_TENANT_IDS = frozenset(
    tid.strip() for tid in os.environ["ALLOWED_ENTRA_TIDS"].split(",") if tid.strip()
)
FEDERATED_TOKEN_PATH = Path(
    os.environ.get("AZURE_FEDERATED_TOKEN_FILE", "/var/run/secrets/azure/tokens/azure-identity-token")
)

redis_client = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)

# Cache JWKS client and singleton ConfidentialClientApplication per allowlisted tenant
_jwks_clients: Dict[str, PyJWKClient] = {}
_msal_apps: Dict[str, msal.ConfidentialClientApplication] = {}
_lock = threading.Lock()


def _read_workload_assertion() -> str:
    # Re-read projected workload identity token from disk so kubelet rotations take effect
    return FEDERATED_TOKEN_PATH.read_text(encoding="utf-8").strip()


def _get_jwks_client(tid: str) -> PyJWKClient:
    with _lock:
        if tid not in _jwks_clients:
            jwks_uri = f"https://login.microsoftonline.com/{tid}/discovery/v2.0/keys"
            _jwks_clients[tid] = PyJWKClient(jwks_uri, cache_jwk_set=True, lifespan=3600)
        return _jwks_clients[tid]


def _get_singleton_msal_app(tid: str) -> msal.ConfidentialClientApplication:
    with _lock:
        if tid not in _msal_apps:
            _msal_apps[tid] = msal.ConfidentialClientApplication(
                client_id=CLIENT_ID,
                authority=f"https://login.microsoftonline.com/{tid}",
                client_credential={"client_assertion": _read_workload_assertion},
            )
        return _msal_apps[tid]


def verify_entra_v2_bearer(authorization: str = Header(...)) -> tuple[str, dict]:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token")
    raw_token = authorization.removeprefix("Bearer ").strip()

    # Peek unverified claims ONLY to route to an allowlisted tenant JWKS endpoint
    try:
        unverified = jwt.decode(raw_token, options={"verify_signature": False})
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed JWT") from exc

    tid = unverified.get("tid", "")
    if tid not in ALLOWED_TENANT_IDS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant tid is not onboarded")

    signing_key = _get_jwks_client(tid).get_signing_key_from_jwt(raw_token)
    claims = jwt.decode(
        raw_token,
        signing_key.key,
        algorithms=["RS256"],
        audience=AUDIENCE,
        issuer=f"https://login.microsoftonline.com/{tid}/v2.0",
        options={"require": ["exp", "nbf", "iss", "aud", "sub", "tid", "oid"]},
    )
    scopes = set((claims.get("scp") or "").split())
    roles = set(claims.get("roles") or [])
    if "Orders.ReadWrite" not in scopes and "Orders.Admin" not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing required scp or roles")
    return raw_token, claims


def acquire_obo_token_cached(inbound_token: str, tid: str) -> str:
    # Partition distributed MSAL token cache by SHA-256 of inbound user assertion (never share global unkeyed cache)
    cache_key = f"msal:obo:{tid}:{hashlib.sha256(inbound_token.encode('ascii')).hexdigest()}"
    token_cache = msal.SerializableTokenCache()
    cached_blob = redis_client.get(cache_key)
    if cached_blob:
        token_cache.deserialize(cached_blob)

    app = _get_singleton_msal_app(tid)
    # Bind per-user partitioned SerializableTokenCache for this OBO exchange while reusing app metadata/HTTP pool
    app.token_cache = token_cache
    result = app.acquire_token_on_behalf_of(
        user_assertion=inbound_token,
        scopes=DOWNSTREAM_SCOPES,
    )
    if token_cache.has_state_changed:
        redis_client.setex(cache_key, 3600, token_cache.serialize())

    if "access_token" not in result:
        # Propagate Continuous Access Evaluation (CAE) claims challenge if required by downstream API
        if result.get("claims"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Downstream step-up claims challenge required",
                headers={"WWW-Authenticate": f'Bearer error="insufficient_claims", claims="{result["claims"]}"'},
            )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=result.get("error_description", "OBO failed"))
    return result["access_token"]


api = FastAPI()


@api.get("/orders/summary")
def get_order_summary(auth: tuple[str, dict] = Depends(verify_entra_v2_bearer), response: Response = None):
    inbound_jwt, claims = auth
    downstream_access_token = acquire_obo_token_cached(inbound_jwt, claims["tid"])
    return {"tenant_id": claims["tid"], "user_oid": claims["oid"], "downstream_ready": bool(downstream_access_token)}
```

---

## 2. .NET `Microsoft.Identity.Web` `ITokenAcquisition` OBO + Redis Cache

```csharp
using System.Security.Claims;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.Identity.Abstractions;
using Microsoft.Identity.Web;

var builder = WebApplication.CreateBuilder(args);
var allowedTenants = builder.Configuration.GetSection("AllowedTenants").Get<HashSet<string>>()
    ?? throw new InvalidOperationException("AllowedTenants configuration is required.");

builder.Services
    .AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddMicrosoftIdentityWebApi(jwtOptions =>
    {
        builder.Configuration.Bind("AzureAd", jwtOptions);
        jwtOptions.TokenValidationParameters.ValidateIssuer = true;
        jwtOptions.TokenValidationParameters.ValidateAudience = true;
        jwtOptions.TokenValidationParameters.ValidateLifetime = true;
        jwtOptions.TokenValidationParameters.ValidateIssuerSigningKey = true;

        jwtOptions.Events = new JwtBearerEvents
        {
            OnTokenValidated = ctx =>
            {
                var tid = ctx.Principal?.FindFirstValue("tid")
                    ?? ctx.Principal?.FindFirstValue("http://schemas.microsoft.com/identity/claims/tenantid");
                if (string.IsNullOrEmpty(tid) || !allowedTenants.Contains(tid))
                {
                    ctx.Fail("Tenant tid is not in AllowedTenants.");
                    return Task.CompletedTask;
                }
                var hasScope = ctx.Principal?.FindFirstValue("scp")?.Split(' ').Contains("Orders.ReadWrite") == true;
                var hasRole = ctx.Principal?.IsInRole("Orders.Admin") == true;
                if (!hasScope && !hasRole)
                {
                    ctx.Fail("Token lacks required scp or roles claim.");
                }
                return Task.CompletedTask;
            }
        };
    }, identityOptions => builder.Configuration.Bind("AzureAd", identityOptions))
    .EnableTokenAcquisitionToCallDownstreamApi()
    .AddDistributedTokenCaches();

builder.Services.AddStackExchangeRedisCache(opts =>
{
    opts.Configuration = builder.Configuration.GetConnectionString("Redis");
    opts.InstanceName = "entratokencache:";
});
builder.Services.AddAuthorization();

var app = builder.Build();
app.UseAuthentication();
app.UseAuthorization();

app.MapGet("/orders/invoices", async (
    ITokenAcquisition tokenAcquisition,
    MicrosoftIdentityConsentAndConditionalAccessHandler caeHandler,
    HttpContext http) =>
{
    try
    {
        var oboToken = await tokenAcquisition.GetAccessTokenForUserAsync(
            new[] { "api://billing-downstream/Invoices.Read" });
        return Results.Ok(new { TokenIssued = !string.IsNullOrEmpty(oboToken) });
    }
    catch (MicrosoftIdentityWebChallengeUserException ex)
    {
        // Surface CAE / MFA step-up WWW-Authenticate claims challenge to upstream caller
        caeHandler.ChallengeUser(new[] { "api://billing-downstream/Invoices.Read" }, ex.MsalUiRequiredException.Claims);
        return Results.Unauthorized();
    }
}).RequireAuthorization();

app.Run();
```

---

## 3. WebAuthn / Passkey Registration & Authentication Ceremonies (`TypeScript`)

Enforces single-use ceremony-bound challenges (`GETDEL`), server-pinned `EXPECTED_RP_ID` + `EXPECTED_ORIGIN`, user verification, and `signCount` clone detection:

```typescript
import {
  generateAuthenticationOptions,
  generateRegistrationOptions,
  verifyAuthenticationResponse,
  verifyRegistrationResponse,
  type AuthenticationResponseJSON,
  type AuthenticatorTransportFuture,
  type RegistrationResponseJSON,
} from '@simplewebauthn/server';

const EXPECTED_RP_ID = 'app.example.com';
const EXPECTED_ORIGIN = 'https://app.example.com'; // Hard-pinned; NEVER derive from req.headers.origin!
const CHALLENGE_TTL_SECONDS = 300;

export interface StoredCredential {
  credentialId: string; // base64url
  userId: string;
  publicKey: Uint8Array;
  counter: number;
  transports: AuthenticatorTransportFuture[];
  quarantinedAt?: Date | null;
}

export interface CeremonyStore {
  setChallenge(key: string, challenge: string, ttlSeconds: number): Promise<void>;
  consumeChallengeAtomically(key: string): Promise<string | null>; // Redis GETDEL / SQL DELETE ... RETURNING
}

export async function beginPasskeyRegistration(
  store: CeremonyStore,
  user: { id: string; email: string; displayName: string },
  existingCreds: StoredCredential[],
) {
  const options = await generateRegistrationOptions({
    rpName: 'Example Zero-Trust Cloud',
    rpID: EXPECTED_RP_ID,
    userName: user.email,
    userDisplayName: user.displayName,
    attestationType: 'none',
    excludeCredentials: existingCreds.map((c) => ({
      id: c.credentialId,
      transports: c.transports,
    })),
    authenticatorSelection: {
      residentKey: 'required',
      userVerification: 'required',
    },
  });

  await store.setChallenge(`webauthn:reg:${user.id}`, options.challenge, CHALLENGE_TTL_SECONDS);
  return options;
}

export async function finishPasskeyRegistration(
  store: CeremonyStore,
  userId: string,
  response: RegistrationResponseJSON,
) {
  const expectedChallenge = await store.consumeChallengeAtomically(`webauthn:reg:${userId}`);
  if (!expectedChallenge) throw new Error('Registration challenge missing, expired, or already consumed');

  const verification = await verifyRegistrationResponse({
    response,
    expectedChallenge,
    expectedOrigin: EXPECTED_ORIGIN,
    expectedRPID: EXPECTED_RP_ID,
    requireUserVerification: true,
  });
  if (!verification.verified || !verification.registrationInfo) {
    throw new Error('Passkey registration verification failed');
  }

  const { credential } = verification.registrationInfo;
  return {
    credentialId: credential.id,
    userId,
    publicKey: credential.publicKey,
    counter: credential.counter,
    transports: response.response.transports ?? [],
  };
}

export async function beginPasskeyAuthentication(
  store: CeremonyStore,
  ceremonySessionId: string,
  allowedCreds: StoredCredential[],
) {
  const options = await generateAuthenticationOptions({
    rpID: EXPECTED_RP_ID,
    userVerification: 'required',
    allowCredentials: allowedCreds
      .filter((c) => !c.quarantinedAt)
      .map((c) => ({ id: c.credentialId, transports: c.transports })),
  });

  await store.setChallenge(`webauthn:authn:${ceremonySessionId}`, options.challenge, CHALLENGE_TTL_SECONDS);
  return options;
}

export async function finishPasskeyAuthentication(params: {
  store: CeremonyStore;
  ceremonySessionId: string;
  response: AuthenticationResponseJSON;
  lookupCredential(id: string): Promise<StoredCredential | null>;
  updateCounter(id: string, newCounter: number): Promise<void>;
  quarantineClonedCredential(id: string, storedCounter: number, newCounter: number): Promise<void>;
  rotateSession(userId: string): Promise<string>;
}) {
  const expectedChallenge = await params.store.consumeChallengeAtomically(
    `webauthn:authn:${params.ceremonySessionId}`,
  );
  if (!expectedChallenge) throw new Error('Authentication challenge missing, expired, or replayed');

  const cred = await params.lookupCredential(params.response.id);
  if (!cred || cred.quarantinedAt) throw new Error('Unknown or quarantined credential');

  // Explicit pre/post signCount clone check for authenticators reporting non-zero counters
  const verification = await verifyAuthenticationResponse({
    response: params.response,
    expectedChallenge,
    expectedOrigin: EXPECTED_ORIGIN,
    expectedRPID: EXPECTED_RP_ID,
    requireUserVerification: true,
    credential: {
      id: cred.credentialId,
      publicKey: cred.publicKey,
      counter: cred.counter,
      transports: cred.transports,
    },
  });

  if (!verification.verified) throw new Error('Assertion verification failed');

  const { newCounter } = verification.authenticationInfo;
  if ((cred.counter > 0 || newCounter > 0) && newCounter <= cred.counter) {
    await params.quarantineClonedCredential(cred.credentialId, cred.counter, newCounter);
    throw new Error('Cloned authenticator detected: signCount did not advance');
  }

  await params.updateCounter(cred.credentialId, newCounter);
  // Rotate BFF session ID after passkey authentication / step-up to prevent session fixation
  const newSessionId = await params.rotateSession(cred.userId);
  return { userId: cred.userId, newSessionId };
}
```

---

## 4. PostgreSQL Row-Level Security (`RLS`) for `/auth-zerotrust:multitenant`

Application-layer `WHERE tenant_id = $1` filters fail catastrophically if a single new query, ORM eager load, or background export omits the predicate. Pair application authorization with **PostgreSQL `FORCE ROW LEVEL SECURITY`** and **transaction-scoped `SET LOCAL`**.

### Step 1: Least-Privilege Role & `FORCE ROW LEVEL SECURITY` Migration

```sql
-- 1. Application runtime role MUST NOT have SUPERUSER or BYPASSRLS
CREATE ROLE app_runtime LOGIN PASSWORD 'loaded-from-secret-manager' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

CREATE TABLE orders (
    order_id    UUID PRIMARY KEY,
    tenant_id   UUID NOT NULL,
    customer_id UUID NOT NULL,
    total_cents BIGINT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_orders_tenant_created ON orders (tenant_id, created_at DESC);
GRANT SELECT, INSERT, UPDATE, DELETE ON orders TO app_runtime;

-- 2. Enable AND Force RLS (FORCE ensures even the table owner cannot bypass RLS accidentally!)
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE ROW LEVEL SECURITY;

-- 3. Fail-closed restrictive policy: missing or blank app.current_tenant_id evaluates to NULL (0 rows)
CREATE POLICY orders_tenant_isolation ON orders
    AS RESTRICTIVE
    FOR ALL
    TO app_runtime
    USING (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
    );
```

### Step 2: Connection-Pool-Safe Transaction Middleware (`SET LOCAL` / `set_config(..., true)`)

Never run session-scoped `SET app.current_tenant_id = '...'` on pooled connections (PgBouncer transaction pooling, `asyncpg.Pool`, SQLAlchemy `QueuePool`): if an exception skips cleanup, the next request borrowing that connection inherits the previous tenant! Always bind `is_local => true` inside an explicit transaction block:

```python
from contextlib import asynccontextmanager
from typing import AsyncIterator
from uuid import UUID

import asyncpg


@asynccontextmanager
async def tenant_db_tx(pool: asyncpg.Pool, verified_tenant_id: UUID) -> AsyncIterator[asyncpg.Connection]:
    """
    Opens an explicit database transaction and binds `app.current_tenant_id` with `is_local = true`
    (equivalent to `SET LOCAL app.current_tenant_id = ...`), which PostgreSQL resets automatically on COMMIT/ROLLBACK.
    """
    tenant_str = str(UUID(str(verified_tenant_id)))  # Validate canonical UUID format
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT set_config('app.current_tenant_id', $1, true)",
                tenant_str,
            )
            yield conn
```
