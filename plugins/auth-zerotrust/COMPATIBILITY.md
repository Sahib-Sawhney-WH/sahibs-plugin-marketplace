# Auth Zero-Trust Plugin Compatibility (`v1.0.0`)

Targets **OAuth 2.1 (`draft-ietf-oauth-v2-1`)**, **OIDC Core 1.0**, **Microsoft Entra ID v2.0**, **WebAuthn Level 2/3**, **OpenFGA (`schema 1.1`)**, **OPA Rego (`v1`)**, and **Cedar (`v3`/`v4`)**.

| Domain | Recommended Libraries / Standards | Deprecated / Blocked |
| :--- | :--- | :--- |
| **OAuth / OIDC** | Authorization Code + PKCE (`S256`), BFF `HttpOnly` cookies | Implicit (`response_type=token`), ROPC (`grant_type=password`), PKCE `plain` |
| **JWT Verification** | `PyJWT` + `PyJWKClient`, `jose` (`jwtVerify`), `.NET JwtBearer` | `alg: none`, `jwt.decode` without verify, disabled `aud`/`iss`/`exp` |
| **Entra ID** | `accessTokenAcceptedVersion: 2`, `Microsoft.Identity.Web`, cached `msal` | Per-request `ConfidentialClientApplication` (`AUTH-ENTRA-001`) |
| **Fine-Grained AuthZ** | OpenFGA `schema 1.1`, SpiceDB, OPA `import rego.v1`, Cedar | Rego without `default allow := false`, unconstrained Cedar `permit` |
