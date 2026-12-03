# OpenTelemetry & Structured Logging Plugin Compatibility (`v1.0.0`)

Targets **100% vendor-neutral CNCF OpenTelemetry (`SemConv v1.29+` & `GenAI`)** and modern structured JSON logging across **Python, .NET, TypeScript/Node.js, Go, Java, and Kubernetes**.

## Runtime & SDK Matrix

| Ecosystem | Recommended Packages | Avoid / Legacy |
| :--- | :--- | :--- |
| **Python 3.10+** | `opentelemetry-sdk>=1.28`, `opentelemetry-exporter-otlp`, `structlog>=24.1` | `opencensus`, `opentracing`, `print()` in services, `logger.info(f"...")`, `SimpleSpanProcessor` in prod |
| **.NET 8 / 9 / 10** | `OpenTelemetry.Extensions.Hosting`, `OpenTelemetry.Exporter.OpenTelemetryProtocol`, `[LoggerMessage]` | `$"..."` interpolated `ILogger` calls (`CA2254`), side-by-side classic App Insights SDK + OTel |
| **TypeScript / Node 20+** | `@opentelemetry/sdk-node`, `@opentelemetry/exporter-trace-otlp-grpc`, `pino>=9.0` | Template-literal `logger.info(\`...\`)` without structured object |
| **Go 1.22+** | `go.opentelemetry.io/otel`, `log/slog` (`JSONHandler`) | Unstructured `fmt.Println` / `log.Printf` in services |
| **Java 21+** | `io.opentelemetry:opentelemetry-bom`, `opentelemetry-javaagent`, SLF4J + Logback JSON | `System.out.println`, legacy `jaeger-client` |
| **OTel Collector** | `otel/opentelemetry-collector-contrib` **`>= 0.114.0`** | Missing `memory_limiter`, `batch` before `tail_sampling`, inline header secrets |

## Coding Agent Compatibility
- **Claude Code**: `.claude-plugin/plugin.json`, 12 `/otel:*` commands, 6 subagents, 9 skills, `PostToolUse` guardrail hook.
- **Google Antigravity / Cursor / Gemini CLI / Codex / Copilot**: `plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, `AGENTS.md`, `rules/AGENTS.md`, `.cursor/rules/otel-guidelines.mdc`, `.github/copilot-instructions.md`, and `skills/*/SKILL.md`.
