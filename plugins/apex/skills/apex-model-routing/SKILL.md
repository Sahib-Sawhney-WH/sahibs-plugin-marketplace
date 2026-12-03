---
name: apex-model-routing
description: "Routes subtasks across cognitive model tiers (fast Scout for context-guarded exploration, balanced Builder for scoped TDD slices, high-reasoning Judge & cross-vendor panels for architecture, /apex:interrogate, and /apex:arena). Use on /apex:setup or multi-agent orchestration."
---

# Cognitive Multi-Model Routing

Different phases of engineering demand radically different speed, context, and reasoning profiles. Configure workspace routing via [`./scripts/configure_models.py`](./scripts/configure_models.py) (stored in `.apex/models.json`):

```bash
python skills/apex-model-routing/scripts/configure_models.py --preset balanced --emit-rules
```

## 1. The Three Cognitive Roles

| Role | Subagents | Cognitive Profile | Default Tier (`balanced`) | Rules |
| :--- | :--- | :--- | :--- | :--- |
| **`scout`** | `scout` | Fast, cheap, read-only high-throughput search | `haiku` / `flash` / `composer-fast` | Offload bulk file reads, grep sweeps, `/apex:how`, and `/apex:why` so the main context stays razor-clean. |
| **`builder`** | `slice-builder`, `deslopper` | High-accuracy idiomatic code generation & TDD | `sonnet` / `inherit` / `gpt-5` | **Turn count beats token price**: never drop prose-driven multi-file coding onto ultra-tiny models that thrash 3× more turns! Use cheap tier *only* for 1-file mechanical transcriptions. |
| **`judge`** | `spec-challenger`, `spec-auditor`, `adversarial-judge` | Maximum reasoning depth & invariant checking | `opus` / `pro` / `o3` / `gpt-5-high` | Mandatory for contested architecture, `/apex:interrogate` fault-finding, `/apex:arena` cross-judging, and round 3+ fix-loop escalations. |

## 2. Escalation & Cross-Diversity Rules
1. **Explicit Model Specification**: Always pass the role's model explicitly when invoking a subagent so `scout` workers don't silently burn your most expensive model and `judge` reviewers don't silently downgrade to a fast model.
2. **Cross-Vendor / Fresh-Context Judging**: When your harness exposes multiple model families (e.g., Cursor or multi-provider setups), run `/apex:arena` cross-judging and `/apex:interrogate` panels across **diverse model families** (`Claude Opus` + `GPT` + `Gemini Pro`)—different model families catch systematically different blind spots!
3. **Graceful Slug Fallback**: If a harness rejects a specific model slug, fall back to the nearest valid tier (`pro` / `opus` -> `inherit`) and note the fallback in one line.

## References
- [references/role-matrix.md](./references/role-matrix.md) — Detailed task-to-model decision matrix & fix-loop tier escalation rules
