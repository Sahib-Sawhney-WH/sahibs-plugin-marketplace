---
description: "Configure and validate Dapr HTTP middleware pipelines (OAuth2, OIDC/Bearer, OPA Rego, Rate Limit, Sentinel, WASM)"
---

# `/dapr:middleware` - HTTP Middleware & Pipeline Security

Generate and audit Dapr `middleware.http.*` components and `Configuration` pipelines (`httpPipeline` & `appHttpPipeline`) using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-building-blocks/references/middleware-and-pluggable.md` and `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/component-templates/middleware-and-bindings.md`.

## Supported Middleware Types

- **Authentication**: `middleware.http.bearer` (OIDC/JWT), `middleware.http.oauth2` (Auth Code), `middleware.http.oauth2clientcredentials` (S2S M2M)
- **Authorization**: `middleware.http.opa` (Rego policy with mandatory `default allow = false`)
- **Traffic Protection**: `middleware.http.ratelimit`, `middleware.http.sentinel`
- **Routing & Extensibility**: `middleware.http.routerchecker`, `middleware.http.routeralias`, `middleware.http.wasm`

## Mandatory Security & Ordering Rules (`DMW-001..DMW-004`)

1. **Order Incoming `httpPipeline` Handlers**: `routerchecker` -> `ratelimit` / `sentinel` -> `bearer` / `oauth2` -> `opa` -> `routeralias` / `wasm`. Never put authentication before rate limiting!
2. **No Plaintext Credentials**: `clientId`, `clientSecret`, and `signingKey` MUST use `secretKeyRef` + root-level `auth: { secretStore: ... }`.
3. **HTTPS Only**: All IdP URLs (`authURL`, `tokenURL`, `issuer`, `jwksURL`) must use `https://`.
4. **Default Deny**: Every OPA Rego policy must declare `default allow = false`.
5. **Validate**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" <files>` after generating manifests.

## Examples

```text
/dapr:middleware bearer entra-auth --issuer "https://login.microsoftonline.com/<tenant>/v2.0" --audience "api://orders"
/dapr:middleware opa rbac-policy
/dapr:middleware pipeline --http "routerchecker,ratelimit,bearer,opa"
```
