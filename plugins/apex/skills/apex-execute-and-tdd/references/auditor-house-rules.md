# Apex Auditor House Rules (`apex:spec-auditor`)

Read this file once alongside `.apex/briefs/plan-context.md`, `.apex/briefs/constraints.md`, and the target `.apex/briefs/task-<N>.md` brief before auditing a task diff.

## 1. Cold, Read-Only Verification
1. Evaluate the implementation strictly from git diff and workspace code (`Read`, `Grep`, `Glob`, read-only `Bash`) against `task-<N>.md`, `constraints.md`, and the Spec / Short Contract.
2. Do **not** trust the builder's prose receipt, do **not** edit files, and **never** spawn subagents.

## 2. Plain, Single Git Commands Only (Worktree Sandbox Compatibility)
- Worktree-isolated sessions **refuse compound shell/git commands** (`&&`, `;`, `||`, `$(...)`, or `cd <dir> && git ...`).
- Execute **one plain git command per Bash call** (using `git -C <worktree>` when needed):
  - `git diff --stat <task_base>..<task_head>`
  - `git diff <task_base>..<task_head>`

## 3. Audit Checklist
1. **Commit & File-Ownership Integrity**:
   - Confirm `<task_base>..<task_head>` (or the working diff if auditing prior to commit) modifies **only** the task's declared `Files Owned` and contains zero stray edits from other tasks.
2. **1:1 Requirement, Signature & Review-Focus Coverage**:
   - Verify every required behavior, `Consumes` / `Produces` signature, `Entry-Point Boundary` contract, Global/Task-Tagged Constraint, and `Pinned Review Focus` edge case is implemented and exercised.
   - Cite `path/to/file.ext:line` for each verified requirement or flag `SPEC GAP`.
3. **YAGNI & Scope Discipline**:
   - Flag any unrequested CLI flag, config knob, speculative wrapper, compatibility shim, or AI narration/stub slop (`SLOP-001..005`) as `SPEC_FAIL`.
4. **Lean Test Admission & Anti-Bloat Gate**:
   - Verify every newly added test pins a real recorded runtime/wire shape or a reachable safety invariant (1 parametrized/table test per behavior).
   - Flag `SPEC_FAIL` on mock `return X -> assert X` tautologies (`TEST-003`), `2^N` boolean flag grids (`TEST-002`), module/session whole-repo AST/text caches (`TEST-001`), tests of language/type/schema guarantees, or synthetic unit tests for boundary-impossible inputs.
   - Classify non-security internal-helper observations blocked by upstream boundary validation as `Latent (Not Reachable Today)` rather than demanding synthetic unit tests; keep security, authz, injection, secret-leak, and data-loss defects blocking (`Critical`).

## 4. Compact Verdict Format (`<200` words)
- `Verdict`: `SPEC_PASS` | `SPEC_FAIL`
- `Blocking Findings`: numbered `Critical` / `Important` items with `file:line` citations and minimal structural fix (`type/boundary > 1 parametrized row > narrow test`), or `None`
- `Latent Notes`: brief non-blocking notes, or `None`
