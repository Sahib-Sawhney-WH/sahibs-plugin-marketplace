# HTTP Middleware Pipelines, Bindings & Pluggable gRPC Components

## 1. HTTP Middleware (`middleware.http.*`)

Dapr intercepts HTTP traffic in two distinct pipelines configured inside `kind: Configuration`:
- **`spec.httpPipeline`**: Applies to **inbound** HTTP requests entering the Dapr sidecar before reaching your application.
- **`spec.appHttpPipeline`**: Applies to **outbound** HTTP calls leaving your application through Dapr service invocation.

### Pipeline Ordering Rules

Always order `httpPipeline.handlers` so cheap validation and rate limiting execute **before** cryptographic token verification or policy evaluation:
1. `middleware.http.routerchecker` - Regex path allowlist (`^[A-Za-z0-9/_.-]+$`)
2. `middleware.http.ratelimit` or `middleware.http.sentinel` - Shed overload before auth endpoints can be DoS'd
3. `middleware.http.bearer` or `middleware.http.oauth2` - Validate OIDC/JWT signature, `issuer`, and `audience`
4. `middleware.http.opa` - Evaluate Rego authorization rules (`default allow = false` mandatory!)
5. `middleware.http.routeralias` or `middleware.http.wasm` - Rewrite paths or mutate headers last

See [`../../dapr-shared/component-templates/middleware-and-bindings.md`](../../dapr-shared/component-templates/middleware-and-bindings.md) for copy-ready YAML manifests and attach the `Configuration` to pods via `dapr.io/config: "api-security-config"`.

---

## 2. Input & Output Bindings (`bindings.*`)

### When to Choose Bindings vs Newer Dapr Building Blocks

| Use Case | Prefer | Why |
| :--- | :--- | :--- |
| Scheduled / cron execution | **Jobs API** (`/v1.0/jobs`) | Raft-backed `dapr-scheduler` avoids duplicate triggers across horizontal replicas (unlike `bindings.cron`). |
| Calling external REST APIs | **`HTTPEndpoint`** + Service Invocation | Supports mTLS/TLS certs, root `auth:`, header injection, and `Resiliency` policies per endpoint. |
| Cloud object storage, queues, IoT MQTT, SMTP | **`bindings.*`** | Clean decoupled input (`POST /<binding-name>`) and output (`/v1.0/bindings/<name>`) adapters. |

### Invoking Output Bindings & Receiving Input Bindings

**Python (`dapr.aio.clients.DaprClient` + FastAPI):**
```python
import json
from fastapi import FastAPI, Request
from dapr.aio.clients import DaprClient

app = FastAPI()

@app.post("/invoices-blob")  # Matches metadata.name of input binding Component
async def on_new_blob(request: Request) -> dict:
    event = await request.json()
    return {"status": "SUCCESS"}

async def upload_invoice(invoice_id: str, content: dict) -> None:
    async with DaprClient() as client:
        await client.invoke_binding(
            binding_name="invoices-blob",
            operation="create",
            data=json.dumps(content),
            binding_metadata={"blobName": f"{invoice_id}.json"},
        )
```

**.NET (`DaprClient`):**
```csharp
await daprClient.InvokeBindingAsync(
    bindingName: "invoices-blob",
    operation: "create",
    data: invoiceDto,
    metadata: new Dictionary<string, string> { ["blobName"] = $"{invoiceId}.json" },
    cancellationToken: ct);
```

**TypeScript (`@dapr/dapr`):**
```typescript
await client.binding.send("invoices-blob", "create", invoiceDto, {
  blobName: `${invoiceId}.json`,
});
```

---

## 3. Custom Pluggable gRPC Components

When an internal database, ledger, or queue has no built-in component in `dapr/components-contrib`, build an out-of-process **Pluggable Component** speaking Dapr's component gRPC protocol (`dapr.proto.components.v1`) over a shared Unix Domain Socket.

### Architecture & Socket Path

- Default socket directory: `/tmp/dapr-components-sockets`
- Socket filename `<socket-name>.sock` registers component type `state.<socket-name>`, `pubsub.<socket-name>`, `bindings.<socket-name>`, or `secretstores.<socket-name>`.
- Local run: `dapr run --app-id ledger-svc --unix-domain-socket /tmp/dapr-components-sockets -- ...`

### Python Pluggable State Store Skeleton (`"dapr[grpc]>=1.19.0"`)

Install `"dapr-pluggable-components"` or `"dapr[grpc]>=1.19.0"` + `grpcio` and bind a Unix socket server:

```python
import os
import grpc
from concurrent import futures
from dapr.proto.components.v1 import state_pb2, state_pb2_grpc

SOCKET_PATH = os.getenv(
    "DAPR_COMPONENT_SOCKET_PATH",
    "/tmp/dapr-components-sockets/custom-ledger.sock",
)

class CustomLedgerStateStore(state_pb2_grpc.StateStoreServicer):
    def __init__(self) -> None:
        self._store: dict[str, bytes] = {}

    def Init(self, request: state_pb2.InitRequest, context: grpc.ServicerContext):
        props = dict(request.metadata.properties)
        # Validate props.get("endpoint") etc.
        return state_pb2.InitResponse()

    def Features(self, request, context):
        return state_pb2.FeaturesResponse(features=["ETAG", "TTL"])

    def Ping(self, request, context):
        return state_pb2.PingResponse()

    def Get(self, request: state_pb2.GetRequest, context):
        data = self._store.get(request.key, b"")
        return state_pb2.GetResponse(data=data)

    def Set(self, request: state_pb2.SetRequest, context):
        self._store[request.key] = request.value
        return state_pb2.SetResponse()

    def Delete(self, request: state_pb2.DeleteRequest, context):
        self._store.pop(request.key, None)
        return state_pb2.DeleteResponse()

def serve() -> None:
    os.makedirs(os.path.dirname(SOCKET_PATH), exist_ok=True)
    if os.path.exists(SOCKET_PATH):
        os.remove(SOCKET_PATH)
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=8))
    state_pb2_grpc.add_StateStoreServicer_to_server(CustomLedgerStateStore(), server)
    server.add_insecure_port(f"unix://{SOCKET_PATH}")
    server.start()
    server.wait_for_termination()

if __name__ == "__main__":
    serve()
```

### Kubernetes Pod Configuration for Pluggable Components

Dapr supports two Kubernetes wiring modes for Unix-socket pluggable components:
1. **Manual Container in Pod Spec (`dapr.io/pluggable-components`)**: Declare the pluggable container inside `spec.template.spec.containers` and list its container name on `dapr.io/pluggable-components: "custom-ledger"` (`dapr-sidecar-injector` automatically mounts the shared `/tmp/dapr-components-sockets` `emptyDir` volume into both `daprd` and `custom-ledger`).
2. **Automatic Operator Injection (`dapr.io/inject-pluggable-components: "true"`)**: Annotate the `kind: Component` manifest with `dapr.io/component-container: '{"image":"ghcr.io/org/custom-ledger-component:1.0.0"}'` and set `dapr.io/inject-pluggable-components: "true"` on the Pod.

Example using explicit container declaration (`dapr.io/pluggable-components`):

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ledger-service
  namespace: production
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "ledger-service"
        dapr.io/app-port: "8080"
        dapr.io/pluggable-components: "custom-ledger"
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "128Mi"
        dapr.io/sidecar-cpu-limit: "500m"
        dapr.io/sidecar-memory-limit: "512Mi"
    spec:
      containers:
        - name: ledger-service
          image: ghcr.io/org/ledger-service:1.0.0
          ports:
            - containerPort: 8080
        - name: custom-ledger
          image: ghcr.io/org/custom-ledger-component:1.0.0
          env:
            - name: DAPR_COMPONENT_SOCKET_PATH
              value: /tmp/dapr-components-sockets/custom-ledger.sock
```
