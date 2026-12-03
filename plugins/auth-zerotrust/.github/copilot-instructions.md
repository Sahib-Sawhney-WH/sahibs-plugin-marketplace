# GitHub Copilot Instructions - Auth Zero-Trust

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md) when writing authentication, JWT, Entra ID / MSAL, or OpenFGA / OPA / Cedar authorization code:
- Enforce full JWT signature + `iss` + `aud` + `exp` verification, OAuth 2.1 + PKCE (`S256`), singleton cached MSAL OBO clients, `HttpOnly; Secure` session cookies, fail-closed `default allow := false` Rego policies, and validated `.fga` relation graphs.
