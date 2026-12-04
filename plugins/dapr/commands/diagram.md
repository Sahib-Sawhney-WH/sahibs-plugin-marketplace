---
description: "Generate official docs.dapr.io-styled SVG/PNG architecture diagrams or Mermaid diagrams for Dapr systems"
---

# `/dapr:diagram` - Dapr Architecture & Workflow Diagrams

Render publication-quality light & dark SVG/PNG Dapr architecture diagrams (using the bundled Apache-2.0 `docs.dapr.io` Node diagram engine) or inline GitHub/Slidev Mermaid diagrams via `${CLAUDE_PLUGIN_ROOT}/skills/dapr-diagrams/SKILL.md`.

## Modes

1. **SVG / PNG Architecture Diagrams (Default when Node.js is available)**:
   - Bootstrap a render workspace:
     ```bash
     node "${CLAUDE_PLUGIN_ROOT}/skills/dapr-diagrams/scripts/setup.mjs" ./diagrams
     ```
   - Author an `.mjs` diagram script following `${CLAUDE_PLUGIN_ROOT}/skills/dapr-diagrams/API.md` and `${CLAUDE_PLUGIN_ROOT}/skills/dapr-diagrams/REFERENCE.md` (services, `daprd` sidecars, API blocks, state/pubsub/LLM/cloud brand icons) and export deterministic light + dark SVG/PNG outputs.
2. **Mermaid Diagrams (`--mermaid` or Markdown docs)**:
   - Generate GitHub-safe Mermaid `flowchart LR`, `sequenceDiagram`, or `stateDiagram-v2` diagrams following `${CLAUDE_PLUGIN_ROOT}/skills/dapr-diagrams/topics/mermaid.md` (quoted labels when containing parentheses/brackets, zero HTML tags).

## Examples

```text
/dapr:diagram "Orders API -> Dapr Pub/Sub (Service Bus) -> Inventory & Payment Workflows"
/dapr:diagram --from-code .
/dapr:diagram --mermaid sequence "DurableAgent HITL tool approval flow"
```
