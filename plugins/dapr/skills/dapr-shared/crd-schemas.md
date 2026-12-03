# Source-Verified Dapr Resource & CRD Schemas

Verified directly against `github.com/dapr/dapr/pkg/apis` Go Kubebuilder types (Dapr 1.19).

> [!IMPORTANT]
> **The #1 Dapr YAML Mistake**: `scopes:` and `auth:` are **ROOT-LEVEL** fields (siblings of `apiVersion`, `kind`, `metadata`, and `spec`), **NEVER** nested inside `spec:`! Kubernetes CRD validation silently strips or rejects `spec.scopes`.

## Summary of All 7 Dapr CRDs

| Kind | `apiVersion` | Root `scopes:`? | Root `auth:`? | Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `Component` | `dapr.io/v1alpha1` | Yes | Yes (`secretStore`) | State stores, pub/sub brokers, secret stores, bindings, locks, crypto, config stores, conversation LLMs. |
| `Configuration` | `dapr.io/v1alpha1` | **No** | No | Sidecar config (tracing, metrics, mTLS, ACLs, secret/API allowlists, workflow concurrency & retention, actor store bindings). Referenced via `dapr.io/config` annotation or `configFilePath` in `dapr.yaml`. |
| `Subscription` | `dapr.io/v2alpha1` | Yes | No | Declarative pub/sub topic subscription, CEL content-based `routes.rules`, `deadLetterTopic`, `bulkSubscribe`. (`v1alpha1` is deprecated.) |
| `Resiliency` | `dapr.io/v1alpha1` | Yes | No | `timeouts`, `retries`, and `circuitBreakers` bound to `apps`, `actors`, and `components` (`inbound`/`outbound`). |
| `HTTPEndpoint` | `dapr.io/v1alpha1` | Yes | Yes (`secretStore`) | Named external non-Dapr HTTP targets (`baseUrl`, `headers`, `clientTLS`) invocable via Dapr Service Invocation. |
| `MCPServer` | `dapr.io/v1alpha1` | Yes | *(Under `spec.endpoint.<http>.auth`)* | Sidecar-managed MCP server (`streamableHTTP`, `sse`, or `stdio`) exposing tools as durable workflows with optional `beforeCallTool`/`afterCallTool` workflow middleware. |
| `WorkflowAccessPolicy` | `dapr.io/v1alpha1` | Yes | No | Cross-app allowlist controlling which caller `appID`s may `schedule`, `terminate`, `raise`, `pause`, `resume`, `purge`, `get`, or `rerun` workflows/activities, with optional propagated-history `requires` gates. |

---

## 1. `Component` (`dapr.io/v1alpha1`)

Each `spec.metadata[]` item (`common.NameValuePair`) accepts `name` plus **one** of:
- `value`: literal or `{{ENV}}` / `{podName}` / `{namespace}` / `{appID}` (depending on component metadata support)
- `secretKeyRef`: `{ name: <secret-name>, key: <secret-key> }` (production standard; resolved from `auth.secretStore`, which defaults to `kubernetes` in Kubernetes mode)
- `envRef`: `<ENV_VAR_NAME>` (valid in self-hosted `dapr run` mode; disabled by default in Kubernetes for security)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: production
spec:
  type: state.postgresql
  version: v2
  ignoreErrors: false
  initTimeout: 15s
  metadata:
    - name: connectionString
      secretKeyRef:
        name: postgres-credentials
        key: connection-string
    - name: actorStateStore
      value: "true"
auth:
  secretStore: kubernetes
scopes:
  - orders-api
  - checkout-worker
```

---

## 2. `Subscription` (`dapr.io/v2alpha1`)

```yaml
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: orders-subscription
  namespace: production
spec:
  pubsubname: pubsub
  topic: orders
  routes:
    rules:
      - match: 'int(event.data.total) >= 1000'
        path: /events/high-value-orders
    default: /events/orders
  deadLetterTopic: orders-dlq
  bulkSubscribe:
    enabled: false
  metadata:
    rawPayload: "false"   # NEVER write isRawPayload (ignored by daprd!)
scopes:
  - billing-worker
```

---

## 3. `Resiliency` (`dapr.io/v1alpha1`)

In self-hosted mode, save as `resiliency.yaml` inside `--resources-path`.

```yaml
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: app-resiliency
  namespace: production
spec:
  policies:
    timeouts:
      general: 5s
      llmCall: 60s
    retries:
      pubsubInboundRetry:
        policy: exponential
        duration: 1s
        maxInterval: 15s
        maxRetries: 5
      httpRetry:
        policy: constant
        duration: 2s
        maxRetries: 3
        matching:
          httpStatusCodes: "429,500-599"
          gRPCStatusCodes: "14"
    circuitBreakers:
      downstreamBreaker:
        maxRequests: 1
        interval: 10s
        timeout: 30s
        trip: consecutiveFailures > 5
  targets:
    apps:
      pricing-service:
        timeout: general
        retry: httpRetry
        circuitBreaker: downstreamBreaker
    components:
      pubsub:
        inbound:
          timeout: general
          retry: pubsubInboundRetry
        outbound:
          retry: httpRetry
      llm-provider:
        outbound:
          timeout: llmCall
scopes:
  - orders-api
  - billing-worker
```

---

## 4. `Configuration` (`dapr.io/v1alpha1`)

> [!NOTE]
> `Configuration` has **no** `scopes:` field! In Kubernetes, omit `spec.mtls` on app-level `Configuration` CRDs (mTLS is managed cluster-wide by `daprsystem` in `dapr-system` and defaults to `enabled: true`; if `spec.mtls` is present in Kubernetes, OpenAPI requires `enabled`, `controlPlaneTrustDomain`, AND `sentryAddress`). API Token authentication is **not** configured in `Configuration`; use `dapr.io/api-token-secret` / `DAPR_API_TOKEN`.

```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: appconfig
  namespace: production
spec:
  features:
    - name: WorkflowHistorySigning
      enabled: true
  tracing:
    samplingRate: "0.1"
    otel:
      endpointAddress: "otel-collector.observability.svc.cluster.local:4317"
      isSecure: false
      protocol: grpc
  metrics:
    enabled: true
    recordErrorCodes: true
  accessControl:
    defaultAction: deny
    trustDomain: "public"
    policies:
      - appId: orders-api
        defaultAction: allow
        trustDomain: "public"
        namespace: "production"
        operations:
          - name: /v1/charge
            httpVerb: ["POST"]
            action: allow
  secrets:
    scopes:
      - storeName: kubernetes
        defaultAccess: deny
        allowedSecrets: ["postgres-credentials", "llm-secrets"]
  workflow:
    maxConcurrentWorkflowInvocations: 100
    maxConcurrentActivityInvocations: 200
    dispatchMode: pull
    stateRetentionPolicy:
      completed: 72h
      failed: 168h
      terminated: 24h
```

---

## 5. `HTTPEndpoint` (`dapr.io/v1alpha1`)

```yaml
apiVersion: dapr.io/v1alpha1
kind: HTTPEndpoint
metadata:
  name: stripe-api
  namespace: production
spec:
  baseUrl: https://api.stripe.com
  headers:
    - name: Authorization
      secretKeyRef:
        name: stripe-secrets
        key: bearer-token
auth:
  secretStore: kubernetes
scopes:
  - billing-worker
```

---

## 6. `MCPServer` (`dapr.io/v1alpha1`, Dapr 1.18+)

Exactly **one** of `spec.endpoint.streamableHTTP`, `spec.endpoint.sse`, or `spec.endpoint.stdio` must be set.

```yaml
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: github-tools
  namespace: production
spec:
  endpoint:
    streamableHTTP:
      url: https://mcp.internal.example.com/mcp
      timeout: 30s
      headers:
        - name: Authorization
          secretKeyRef:
            name: mcp-secrets
            key: bearer-token
      auth:
        secretStore: kubernetes
  middleware:
    beforeCallTool:
      - workflow:
          workflowName: validate_tool_args_workflow
        mutate: true
    afterCallTool:
      - workflow:
          workflowName: audit_tool_call_workflow
scopes:
  - research-agent
```

---

## 7. `WorkflowAccessPolicy` (`dapr.io/v1alpha1`, Dapr 1.18+)

> [!IMPORTANT]
> Rules using `requires:` must set `operations: ["schedule"]` ONLY (split `get` / `terminate` into a separate rule without `requires:`), AND the target app's `Configuration` must enable `features: [{ name: WorkflowHistorySigning, enabled: true }]` (disabled by default - when disabled, `requires:` rules fail closed and deny all calls!).

```yaml
apiVersion: dapr.io/v1alpha1
kind: WorkflowAccessPolicy
metadata:
  name: payment-workflow-policy
  namespace: production
spec:
  rules:
    - callers:
        - appID: coordinator-agent
      workflows:
        - name: ProcessPaymentWorkflow
          operations: ["schedule"]
          requires:
            - eventType: activity.completed
              name: VerifyFraudCheck
              appID: coordinator-agent
        - name: ProcessPaymentWorkflow
          operations: ["get"]
scopes:
  - payment-worker
```

---

## 8. Azure Container Apps Dapr Component Schema (ARM / Bicep / YAML)

> [!WARNING]
> Azure Container Apps managed Dapr components do **NOT** use `apiVersion: dapr.io/v1alpha1` / `kind: Component`! Passing Kubernetes CRD YAML to `az containerapp env dapr-component set --yaml` fails. Use the ACA component format below:

### ACA CLI YAML (`az containerapp env dapr-component set --yaml component.aca.yaml`)
```yaml
componentType: pubsub.azure.servicebus.topics
version: v1
ignoreErrors: false
initTimeout: 10s
metadata:
  - name: namespaceName
    value: my-sb-namespace.servicebus.windows.net
  - name: azureClientId
    value: 00000000-0000-0000-0000-000000000000 # Omit if using System-Assigned Managed Identity
scopes:
  - orders-api
  - billing-worker
```
*(When secrets are needed instead of Managed Identity, define `secrets: [{ name: conn, keyVaultUrl: ..., identity: ... }]` and reference via `secretRef: conn` in `metadata` - note `secretRef` string, NOT `secretKeyRef` object!)*
