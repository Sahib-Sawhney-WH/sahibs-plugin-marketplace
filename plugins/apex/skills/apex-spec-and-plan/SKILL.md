---
name: apex-spec-and-plan
description: "Prevents building the wrong thing on ambiguous or multi-file tasks via Socratic discovery, domain-vocabulary reframing, types-first options, plan-time signature pinning, and verifiable plans (validate_plan.py) with explicit subagent vs inline handoff. Use on /apex:spec or /apex:plan."
---

# Socratic Spec Discovery, Domain Reframing & Bite-Sized Verifiable Planning

## Part 1: Spec Discovery & Domain Reframing (`/apex:spec`)

Your first mental model of a feature is usually thinner than it feels. On `Architectural` or ambiguous tasks, lock the *what*, *why*, and *domain shape* before touching production code:

1. **Look Before You Ask & Pin Signatures via `apex:scout` (`P-01`)**:
   - Dispatch `Agent(subagent_type="apex:scout", model="haiku", ...)` to inspect referenced files, existing patterns, verbatim boundary signatures (`file:line`), and recent commits *before* speaking. Never ask what the repo already answers, and never reopen decisions the user already made.
2. **Reframe with Precise Domain Vocabulary**:
   - Name the exact systems/CS concept behind the user's problem (e.g., *transactional outbox*, *idempotency key + lease fencing*, *parse-don't-validate boundary*, *hierarchical statechart*, *token-bucket backpressure*, *cursor pagination*) and pull proven invariants from neighboring prior art instead of inventing fragile ad-hoc abstractions.
3. **Align According to Active Autonomy Gear**:
   - **In `adaptive` (default) or `collaborative` mode**: Ask **1-2 sharp open questions** where the answer materially changes what gets built, and offer a frictionless opt-out on unprompted triggers (*"Or say 'autopilot' to log rulings in `.apex/decisions.tsv` and build straight through via `apex:slice-builder`"*).
   - **In `autopilot` ("Never Block on the Human") mode**: Do **not** pause for human Q&A unless hitting one of the 4 Hard Gates. Run `Agent(subagent_type="apex:spec-challenger", model="opus", ...)` cold against your draft spec, resolve `Answered by Repo` via citations, record explicit choices + the `delegation` ruling in `.apex/decisions.tsv` (`log_decision.py`), write the plan, and proceed directly into `/apex:execute`.
4. **Cover the Critical Territory**:
   - **Goals**, **Non-Goals**, and **Anti-Goals** (*what would make this a failure even if it technically works, such as p99 latency regressions, config sprawl, or breaking existing CLI callers*).
5. **Sketch 2-3 Concrete Approaches (Types & Boundaries First)**:
   - Compare a **Minimal Baseline** (smallest change) against a **Clean Domain Shape** (making illegal states unrepresentable). State concrete trade-offs and name your recommended pick.
6. **Single-Round Builder Check**:
   - Separate what *the human* specified from defaults *you* proposed. For saved specs (`docs/apex/specs/YYYY-MM-DD-<topic>.md`), have a fresh `apex:spec-challenger` subagent read it cold as tomorrow's implementer so every missing edge case is caught before code is written.

---

## Part 2: Bite-Sized Verifiable Plans & Execution Handoff (`/apex:plan`)

Write plans for a skilled `apex:slice-builder` worker who has **zero** memory of your chat history (`docs/apex/plans/YYYY-MM-DD-<topic>.md`). Run `scripts/validate_plan.py` on every saved plan:
```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_plan.py" docs/apex/plans/YYYY-MM-DD-<topic>.md
```

### Mandatory Plan Anatomy ([references/spec-and-plan-templates.md](./references/spec-and-plan-templates.md))
1. **Header & Tagged Global Constraints**: Goal, 2-3 sentence Architecture, Falsifiable Exit Predicate, and `## Global Constraints`. Group domain-specific rules under `### [<tag>] <Group Name> (Tasks X-Y)` (or tag tasks via `- **Constraint Tags**: \`<tag>\``) so `task_brief.py` writes `.apex/briefs/constraints.md` once and inlines **only** matching groups into each task brief instead of repeating 100+ lines across every slice.
2. **Review Focus (Top 5 Reachable Failure Inputs)**:
   - List the 5 realistic entry-point-reachable inputs, races, or failure conditions implied by the spec that naive happy-path tests miss, and **consolidate them as parametrized rows inside their owning task's test** under the Test Admission Gate (never unparametrized copy-pasted test clones or boundary-impossible synthetic nits).
3. **Plan-Time Verbatim Signature Pinning & Explicit Backticked `Files`**:
   - Pin verbatim `Consumes` / `Produces` type and function signatures (with `file:line` citations gathered by `apex:scout` during planning) **inside each task block at plan time**.
   - Put **every** touched file path in backticks with its full repo-relative folder (`src/module/file.ext`) inside the task's `Files` block (any verb - `Create`, `Modify`, `Extend`, `Append`, `Test` - works across wrapped lines; unbackticked prose lines or bare filenames force `task_brief.py` to fall back to `serial` with a warning).

### Mandatory Execution Handoff Question (`adaptive` & `collaborative` Gears)
Whenever you present a saved Plan (or a `collaborative` Short Contract) for approval, end with this explicit execution choice:
> **Execution mode** once approved:
> 1. **Subagent-driven (Recommended - loads `apex:execute`)** - Immediately load `apex:execute` and run in the mode the Delegation Payoff Rule picks, named in your summary: `lean` for 1-2 tasks under ~150 LOC with no risky area (build inline, commit per task, one `apex:spec-auditor` plan audit); otherwise `subagent` (`task_brief.py --emit-all .apex/briefs`, a fresh `apex:slice-builder` per task, `serial` on shared files or `parallel-wave` on disjoint files, + `apex:spec-auditor` after each task). Never invoke `superpowers:*` skills, including on `.superpowers/` plans.
> 2. **Inline (`--inline`)** - Execute tasks sequentially in this main conversation.
> *(Replying "approved" / "go ahead" without specifying a mode defaults to **1: Subagent-driven (`apex:execute`)**, recorded in `.apex/ledger/<slug>.md`.)*

*(In `autopilot` gear, never ask this question: read `delegation` from `.apex/models.json` [default `"subagent"`], log the delegation ruling to `.apex/decisions.tsv`, record `Execution Mode: subagent (source: autopilot default)` in `.apex/ledger/<slug>.md`, and immediately start [`../apex-execute-and-tdd/SKILL.md`](../apex-execute-and-tdd/SKILL.md).)*

## Part 3: Prompt Deepening (`/apex:sharpen`)

When asked to sharpen a rough prompt or make a task *deeper, not bigger*:
1. State what a top specialist in that domain would inspect or verify that the prompt did not mention.
2. Name the rawest primary artifact to start from (live wire capture, schema, bytecode, git log, benchmark) instead of pre-digested summaries.
3. Name the concrete tools and methods to run, and what external signal (other than agent/human opinion) proves the outcome is right.
4. Rewrite the prompt so the agent prototypes any choice an experiment can settle and brings back only genuine product/preference calls.

## References
- [references/spec-and-plan-templates.md](./references/spec-and-plan-templates.md) - Drop-in Markdown templates for Short Contracts, Full Specs, Verifiable Plans, and the Execution Handoff prompt
