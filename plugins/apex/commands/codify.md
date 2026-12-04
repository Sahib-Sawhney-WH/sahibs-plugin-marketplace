---
description: "Eliminate recurring agent or team mistakes permanently using the 4-level structural hierarchy (Architecture -> Types -> Self-Fixing Lint/AST Check -> Test)"
argument-hint: "[mistake_or_repo_history]"
---

# `/apex:codify` - Encode Lessons in Structure

Stop repeating prose reminders - make recurring mistakes structurally impossible (`${CLAUDE_PLUGIN_ROOT}/skills/apex-understand-and-codify/SKILL.md`):

1. Scan recent user corrections, revert commits, review comments, or workaround notes to identify repeated mistake classes.
2. Enforce the fix at the highest viable level:
   - **Level 1 (Architecture)**: Single state owner; delete legacy patterns agents copy.
   - **Level 2 (Types)**: Make the invalid call/state unrepresentable at compile time.
   - **Level 3 (Lint / AST Check & Collected-Item Ratchet)**: Fast check whose error message names the exact replacement API (and for test bloat, enforce downward-only ratchets on total collected test items including expanded parametrized rows - never naive `"max 3-5 tests per function"` caps).
   - **Level 4 (Behavior Test)**: Narrow parametrized regression test pinning a real recorded runtime shape or reachable safety invariant.
3. **Prove the Ratchet**: Temporarily trigger the historical mistake, confirm the new check fails loudly with the right message, restore clean code, and verify `exit 0`.
