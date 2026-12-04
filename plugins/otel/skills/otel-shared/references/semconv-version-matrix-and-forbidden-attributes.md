# OpenTelemetry SemConv Version Matrix, Forbidden Attributes/APIs & SDK/Collector Stability

Authoritative compatibility and migration reference for OpenTelemetry Semantic Conventions (`v1.29+` through `v1.37+` and `semantic-conventions-genai`), forbidden legacy APIs/attributes, polyglot SDK v1/v2 signal stability, and Collector component maturity.

---

## 1. Semantic Conventions (`v1.29+` & `SemConv-GenAI`) Stable vs Retired Matrix

| Signal Domain | Stable Attribute (`v1.29+` / `SemConv-GenAI`) | Retired / Forbidden Attribute | Notes & Migration Guidance |
| :--- | :--- | :--- | :--- |
| **HTTP Request** | `http.request.method`, `http.request.method_original`, `http.request.body.size`, `http.request.resend_count` | `http.method`, `http.request_content_length`, `http.retry_count` | Uppercase HTTP verb (`"GET"`, `"POST"`, `"_OTHER"` for unknown verbs) |
| **HTTP Response & Route** | `http.response.status_code`, `http.response.body.size`, `http.route` | `http.status_code`, `http.response_content_length` | `http.route` must be the low-cardinality route template (`"/users/{id}"`) |
| **URL & User-Agent** | `url.full` (spans only), `url.path`, `url.query`, `url.scheme`, `user_agent.original` | `http.url`, `http.target`, `http.scheme`, `http.user_agent` | Scrub tokens in `url.full` / `url.query`; never place `url.full` on metrics |
| **Server & Network** | `server.address`, `server.port`, `client.address`, `network.peer.address`, `network.peer.port`, `network.protocol.version` | `net.peer.name`, `net.peer.port`, `net.host.name`, `net.host.port`, `net.sock.peer.addr`, `http.flavor` | `server.address` holds logical target hostname; `network.peer.address` holds resolved IP |
| **Database (`v1.29+` / `v1.30+`)** | `db.system.name`, `db.namespace`, `db.collection.name`, `db.operation.name`, `db.query.text`, `db.query.summary`, `db.response.status_code` | `db.system`, `db.name`, `db.statement`, `db.operation`, `db.sql.table`, `db.mongodb.collection` | Sanitize/parameterize `db.query.text` (`SELECT * FROM orders WHERE id = $1`); never attach `db.query.text` to metrics |
| **Messaging** | `messaging.system`, `messaging.operation.type` (`send`, `receive`, `process`, `settle`), `messaging.operation.name`, `messaging.destination.name`, `messaging.consumer.group.name`, `messaging.message.id` | `messaging.destination`, `messaging.destination_kind`, `messaging.operation` (legacy verbs), `messaging.kafka.consumer_group` | Pair `PRODUCER` (`send`) and `CONSUMER` (`process`) spans via W3C `traceparent` headers or Span Links on batch consumers |
| **RPC / gRPC** | `rpc.system.name` (`"grpc"`), `rpc.service`, `rpc.method`, `rpc.response.status_code`, `rpc.server.call.duration` (`s`) | `rpc.server.duration` (`ms`), `net.grpc.status_code` | Duration histograms moved from milliseconds (`ms`) to seconds (`s`) |
| **Resource & Deployment** | `service.name`, `service.version`, `service.namespace`, `service.instance.id`, `deployment.environment.name` | `deployment.environment` | Consistent `service.name` + `deployment.environment.name` across traces, metrics, logs, and profiles |
| **GenAI & Agents (`v1.37+`)** | `gen_ai.provider.name`, `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.agent.name`, `gen_ai.tool.name`, `gen_ai.conversation.id` | `gen_ai.system`, `gen_ai.usage.prompt_tokens`, `gen_ai.usage.completion_tokens`, unredacted `llm.prompts` | Keep `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` in prod unless scrubbed via OTTL |

---

## 2. Forbidden APIs, Removed Components & Cardinality Traps

### Retired SDKs, Exporters & Config Keys (Never Generate)
- **OpenCensus & OpenTracing (`opencensus-*`, `opentracing-*`)**: Archived CNCF projects. Replace completely with native OpenTelemetry SDKs (or use `opentelemetry-opentracing-shim` temporarily during phased migration).
- **Removed Jaeger Native Exporters (`opentelemetry-exporter-jaeger`, `@opentelemetry/exporter-jaeger`)**: Removed from Python, JS, Java, and .NET SDKs. Jaeger v1.35+ and v2.x ingest OTLP natively on `:4317` (gRPC) and `:4318` (HTTP).
- **Removed Collector `logging` Exporter (`otelcol >= 0.111.0`)**: Crashes Collector startup (`OCOL-001`). Always use `exporters.debug` (`verbosity: basic | normal | detailed`).
- **Removed Collector `memory_ballast` Extension**: Removed in favor of Go `GOMEMLIMIT` (`80-85%` of container memory limit) paired with `processors.memory_limiter` as the first pipeline processor (`OCOL-002`).
- **Hallucinated `exporters.azuremonitor.aad_auth` Block**: Invalid Collector schema (`OCOL-001`). Configure Microsoft Entra Workload/Managed Identity via `extensions.azureauth` + `exporters.azuremonitor.auth.authenticator: azureauth` + `service.extensions: [azureauth]`.
- **Side-by-Side Classic Vendor Agents + OTel SDK**: Never run classic `Microsoft.ApplicationInsights.AspNetCore`, `opencensus-ext-azure`, `dd-trace` (non-OTLP mode), or `aws-xray-sdk` alongside OpenTelemetry SDKs - causes duplicate ingestion billing and broken `traceparent` parent-child links.

### Forbidden High-Cardinality Dimensions
- **On Metrics (`OTEL-003`)**: Never pass `user.id`, `user_id`, `order_id`, `request_id`, `trace_id`, `span_id`, `session.id`, `email`, `client.address`, `url.full`, `db.query.text`, or raw exception strings into `.add()` / `.record()`. Attach them to spans/logs and link metrics via Histogram **Exemplars**.
- **On Span / Activity Names (`OTEL-SPAN-001`)**: Never interpolate request IDs, user IDs, or dynamic URLs into `tracer.startSpan(\`GET /users/${userId}\`)` or `ActivitySource.StartActivity($"User {userId}")`. Use static templates (`"GET /users/{id}"`, `"Users.Get"`).

---

## 3. Polyglot OpenTelemetry SDK v1 / v2 & Signal Stability Matrix

| Ecosystem | Recommended SDK Baseline | Traces | Metrics | Logs (Bridge) | Profiles | SemConv v1.29+ Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Python 3.10+** | `opentelemetry-api` / `opentelemetry-sdk >= 1.29` | Stable | Stable | Stable (`LoggingHandler` + `structlog`) | Alpha (eBPF) | Pass `SemConv v1.29+` keys directly; `OTEL_SEMCONV_STABILITY_OPT_IN=http,database` for older contrib instrumentations |
| **TypeScript / Node 20+** | `@opentelemetry/api >= 1.9`, `@opentelemetry/sdk-node >= 0.200` (JS SDK `v2.0` line) | Stable | Stable | Stable (`api-logs` / `pino` OTLP) | Alpha (eBPF) | JS SDK `v2.x` drops deprecated `SemanticResourceAttributes` / `SemanticAttributes`; import `ATTR_*` from `@opentelemetry/semantic-conventions` |
| **.NET 8 / 9 / 10** | `OpenTelemetry.Extensions.Hosting >= 1.10` + BCL `System.Diagnostics.ActivitySource` / `Meter` | Stable | Stable | Stable (`ILogger` OTLP) | Alpha (eBPF) | .NET 8+ emits stable `http.server.request.duration` (`s`) natively; always pair `Activity.AddException(ex)` with `SetStatus(ActivityStatusCode.Error)` (`OTEL-SPAN-002`) |
| **Java 21+** | `opentelemetry-bom >= 1.44`, `opentelemetry-javaagent >= 2.10` | Stable | Stable | Stable (Logback/Log4j2 appender) | Alpha (eBPF) | Javaagent `v2.x` emits stable `SemConv v1.29+` HTTP/JVM metrics and attributes by default |
| **Go 1.22+** | `go.opentelemetry.io/otel >= v1.32`, `bridges/otelslog` | Stable | Stable | Stable (`otelslog` + `log/slog`) | Alpha (eBPF) | Use `semconv/v1.27.0`+ packages and `otelhttp` / `otelgrpc` interceptors |
| **Rust 1.80+** | `opentelemetry >= 0.27`, `tracing-opentelemetry` | Stable | Stable | Experimental / Bridge | Alpha (eBPF) | Bridge `tracing` spans and structured events via `opentelemetry-appender-tracing` |

---

## 4. OpenTelemetry Collector Component Stability Matrix (`otelcol-contrib >= 0.114+`)

| Category | Component | Distribution | Signal Stability | Operational Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Receiver** | `otlp` | Core & Contrib | Traces/Metrics/Logs: **Stable**, Profiles: **Alpha/Dev** | Bind `0.0.0.0:4317` (gRPC) & `:4318` (HTTP) inside cluster; `127.0.0.1` on host networks |
| **Receiver** | `filelog` | Contrib | Logs: **Beta** (Prod-ready) | Pair with `container` operator + `file_storage` extension for crash-safe pod log offsets |
| **Receiver** | `prometheus` / `kubeletstats` / `k8s_cluster` | Contrib | Metrics: **Beta** | Scrape legacy `/metrics` endpoints and node/pod resource utilization |
| **Processor** | `memory_limiter` | Core & Contrib | All signals: **Stable** | Must be **index 0** in every pipeline (`OCOL-002`) + container `GOMEMLIMIT` |
| **Processor** | `batch` | Core & Contrib | Traces/Metrics/Logs: **Stable** | Must run **after** `tail_sampling` and **last** before exporters (`OCOL-003`) |
| **Processor** | `k8sattributes` / `resourcedetection` | Contrib | Traces/Metrics/Logs: **Beta** | Enriches `k8s.pod.name`, `k8s.namespace.name`, `k8s.deployment.name`, cloud region/zone |
| **Processor** | `transform` (OTTL) / `filter` | Contrib | Traces/Metrics/Logs: **Beta** | Preferred engine for PII/header scrubbing (`delete_key`, `replace_pattern`), replacing legacy `attributes` where complex logic is needed |
| **Processor** | `tail_sampling` | Contrib | Traces: **Beta** | Requires stateful trace-ID routing (`loadbalancing` exporter) when running `>1` Gateway replica |
| **Connector** | `spanmetrics` / `servicegraph` | Contrib | Traces -> Metrics: **Beta** | Generates RED histograms + Exemplars from raw spans **before** `tail_sampling`; must be wired as both exporter and receiver (`OCOL-005`) |
| **Exporter** | `otlp` / `otlphttp` / `debug` | Core & Contrib | Traces/Metrics/Logs: **Stable** | Enable `retry_on_failure` + `sending_queue` on remote hops (`OCOL-006`) |
| **Exporter** | `loadbalancing` | Contrib | Traces/Logs: **Beta** | Consistent-hash `routing_key: traceID` from DaemonSet agents to headless Gateway `Service` |
| **Exporter** | `azuremonitor` / `awsxray` / `prometheusremotewrite` | Contrib | **Beta** | Pair with `azureauth` / `sigv4auth` extensions enabled in `service.extensions` |
| **Extension** | `health_check`, `azureauth`, `sigv4auth`, `googleclientauth`, `file_storage` | Contrib | **Beta / Stable** | Declare under `extensions:` AND enable under `service.extensions` (`OCOL-001`) |
