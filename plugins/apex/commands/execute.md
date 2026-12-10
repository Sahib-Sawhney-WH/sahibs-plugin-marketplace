---
description: "Execute an implementation plan continuously using a compaction-proof ledger, in lean mode (build inline, one plan audit) or subagent mode (task_brief.py extraction, per-task apex:slice-builder + apex:spec-auditor), with safe ship gates"
argument-hint: "<plan_path> [--worktree] [--inline]"
---

# `/apex:execute` - Ledger-Backed Subagent Plan Execution

Execute an implementation plan (`${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/SKILL.md`) without stalling between reversible steps:

1. **Initialize Ledger, Decision Log & Shared Brief Bundle**:
   - Create `.apex/ledger/<plan-slug>.md` recording `BASE_SHA` and `Execution Mode: lean | subagent | inline (source: ...)`, picked by the Delegation Payoff Rule (`lean` for 1-2 tasks, `<=150` LOC, no risky area; otherwise `subagent`; `inline` only with `--inline` or `delegation="inline"`). Log the ruling via `log_decision.py` (plain single commands, never `&&` chains).
   - **`lean`**: skip briefs. Build each task yourself with TDD, commit each task on its own, then dispatch one `apex:spec-auditor` on the whole `<base>..<head>` range and record `- [x] Plan audit (<base>..<head>) SPEC_PASS` (fix inline and re-audit on `SPEC_FAIL`). Past 5 files or ~150 changed lines since the last commit, switch the ledger to `subagent` for the remaining tasks. Then go to step 3.
   - **`subagent`**: emit `.apex/briefs/plan-context.md`, `.apex/briefs/constraints.md`, and `.apex/briefs/task-<N>.md` in one command:
     ```bash
     python "${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/scripts/task_brief.py" <plan_path> --emit-all .apex/briefs
     ```
   - Stay in the current checkout unless `--worktree` is passed (if creating a worktree, branch `.apex/worktrees/<slug>` explicitly from `HEAD`, pass `--worktree .apex/worktrees/<slug>` to `task_brief.py`, and run plain single git commands only).
2. **Per-Task `apex:slice-builder` -> Wave-Join Commit -> `apex:spec-auditor` Loop**:
   - Resolve role models from `.apex/models.json` (`roles.builder.claude` and `roles.judge.claude`; omit `model` when set to `"inherit"`, `balanced` defaults `"sonnet"` and `"opus"`).
   - When `Execution Mode: subagent`, dispatch **every** task via `Agent` (`subagent_type: "apex:slice-builder"`) pointing at `.apex/briefs/plan-context.md` + `.apex/briefs/task-<N>.md`. In `parallel-wave`, builders run only their target test(s) and **leave changes uncommitted on disk**; at wave join, the orchestrator runs the suite gate once and commits **each task's `Files Owned` separately** (`git add -- <Task N files>`, then `git commit -m "..."` as plain single commands) so every task gets one clean `<task_base>..<task_head>` range in `.apex/ledger/<plan-slug>.md`!
   - After **each** task's commit (or each task committed at wave join), invoke `Agent` (`subagent_type: "apex:spec-auditor"`) on `git diff <task_base>..<task_head>` (+ `apex:adversarial-judge` on high-risk slices and final `Architectural` gates).
   - Resolve minor ambiguities via logged `Ruling` entries (`log_decision.py`) and pause **only** on the 4 Hard Gates.
3. **Unslop & Prove Ship Gate**: Dispatch `apex:deslopper` (`lean_diff_check.py --git`) on `>=80`-LOC diffs and run `verify_evidence.py --ship` (full suite by default; `--tier affected` only when a verified CI full-suite workflow exists) before presenting the completed branch summary.
