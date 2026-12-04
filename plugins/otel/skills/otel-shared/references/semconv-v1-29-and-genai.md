# OpenTelemetry Semantic Conventions (`v1.29+` & `SemConv-GenAI`) Reference

Base LLMs routinely emit retired `v1.12`-`v1.20` OpenTelemetry attribute names or deprecated early GenAI keys (`gen_ai.system`). Always emit the stable `v1.29+` core attributes and `open-telemetry/semantic-conventions-genai` (`v1.37+` / split repo as of `v1.42.0+`) attributes below so dashboards, Collector transforms, and cloud backends correlate spans, metrics, and logs identically.

## 1. Retired vs Stable `SemConv v1.29+` Attribute Migration Table

| Domain | Retired / Deprecated Attribute (Avoid) | Stable `v1.29+` Attribute (Use) | Example |
| :--- | :--- | :--- | :--- |
| **Environment** | `deployment.environment` | `deployment.environment.name` | `"production"`, `"staging"` |
| **Remote Host / Port** | `net.peer.name`, `net.peer.port`, `net.host.name` | `server.address`, `server.port` | `"orders-db.internal"`, `5432` |
| **HTTP Method & Status** | `http.method`, `http.status_code` | `http.request.method`, `http.response.status_code` | `"POST"`, `201` |
| **HTTP URL & Route** | `http.url`, `http.target`, `http.scheme` | `url.full` (spans only!), `url.path`, `url.scheme`, `http.route` | `http.route="/orders/{id}"` |
| **HTTP Body Size** | `http.request_content_length` | `http.request.body.size`, `http.response.body.size` | `1024` |
| **RPC / gRPC** | `rpc.server.duration` (`ms`) | `rpc.system.name`, `rpc.server.call.duration` (`s`), `rpc.response.status_code` | `"grpc"`, `0.042` |
| **Database** | `db.system`, `db.statement`, `db.name`, `db.operation` | `db.system.name`, `db.query.text`, `db.namespace`, `db.operation.name` | `"postgresql"`, `"SELECT"` |
| **Messaging** | `messaging.destination`, `messaging.operation` | `messaging.destination.name`, `messaging.operation.type` | `"orders.created"`, `"process"` |
| **Kubernetes** | Custom `pod_name` / `ns` tags | `k8s.namespace.name`, `k8s.pod.name`, `k8s.deployment.name`, `k8s.container.name`, `k8s.node.name` | `"payments"`, `"orders-7d9f"` |
| **GenAI Provider & Tokens** | `gen_ai.system`, `gen_ai.usage.prompt_tokens`, `gen_ai.usage.completion_tokens` | `gen_ai.provider.name`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` | `"openai"`, `"anthropic"`, `"aws.bedrock"` |
| **Exceptions** | Custom `err_msg` / `stack` tags | `exception.type`, `exception.message`, `exception.stacktrace`, `error.type` | Via `span.record_exception(exc)` |

> **Metric Cardinality Rule**: Never copy `url.full`, `db.query.text`, `user.id`, `session.id`, or `trace_id` onto **metric** attributes. Only low-cardinality templates (`http.route`, `http.request.method`, `http.response.status_code`, `db.operation.name`, `error.type`) belong on metrics.

---

## 2. `gen_ai.*` & Agent Observability Attributes (`semantic-conventions-genai`)

| Attribute | Type | Required / Opt-In | Purpose |
| :--- | :--- | :--- | :--- |
| `gen_ai.operation.name` | `string` | Required | `"chat"`, `"embeddings"`, `"execute_tool"`, `"invoke_agent"` |
| `gen_ai.provider.name` | `string` | Required | `"openai"`, `"anthropic"`, `"aws.bedrock"`, `"gcp.vertex_ai"`, `"gcp.gemini"`, `"azure.ai.openai"`, `"azure.ai.inference"` (replaces deprecated `gen_ai.system`) |
| `gen_ai.request.model` | `string` | Required | Requested model ID (e.g., `"claude-sonnet-4-5"`, `"gpt-4o"`) |
| `gen_ai.response.model` | `string` | Recommended | Actual model served by provider |
| `gen_ai.response.finish_reasons` | `string[]` | Recommended | `["stop"]`, `["tool_calls"]`, `["length"]` |
| `gen_ai.usage.input_tokens` | `int` | Required | Prompt/input tokens consumed |
| `gen_ai.usage.output_tokens` | `int` | Required | Completion/output tokens generated |
| `gen_ai.agent.name` / `gen_ai.agent.id` | `string` | Recommended | Logical agent name and instance identifier |
| `gen_ai.tool.name` / `gen_ai.tool.call.id` | `string` | Recommended | Tool invoked during an agent turn |
| `gen_ai.input.messages` / `gen_ai.output.messages` | `json/struct` | **Opt-In Only** | Structured message array attribute/event; disable raw prompt/completion capture in prod unless PII-redacted (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false`) |

### Standard GenAI Histograms
- `gen_ai.client.token.usage` (`{token}`): attributes `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.token.type` (`"input"` | `"output"`), `gen_ai.request.model`, `gen_ai.response.model`, `server.address`.
- `gen_ai.client.operation.duration` (`s`): explicit buckets `[0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.56, 5.12, 10.24, 20.48, 40.96, 81.92]`.
