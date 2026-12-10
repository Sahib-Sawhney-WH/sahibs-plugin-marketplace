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

## III. Execution & Multi-Model Principles (Thin Orchestrator & Binary Delegation)
- **`P-08` Delegation Payoff Rule & Plan-Time Signature Pinning**: Main chat owns architecture, Short Contracts / Plans, `.apex/ledger/` + `.apex/decisions.tsv`, and verdicts. Delegate only where it pays: short `Tactical` work (1-2 tasks, `<=150` LOC, no risky area) runs `lean` (main chat builds, one independent `apex:spec-auditor` plan audit); longer, parallel, risky, or `Architectural` plans pin verbatim `file:line` signatures at plan time via `apex:scout`, extract briefs via `task_brief.py`, and dispatch each task to `apex:slice-builder` + `apex:spec-auditor` (`serial` on shared files, `parallel-wave` running target tests only on disjoint files with suite gate at join).
- **`P-09` Autonomous on Reversible, Gate on Irreversible**: Once a spec/plan is aligned, execute reversible steps (code edits, test runs, local builds) without pausing for permission; gate only on destructive git/cloud/schema operations or genuine spec forks.
- **`P-10` Right Model for the Cognitive Job**: Use fast models for scouting, balanced coding models for scoped TDD slices, and high-reasoning models for architecture trade-offs and adversarial critique.

## IV. Verification & Ratcheting Principles (Prove It Works & Lean Tests)
- **`P-11` Hard Runtime Proof & Lean Test Admission**: Drive the real CLI/HTTP/DB/UI path and check non-zero test counts. Every committed test must pin a recorded runtime shape or a reachable safety invariant (1 parametrized test per behavior; zero mock tautologies, boundary-refused interior tests, or `2^N` flag grids).
- **`P-12` Encode Lessons in Structure**: Never rely on "remember next time" prose - or pile on a new test per review nit - when a type, boundary parser, compiler flag, or AST/lint check eliminates an entire bug class permanently.
