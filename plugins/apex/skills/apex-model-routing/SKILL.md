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
- **`adaptive` (Default Gear)**: Surgical (`1-2` known files, `<30 LOC`) executes inline; Tactical (`3-5` files or `30-250 LOC`) posts a 3-line Inline Contract + task list and delegates high-volume phases; Architectural (`6+` files / `>250 LOC` / ambiguous boundary) runs Socratic spec + trade-offs before ledger-backed execution.
- **`autopilot` ("Never Block on the Human")**: Runs as a Thin Orchestrator (`scout` + internal `spec-challenger` + contract-pinned `slice-builder` workers), defines a falsifiable Exit Predicate, settles empirical forks via prototypes, appends choices to `.apex/decisions.tsv`, and pauses **only** on the 4 Hard Gates.
- **`collaborative`**: Presents a concise spec & verification contract and waits for human approval on Tactical and Architectural tasks.

## 2. The Three Cognitive Roles (Output-Volume Delegation)

| Role | Subagents | Cognitive Profile | Default Tier (`balanced`) | Rules |
| :--- | :--- | :--- | :--- | :--- |
| **`scout`** | `scout` | Fast, cheap, read-only high-throughput search (`effort: low`) | `haiku` / `flash` / `composer-fast` | Offloads unfamiliar repo sweeps, `/apex:how`, and `/apex:why`; returns `<400`-word briefs quoting boundary signatures verbatim (`file:line`) so the orchestrator can read those lines directly before locking contracts. |
| **`builder`** | `investigator`, `slice-builder`, `deslopper` | High-accuracy forensics, TDD slices & subtraction (`effort: medium`) | `sonnet` / `inherit` / `gpt-5` | `investigator` isolates stack traces, bisect runs, and profiles (`<250` words, read+Bash only); `slice-builder` runs TDD slices (target tests only in `parallel-wave`, `<200`-word receipts); `deslopper` trims `>=80`-LOC diffs. **Turn count beats token price**. |
| **`judge`** | `spec-challenger`, `spec-auditor`, `adversarial-judge` | Deep invariant & security reasoning (`effort: high`) | `opus` / `pro` / `o3` / `gpt-5-high` | `spec-auditor` checks 1:1 spec + Lean Test Admission; reserve Opus `adversarial-judge` for high-risk surfaces (concurrency, auth/security, statecharts, migrations, public APIs, `/apex:interrogate`, `/apex:arena`, and Round-3 escalations). |

## 3. Escalation & Cross-Diversity Rules
1. **Explicit Model Specification**: Always pass the role's model explicitly when invoking a subagent so `scout` workers do not burn your heaviest reasoning model and `judge` reviewers do not silently downgrade.
2. **Cross-Vendor / Fresh-Context Judging**: When your harness exposes multiple model families, run `/apex:arena` cross-judging and `/apex:interrogate` panels across **diverse model families** (`Claude Opus` + `GPT` + `Gemini Pro`) so correlated single-family blind spots are caught.
3. **Graceful Slug Fallback**: If a harness rejects a specific model slug, fall back to the nearest valid tier (`pro` / `opus` -> `inherit`) and note the fallback in one line.

## References
- [references/role-matrix.md](./references/role-matrix.md) - Detailed task-to-model decision matrix & fix-loop tier escalation rules
