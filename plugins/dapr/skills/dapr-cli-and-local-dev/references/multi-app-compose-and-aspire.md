# Multi-App Run (`dapr.yaml`), Docker Compose & .NET Aspire

## 1. Multi-App Run (`dapr.yaml`)

`dapr run -f .` starts multiple microservices and their `daprd` sidecars together with consolidated logs.

### Port Allocation Discipline (Avoid Startup Collisions!)
Assign sequential, non-overlapping ports across every app in `dapr.yaml`:
- `appPort`: `8001`, `8002`, `8003` ... *(omit `appPort` entirely for pure outbound workers or streaming-only pub/sub subscribers)*
- `daprHTTPPort`: `3501`, `3502`, `3503` ...
- `daprGRPCPort`: `50001`, `50002`, `50003` ...
- `metricsPort`: `9091`, `9092`, `9093` ... *(remember `dapr_zipkin` / Prometheus / slim binaries often use `9090`)*

```yaml
version: 1
common:
  resourcesPath: ./resources
  configFilePath: ./resources/tracing.yaml
  logLevel: info
  env:
    OTEL_EXPORTER_OTLP_ENDPOINT: http://localhost:4317
apps:
  - appID: orders-api
    appDirPath: ./orders-api
    appPort: 8001
    appProtocol: http
    daprHTTPPort: 3501
    daprGRPCPort: 50001
    metricsPort: 9091
    command: ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
  - appID: billing-worker
    appDirPath: ./billing-worker
    appPort: 8002
    appProtocol: http
    daprHTTPPort: 3502
    daprGRPCPort: 50002
    metricsPort: 9092
    command: ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8002"]
```

> [!TIP]
> Never hardcode `localhost:3500` or `50001` in application code when using `dapr.yaml`! Official Dapr SDKs automatically read `DAPR_HTTP_PORT` and `DAPR_GRPC_PORT` injected by `dapr run` into each app's environment. If making raw HTTP calls (e.g. `httpx` or `fetch`), read `DAPR_HTTP_PORT` from `os.getenv("DAPR_HTTP_PORT", "3500")`.

---

## 2. Docker Compose Sidecar Pattern

In `docker-compose.yaml`, each application container gets a companion `daprd` container sharing its network namespace via `network_mode: "service:<app>"` so both talk over `127.0.0.1`:

```yaml
services:
  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  placement:
    image: daprio/dapr:1.19.1
    command: ["./placement", "-port", "50006"]
    ports: ["50006:50006"]

  scheduler:
    image: daprio/dapr:1.19.1
    command: ["./scheduler", "--port", "50007", "--etcd-data-dir", "/var/lock/dapr/scheduler"]
    ports: ["50007:50007"]

  orders-api:
    build: ./orders-api
    ports: ["8001:8001"]
    environment:
      - DAPR_HTTP_PORT=3500
      - DAPR_GRPC_PORT=50001
    depends_on: [redis, placement, scheduler]

  orders-api-dapr:
    image: daprio/daprd:1.19.1
    command:
      [
        "./daprd",
        "--app-id", "orders-api",
        "--app-port", "8001",
        "--dapr-http-port", "3500",
        "--dapr-grpc-port", "50001",
        "--placement-host-address", "placement:50006",
        "--scheduler-host-address", "scheduler:50007",
        "--resources-path", "/components",
        "--config", "/components/tracing.yaml"
      ]
    volumes:
      - "./resources:/components:ro"
    network_mode: "service:orders-api"
    depends_on: [orders-api]
```

---

## 3. .NET Aspire (`CommunityToolkit.Aspire.Hosting.Dapr`)

Open-source .NET Aspire orchestrates Dapr sidecars natively in `AppHost/Program.cs`:

```bash
dotnet add AppHost package CommunityToolkit.Aspire.Hosting.Dapr
```

```csharp
using CommunityToolkit.Aspire.Hosting.Dapr;

var builder = DistributedApplication.CreateBuilder(args);

var ordersApi = builder.AddProject<Projects.Orders_Api>("orders-api")
    .WithDaprSidecar(new DaprSidecarOptions
    {
        AppId = "orders-api",
        ResourcesPaths = ["../resources"]
    });

var billingWorker = builder.AddProject<Projects.Billing_Worker>("billing-worker")
    .WithDaprSidecar(new DaprSidecarOptions
    {
        AppId = "billing-worker",
        ResourcesPaths = ["../resources"]
    });

builder.Build().Run();
```
- When `DaprSidecarOptions.AppId` is set, component/subscription `scopes:` must match `AppId` (otherwise they match the Aspire resource name).
- Aspire automatically assigns unique sidecar ports and injects `DAPR_HTTP_PORT` / `DAPR_GRPC_PORT` into each project.
