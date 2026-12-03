---
name: apex-spec-and-plan
description: "Prevents building the wrong thing on ambiguous or multi-file tasks via Socratic discovery, Goals/Non-Goals/Anti-Goals, types-first architecture options, single-round Builder Check, and bite-sized verifiable plans (validate_plan.py). Use on /apex:spec or /apex:plan."
---

# Socratic Spec Discovery & Bite-Sized Verifiable Planning

## Part 1: Socratic Spec Discovery (`/apex:spec`)

Your belief about what your human partner wants is usually thinner than it feels. On `Architectural` or ambiguous tasks, lock the *what* and *why* before touching code:

1. **Look Before You Ask (`P-01`)**:
   - Inspect the referenced files, existing patterns, and recent commits (`scout`) *before* your first question. Never ask what the repo already answers, and never reopen decisions the user already made.
2. **Uncover the *Why* Without Steering**:
   - Until you understand *why* they want it and what user outcome matters, ask **1–2 sharp open questions** (in plain language, zero process jargon) where the answer materially changes what gets built.
   - Always offer a frictionless opt-out on unprompted triggers: *"Or if you'd rather I state my assumptions and dive straight in, say the word."*
3. **Cover the Critical Territory**:
   - **Goals**, **Non-Goals**, and **Anti-Goals** (*what would make this a failure even if it technically works—e.g. latency spikes, config bloat, breaking existing CLI callers*).
4. **Sketch 2–3 Concrete Approaches (Types & Boundaries First)**:
   - Include a **Minimal Baseline** (smallest change) vs **Clean Domain Shape** (making illegal states unrepresentable). State concrete trade-offs, name your recommended pick and why, and align with the user.
5. **Play Back & Single-Round Builder Check**:
   - Separate what *they* specified from defaults *you* proposed (so they can reject hidden defaults!).
   - For large specs (`docs/apex/specs/YYYY-MM-DD-<topic>.md`), have a fresh `spec-challenger` subagent read it as an implementer: answer repo-solvable questions inline, settle minor implementation calls as yours, and surface truly human-owned forks in **one single round**.

> **Hard Gate**: Do not write production code on an Architectural spec until the user approves the design (unless they explicitly opted out or requested a throwaway spike).

---

## Part 2: Bite-Sized Verifiable Plans (`/apex:plan`)

Write plans for a skilled engineer who has **zero** memory of your chat history (`docs/apex/plans/YYYY-MM-DD-<topic>.md`). Run `scripts/validate_plan.py` on every saved plan:
```bash
python skills/apex-spec-and-plan/scripts/validate_plan.py docs/apex/plans/YYYY-MM-DD-<topic>.md
```

### Mandatory Plan Anatomy ([references/spec-and-plan-templates.md](./references/spec-and-plan-templates.md))
1. **Header & Global Constraints**: Goal, 2–3 sentence Architecture, and exact version/platform/naming constraints copied verbatim from the spec.
2. **Review Focus (Top 5 Uncovered Failure Inputs)**:
   - List the 5 realistic inputs, races, or failure conditions implied by the spec that naive happy-path tests miss—and **pin each one as a concrete test step inside its owning task**!
3. **Right-Sized Tasks with `Files` + `Interfaces (Consumes / Produces)` + `Verify`**:
   - Each task names exact `Create:` / `Modify:` / `Test:` paths, exact function/type signatures it `Consumes` and `Produces`, a fail-first test assertion, and an exact runnable `Verify:` command. Zero `"TBD"` or `"handle edge cases appropriately"` hand-waving!

## References
- [references/spec-and-plan-templates.md](./references/spec-and-plan-templates.md) — Drop-in Markdown templates for Short Inline Contracts, Full Specs, and Verifiable Plans
