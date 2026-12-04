---
description: "Decompose an approved spec or feature into a bite-sized, file-scoped implementation plan with plan-time signature pinning and an explicit Subagent-driven vs Inline execution handoff"
argument-hint: "[spec_path_or_goal]"
---

# `/apex:plan` - Write, Validate & Hand Off Implementation Plan

Create an unambiguous, subagent-ready implementation plan (`${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/SKILL.md`):

1. **Pin Verbatim Signatures at Plan Time (`apex:scout`)**: Use `Agent` (`subagent_type: "apex:scout"`, `scout` model from `.apex/models.json`; omit `model` if `"inherit"`) to gather exact `Create` / `Modify` / `Test` paths and verbatim `Consumes` / `Produces` signatures (`file:line`) so `task_brief.py` can extract self-contained briefs at dispatch time with zero orchestrator source reads.
2. **Define Boundaries & Review Focus**: Map `Global Constraints`, `Entry-Point Boundary` (what upstream schema/parser already rejects), and the **Review Focus** list (top 5 realistic reachable failure inputs/races consolidated into parametrized task tests under the Test Admission Gate), plus exact runnable `Verify:` commands per task.
3. **Save & Validate Structure**: Save to `docs/apex/plans/YYYY-MM-DD-<slug>.md` and validate via:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/scripts/validate_plan.py" docs/apex/plans/YYYY-MM-DD-<slug>.md
   ```
4. **Present Execution Choice (`adaptive` & `collaborative`)**: End your plan summary by asking:
   - **1. Subagent-driven (Recommended)** - Every task dispatches via `task_brief.py` to `apex:slice-builder` + `apex:spec-auditor` (`serial` on shared files, `parallel-wave` on disjoint files).
   - **2. Inline (`--inline`)** - Execute tasks sequentially in this conversation.
   *(State clearly that plain `"approved"` / `"go ahead"` defaults to **Subagent-driven** and is recorded in `.apex/ledger/<slug>.md`.)*
