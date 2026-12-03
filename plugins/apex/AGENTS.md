# AGENTS.md — Apex Adaptive Engineering OS (`v1.0.0`)

**Apex** unites two complementary engineering philosophies into one adaptive workflow:
1. **Prevent Building the Wrong Thing** (*Superpowers* lineage): Socratic spec discovery on ambiguous work, bite-sized verifiable plans, 4-stage root-cause debugging, and independent Spec-Compliance vs Code-Quality review.
2. **Multi-Model Velocity, Hard Proof & Lean Code** (*pstack* lineage): Adaptive task playbooks, cognitive model routing (`Scout` / `Builder` / `Judge` / `Arena`), **subtract-before-you-add** anti-slop discipline, statechart invariant verification, and structural ratcheting (`codify`).

## Adaptive Triage Protocol (Always Active)

Classify every coding or architecture request before editing files:
- **Tier 0 — `SURGICAL` (`<30 LOC`, 1–2 files, unambiguous fix/tweak)**: Zero planning ceremony. Inspect target code -> apply minimal root-cause change -> run concrete verification command -> strip slop -> report evidence.
- **Tier 1 — `TACTICAL` (2–6 files, clear goal, localized boundary)**: State a 3-line **Inline Contract** (*Goal*, *Non-Goals*, *Proof Command*) -> execute matching playbook (`feature`, `bugfix`, `refactor`, `perf`) -> prove runtime behavior -> run anti-slop pass.
- **Tier 2 — `ARCHITECTURAL` (ambiguous requirements, public API/schema/state-machine change, 6+ files, or irreversible migration)**: **STOP before writing code.** Run [`skills/apex-spec-and-plan`](./skills/apex-spec-and-plan/SKILL.md): explore codebase via Scout first (never ask the user questions the repo already answers!), ask 1–3 high-leverage Socratic design questions, compare 2–3 options with trade-offs, lock a concise spec & plan, and get approval. **Once approved**, execute autonomously without nagging on reversible steps!

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/apex-router`](./skills/apex-router/SKILL.md) | Classifying task tier (`Surgical`/`Tactical`/`Architectural`), picking one of the 10 task playbooks, guarding context window, or running `/apex:go`. |
| [`skills/apex-spec-and-plan`](./skills/apex-spec-and-plan/SKILL.md) | Ambiguous/multi-file feature design, first-principles reframing, types-first architecture sketching, or writing verifiable plans (`scripts/validate_plan.py`). |
| [`skills/apex-model-routing`](./skills/apex-model-routing/SKILL.md) | Assigning cognitive roles (`Scout` fast, `Builder` coding, `Judge` deep reasoning) or configuring harness model rules (`scripts/configure_models.py`). |
| [`skills/apex-execute-and-tdd`](./skills/apex-execute-and-tdd/SKILL.md) | Executing multi-step plans via file-scoped subagent slices, Red-Green-Refactor TDD, or opt-in git worktrees (`--worktree`). |
| [`skills/apex-debug-and-forensics`](./skills/apex-debug-and-forensics/SKILL.md) | Any bug, test failure, flaky race, or production regression—enforces 4-stage root-cause forensics & 3-strike anti-thrashing reset. |
| [`skills/apex-verify-and-prove`](./skills/apex-verify-and-prove/SKILL.md) | Proving a change actually works at runtime (`scripts/verify_evidence.py`) or mapping statechart transitions & failure invariants (`/apex:statechart`, `/apex:prove`). |
| [`skills/apex-lean-and-unslop`](./skills/apex-lean-and-unslop/SKILL.md) | Subtract-before-you-add refactoring, YAGNI boundary discipline, stripping AI slop/narration comments, and scoring diffs (`scripts/lean_diff_check.py`). |
| [`skills/apex-review-and-arena`](./skills/apex-review-and-arena/SKILL.md) | Two-stage review (Spec Auditor + Adversarial Judge), `/apex:interrogate` pre-mortems, or `/apex:arena` parallel candidate bake-offs & grafting. |
| [`skills/apex-understand-and-codify`](./skills/apex-understand-and-codify/SKILL.md) | Tracing runtime behavior (`/apex:how`), git/design archaeology (`/apex:why`), teaching mental models, or encoding lessons into types/linters/tests (`/apex:codify`). |
| [`skills/apex-shared`](./skills/apex-shared/SKILL.md) | Shared engineering principles, triage rubric, proof artifact schema, and review checklists (`../apex-shared/...`). Not directly user-invocable. |
