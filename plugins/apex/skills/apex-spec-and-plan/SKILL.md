---
name: apex-spec-and-plan
description: "Prevents building the wrong thing on ambiguous or multi-file tasks via Socratic discovery, domain-vocabulary reframing, Goals/Non-Goals/Anti-Goals, types-first options, Builder Check, and verifiable plans (validate_plan.py). Use on /apex:spec or /apex:plan."
---

# Socratic Spec Discovery, Domain Reframing & Bite-Sized Verifiable Planning

## Part 1: Spec Discovery & Domain Reframing (`/apex:spec`)

Your first mental model of a feature is usually thinner than it feels. On `Architectural` or ambiguous tasks, lock the *what*, *why*, and *domain shape* before touching production code:

1. **Look Before You Ask (`P-01`)**:
   - Inspect referenced files, existing patterns, and recent commits (`scout`) *before* speaking. Never ask what the repo already answers, and never reopen decisions the user already made.
2. **Reframe with Precise Domain Vocabulary**:
   - Name the exact systems/CS concept behind the user's problem (e.g., *transactional outbox*, *idempotency key + lease fencing*, *parse-don't-validate boundary*, *hierarchical statechart*, *token-bucket backpressure*, *cursor pagination*) and pull proven invariants from neighboring prior art instead of inventing fragile ad-hoc abstractions.
3. **Align According to Active Autonomy Gear**:
   - **In `adaptive` (default) or `collaborative` mode**: Ask **1-2 sharp open questions** where the answer materially changes what gets built, and offer a frictionless opt-out on unprompted triggers (*"Or say 'autopilot' if you'd like me to state my rulings in `.apex/decisions.tsv` and build straight through"*).
   - **In `autopilot` ("Never Block on the Human") mode**: Do **not** pause for human Q&A unless hitting one of the 4 Hard Gates. Instead, run `spec-challenger` cold against your draft spec, resolve `Answered by Repo` via citations, record explicit choices + trade-offs for `Minor` and product defaults in `.apex/decisions.tsv` (`log_decision.py`), and proceed directly to implementation.
4. **Cover the Critical Territory**:
   - **Goals**, **Non-Goals**, and **Anti-Goals** (*what would make this a failure even if it technically works, such as p99 latency regressions, config sprawl, or breaking existing CLI callers*).
5. **Sketch 2-3 Concrete Approaches (Types & Boundaries First)**:
   - Compare a **Minimal Baseline** (smallest change) against a **Clean Domain Shape** (making illegal states unrepresentable). State concrete trade-offs and name your recommended pick.
6. **Single-Round Builder Check**:
   - Separate what *the human* specified from defaults *you* proposed. For saved specs (`docs/apex/specs/YYYY-MM-DD-<topic>.md`), have a fresh `spec-challenger` subagent read it cold as tomorrow's implementer so every missing edge case is caught before code is written.

---

## Part 2: Bite-Sized Verifiable Plans (`/apex:plan`)

Write plans for a skilled engineer who has **zero** memory of your chat history (`docs/apex/plans/YYYY-MM-DD-<topic>.md`). Run `scripts/validate_plan.py` on every saved plan:
```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_plan.py" docs/apex/plans/YYYY-MM-DD-<topic>.md
```

### Mandatory Plan Anatomy ([references/spec-and-plan-templates.md](./references/spec-and-plan-templates.md))
1. **Header & Global Constraints**: Goal, 2-3 sentence Architecture, Falsifiable Exit Predicate, and exact version/platform/naming constraints copied verbatim from the spec.
2. **Review Focus (Top 5 Reachable Failure Inputs)**:
   - List the 5 realistic entry-point-reachable inputs, races, or failure conditions implied by the spec that naive happy-path tests miss, and **consolidate them as parametrized rows inside their owning task's test** under the Test Admission Gate (never unparametrized copy-pasted test clones or boundary-impossible synthetic nits).
3. **Right-Sized Tasks with `Files` + `Interfaces (Consumes / Produces)` + `Entry-Point Boundary` + `Verify`**:
   - Each task names exact `Create:` / `Modify:` / `Test:` paths (marking strictly disjoint file sets vs shared files that must serialize), exact signatures it `Consumes` and `Produces`, its `Entry-Point Boundary` (what upstream validation already enforces), a fail-first behavioral test assertion, and an exact runnable tiered `Verify:` command. Zero `"TBD"` hand-waving.

## Part 3: Prompt Deepening (`/apex:sharpen`)

When asked to sharpen a rough prompt or make a task *deeper, not bigger*:
1. State what a top specialist in that domain would inspect or verify that the prompt did not mention.
2. Name the rawest primary artifact to start from (live wire capture, schema, bytecode, git log, benchmark) instead of pre-digested summaries.
3. Name the concrete tools and methods to run, and what external signal (other than agent/human opinion) proves the outcome is right.
4. Rewrite the prompt so the agent prototypes any choice an experiment can settle and brings back only genuine product/preference calls.

## References
- [references/spec-and-plan-templates.md](./references/spec-and-plan-templates.md) - Drop-in Markdown templates for Short Inline Contracts, Full Specs, and Verifiable Plans
