---
description: "Execute concrete runtime verification commands, block vacuous 0-test runs, check blast-radius safety facts, and emit a Verification Proof receipt"
argument-hint: "[command_or_feature]"
---

# `/apex:prove` - Hard Runtime Verification Gate

Prove work is genuinely complete (`skills/apex-verify-and-prove/SKILL.md`):

1. Identify the real user-facing surface (CLI, HTTP endpoint, DB state, UI, test suite) and the **one blast-radius safety fact** the change relies on.
2. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/apex-verify-and-prove/scripts/verify_evidence.py" --cmd "..."` to capture exit codes, durations, non-zero test counts (`EVD-001`), and output excerpts.
3. If the project has no verification harness yet, offer to generate `.apex/verify-app.md` (`Launch -> Doctor -> Drive -> Evidence -> Cleanup`).
