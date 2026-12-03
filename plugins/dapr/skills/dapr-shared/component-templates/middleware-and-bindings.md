# HTTP Middleware, Bindings & Pluggable Component Templates

Verified open-source CNCF Dapr 1.19+ templates for `middleware.http.*` security pipelines, common input/output `bindings.*`, and Unix-socket pluggable gRPC components.

> **Schema Rule**: `scopes:` and `auth:` are ALWAYS root-level fields (siblings of `metadata:` and `spec:`), never nested inside `spec:`.

---

## 1. HTTP Middleware Components & Pipeline Ordering

### Recommended `Configuration` Pipeline Order

Always order incoming `httpPipeline` handlers from cheapest/outermost protection to innermost transformation:
1. `middleware.http.routerchecker` (block malformed paths)
2. `middleware.http.ratelimit` / `middleware.http.sentinel` (shed DoS load BEFORE expensive crypto/JWKS calls)
3. `middleware.http.bearer` / `middleware.http.oauth2` (authenticate identity)
4. `middleware.http.opa` (authorize claims with `default allow = false`)
5. `middleware.http.routeralias` / `middleware.http.wasm` (transform route/headers last)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: api-security-config
  namespace: production
spec:
  mtls:
    enabled: true
  httpPipeline:
    handlers:
      - name: route-checker
        type: middleware.http.routerchecker
      - name: api-ratelimit
        type: middleware.http.ratelimit
      - name: oidc-bearer
        type: middleware.http.bearer
      - name: opa-rbac
        type: middleware.http.opa
  appHttpPipeline:
    handlers:
      - name: s2s-oauth2-cc
        type: middleware.http.oauth2clientcredentials
```

### OIDC / JWT Bearer Validation (`middleware.http.bearer`)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: oidc-bearer
  namespace: production
spec:
  type: middleware.http.bearer
  version: v1
  metadata:
    - name: audience
      value: "api://orders-platform"
    - name: issuer
      value: "https://login.microsoftonline.com/<tenant-id>/v2.0"
scopes:
  - api-gateway
```

### OAuth2 Client Credentials (`middleware.http.oauth2clientcredentials`)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: s2s-oauth2-cc
  namespace: production
spec:
  type: middleware.http.oauth2clientcredentials
  version: v1
  metadata:
    - name: clientId
      secretKeyRef:
        name: oauth-secrets
        key: client-id
    - name: clientSecret
      secretKeyRef:
        name: oauth-secrets
        key: client-secret
    - name: scopes
      value: "api://downstream/.default"
    - name: tokenURL
      value: "https://login.microsoftonline.com/<tenant-id>/oauth2/v2.0/token"
    - name: headerName
      value: "authorization"
auth:
  secretStore: secretstore
scopes:
  - orders-api
```

### Open Policy Agent Authorization (`middleware.http.opa`)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: opa-rbac
  namespace: production
spec:
  type: middleware.http.opa
  version: v1
  metadata:
    - name: defaultStatus
      value: "403"
    - name: includedHeaders
      value: "Authorization, X-Tenant-ID"
    - name: rego
      value: |
        package http
        default allow = false

        allow {
          auth_header := input.request.headers["Authorization"]
          startswith(auth_header, "Bearer ")
          token := substring(auth_header, 7, -1)
          [_, payload, _] := io.jwt.decode(token)
          payload.roles[_] == "orders:write"
        }
scopes:
  - api-gateway
```

### Rate Limit, Sentinel, RouterChecker & WASM

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: api-ratelimit
  namespace: production
spec:
  type: middleware.http.ratelimit
  version: v1
  metadata:
    - name: maxRequestsPerSecond
      value: "100"
scopes:
  - api-gateway
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: route-checker
  namespace: production
spec:
  type: middleware.http.routerchecker
  version: v1
  metadata:
    - name: rule
      value: "^[A-Za-z0-9/_.-]+$"
scopes:
  - api-gateway
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: custom-wasm
  namespace: production
spec:
  type: middleware.http.wasm
  version: v1
  metadata:
    - name: url
      value: "file:///middleware/header-enricher.wasm"
scopes:
  - api-gateway
```

---

## 2. Input / Output Bindings (`bindings.*`)

> **Tip**: For scheduled recurring work in Dapr 1.15+, prefer the **Jobs API** (`/v1.0/jobs/{name}` -> `POST /job/{name}`) over `bindings.cron` because Jobs is backed by the HA Raft `dapr-scheduler` without duplicate multi-replica cron fires. For external HTTP APIs, prefer `kind: HTTPEndpoint` with service invocation over `bindings.http`.

### Cloud Object Storage Bindings (Azure Blob, AWS S3, GCP Cloud Storage)

```yaml
# Azure Blob Storage (Workload Identity)
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: invoices-blob
  namespace: production
spec:
  type: bindings.azure.blobstorage
  version: v1
  metadata:
    - name: storageAccount
      value: "stordersprod"
    - name: container
      value: "invoices"
    - name: azureClientId
      value: "<managed-identity-client-id>"
scopes:
  - billing-service
---
# AWS S3 (EKS Pod Identity / IRSA — omit static keys)
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: exports-s3
  namespace: production
spec:
  type: bindings.aws.s3
  version: v1
  metadata:
    - name: bucket
      value: "orders-exports-prod"
    - name: region
      value: "us-east-1"
scopes:
  - reporting-service
---
# GCP Cloud Storage (GKE Workload Identity)
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: exports-gcs
  namespace: production
spec:
  type: bindings.gcp.bucket
  version: v1
  metadata:
    - name: bucket
      value: "orders-exports-prod"
scopes:
  - reporting-service
```

### Messaging & Notification Bindings (Kafka, SMTP)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: smtp-mailer
  namespace: production
spec:
  type: bindings.smtp
  version: v1
  metadata:
    - name: host
      value: "smtp.sendgrid.net"
    - name: port
      value: "587"
    - name: user
      value: "apikey"
    - name: password
      secretKeyRef:
        name: smtp-secrets
        key: api-key
auth:
  secretStore: secretstore
scopes:
  - notification-service
```

---

## 3. Pluggable gRPC Component Registration

Pluggable components communicate with `daprd` over a shared Unix Domain Socket (`/tmp/dapr-components-sockets/<socket-name>.sock`). `spec.type` takes `<category>.<socket-name>`:

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: custom-ledger-state
  namespace: production
spec:
  type: state.custom-ledger
  version: v1
  metadata:
    - name: endpoint
      value: "https://ledger.internal:8443"
scopes:
  - ledger-service
```
