---
description: "Decompose an approved spec or feature into a bite-sized, file-scoped, test-first implementation plan with Interfaces and Review Focus failure modes"
argument-hint: "[spec_path_or_goal]"
---

# `/apex:plan` - Write & Validate Implementation Plan

Create an unambiguous, subagent-ready implementation plan (`skills/apex-spec-and-plan/SKILL.md`):

1. Map exact files (`Create` / `Modify` / `Test`), `Global Constraints`, `Entry-Point Boundary` (what upstream schema/parser already rejects), and the **Review Focus** list (top 5 realistic reachable failure inputs/races consolidated into parametrized task tests under the Test Admission Gate).
2. Break work into independent right-sized tasks, each declaring `Files`, `Interfaces (Consumes / Produces)`, `Entry-Point Boundary`, fail-first behavioral test assertions, and an exact runnable tiered `Verify:` command.
3. Save to `docs/apex/plans/YYYY-MM-DD-<slug>.md` and validate structure via:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/scripts/validate_plan.py" docs/apex/plans/YYYY-MM-DD-<slug>.md
   ```
