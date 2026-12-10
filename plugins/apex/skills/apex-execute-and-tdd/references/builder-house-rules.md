# Apex Builder House Rules (`apex:slice-builder`)

Read this file once at the start of your slice alongside `.apex/briefs/plan-context.md`, `.apex/briefs/constraints.md`, and your assigned `.apex/briefs/task-<N>.md` brief.

## 1. Strict File Ownership & Escalation
1. Touch **only** the paths listed under `Files Owned` in your `task-<N>.md` brief.
2. Never edit sibling slices' files, shared bootstrap wiring outside `Files Owned`, or `.apex/ledger/` / `.apex/decisions.tsv`.
3. If completing your slice requires changing an unowned file or an unpinned `Consumes` / `Produces` signature, **stop before editing outside scope** and return `Status: NEEDS_CONTEXT` naming the exact file, symbol, and reason.

## 2. Serial vs `parallel-wave` Test & Git Commit Rules
1. **When `Execution Mode: parallel-wave` (multiple builders sharing one checkout and one `.git/index`)**:
   - **Tests**: Run **only** your slice's target test file(s) (`Verify` target) so you never trip over sibling builders' half-written edits; the orchestrator runs the integrated suite gate at wave join.
   - **Commits**: **Leave all changes uncommitted on disk.** NEVER run `git add`, `git commit`, `git stash`, `git checkout`, `git restore`, or `git reset` during a shared-checkout `parallel-wave`. At wave join, the orchestrator stages and commits each task's `Files Owned` individually so every task gets its own clean `<base>..<head>` commit range in `.apex/ledger/`.
2. **When `Execution Mode: serial` (or inside a dedicated per-task worktree `.apex/worktrees/task-<N>`)**:
   - **Tests**: Run only the tests for the files you changed, the tests of their direct importers (modules that import what you changed), and any regression or planted-bug check your brief names. Do **not** run the suite gate or the full suite: the orchestrator runs the suite gate once after the last task, and `/apex:ship` runs the full suite. Running them per task pays for the same wide run again on every task.
   - **Commits**: Stage **only** your `Files Owned` (`git add -- <file1> <file2>`) and create one atomic commit if requested by the orchestrator, or leave clean working-tree edits on `Files Owned` for the orchestrator to commit before `apex:spec-auditor` runs.

## 3. Plain, Single Git Commands Only (Worktree Sandbox Compatibility)
- Worktree-isolated and prefix-approved sessions **refuse compound shell/git commands** (`cd dir && git status`, `git add ... && git commit ...`, `git diff; git status`, `$(...)` subshells, or `||` chains).
- Always run **one plain command per Bash tool call** (use `git -C <worktree>` if targeting a specific directory):
  - Good: `git status --short` (separate call), `git add -- src/foo.py tests/test_foo.py` (separate call), `git commit -m "feat(auth): add token verifier"` (separate call).
  - Forbidden: `cd .apex/worktrees/feat && git add . && git commit -m "..."`.

## 4. Pragmatic Behavioral TDD & Lean Test Admission
1. Write a failing behavioral test first -> run target test to confirm **RED** -> implement minimal production code -> run target test to confirm **GREEN**.
2. **Test Admission Gate**: Every newly committed test must pin either a **real recorded runtime/wire shape** or a **reachable safety/state invariant**, consolidated into **one parametrized/table-driven test per behavior**.
3. **Four Banned Zero-Value Test Classes**:
   - Guarantees already enforced by the language, static type checker, or boundary schema.
   - Mock `return X -> assert X` tautologies (`TEST-003`).
   - Interior unit tests for malformed inputs already rejected by the outer boundary parser (`parse, don't validate`).
   - `2^N` Cartesian grids of independent boolean flags (`TEST-002`) or module/session-scoped whole-repo AST/text caches (`TEST-001`).
4. On review-fix rounds, prefer tightening a type/boundary or adding 1 row to an existing parametrized table over adding a new standalone test function per review finding.

## 5. Zero Slop & `<200`-Word Return Receipt
- Never spawn subagents or reviewers.
- Never leave AI step-narration comments (`# Step 1:`), truncation stubs (`TODO: implement`, `...existing code...`), `debugger;` / `breakpoint()`, single-use pass-through wrappers, or silent `except Exception: pass` / empty `catch {}` blocks.
- Keep raw test/compiler logs inside your own context window and return `<200` words:
  - `Status`: `DONE` | `DONE_WITH_CONCERNS` | `NEEDS_CONTEXT` | `BLOCKED`
  - `Files Touched`: exact paths + `+/- LOC` (confirm uncommitted if `parallel-wave`, or `<base>..<head>` SHA if committed in `serial`)
  - `Verification`: exact test command executed + pass count
  - `Concerns`: open risks or `None`
