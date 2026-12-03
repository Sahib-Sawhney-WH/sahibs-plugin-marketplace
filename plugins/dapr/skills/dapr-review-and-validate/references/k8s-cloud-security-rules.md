# CRD, Kubernetes, Multi-Cloud & Security Audit Rules (`DCRD-*`, `DK8S-*`, `DACA-*`, `DSEC-*`)

Verified against `github.com/dapr/dapr/pkg/apis` Go CRD structs (v1.19+). Most of these rules are also checked automatically by `scripts/validate_dapr.py`.

## 1. Dapr CRD Schema Rules (`DCRD-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DCRD-001` | critical | `scopes:` or `auth:` placed inside `spec:` on `Component`, `Subscription`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, or `WorkflowAccessPolicy` | Invalid per Dapr Go CRD structs; Kubernetes strips `spec.scopes`, leaving the resource **unscoped** across all apps! | Move `scopes:` and `auth:` to the root document level (sibling of `spec:`) |
| `DCRD-002` | warning | `scopes:` placed on `kind: Configuration` | `Configuration` has no `scopes` field (`GetScopes()` returns `nil`) | Remove `scopes:` and reference the Configuration via `dapr.io/config` annotation or `configFilePath` |
| `DCRD-003` | critical | Hallucinated `spec.authentication` block inside `kind: Configuration` | Does not exist in Dapr `ConfigurationSpec` | Configure API tokens via `dapr.io/api-token-secret` / `DAPR_API_TOKEN` |
| `DCRD-004` | critical | `kind: MCPServer` sets zero or more than one transport (`streamableHTTP`, `sse`, `stdio`) under `spec.endpoint` | Violates CEL XValidation `(has(streamableHTTP) + has(sse) + has(stdio)) == 1` | Set exactly one transport under `spec.endpoint` |
| `DCRD-005` | critical | `kind: WorkflowAccessPolicy` attaches `requires:` to a workflow rule whose `operations` is not `["schedule"]` | Violates CEL XValidation (`requires` checks propagated history carried only on `schedule`) | Restrict `operations` to `["schedule"]` on rules using `requires`, and add a separate rule for `get`/`terminate` |
| `DCRD-006` | warning | Kubernetes production CRD omits `metadata.namespace` or uses `namespace: default` | Accidental cross-team leakage or deployment to wrong namespace | Specify an explicit workload namespace (skip in `--mode local`) |
| `DCRD-007` | warning | Production Kubernetes `Component` uses `envRef` in `spec.metadata` | `envRef` is disabled by default in Kubernetes `daprd` for security | Use `secretKeyRef` + `auth.secretStore` (or keyless cloud workload identity) |

## 2. Kubernetes Workload & Jobs Rules (`DK8S-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DK8S-001` | critical | Workload sets `dapr.io/enabled: "true"` without `dapr.io/app-id` | Sidecar injection fails or generates unpredictable identity | Set lowercase kebab-case `dapr.io/app-id` |
| `DK8S-002` | warning | Workload receives inbound HTTP/gRPC (Pub/Sub, Service Invocation, Jobs, Actors) without valid `dapr.io/app-port` | `daprd` cannot deliver callbacks to the application container | Set `dapr.io/app-port` matching `containerPort` (exempt streaming-only workers) |
| `DK8S-003` | warning | Missing `dapr.io/sidecar-cpu-request`, `sidecar-memory-request`, `sidecar-cpu-limit`, or `sidecar-memory-limit` | Omitting requests gives `daprd` the worst Burstable OOM score under node pressure, destabilizes HPA, and fails GKE Autopilot admission | Set all four sidecar resource annotations (size memory limit `>= 4x max-body-size + working set`) |
| `DK8S-004` | info | Production `Deployment` omits `dapr.io/block-shutdown-duration` / `dapr.io/graceful-shutdown-seconds` | Rolling restarts drop in-flight pub/sub or workflow activity callbacks | Set `dapr.io/block-shutdown-duration: "20s"` and `terminationGracePeriodSeconds >= 35` |
| `DK8S-005` | critical | Workload `dapr.io/app-id` does not match `scopes:` of the `Component` / `Subscription` resources it uses | `daprd` refuses to load the component/subscription for that app | Align `dapr.io/app-id` and root `scopes:` |
| `DK8S-006` | critical | Dapr Jobs callback route mounted under a prefix (`/api/job/{name}`, `/dapr/job/{name}`) or using non-existent callback header | `daprd` invokes `POST /job/{name}` at the app root - prefixed routes 404! | Mount `POST /job/{job_name}` at root `/` |
| `DK8S-007` | warning | `dapr.io/sidecar-memory-limit` is `< 4x` `dapr.io/max-body-size` (or legacy `http-max-request-size`) | `daprd` buffers, copies, and JSON/protobuf-marshals payloads in memory; static `128Mi`/`256Mi` limits OOMKill on `64Mi` payloads | Set `dapr.io/sidecar-memory-limit` to at least `4x max-body-size` + baseline (`>=512Mi` for `64Mi` bodies) and raise SDK 4 MiB gRPC message limits |
| `DK8S-008` | warning | Workload uses deprecated `dapr.io/http-max-request-size` instead of `dapr.io/max-body-size` | `http-max-request-size` is deprecated in Dapr and takes raw integer MiB rather than Kubernetes quantity strings | Replace with `dapr.io/max-body-size: "<N>Mi"` (e.g. `"16Mi"` or `"64Mi"`) |

## 3. Azure Container Apps Rules (`DACA-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DACA-001` | critical | Passing Kubernetes `apiVersion: dapr.io/v1alpha1` YAML into `az containerapp env dapr-component set` or Bicep `daprComponents` | ACA expects `componentType`, `version`, `metadata`, `secrets`, `scopes` - K8s CRD YAML is rejected! | Convert to ACA Dapr component schema (`--target aca` in `generate_resource.py`) |
| `DACA-002` | critical | ACA Dapr component `metadata` uses Kubernetes `secretKeyRef: {name, key}` instead of ACA `secretRef: <secret-name>` | ACA schema uses top-level `secrets` array + `secretRef` string | Use Managed Identity (`azureClientId`) or ACA `secrets` + `secretRef` |
| `DACA-003` | warning | ACA Container App running Dapr Workflows, Actors, or Jobs has `minReplicas: 0` | Scale-to-zero suspends workflow/actor timers and background callbacks | Set `minReplicas: 1` (or higher) |

## 4. Security & Resiliency Rules (`DSEC-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DSEC-001` | critical | Plaintext secret (`password`, `connectionString`, `secret`, `apiKey`, `token`, `saslPassword`, `key`) in `value:` for a non-localhost endpoint | Credential leak in Git and logs | Use keyless cloud Workload/Managed Identity or `secretKeyRef` |
| `DSEC-002` | critical | `Configuration` explicitly sets `spec.mtls.enabled: false` in production (`--mode k8s`) | Disables SPIFFE mTLS encryption and app-identity verification between sidecars! *(Note: omitting `spec.mtls` is SAFE because Dapr defaults `mtls.enabled` to `true`!)* | Set `mtls.enabled: true` or omit `spec.mtls` |
| `DSEC-003` | warning | Non-localhost Redis/Kafka/Postgres component without TLS (`enableTLS: "true"` / `sslmode=require`) or authentication | Cleartext data/traffic beyond loopback | Enable TLS and authentication |
| `DSEC-004` | warning | ECS Fargate or Cloud Run `daprd` sidecar omits `--dapr-listen-addresses=127.0.0.1` | Risks exposing unauthenticated Dapr sidecar API beyond loopback | Pass `--dapr-listen-addresses=127.0.0.1` |
| `DSEC-005` | info | Workload omits `dapr.io/api-token-secret` / `DAPR_API_TOKEN` | Optional defense-in-depth when `daprd` binds strictly to `127.0.0.1` inside a single-tenant `NetworkPolicy`-isolated pod; required (`warning`/`critical`) when untrusted containers share the pod network namespace or `daprd` listens beyond loopback | Add `dapr.io/api-token-secret` + `DAPR_API_TOKEN` when multiple trust domains share a pod |

## 5. HTTP Middleware & Pipeline Rules (`DMW-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DMW-001` | critical | `middleware.http.oauth2`, `oauth2clientcredentials`, or `bearer` uses plain `http://` (non-localhost) for `authURL`, `tokenURL`, `issuer`, `issuerURL`, or `jwksURL` | Leaks bearer tokens and authorization codes over cleartext HTTP | Use `https://` identity provider URLs |
| `DMW-002` | critical | `middleware.http.opa` `rego` policy omits `default allow = false` (or sets `default allow = true`) | Fail-open authorization permits unauthenticated/unauthorized requests by default | Set `default allow = false` in `package http` |
| `DMW-003` | critical | `middleware.http.ratelimit` omits `maxRequestsPerSecond` or sets a non-positive integer (`<= 0`) | Breaks rate-limit initialization or blocks all traffic | Set a positive integer string (e.g. `"100"`) |
| `DMW-004` | warning | `Configuration` `httpPipeline` or `appHttpPipeline` places `ratelimit` AFTER `oauth2`/`bearer`, or places `opa` BEFORE `oauth2`/`bearer` | Allows DoS of expensive JWKS/OAuth endpoints or runs authorization before identity claims exist | Order handlers `routerchecker -> ratelimit -> bearer/oauth2 -> opa -> routeralias` |
