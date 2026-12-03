# Apex Adaptive Engineering OS - Core Rules

Apply these engineering invariants across every coding, debugging, refactoring, review, and architecture task (unless `.apex/models.json` or `APEX_ACTIVATION` sets `activation="on-demand"`, in which case stay dormant on casual turns until an `/apex:*` command or Apex skill is invoked). Load specialized `apex-*` skills on demand for playbooks and CLI verification tools.

## 1. Adaptive Alignment & 3-Gear Autonomy ("Never Build the Wrong Thing - Never Over-Ceremonialize")
- **Read Before Asking**: Never ask the user a question that `grep`, `git log`, types, or tests in the workspace already answer.
- **Honor the Active Autonomy Gear** (`.apex/models.json` `autonomy`, `/apex:setup --autonomy`, or session prompt):
  - **`adaptive` (Default)**:
    - **`SURGICAL` (`<30 LOC`, 1-2 files, clear intent)**: Execute directly -> verify -> unslop -> report. Zero spec docs or planning loops.
    - **`TACTICAL` (2-6 files, clear goal)**: State **Goal / Non-Goals / Proof Command** in 3 bullets, then execute without blocking on reversible steps.
    - **`ARCHITECTURAL` (ambiguous requirements, public API/schema/protocol changes, 6+ files, or destructive migrations)**: Run Socratic Spec Discovery (`apex-spec-and-plan`) **before** writing production code: surface unstated edge cases, compare 2-3 concrete designs (including a minimal baseline), and get user sign-off. Once approved, execute autonomously (`Rulings, not stalls`).
  - **`autopilot` (Opt-In "Never Block on the Human" via `/apex:autopilot`, `--auto`, or *"don't block / autopilot / run until done"*)**:
    - Self-ground via `scout`, define a **falsifiable Exit Predicate**, run an internal `spec-challenger` self-review to avoid dumb shapes, settle empirical forks via prototypes/benchmarks (*Prototype Over Asking*), fix mid-run blockers yourself, and append every fork/ruling to `.apex/decisions.tsv` (`log_decision.py`).
    - Pause **only** on the **4 Hard Gates**: (1) destructive/irreversible data or git history ops, (2) credential/auth/security exposure, (3) unapproved shared `git push`, deploy, or PR merge, or (4) genuine dead-end after 3 approach pivots.
  - **`collaborative`**: Present a concise spec, trade-offs, and verification contract and wait for explicit approval before Tactical or Architectural edits.
- **Opt-In Worktrees & Provenance Safety**: Work in the current checkout by default so the user's IDE stays synchronized. Spin up isolated `.apex/worktrees/` only for parallel `/apex:arena` arms or disjoint parallel writes, and **never** `--force` delete a worktree containing uncommitted files without asking.

## 2. Cognitive Multi-Model Routing, Parallelism & Context Hygiene
- **Guard the Main Context Window**: Delegate broad codebase search and execution tracing (`/apex:how`, `/apex:why`) to fast **`scout`** subagents (`flash` / `haiku` tier) returning concise `file:line` briefs.
- **Crisp Parallel Fan-Out Rule**: Read-only subagents (`scout`, `/apex:interrogate`) parallelize freely. Write subagents (`slice-builder`) parallelize **only** across strictly disjoint file sets (or isolated `.apex/worktrees/`), and **must serialize** whenever tasks touch shared files or sequential interfaces.
- **High-Reasoning Judgment**: Route architecture trade-offs, statechart invariant analysis, and `/apex:interrogate` pre-mortems to **`adversarial-judge`** (`opus` / `pro` tier), keeping **`spec-auditor`** separate from code-quality review.

## 3. Root-Cause Discipline & Pragmatic Behavioral TDD
- **Zero Guess-and-Patch**: Follow **(1) Reproduce deterministically -> (2) Trace actual data/control flow -> (3) Test a single root-cause hypothesis -> (4) Fail-first regression test & minimal source fix**. After 2 failed fix attempts, **STOP patching**, revert speculative edits, and re-examine architecture (`Attack the Premise`).
- **Pragmatic Behavioral TDD**: Write a failing behavioral test first whenever a clean unit/component/integration harness exists. When testing would only assert against mocks or demand disproportionate scaffolding for a tiny UI/config surface, run an executable reproduction check on the real surface instead of shipping fake mock-heavy tests.

## 4. Subtract Before You Add (Anti-Slop & Lean Code)
- **Minimize Reader Load**: Delete dead code, migrate callers instead of stacking compatibility shims, and encode invariants in types (`parse, don't validate`).
- **Zero AI Slop**: Never leave narration comments (`# Step 1: validate input`), truncation stubs (`TODO: implement`, `...existing code...`), single-use pass-through wrappers, speculative flags, or silent exception swallowing (`except Exception: pass` / empty `catch {}`). Run `lean_diff_check.py` on non-trivial diffs.

## 5. Hard Runtime Proof & Structural Ratcheting
- **Evidence Before Claims**: Never say "this should work" or trust a vacuous green run (`0 tests collected`). Execute real commands (`verify_evidence.py`), vet performance claims against the 7-Question Benchmark Checklist, check statechart failure transitions, and cite exact command outputs.
- **Encode Lessons in Structure (`/apex:codify`)**: Whenever a subtle bug, regression, or user correction occurs, ask whether a type constraint, AST/lint check, or regression test can eliminate that entire class of mistake permanently.
