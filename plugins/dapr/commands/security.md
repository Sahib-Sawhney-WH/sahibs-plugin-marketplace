---
description: "Audit Dapr CRDs, Kubernetes/Cloud manifests, workflows, pub/sub handlers, middleware, and AI agents for security and schema bugs"
---

# `/dapr:security` - Full Dapr Security & Best-Practice Audit

Run a comprehensive static audit across Dapr YAML manifests and application code using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/SKILL.md`.

## Workflow

0. **Context & Version Scoping**:
   - Inspect pinned SDK/runtime versions (`1.15-1.18` vs `1.19+`, `dapr-agents 1.0.x`), live deployment manifests vs local/unused files, and `DurableAgent` hosting mode (`AgentRunner` vs custom activity) per `${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/SKILL.md`.
1. **Automated Schema, Helm & Code Scan**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" . --mode auto
   # When Helm charts exist, also validate rendered manifests via '-' stdin:
   helm template ./chart | python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" - --mode k8s
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr_code.py" .
   python "${CLAUDE_PLUGIN_ROOT}/scripts/dependency-analyzer.py" --path .
   ```
   Checks all 7 Dapr CRDs (`DCRD-001..014`), Kubernetes pod annotations & `max-body-size` memory ratios (`DK8S-001..008`), Azure Container Apps components (`DACA-001..003`), plaintext secrets & mTLS (`DSEC-001..005`), HTTP Middleware & pipeline ordering (`DMW-001..004`), `agent-registry` `keyPrefix: none` (`DAG-MEM-008`), and scoped duplicate `actorStateStore` (`DAG-MEM-009`).
2. **Code-Level Audit**:
   - Inspect Workflows & Pub/Sub against `${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/references/workflow-and-pubsub-rules.md` (determinism `DWF-DET-*` including `yield from` helpers & unordered sets, workflow purge/retention `DWF-MGT-003`, CloudEvent unwrapping & `RETRY`/`DROP` statuses `DPS-SUB-*`, Outbox `execute_state_transaction` `DPS-OUTBOX-001`).
   - Inspect Dapr Agents against `${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/references/agent-rules.md` (`@tool` error safety, `subagent.register(runtime)`, `Hooks` determinism, hardcoded API keys).
3. **Structured Report**:
   - Output findings in the canonical severity-graded format (`${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/review-report-format.md`) without printing raw secret values. Only modify files if `--fix` is requested.

## Examples

```text
/dapr:security
/dapr:security ./k8s --mode k8s
/dapr:security --fix
```
