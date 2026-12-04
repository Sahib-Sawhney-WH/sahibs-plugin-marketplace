---
description: "Decompose an approved spec or feature into a bite-sized, file-scoped, test-first implementation plan with Interfaces and Review Focus failure modes"
argument-hint: "[spec_path_or_goal]"
---

# `/apex:plan` - Write & Validate Implementation Plan

Create an unambiguous, subagent-ready implementation plan (`skills/apex-spec-and-plan/SKILL.md`):

1. Map exact files (`Create` / `Modify` / `Test`), `Global Constraints`, and the **Review Focus** list (top 5 realistic failure inputs/races pinned to task tests).
2. Break work into independent right-sized tasks, each declaring `Files`, `Interfaces (Consumes / Produces)`, fail-first test assertions, and an exact runnable `Verify:` command.
3. Save to `docs/apex/plans/YYYY-MM-DD-<slug>.md` and validate structure via:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/scripts/validate_plan.py" docs/apex/plans/YYYY-MM-DD-<slug>.md
   ```
