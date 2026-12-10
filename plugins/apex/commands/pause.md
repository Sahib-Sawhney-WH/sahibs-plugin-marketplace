---
description: "Stop cleanly at an atomic boundary - lets running subagents finish and records their results, starts nothing new, performs zero external/irreversible side effects, logs a pause marker in .apex/decisions.tsv, and writes a cold-start resume note"
argument-hint: "[optional_note]"
---

# `/apex:pause` - Safe Atomic Checkpoint & Handoff

Pause an in-progress run cleanly so another session (or tomorrow's human) can resume in 10 seconds with zero lost context:

1. **Reach an Atomic Local State**:
   - **Start nothing new, and let what is running finish.** Dispatch no new subagents or tasks. Wait for subagents and background tasks that are already running to return, then record each result in the ledger as usual (verdict, commit range, concerns) and commit gated work. A stopped builder leaves unverified edits and a stopped audit loses its findings, so the next session redoes both.
   - **Cancel only when the user says to stop now** (for example "pause now", "stop now", "kill them"), or a task is stuck (no progress for 10 minutes, or an error loop). Then record what was cancelled, the uncommitted files it left, and that those edits are unverified.
   - **Never** push, deploy, discard uncommitted user edits, or remove local resources (containers, databases, worktrees) that the resume might need. Leave tests in a known state (or note the exact failing test if mid-red-phase).
2. **Record Decision & Cold-Start Resume Note**:
   - Append a `pause` entry via `log_decision.py --phase pause --decision "Paused at <step>" --evidence "<HEAD + git status>" --result "active"`.
   - Write `.apex/ledger/resume-<branch-or-slug>.md` (under ~40 lines; point at the ledger, plan and decisions log instead of copying them) containing:
     - **Goal & Falsifiable Exit Predicate**
     - **Current Git State**: Branch, `HEAD` SHA, and dirty/untracked files
     - **Completed & Verified Slices** vs **Remaining Slices**
     - **Exact Next Command** to resume (`/apex:go` or `/apex:autopilot`).
