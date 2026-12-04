---
description: "Execute an implementation plan continuously using a compaction-proof ledger, mechanical task_brief.py extraction, per-task apex:slice-builder + apex:spec-auditor subagents, and safe ship gates"
argument-hint: "<plan_path> [--worktree] [--inline]"
---

# `/apex:execute` - Ledger-Backed Subagent Plan Execution

Execute an implementation plan (`${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/SKILL.md`) without stalling between reversible steps:

1. **Initialize Ledger, Decision Log & Briefs**:
   - Create `.apex/ledger/<plan-slug>.md` recording `BASE_SHA` and `Execution Mode: subagent | inline (source: ...)` (`subagent` unless `--inline` or `.apex/models.json` `delegation="inline"`), log the delegation ruling via `log_decision.py`, and extract all task briefs mechanically (zero manual brief copying or target source reads in main chat):
     ```bash
     python "${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/scripts/task_brief.py" <plan_path> --emit-all .apex/briefs
     ```
   - Stay in the current checkout unless `--worktree` is passed (if creating a worktree, branch `.apex/worktrees/<slug>` explicitly from `HEAD`, never via built-in `isolation: worktree`).
2. **Per-Task `apex:slice-builder` -> `apex:spec-auditor` Loop**:
   - Resolve role models from `.apex/models.json` (`roles.builder.claude` and `roles.judge.claude`; omit `model` when set to `"inherit"`, `balanced` defaults `"sonnet"` and `"opus"`).
   - When `Execution Mode: subagent`, dispatch **every** task via `Agent` (`subagent_type: "apex:slice-builder"`) pointing at `.apex/briefs/task-<N>.md` (`serial` when sharing files or `Produces -> Consumes` contracts; `parallel-wave` running target tests only when disjoint, with orchestrator running the suite gate at wave join).
   - After **each** task (or joined parallel wave), invoke `Agent` (`subagent_type: "apex:spec-auditor"`) on `git diff <task_base>..<task_head>` (+ `apex:adversarial-judge` on high-risk slices and final `Architectural` gates).
   - Resolve minor ambiguities via logged `Ruling` entries (`log_decision.py`) and pause **only** on the 4 Hard Gates.
3. **Unslop & Prove Ship Gate**: Dispatch `apex:deslopper` (`lean_diff_check.py --git`) on `>=80`-LOC diffs and run `verify_evidence.py --ship` (full suite by default; `--tier affected` only when a verified CI full-suite workflow exists) before presenting the completed branch summary.
