# OAuth 2.1, Entra ID v2.0 Claims & `AUTH-*` Validator Catalog

## 1. Entra ID v2.0 vs v1.0 Token Trap

Configure `"api": { "requestedAccessTokenVersion": 2 }` in the **Microsoft Graph** app manifest (`az ad app update` / Microsoft Graph REST API). Note: `accessTokenAcceptedVersion: 2` was the retired legacy Azure AD Graph manifest key name.

| Field | v1.0 Token (`api.requestedAccessTokenVersion: null/1`) | v2.0 Token (`api.requestedAccessTokenVersion: 2` - Use) |
| :--- | :--- | :--- |
| **`iss` (Issuer)** | `https://sts.windows.net/{tid}/` | `https://login.microsoftonline.com/{tid}/v2.0` |
| **Delegated Scopes** | `scp` | `scp` (space-delimited string) |
| **App-Only Permissions** | `roles` | `roles` (JSON string array) |
| **Authorized Party** | `appid` | `azp` (plus `azpacr` client auth method) |
| **Token Identity Type** | Inferred from `appid` / `upn` | `idtyp` (`"app"` for app-only when optional claim enabled) |

## 2. `AUTH-*` Validator Rule Catalog (`validate_auth.py` & `check_authz_model.py`)

| Code | Severity | Vulnerability / Anti-Pattern | Fix |
| :--- | :--- | :--- | :--- |
| `AUTH-JWT-001` | `CRITICAL` | Disabled JWT signature, `aud`, `iss`, `exp`, or `nbf` verification, `alg: none`, JS `jwt.decode` / `ignoreExpiration: true`, Go `jwt.ParseUnverified` / `SigningMethodNone` / `jwt.Parse` without `jwt.WithValidMethods` | Verify signature, `iss`, `aud`, and `exp` with `["RS256", "ES256"]` (`jwt.WithValidMethods` in Go, `jose.jwtVerify` in JS/TS) |
| `AUTH-JWT-002` | `CRITICAL` | Hardcoded HMAC/JWT secret in `jwt.encode`/`jwt.decode`, JS `jwt.sign`/`TextEncoder().encode`, Go `[]byte("...")` HMAC keys, or production secret variable assignments (`jwt_secret`, `client_secret`, `signing_key`) | Use asymmetric JWKS discovery from a pinned issuer or load >=32-byte secrets from KMS/secret storage (test/fixture paths are exempted) |
| `AUTH-OAUTH-001` | `CRITICAL` | Legacy `response_type=token` (Implicit), `grant_type=password` (ROPC), or PKCE `plain` | Use Authorization Code + PKCE (`code_challenge_method=S256`) |
| `AUTH-STORAGE-001` | `WARNING` | `localStorage`/`sessionStorage` storing `access_token`, `id_token`, or `refresh_token` | Use BFF pattern with `__Host-` `HttpOnly; Secure; SameSite=Lax; Path=/` session cookies |
| `AUTH-ENTRA-001` | `WARNING` | Per-request `ConfidentialClientApplication(...)` instantiation (bypasses MSAL token cache) | Reuse a singleton MSAL client with distributed user-keyed token cache |
| `AUTH-POL-001` | `CRITICAL` | OPA `.rego` missing `default allow := false` or unconstrained Cedar `permit(principal, action, resource);` | Add `default allow := false` (Rego) or scope/condition constraints (Cedar) |
| `AUTH-FGA-001` | `CRITICAL` | OpenFGA `.fga` relation references an undefined type | Define the missing `type <name>` block in the `.fga` schema |
