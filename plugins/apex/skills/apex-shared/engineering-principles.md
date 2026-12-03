# Apex Engineering Principles Catalog

Cite these principles by ID (`P-01`..`P-12`) during architecture reviews, `/apex:interrogate` panels, and `/apex:unslop` passes.

## I. Alignment Principles (Never Build the Wrong Thing)
- **`P-01` Read Before Asking**: Exhaust repository evidence (`grep`, types, tests, `git log -S`) before asking the human. Ask only genuine product/trade-off decisions.
- **`P-02` Proportional Ceremony**: Match planning depth to irreversibility and ambiguity. Over-planning a 10-line fix wastes velocity; under-planning a schema/API boundary wastes days.
- **`P-03` Exhaust the Design Space Early**: Before committing to an architectural path, sketch at least a **Minimal Baseline** (smallest possible change) alongside the **Clean Redesign** so trade-offs are explicit.

## II. Lean Code & Architecture Principles (Subtract Before You Add)
- **`P-04` Subtract Before You Add**: The best code is deleted code. Migrate callers and delete legacy shims rather than layering adapters on adapters.
- **`P-05` Parse, Don't Validate (Boundary Discipline)**: Validate external inputs once at the boundary into narrow domain types; keep internal functions total and free of defensive null/type re-checks.
- **`P-06` Minimize Reader Load**: Prefer flat control flow, early returns, explicit names, and self-evident code over clever indirection, single-use helper wrappers, or narration comments.
- **`P-07` Make Mutations Idempotent & Explicit**: Separate pure state transitions from side-effecting I/O so logic is trivially testable without brittle mocks.

## III. Execution & Multi-Model Principles (Guard Context & Momentum)
- **`P-08` Guard the Main Context Window**: Offload wide code reading, log sifting, and call-graph tracing to fast `scout` subagents; keep only distilled `file:line` facts in the primary thread.
- **`P-09` Autonomous on Reversible, Gate on Irreversible**: Once a spec/plan is aligned, execute reversible steps (code edits, test runs, local builds) without pausing for permission; gate only on destructive git/cloud/schema operations or genuine spec forks.
- **`P-10` Right Model for the Cognitive Job**: Use fast models for scouting, balanced coding models for scoped TDD slices, and high-reasoning models for architecture trade-offs and adversarial critique.

## IV. Verification & Ratcheting Principles (Prove It Works & Codify)
- **`P-11` Hard Runtime Proof Over Plausibility**: Passing typechecks or heavily mocked unit tests is necessary, not sufficient. Drive the real CLI/HTTP/DB/UI path, check non-zero test counts, and verify failure/retry transitions.
- **`P-12` Encode Lessons in Structure**: Never rely on "remember next time" prose when a type, compiler flag, AST/lint check, or regression test can permanently eliminate a bug class.
