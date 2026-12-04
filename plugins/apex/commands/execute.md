---
description: "Execute an implementation plan continuously using a compaction-proof ledger, file-scoped slice-builder subagents, and two-stage Spec + Judge reviews"
argument-hint: "<plan_path> [--worktree]"
---

# `/apex:execute` - Ledger-Backed Autonomous Plan Execution

Execute an implementation plan (`skills/apex-execute-and-tdd/SKILL.md`) without stalling between reversible steps:

1. Initialize `.apex/ledger/<plan-slug>.md` with `BASE_SHA` (stay in current checkout unless `--worktree` is passed).
2. For each task:
   - Dispatch `slice-builder` with **only** that task's contract-pinned brief (`Files Owned`, `Consumes`, `Produces`, `Entry-Point Boundary`, `Test Admission Rules`, `Global Constraints`, `Verify`) - zero chat history dumps, zero worker-spawned reviewers, `<200`-word 5-line receipt!
   - Run two-stage review (`spec-auditor` + entry-point-reachable `adversarial-judge`) on the task's `BASE..HEAD` diff without auto-graduating ephemeral review repros into standalone test bloat.
   - Resolve minor ambiguities via logged `Ruling: <what> - <why> - <cost if wrong>` entries.
3. Dispatch `deslopper` (`lean_diff_check.py --git`) on multi-file diffs and run the tiered suite gate (`verify_evidence.py`: full suite when `<60s`, or affected + `tests/infra` + source-text/AST scanners + touched fixtures when `>=60s`) before presenting the completed branch summary.
