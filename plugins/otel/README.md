# OpenTelemetry, Structured Logging & SRE Master Plugin (`v1.1.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Vendor-Neutral CNCF OpenTelemetry (`SemConv v1.29+` & `GenAI`), Polyglot Structured Logging & SRE Burn-Rate Alerting** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Eliminates unstructured `print()` / f-string / `$"..."` log soup, swallowed stack traces, duplicate log-and-rethrow storms, leaked credentials, replay log amplification, Prometheus metric cardinality explosions, broken Collector pipelines, and noisy static-threshold alerts - enforced in real time by `<50ms` `PostToolUse` AST and YAML guardrails.

---

## Installation

```bash
# Claude Code Marketplace
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install otel@sahibs-plugin-marketplace

# Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/otel
```

---

## What's Inside (`v1.1.0`)

### 1. 9 Modular Skills (`skills/`)

| Skill | Purpose |
| :--- | :--- |
| `otel-logging-best-practices` | Production JSON logging across Python (`structlog`/stdlib), .NET (`[LoggerMessage]`), TS (`pino`), Go (`slog`), and Java (`SLF4J`) with `trace_id`/`span_id` injection, `exc_info=True` discipline, single-boundary error logging, PII redaction, and replay-safe workflow guards |
| `otel-sdk-instrumentation` | Singleton `TracerProvider`/`MeterProvider`/`LoggerProvider`, `BatchSpanProcessor`, W3C `tracecontext`/`baggage` propagation across async tasks/threads/brokers, declarative SDK YAML, and `SIGTERM` `shutdown()` |
| `otel-metrics-and-cardinality` | Counter/UpDownCounter/Histogram/Gauge design, cardinality budgets (`OTEL-003`, `OTEL-SPAN-001`), custom bucket `View`s for long-running workflows/AI, and trace Exemplars |
| `otel-genai-and-agents` | `gen_ai.*` Semantic Conventions (`gen_ai.provider.name`) & OpenInference spans for LLMs, RAG, MCP tools, and multi-agent workflows with PII-safe prompt redaction |
| `otel-collector-and-pipelines` | Hardened `otelcol-contrib` & K8s Operator configs (`kind: OpenTelemetryCollector` & zero-code `kind: Instrumentation`, `filelog` CRI/JSON logs, `memory_limiter` -> OTTL redaction -> `tail_sampling` -> `batch`, `OBI` eBPF & OTLP continuous `profiles`) |
| `otel-sre-slos-and-dashboards` | Google SRE multi-window burn-rate `PrometheusRule` generator (`scripts/generate_slo_alerts.py`), Collector health alerts, and Grafana `Metrics <-> Traces <-> Logs` correlation |
| `otel-cloud-backends` | Vendor-neutral OTLP export to Grafana LGTM, Azure Monitor (`azureauth` Workload Identity), AWS ADOT / AMP (`sigv4auth`), Google Cloud Telemetry (`googleclientauth`), and ClickHouse |
| `otel-review-and-validate` | Static code & Collector audit (`OLOG-001..009`, `OTEL-001..005`, `OTEL-SDK-002`, `OTEL-LOG-001..002`, `OTEL-SPAN-001..002`, `OCOL-001..006`, `OSRE-001`) via `validate_otel_code.py` and `validate_otel_config.py` |
| `otel-shared` | `SemConv v1.29+` version/stability matrices, forbidden legacy APIs, `gen_ai.*` schemas, and validator rule catalogs |

### 2. 12 Slash Commands (`commands/`)
`/otel:init`, `/otel:logging`, `/otel:audit`, `/otel:collector`, `/otel:slo`, `/otel:genai`, `/otel:metrics`, `/otel:grafana`, `/otel:redact`, `/otel:propagate`, `/otel:backend`, and `/otel:migrate`.

### 3. 6 Specialized Subagents (`agents/`)
`logging-hygiene-auditor`, `otel-sdk-architect`, `collector-pipeline-engineer`, `sre-slo-specialist`, `genai-observability-expert`, and `cardinality-guardian`.

### 4. Verification & Self-Tests

```bash
node scripts/validate-plugin.mjs
python skills/otel-review-and-validate/scripts/validate_otel_code.py --self-test
python skills/otel-review-and-validate/scripts/validate_otel_config.py --self-test
python skills/otel-sre-slos-and-dashboards/scripts/generate_slo_alerts.py --self-test
python -m pytest tests
```
