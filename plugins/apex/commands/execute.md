---
description: "Execute an implementation plan continuously using a compaction-proof ledger, file-scoped slice-builder subagents, and two-stage Spec + Judge reviews"
argument-hint: "<plan_path> [--worktree]"
---

# `/apex:execute` - Ledger-Backed Autonomous Plan Execution

Execute an implementation plan (`skills/apex-execute-and-tdd/SKILL.md`) without stalling between reversible steps:

1. Initialize `.apex/ledger/<plan-slug>.md` with `BASE_SHA` (stay in current checkout unless `--worktree` is passed).
2. For each task:
   - Dispatch `slice-builder` with **only** that task's brief (`Files`, `Consumes`, `Produces`, `Global Constraints`, `Verify`) - zero chat history dumps, zero worker-spawned reviewers!
   - Run two-stage review (`spec-auditor` + `adversarial-judge`) on the task's `BASE..HEAD` diff.
   - Resolve minor ambiguities via logged `Ruling: <what> - <why> - <cost if wrong>` entries.
3. Run final full-suite `verify_evidence.py` + `lean_diff_check.py` before presenting the completed branch summary.
