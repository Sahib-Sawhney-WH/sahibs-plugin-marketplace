---
name: otel-genai-and-agents
description: "Instrument LLM calls, RAG pipelines, MCP tool executions, and multi-agent workflows using OpenTelemetry gen_ai.* Semantic Conventions and OpenInference spans with PII-safe prompt redaction."
---

# GenAI, MCP & Multi-Agent Observability (`gen_ai.*` & OpenInference)

Gain full visibility into agent reasoning loops, tool latency, token burn, model fallbacks, and RAG retrieval quality without leaking customer prompts or API keys.

## Reference
- **Complete `gen_ai.*` attribute & histogram specification**: [semconv-v1-29-and-genai.md](../otel-shared/references/semconv-v1-29-and-genai.md)
- **SemConv stability matrix & retired `gen_ai.system` migration**: [semconv-version-matrix-and-forbidden-attributes.md](../otel-shared/references/semconv-version-matrix-and-forbidden-attributes.md)

---

## 1. Span Hierarchy for Agent & Workflow Runs

Structure traces so a single root span parents every reasoning turn, LLM call, retrieval query, and MCP tool execution:

```text
invoke_agent support-triage (SpanKind.INTERNAL, gen_ai.agent.name="support-triage")
 ├── chat claude-sonnet-4-5 (SpanKind.CLIENT, gen_ai.operation.name="chat", gen_ai.usage.input_tokens=1420)
 ├── execute_tool lookup_order (SpanKind.INTERNAL, gen_ai.operation.name="execute_tool", gen_ai.tool.name="lookup_order")
 │    └── HTTP GET /orders/{id} (SpanKind.CLIENT)
 └── chat claude-sonnet-4-5 (SpanKind.CLIENT, gen_ai.operation.name="chat", gen_ai.usage.output_tokens=310)
```

## 2. Privacy-First Prompt & Completion Capture

- **Default in Production**: Set `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` so raw user prompts, RAG chunks, and tool outputs are **not** shipped to trace storage unredacted.
- When debugging requires content capture in staging or scrubbed production, emit `gen_ai.input.messages` / `gen_ai.output.messages` through an OTel Collector `transform` (OTTL) processor that redacts emails, SSNs, bearer tokens, and API keys before export.

## 3. Vendor-Neutral Python GenAI Wrapper (`gen_ai.*` Spans + Token Histograms)

```python
import time
from opentelemetry import metrics, trace
from opentelemetry.trace import SpanKind, Status, StatusCode

tracer = trace.get_tracer("genai.client")
meter = metrics.get_meter("genai.client")

token_histogram = meter.create_histogram(
    name="gen_ai.client.token.usage",
    unit="{token}",
    description="Input and output tokens consumed per GenAI operation",
)
duration_histogram = meter.create_histogram(
    name="gen_ai.client.operation.duration",
    unit="s",
    description="Duration of GenAI client operations",
)


async def traced_chat_call(provider: str, model: str, call_coro):
    base_attrs = {
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": provider,
        "gen_ai.request.model": model,
    }
    start = time.perf_counter()
    with tracer.start_as_current_span(f"chat {model}", kind=SpanKind.CLIENT, attributes=base_attrs) as span:
        try:
            resp = await call_coro()
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            duration_histogram.record(time.perf_counter() - start, {**base_attrs, "error.type": type(exc).__name__})
            raise

        in_tok = int(getattr(resp, "input_tokens", 0))
        out_tok = int(getattr(resp, "output_tokens", 0))
        span.set_attribute("gen_ai.usage.input_tokens", in_tok)
        span.set_attribute("gen_ai.usage.output_tokens", out_tok)
        if getattr(resp, "model", None):
            span.set_attribute("gen_ai.response.model", resp.model)

        token_histogram.record(in_tok, {**base_attrs, "gen_ai.token.type": "input"})
        token_histogram.record(out_tok, {**base_attrs, "gen_ai.token.type": "output"})
        duration_histogram.record(time.perf_counter() - start, base_attrs)
        return resp
```
