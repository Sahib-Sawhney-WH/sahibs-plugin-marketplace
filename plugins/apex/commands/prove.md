---
description: "Execute concrete runtime verification commands, block vacuous 0-test runs, check blast-radius safety facts, and emit a Verification Proof receipt"
argument-hint: "[command_or_feature]"
---

# `/apex:prove` - Hard Runtime Verification Gate

Prove work is genuinely complete (`${CLAUDE_PLUGIN_ROOT}/skills/apex-verify-and-prove/SKILL.md`):

1. Identify the real user-facing surface (CLI, HTTP endpoint, DB state, UI, test suite) and the **one blast-radius safety fact** the change relies on.
2. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/apex-verify-and-prove/scripts/verify_evidence.py" --cmd "..."` (passing `--ship` when finishing a branch/PR so `EVD-001` blocks `0 tests` runs and `EVD-002` blocks `--tier affected` without a verified CI full-suite workflow).
3. If the project has no verification harness yet, offer to generate `.apex/verify-app.md` (`Launch -> Doctor -> Drive -> Evidence -> Cleanup`).
