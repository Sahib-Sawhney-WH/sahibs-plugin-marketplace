---
description: "Decompose an approved spec or feature into a bite-sized, file-scoped implementation plan with plan-time signature pinning, tagged constraint groups, and an explicit apex:execute Subagent-driven vs Inline handoff"
argument-hint: "[spec_path_or_goal]"
---

# `/apex:plan` - Write, Validate & Hand Off Implementation Plan

Create an unambiguous, subagent-ready implementation plan (`${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/SKILL.md`):

1. **Pin Verbatim Signatures at Plan Time (`apex:scout`)**: Use `Agent` (`subagent_type: "apex:scout"`, `scout` model from `.apex/models.json`; omit `model` if `"inherit"`) to gather exact backticked `Files` paths (every touched file backticked across any verb or wrapped line) and verbatim `Consumes` / `Produces` signatures (`file:line`) so `task_brief.py` extracts self-contained briefs with zero orchestrator source reads.
2. **Define Tagged Global Constraints, Boundaries & Review Focus**: Put shared workspace rules under `## Global Constraints` and subsystem-specific rules under `### [<tag>] <Title> (Tasks X-Y)` so `task_brief.py` writes `constraints.md` once and inlines only matching groups per task. Map `Entry-Point Boundary` and **Review Focus** (top 5 reachable failure inputs consolidated into parametrized task tests), plus exact runnable `Verify:` commands per task.
3. **Save & Validate Structure**: Save to `docs/apex/plans/YYYY-MM-DD-<slug>.md` and validate via:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/scripts/validate_plan.py" docs/apex/plans/YYYY-MM-DD-<slug>.md
   ```
4. **Present Execution Choice (`adaptive` & `collaborative`)**: End your plan summary by asking:
   - **1. Subagent-driven (Recommended - loads `apex:execute`)** - Immediately load `apex:execute` and run in the mode the Delegation Payoff Rule picks (name it): `lean` for 1-2 tasks under ~150 LOC with no risky area (build inline, one `apex:spec-auditor` plan audit), otherwise `subagent` (`task_brief.py --emit-all .apex/briefs`, `apex:slice-builder` + `apex:spec-auditor` per task, `serial` on shared files, `parallel-wave` on disjoint files; never call `superpowers:*`).
   - **2. Inline (`--inline`)** - Execute tasks sequentially in this conversation.
   *(State clearly that plain `"approved"` / `"go ahead"` defaults to **Option 1: Subagent-driven (`apex:execute`)** and is recorded in `.apex/ledger/<slug>.md`.)*
