# AGENTS.md - Apex (`v1.3.2`)

**Apex** unites two complementary engineering philosophies into one conflict-free adaptive workflow:
1. **Prevent Building the Wrong Thing** (*Superpowers* lineage): Socratic spec discovery on ambiguous work, domain-vocabulary reframing, bite-sized verifiable plans, 4-stage root-cause debugging (`investigator`), and independent Spec-Compliance vs Reachability-Classified Code-Quality review.
2. **Thin-Orchestrator Velocity, Autonomy, Hard Proof & Lean Code/Tests** (*pstack* lineage): Output-volume subagent delegation with `file:line`-verified contract briefs, parallel-safe slice joins, opt-in `"Never Block on the Human"` (`autopilot`) execution with append-only `.apex/decisions.tsv` audit trails, cognitive model routing (`Scout` / `Builder` / `Judge` / `Arena`), **subtract-before-you-add** code & test-bloat hygiene, CI-verified ship gates (`EVD-002`), 7-question benchmark vetting, statechart invariant verification, and structural ratcheting (`codify`).

## 3-Gear Autonomy & Thin-Orchestrator Triage (Always Active)

Check the active autonomy gear (`.apex/models.json`, `APEX_AUTONOMY`, or user prompt) and classify task scope before editing files:
- **Gear 1 - `adaptive` (Default)**:
  - **Tier 0 (`SURGICAL`, `1-2` already-known files, `<30 LOC`, unambiguous)**: Zero planning ceremony or subagent overhead. Inspect target code inline -> apply minimal root-cause change -> run concrete verification command -> strip slop -> report evidence.
  - **Tier 1 (`TACTICAL`, `3-5` files or `30-250 LOC`, clear goal, localized boundary)**: State a 3-line **Inline Contract** (*Goal*, *Non-Goals*, *Proof Command*) + live task checklist, read exact `file:line` spans before locking `Consumes` / `Produces`, and delegate high-output phases (`scout` for unfamiliar sweeps, `investigator` for noisy bug traces/bisect, `slice-builder` for test-heavy/independent slices, `deslopper` for `>=80`-LOC cleanup).
  - **Tier 2 (`ARCHITECTURAL`, ambiguous requirements, public API/schema/state-machine change, `6+` files / `>250 LOC`, or irreversible migration)**: **STOP before writing code.** Run [`skills/apex-spec-and-plan`](./skills/apex-spec-and-plan/SKILL.md): explore codebase via `scout` first, ask 1-2 high-leverage Socratic design questions, compare 2-3 options with trade-offs, lock a concise spec & plan, and get approval. **Once approved**, execute via `.apex/ledger/` + contract-pinned subagent briefs (`Rulings, not stalls`).
- **Gear 2 - `autopilot` (Opt-In "Never Block on the Human" via `/apex:autopilot`, `/apex:go --auto`, `/apex:setup --autonomy autopilot`, or *"don't block / autopilot / run until done"*)**:
  - Self-ground via `scout`, define a **falsifiable Exit Predicate**, challenge your own framing via `spec-challenger`, settle empirical forks via prototypes/benchmarks (*Prototype Over Asking*), fix mid-run blockers yourself, and log every choice to `.apex/decisions.tsv` (`log_decision.py`). Pause **only** on the **4 Hard Gates** (destructive/irreversible ops, credentials/security, unapproved shared push/deploy/merge, or 3-pivot dead-end). Pair with `/apex:catchup` and `/apex:pause` for clean human handoffs.
- **Gear 3 - `collaborative`**: Present a concise spec & verification contract and wait for explicit human sign-off before Tactical or Architectural edits.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/apex-router`](./skills/apex-router/SKILL.md) | Selecting autonomy gear (`adaptive`/`autopilot`/`collaborative`), classifying tier, picking task playbooks (`feature`, `bugfix`, `refactor`, `perf`, `hillclimb`, `figure-it-out`, `autopilot`, `pause`, `catchup`), or running `/apex:go` and `/apex:autopilot`. |
| [`skills/apex-spec-and-plan`](./skills/apex-spec-and-plan/SKILL.md) | Ambiguous/multi-file feature design, domain-vocabulary reframing, types-first architecture options, internal `spec-challenger` checks, or writing verifiable plans (`scripts/validate_plan.py`). |
| [`skills/apex-model-routing`](./skills/apex-model-routing/SKILL.md) | Assigning cognitive roles (`Scout` fast, `Builder` coding, `Judge` deep reasoning) or configuring workspace model & autonomy profiles (`scripts/configure_models.py`). |
| [`skills/apex-execute-and-tdd`](./skills/apex-execute-and-tdd/SKILL.md) | Executing multi-step plans via file-scoped `slice-builder` subagents, `.apex/decisions.tsv` logging (`scripts/log_decision.py`), pragmatic Red-Green-Refactor TDD, disjoint parallel dispatch, or provenance-safe opt-in worktrees. |
| [`skills/apex-debug-and-forensics`](./skills/apex-debug-and-forensics/SKILL.md) | Any bug, test failure, flaky race, independent multi-domain failure triage, or production regression; enforces 4-stage root-cause forensics & 3-strike anti-thrashing reset. |
| [`skills/apex-verify-and-prove`](./skills/apex-verify-and-prove/SKILL.md) | Proving runtime behavior (`scripts/verify_evidence.py`), vetting perf claims against the 7-Question Benchmark Checklist, or mapping statechart failure invariants (`/apex:statechart`, `/apex:prove`). |
| [`skills/apex-lean-and-unslop`](./skills/apex-lean-and-unslop/SKILL.md) | Subtract-before-you-add refactoring, YAGNI boundary discipline, stripping AI slop/narration comments, and scoring diffs (`scripts/lean_diff_check.py`). |
| [`skills/apex-review-and-arena`](./skills/apex-review-and-arena/SKILL.md) | Two-stage review (`spec-auditor` + `adversarial-judge`), `/apex:interrogate` pre-mortems, or `/apex:arena` parallel candidate bake-offs & manual grafting. |
| [`skills/apex-understand-and-codify`](./skills/apex-understand-and-codify/SKILL.md) | Tracing runtime behavior (`/apex:how`), git/design archaeology (`/apex:why`), teaching mental models, or encoding lessons into types/linters/tests (`/apex:codify`). |
| [`skills/apex-shared`](./skills/apex-shared/SKILL.md) | Shared engineering principles, 3-gear autonomy & triage rubric, proof artifact schema, and review checklists (`../apex-shared/...`). Not directly user-invocable. |
