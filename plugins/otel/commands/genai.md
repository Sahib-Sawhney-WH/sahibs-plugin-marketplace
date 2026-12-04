---
description: "Instrument LLM calls, RAG pipelines, MCP tools, and multi-agent workflows with OpenTelemetry gen_ai.* Semantic Conventions and OpenInference"
---

# `/otel:genai` - GenAI, MCP & Agent Instrumentation

Instrument LLM clients, RAG retrievers, MCP servers, and multi-agent orchestrators using `${CLAUDE_PLUGIN_ROOT}/skills/otel-genai-and-agents/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/otel-shared/references/semconv-v1-29-and-genai.md`.

## Procedural Checklist
- [ ] **1. Structure Hierarchical Agent Spans**:
  - Wrap agent turns in `invoke_agent <agent_name>` (`SpanKind.INTERNAL`, `gen_ai.operation.name="invoke_agent"`, `gen_ai.agent.name`).
  - Wrap model calls in `chat <model>` / `embeddings <model>` (`SpanKind.CLIENT`) and tool invocations in `execute_tool <tool_name>` (`gen_ai.tool.name`, `gen_ai.tool.call.id`).
- [ ] **2. Use Current `SemConv-GenAI` Attributes (`OTEL-004`)**:
  - Emit `gen_ai.provider.name` (`"openai"`, `"anthropic"`, `"aws.bedrock"`, `"gcp.vertex_ai"`, `"azure.ai.openai"`), `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, and `gen_ai.usage.output_tokens` (never retired `gen_ai.system` or `prompt_tokens`).
- [ ] **3. Record Token & Duration Histograms**:
  - Emit `gen_ai.client.token.usage` (`{token}`, `gen_ai.token.type="input"|"output"`) and `gen_ai.client.operation.duration` (`s`) with extended latency buckets (`0.01s`..`81.92s`).
- [ ] **4. Enforce Prompt Privacy & MCP `stdio` Discipline**:
  - Set `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` in production unless scrubbed via Collector OTTL, and route MCP `stdio` server logs strictly to `stderr` or OTLP (never `print()` to `stdout`).
- [ ] **5. Validate Instrumentation**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <target>
  ```
