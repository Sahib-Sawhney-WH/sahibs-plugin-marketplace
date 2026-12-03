---
name: apex-model-routing
description: "Routes subtasks across cognitive model tiers (Scout, Builder, Judge, Arena) and configures workspace autonomy gears (adaptive, autopilot, collaborative) via configure_models.py. Use on /apex:setup or multi-agent orchestration."
---

# Cognitive Multi-Model Routing & Autonomy Configuration

Different phases of engineering demand radically different speed, context, and reasoning profiles. Configure workspace routing and default autonomy gear via [`./scripts/configure_models.py`](./scripts/configure_models.py) (stored in `.apex/models.json`):

```bash
python skills/apex-model-routing/scripts/configure_models.py --preset balanced --activation always --autonomy adaptive --emit-rules
```

## 1. Activation Modes (`--activation`) & Autonomy Gears (`--autonomy`)
- **Activation**: `always` (default lightweight `SessionStart` + `PostToolUse` guardrails) or `on-demand` (`poteto-mode`-style explicit activation per repo where hooks stay dormant until `/apex:*` is invoked).
- **`adaptive` (Default Gear)**: Surgical (`<30 LOC`) executes directly; Tactical (`2-6` files) states a 3-line Inline Contract; Architectural runs Socratic spec + trade-offs before implementation.
- **`autopilot` ("Never Block on the Human")**: Self-grounds via `scout` + internal `spec-challenger`, defines a falsifiable Exit Predicate, settles empirical forks via prototypes, appends choices to `.apex/decisions.tsv`, and pauses **only** on the 4 Hard Gates.
- **`collaborative`**: Presents a concise spec & verification contract and waits for human approval on Tactical and Architectural tasks.

## 2. The Three Cognitive Roles

| Role | Subagents | Cognitive Profile | Default Tier (`balanced`) | Rules |
| :--- | :--- | :--- | :--- | :--- |
| **`scout`** | `scout` | Fast, cheap, read-only high-throughput search | `haiku` / `flash` / `composer-fast` | Offload bulk file reads, grep sweeps, `/apex:how`, and `/apex:why` so the main context stays razor-clean. |
| **`builder`** | `slice-builder`, `deslopper` | High-accuracy idiomatic code generation & TDD | `sonnet` / `inherit` / `gpt-5` | **Turn count beats token price**: never starve prose-driven multi-file coding onto ultra-tiny models that thrash 3x more turns. Use cheap tier *only* for 1-file mechanical transcriptions. |
| **`judge`** | `spec-challenger`, `spec-auditor`, `adversarial-judge` | Maximum reasoning depth & invariant checking | `opus` / `pro` / `o3` / `gpt-5-high` | Mandatory for contested architecture, `/apex:interrogate` fault-finding, `/apex:arena` cross-judging, and round 3+ fix-loop escalations. |

## 3. Escalation & Cross-Diversity Rules
1. **Explicit Model Specification**: Always pass the role's model explicitly when invoking a subagent so `scout` workers do not burn your heaviest reasoning model and `judge` reviewers do not silently downgrade.
2. **Cross-Vendor / Fresh-Context Judging**: When your harness exposes multiple model families, run `/apex:arena` cross-judging and `/apex:interrogate` panels across **diverse model families** (`Claude Opus` + `GPT` + `Gemini Pro`) so correlated single-family blind spots are caught.
3. **Graceful Slug Fallback**: If a harness rejects a specific model slug, fall back to the nearest valid tier (`pro` / `opus` -> `inherit`) and note the fallback in one line.

## References
- [references/role-matrix.md](./references/role-matrix.md) - Detailed task-to-model decision matrix & fix-loop tier escalation rules
