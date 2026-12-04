---
description: "Execute an implementation plan continuously using a compaction-proof ledger, file-scoped slice-builder subagents, and two-stage Spec + Judge reviews"
argument-hint: "<plan_path> [--worktree]"
---

# `/apex:execute` - Ledger-Backed Autonomous Plan Execution

Execute an implementation plan (`skills/apex-execute-and-tdd/SKILL.md`) without stalling between reversible steps:

1. Initialize `.apex/ledger/<plan-slug>.md` with `BASE_SHA` (stay in current checkout unless `--worktree` is passed; if creating a worktree, branch `.apex/worktrees/<slug>` explicitly from `HEAD`, never via built-in `isolation: worktree`).
2. For each task or disjoint parallel wave:
   - Read exact `file:line` boundary signatures directly before locking contracts, then dispatch `slice-builder` with **only** that task's brief (`Execution Mode: serial | parallel-wave`, `Files Owned`, `Consumes`, `Produces`, `Entry-Point Boundary`, `Global Constraints`, `Verify`) - in `parallel-wave`, builders run only their target test(s) and the orchestrator runs the suite gate at join!
   - Run `spec-auditor` (+ Opus `adversarial-judge` on high-risk slices and final gate) on `BASE..HEAD` without auto-graduating ephemeral review repros into standalone test bloat.
   - Resolve minor ambiguities via logged `Ruling: <what> - <why> - <cost if wrong>` entries.
3. Dispatch `deslopper` (`lean_diff_check.py --git`) on `>=80`-LOC diffs and run `verify_evidence.py --ship` (full suite by default; `--tier affected` only when a verified CI full-suite workflow exists) before presenting the completed branch summary.
