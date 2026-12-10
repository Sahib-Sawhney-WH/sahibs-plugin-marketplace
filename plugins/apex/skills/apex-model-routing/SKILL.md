---
name: apex-model-routing
description: "Routes subtasks across cognitive model tiers (Scout, Builder, Judge, Arena) and configures workspace autonomy gears (adaptive, autopilot, collaborative) and binary delegation (subagent vs inline) via configure_models.py. Use on /apex:setup or multi-agent orchestration."
---

# Cognitive Multi-Model Routing, Autonomy & Binary Delegation

Different phases of engineering demand radically different speed, context, and reasoning profiles. Configure workspace routing, session activation, default autonomy gear, and delegation mode via [`./scripts/configure_models.py`](./scripts/configure_models.py) (stored in `.apex/models.json`):

```bash
python "${CLAUDE_SKILL_DIR}/scripts/configure_models.py" --preset balanced --activation always --autonomy adaptive --delegation subagent --emit-rules
```

## 1. Activation (`--activation`), Autonomy (`--autonomy`) & Delegation (`--delegation`)
- **Activation**: `always` (default lightweight `SessionStart` + `PostToolUse` guardrails) or `on-demand` (`poteto-mode`-style explicit activation per repo where hooks stay dormant until `/apex:*` is invoked).
- **Delegation (`subagent` default | `inline` opt-out)**:
  - `subagent` (Default): the **Delegation Payoff Rule**. `Surgical` (`1-2` known files, `<30 LOC`) runs inline; short `Tactical` work (1-2 tasks, `<=150` LOC, no risky area) runs `lean` (main session builds, one `apex:spec-auditor` plan audit); longer, parallel, risky, or `Architectural` plans dispatch each task via `task_brief.py` to `apex:slice-builder` + `apex:spec-auditor`, serially on shared files and in `parallel-wave` on disjoint files. `--inline` opts out per run.
  - `inline`: Runs tasks inline in the main conversation unless `--subagents`, `/apex:execute`, or `/apex:arena` is explicitly invoked.
- **`adaptive` (Default Gear)**: `Surgical` runs inline; `Tactical` (`3-5` files or `30-250 LOC`) posts a 3-line **Short Contract** + dispatches `>=1` `apex:slice-builder` worker; `Architectural` (`6+` files / `>250 LOC` / boundary) runs Socratic spec + plan handoff (asking *Subagent-driven [Recommended] vs Inline*, defaulting to Subagent-driven on plain approval).
- **`autopilot` ("Never Block on the Human")**: Main chat owns architecture, plan, `.apex/ledger/`, `.apex/decisions.tsv`, and verdicts - never multi-task code. Logs the `delegation` ruling in `.apex/decisions.tsv`, dispatches every task via `task_brief.py` -> `apex:slice-builder` + `apex:spec-auditor`, and pauses **only** on the 4 Hard Gates.
- **`collaborative`**: Presents a concise Short Contract or Spec/Plan + execution choice and waits for human approval on Tactical and Architectural tasks.

## 2. The Three Cognitive Roles (Literal `apex:*` Subagent Types)

| Role | `subagent_type` | Cognitive Profile | Default Tier (`balanced`) | Rules |
| :--- | :--- | :--- | :--- | :--- |
| **`scout`** | `apex:scout` | Fast, cheap, read-only high-throughput search (`effort: low`) | `haiku` / `flash` / `inherit` | Offloads unfamiliar repo sweeps, `/apex:how`, and `/apex:why`; returns `<400`-word briefs quoting boundary signatures verbatim (`file:line`) so contracts are pinned at plan time. |
| **`builder`** | `apex:slice-builder`, `apex:investigator`, `apex:deslopper` | High-accuracy TDD slices, forensics & subtraction (`effort: medium`) | `sonnet` / `inherit` / `inherit` | `apex:slice-builder` executes each task in `subagent` mode (`<200`-word receipt; target tests only in `parallel-wave`); `apex:investigator` isolates stack traces/bisect (`<250` words, read+Bash only); `apex:deslopper` trims `>=80`-LOC diffs. |
| **`judge`** | `apex:spec-auditor`, `apex:spec-challenger`, `apex:adversarial-judge` | Deep invariant & security reasoning (`effort: high`) | `opus` / `pro` / `inherit` | `apex:spec-auditor` runs after each task in `subagent` mode and once per `lean` plan; `apex:spec-challenger` stress-tests specs; `apex:adversarial-judge` guards high-risk slices, final `Architectural` gates, `/apex:interrogate`, and `/apex:arena`. |

## 3. Escalation & Cross-Diversity Rules
1. **Explicit `subagent_type` & Preset-Aware `model`**: Always pass the full `apex:<agent>` name and resolve `model` from `.apex/models.json` (`roles.<role>.claude`; defaults under `balanced`: `scout="haiku"`, `builder="sonnet"`, `judge="opus"`). **When a role's configured model is `"inherit"`, omit the `model` parameter from the `Agent` call** so the subagent inherits the active session model cleanly without schema errors.
2. **Cross-Vendor / Fresh-Context Judging**: When your harness exposes multiple model families, run `/apex:arena` cross-judging and `/apex:interrogate` panels across **diverse model families** (`Claude Opus` + `GPT` + `Gemini Pro`) so correlated single-family blind spots are caught.
3. **Cursor Defaults to `inherit`**: Cursor silently runs an unrecognized `model` ID on the parent model, and pinned version IDs go stale, so every preset uses `inherit` for Cursor. To pin one, copy a current ID from Cursor's model picker into `roles.<role>.cursor`.
4. **Graceful Slug Fallback**: If a harness rejects a specific model slug, fall back to the nearest valid tier (`pro` / `opus` -> `inherit`) and note the fallback in one line.

## References
- [references/role-matrix.md](./references/role-matrix.md) - Detailed task-to-model decision matrix & fix-loop tier escalation rules
