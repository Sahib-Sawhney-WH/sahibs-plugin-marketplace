---
description: "Instrument LLM calls, RAG pipelines, MCP tools, and multi-agent workflows with OpenTelemetry gen_ai.* Semantic Conventions and OpenInference"
---

# `/otel:genai` - GenAI, MCP & Agent Instrumentation

Instrument AI workloads using `skills/otel-genai-and-agents/SKILL.md`:
1. Emit `invoke_agent`, `chat`, `embeddings`, and `execute_tool` spans with `gen_ai.operation.name`, `gen_ai.provider.name` (replacing deprecated `gen_ai.system`), `gen_ai.request.model`, `gen_ai.usage.input_tokens`, and `gen_ai.usage.output_tokens`.
2. Record `gen_ai.client.token.usage` and `gen_ai.client.operation.duration` histograms with extended bucket boundaries (`0.01s`..`81.92s`).
3. Keep `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` in production by default unless routed through OTTL PII scrubbing.
