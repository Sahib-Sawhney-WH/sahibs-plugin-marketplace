---
description: "Run Socratic spec discovery (Look Before You Ask via apex:scout, Goals/Non-Goals/Anti-Goals, competing types-first approaches, and single-round apex:spec-challenger check) to prevent building the wrong thing"
argument-hint: "<idea_or_feature>"
---

# `/apex:spec` - Socratic Spec & Architecture Alignment

Prevent building the wrong thing (`${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/SKILL.md`):

1. **Look Before You Ask (`apex:scout`)**: Dispatch `Agent` (`subagent_type: "apex:scout"`, `scout` model from `.apex/models.json`; omit `model` if `"inherit"`) to inspect existing code, verbatim `file:line` boundary signatures, and git context first - never ask questions the codebase already answers!
2. **Clarify Intent & Anti-Goals**: Ask 1-2 sharp open questions where the answer changes what gets built; establish **Goals**, **Non-Goals**, and **Anti-Goals** (*what makes this a failure even if tests pass*).
3. **Compare 2-3 Concrete Shapes**: Contrast a **Minimal Baseline** against a **Clean Domain Shape** (types, state ownership, boundaries) with explicit trade-offs and your recommended pick.
4. **Lock Spec & Next-Step Handoff**: Play back user decisions vs explicit builder defaults, run a fresh `apex:spec-challenger` pass on multi-module designs (write any Data Shape ruling - pluralize now, a state type, a parsed boundary type - into the spec, so `apex:spec-auditor` treats that shape as in scope), and save to `docs/apex/specs/YYYY-MM-DD-<slug>.md` for sign-off before `/apex:plan` (in `collaborative` gear on Tactical tasks, include the **Subagent-driven [Recommended] vs Inline** choice, defaulting to Subagent-driven on plain approval).
