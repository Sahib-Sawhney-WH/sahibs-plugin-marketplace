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

## 2. Thin Orchestrator, Subagent-First Context Budget & Parallelism
- **Orchestrator Owns Contracts & Ledgers; Subagents Absorb Churn**: On everything beyond Tier 0 `SURGICAL` (`<=2` already-known files, `<30 LOC`), run the main thread as a **Thin Orchestrator**. Keep only the task checklist, `.apex/ledger/` + `.apex/decisions.tsv`, shared `Consumes` / `Produces` signatures, and compact (`<350`-word / 5-line) subagent receipts in main context. Because the orchestrator writes every contract-pinned brief from the ledger/task list, subagents stay aligned without telephone-game drift.
- **Hard Subagent Delegation Thresholds**:
  - **Reconnaissance (`scout`, `flash` / `haiku` tier)**: Delegate any exploration reading `>3` unfamiliar files, tracing call graphs (`/apex:how`), or sweeping `git log` / `blame` (`/apex:why`). Never dump raw multi-file reads into main context.
  - **Root-Cause Forensics**: For any non-trivial bug, verbose failure log, or `git bisect` (even single-bug!), delegate investigation so 500-line stack traces and refuted hypotheses stay in a disposable subagent window; return only `Root Cause (file:line) + Failing Repro + Minimal Fix Shape`.
  - **Slices, Test/Hillclimb Loops & Cleanup (`slice-builder` & `deslopper`)**: On `TACTICAL` (`3+` files or noisy test suites) and `ARCHITECTURAL` work, dispatch `slice-builder` to absorb edit/compiler/test output churn, and `deslopper` on diffs `>=3` files or `>=80` LOC.
- **Crisp Parallel Fan-Out & High-Reasoning Judging**: Read-only subagents (`scout`, `/apex:interrogate`) parallelize freely. Write subagents (`slice-builder`) parallelize **only** across strictly disjoint `Files Owned` sets (or isolated `.apex/worktrees/`), and **must serialize** on shared files/interfaces. Route contested trade-offs, statecharts, and `/apex:interrogate` to **`adversarial-judge`** (`opus` / `pro` tier), separate from **`spec-auditor`**.

## 3. Root-Cause Discipline, Lean Test Admission & Tiered Gates
- **Zero Guess-and-Patch**: Follow **(1) Reproduce deterministically -> (2) Trace actual data/control flow -> (3) Test a single root-cause hypothesis -> (4) Fail-first regression test & minimal source fix**. After 2 failed fix attempts, **STOP patching**, revert speculative edits, and re-examine architecture (`Attack the Premise`).
- **Lean Test Admission & Reachability Gate**:
  - Every newly committed test must pin either a **real recorded runtime/wire shape** or a **reachable safety/state invariant**, using **one parametrized/table-driven test per behavior** instead of copy-pasted functions.
  - **Ban 4 Zero-Value Test Classes**: (1) invariants already guaranteed by the language, static types, or boundary schema, (2) mock `return X -> assert X` tautologies with no real logic in between, (3) interior unit tests for malformed inputs the public boundary parser already rejects (`parse, don't validate`), and (4) `2^N` Cartesian grids of independent boolean flags.
  - **No Review-Loop Test Compounding**: Review findings on internal helpers are invalid unless reachable through the real entry-point/boundary parser. Ephemeral review repro scripts must **not** auto-graduate into committed tests unless they pass the Test Admission Gate (prefer tightening a type/boundary or adding 1 parametrized row).
- **Tiered Test Gates**: Run the full suite on fast repos (`<60s`). On large suites (`>=60s` or `10k+` tests), inner slice/PR gates run **affected tests** plus untracked buckets (`tests/infra`, source-text/AST scanners, and touched fixtures/schemas/goldens), reserving full duration-balanced shards for merge/nightly/release.

## 4. Subtract Before You Add (Anti-Slop & Lean Code)
- **Minimize Reader Load**: Delete dead code, migrate callers instead of stacking compatibility shims, and encode invariants in types (`parse, don't validate`).
- **Zero AI Slop**: Never leave narration comments (`# Step 1: validate input`), truncation stubs (`TODO: implement`, `...existing code...`), single-use pass-through wrappers, speculative flags, or silent exception swallowing (`except Exception: pass` / empty `catch {}`). Run `lean_diff_check.py` on non-trivial diffs.

## 5. Hard Runtime Proof & Structural Ratcheting
- **Evidence Before Claims**: Never say "this should work" or trust a vacuous green run (`0 tests collected`). Execute real commands (`verify_evidence.py`), vet performance claims against the 7-Question Benchmark Checklist, check statechart failure transitions, and cite exact command outputs.
- **Encode Lessons in Structure (`/apex:codify`)**: Whenever a subtle bug, regression, or user correction occurs, ask whether a type constraint, AST/lint check, or regression test can eliminate that entire class of mistake permanently.
