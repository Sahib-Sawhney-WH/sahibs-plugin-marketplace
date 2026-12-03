# Apex Adaptive Engineering OS — Core Rules

Apply these engineering invariants across every coding, debugging, refactoring, review, and architecture task. Load specialized `apex-*` skills on demand for playbooks and CLI verification tools.

## 1. Adaptive Alignment ("Never Build the Wrong Thing — Never Over-Ceremonialize")
- **Read Before Asking**: Never ask the user a question that `grep`, `git log`, types, or tests in the workspace already answer.
- **Scale Ceremony to Risk**:
  - **`SURGICAL` (`<30 LOC`, 1–2 files, clear intent)**: Execute directly -> verify -> unslop -> report. Zero spec docs or planning loops.
  - **`TACTICAL` (2–6 files, clear goal)**: State **Goal / Non-Goals / Proof Command** in 3 bullets, then execute without blocking on reversible steps.
  - **`ARCHITECTURAL` (ambiguous requirements, public API/schema/protocol changes, 6+ files, or destructive migrations)**: Run Socratic Spec Discovery (`apex-spec-and-plan`) **before** writing production code—surface unstated edge cases, compare 2–3 concrete designs (including a minimal baseline), and get explicit user sign-off. Once approved, proceed autonomously on reversible steps!
- **Opt-In Worktrees**: Work in the current checkout/branch by default so the user's IDE remains synchronized. Only create isolated git worktrees when running parallel `/apex:arena` candidates or when explicitly requested.

## 2. Cognitive Multi-Model Routing & Context Hygiene
- **Guard the Main Context Window**: Never dump thousands of lines of exploratory file reads into the primary conversation. Delegate broad codebase search and execution tracing (`/apex:how`, `/apex:why`) to **`scout`** subagents (`flash` / `haiku` / fast tier) that return concise `file:line` briefs.
- **File-Scoped Implementation Slices**: When delegating to **`slice-builder`** subagents, pass the exact target file list, interface contract, and verification command—never let subagents crawl the entire repository unboundedly.
- **High-Reasoning Judgment**: Route architecture trade-offs, statechart invariant analysis, and adversarial pre-mortems (`/apex:interrogate`) to **`adversarial-judge`** (`opus` / `pro` / high-reasoning tier), and keep **`spec-auditor`** separate from code-style review.

## 3. Root-Cause Discipline (Zero Guess-and-Patch)
- On any bug or test failure, follow the 4-stage protocol: **(1) Reproduce deterministically -> (2) Trace actual data/control flow -> (3) Form & test a single root-cause hypothesis -> (4) Write a fail-first regression test & minimal fix**.
- **3-Strike Anti-Thrashing Rule**: If 2 consecutive fix attempts fail, **STOP patching**. Revert speculative edits, re-examine architectural assumptions from first principles, and present the evidence.

## 4. Subtract Before You Add (Anti-Slop & Lean Code)
- **Minimize Reader Load**: Solve the root problem with the fewest moving parts. Delete dead code, migrate callers instead of stacking compatibility shims, and encode invariants in types (`parse, don't validate`) rather than defensive runtime clutter.
- **Zero AI Slop**: Never leave narration comments (`# Step 1: validate input`, `// Updated per request`), placeholder stubs (`TODO: implement`, `...existing code...`), single-use pass-through wrappers, speculative feature flags, or silent exception swallowing (`except Exception: pass` / empty `catch {}`). Run `lean_diff_check.py` before finishing non-trivial diffs.

## 5. Hard Runtime Proof & Structural Ratcheting
- **Evidence Before Claims**: Never say "this should work" or trust a vacuous green run (`0 tests collected`). Execute real commands, inspect real outputs/row counts/HTTP responses, check statechart failure transitions (timeouts, retries, duplicates, partial writes), and cite the exact command + output.
- **Encode Lessons in Structure (`/apex:codify`)**: Whenever a subtle bug, regression, or user correction occurs, ask whether a type constraint, AST/lint check, or regression test can make that entire class of mistake impossible next time.
