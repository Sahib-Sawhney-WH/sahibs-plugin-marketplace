---
description: "Run Socratic spec discovery (Look Before You Ask, Goals/Non-Goals/Anti-Goals, competing types-first approaches, and single-round Builder Check) to prevent building the wrong thing"
argument-hint: "<idea_or_feature>"
---

# `/apex:spec` - Socratic Spec & Architecture Alignment

Prevent building the wrong thing (`skills/apex-spec-and-plan/SKILL.md`):

1. **Look Before You Ask**: Dispatch `scout` to inspect existing code, types, and git context first - never ask questions the codebase already answers!
2. **Clarify Intent & Anti-Goals**: Ask 1–2 sharp open questions where the answer changes what gets built; establish **Goals**, **Non-Goals**, and **Anti-Goals** (*what makes this a failure even if tests pass*).
3. **Compare 2–3 Concrete Shapes**: Contrast a **Minimal Baseline** against a **Clean Domain Shape** (types, state ownership, boundaries) with explicit trade-offs and your recommended pick.
4. **Lock Spec**: Play back user decisions vs explicit builder defaults, run a fresh `spec-challenger` builder check if large, and save to `docs/apex/specs/YYYY-MM-DD-<slug>.md` for sign-off before coding.
