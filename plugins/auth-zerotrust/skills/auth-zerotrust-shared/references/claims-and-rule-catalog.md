# OAuth 2.1, Entra ID v2.0 Claims & `AUTH-*` Validator Catalog

## 1. Entra ID v2.0 vs v1.0 Token Trap

| Field | v1.0 Token (`accessTokenAcceptedVersion: null/1`) | v2.0 Token (`accessTokenAcceptedVersion: 2` - Use) |
| :--- | :--- | :--- |
| **`iss` (Issuer)** | `https://sts.windows.net/{tid}/` | `https://login.microsoftonline.com/{tid}/v2.0` |
| **Delegated Scopes** | `scp` | `scp` (space-delimited string) |
| **App-Only Permissions** | `roles` | `roles` (JSON string array) |
| **Authorized Party** | `appid` | `azp` |

## 2. `AUTH-*` Validator Rule Catalog (`validate_auth.py` & `check_authz_model.py`)

| Code | Severity | Vulnerability / Anti-Pattern | Fix |
| :--- | :--- | :--- | :--- |
| `AUTH-JWT-001` | `CRITICAL` | Disabled JWT signature, `aud`, `iss`, or `exp` verification, or `algorithms=["none"]` | Verify signature, `iss`, `aud`, and `exp` with `["RS256", "ES256"]` |
| `AUTH-JWT-002` | `CRITICAL` | Hardcoded HMAC secret (`<32` bytes or literal) or dynamic untrusted `jku`/`x5u` fetch | Use asymmetric JWKS discovery from a pinned issuer or strong KMS-backed secret |
| `AUTH-OAUTH-001` | `CRITICAL` | Legacy `response_type=token` (Implicit), `grant_type=password` (ROPC), or PKCE `plain` | Use Authorization Code + PKCE (`code_challenge_method=S256`) |
| `AUTH-STORAGE-001` | `WARNING` | `localStorage`/`sessionStorage` storing `access_token`, `id_token`, or `refresh_token` | Use BFF pattern with `HttpOnly; Secure; SameSite=Lax` session cookies |
| `AUTH-ENTRA-001` | `WARNING` | Per-request `ConfidentialClientApplication(...)` instantiation (bypasses MSAL token cache) | Reuse a singleton MSAL client with distributed user-keyed token cache |
| `AUTH-POL-001` | `CRITICAL` | OPA `.rego` missing `default allow := false` or unconstrained Cedar `permit(principal, action, resource);` | Add `default allow := false` (Rego) or scope/condition constraints (Cedar) |
| `AUTH-FGA-001` | `CRITICAL` | OpenFGA `.fga` relation references an undefined type | Define the missing `type <name>` block in the `.fga` schema |
