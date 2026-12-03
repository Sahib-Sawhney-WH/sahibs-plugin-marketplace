---
description: "Stop cleanly at an atomic boundary - cancels child tasks, performs zero external/irreversible side effects, logs a pause marker in .apex/decisions.tsv, and writes a cold-start resume note"
argument-hint: "[optional_note]"
---

# `/apex:pause` - Safe Atomic Checkpoint & Handoff

Pause an in-progress run cleanly so another session (or tomorrow's human) can resume in 10 seconds with zero lost context:

1. **Reach an Atomic Local State**:
   - Stop dispatching new subagents, cancel active background tasks, and **never** push, deploy, or discard uncommitted user edits. Leave tests in a known state (or explicitly note the exact failing test if mid-red-phase).
2. **Record Decision & Cold-Start Resume Note**:
   - Append a `pause` entry via `log_decision.py --phase pause --decision "Paused at <step>" --evidence "<HEAD + git status>" --result "active"`.
   - Write `.apex/ledger/resume-<branch-or-slug>.md` containing:
     - **Goal & Falsifiable Exit Predicate**
     - **Current Git State**: Branch, `HEAD` SHA, and dirty/untracked files
     - **Completed & Verified Slices** vs **Remaining Slices**
     - **Exact Next Command** to resume (`/apex:go` or `/apex:autopilot`).
