---
name: apex-model-routing
description: "Routes subtasks across cognitive model tiers (Scout, Builder, Judge, Arena) and configures workspace autonomy gears (adaptive, autopilot, collaborative) via configure_models.py. Use on /apex:setup or multi-agent orchestration."
---

# Cognitive Multi-Model Routing & Autonomy Configuration

Different phases of engineering demand radically different speed, context, and reasoning profiles. Configure workspace routing and default autonomy gear via [`./scripts/configure_models.py`](./scripts/configure_models.py) (stored in `.apex/models.json`):

```bash
python "${CLAUDE_SKILL_DIR}/scripts/configure_models.py" --preset balanced --activation always --autonomy adaptive --emit-rules
```

## 1. Activation Modes (`--activation`) & Autonomy Gears (`--autonomy`)
- **Activation**: `always` (default lightweight `SessionStart` + `PostToolUse` guardrails) or `on-demand` (`poteto-mode`-style explicit activation per repo where hooks stay dormant until `/apex:*` is invoked).
- **`adaptive` (Default Gear)**: Surgical (`<30 LOC`, `<=2` known files) executes inline; Tactical (`2-6` files) posts a 3-line Inline Contract + task list as a Thin Orchestrator; Architectural runs Socratic spec + trade-offs before ledger-backed subagent execution.
- **`autopilot` ("Never Block on the Human")**: Runs as a Thin Orchestrator (`scout` + internal `spec-challenger` + contract-pinned `slice-builder` workers), defines a falsifiable Exit Predicate, settles empirical forks via prototypes, appends choices to `.apex/decisions.tsv`, and pauses **only** on the 4 Hard Gates.
- **`collaborative`**: Presents a concise spec & verification contract and waits for human approval on Tactical and Architectural tasks.

## 2. The Three Cognitive Roles (Thin Orchestrator Delegation)

| Role | Subagents | Cognitive Profile | Default Tier (`balanced`) | Rules |
| :--- | :--- | :--- | :--- | :--- |
| **`scout`** | `scout` | Fast, cheap, read-only high-throughput search | `haiku` / `flash` / `composer-fast` | Mandatory for `>3` unfamiliar file reads, call-graph tracing (`/apex:how`), and `git log` / `blame` (`/apex:why`); returns `<350`-word `file:line` briefs. |
| **`builder`** | `slice-builder`, `deslopper` | High-accuracy idiomatic code generation & TDD | `sonnet` / `inherit` / `gpt-5` | Absorbs `3+`-file implementation, noisy single-bug forensics, verbose test/hillclimb logs, and `>=3`-file/`>=80`-LOC diff & test subtraction (`deslopper`), returning `<200`-word receipts. **Turn count beats token price**: never starve multi-file coding onto tiny models. |
| **`judge`** | `spec-challenger`, `spec-auditor`, `adversarial-judge` | Maximum reasoning depth & invariant checking | `opus` / `pro` / `o3` / `gpt-5-high` | Checks 1:1 spec + Lean Test Admission (`spec-auditor`), entry-point-reachable `/apex:interrogate` breaks (`adversarial-judge`), `/apex:arena` cross-judging, and round 3+ fix-loop escalations. |

## 3. Escalation & Cross-Diversity Rules
1. **Explicit Model Specification**: Always pass the role's model explicitly when invoking a subagent so `scout` workers do not burn your heaviest reasoning model and `judge` reviewers do not silently downgrade.
2. **Cross-Vendor / Fresh-Context Judging**: When your harness exposes multiple model families, run `/apex:arena` cross-judging and `/apex:interrogate` panels across **diverse model families** (`Claude Opus` + `GPT` + `Gemini Pro`) so correlated single-family blind spots are caught.
3. **Graceful Slug Fallback**: If a harness rejects a specific model slug, fall back to the nearest valid tier (`pro` / `opus` -> `inherit`) and note the fallback in one line.

## References
- [references/role-matrix.md](./references/role-matrix.md) - Detailed task-to-model decision matrix & fix-loop tier escalation rules
