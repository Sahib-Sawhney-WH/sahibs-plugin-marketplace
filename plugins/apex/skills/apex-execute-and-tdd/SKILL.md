---
name: apex-execute-and-tdd
description: "Executes implementation plans via compaction-proof ledgers, mechanical task_brief.py extraction, shared house rules & constraints, per-task apex:slice-builder and apex:spec-auditor subagents, and safe wave-join commits. Use on /apex:execute or approved plans."
---

# Subagent Plan Execution, Wave-Join Commits & Pragmatic TDD

> **Ownership Rule**: Once a plan is approved under `Execution Mode: subagent` (the default on plain `"approved"`, `/apex:execute`, and `autopilot` unless `--inline` or `delegation="inline"` was explicitly chosen), **every single task** dispatches to `apex:slice-builder` followed by `apex:spec-auditor` (never call `superpowers:*` skills, even on plans stored under `.superpowers/`). Main chat owns `.apex/ledger/<plan-slug>.md`, `.apex/decisions.tsv`, wave-join commits, and verdicts - **never task implementation code**.

## 1. Ledger Initialization, Shared Brief Bundle & Worktree Rules

1. **Initialize Ledger & Decision Trail Before Task 1**:
   - Create `.apex/ledger/<plan-slug>.md` recording `Plan`, `Initial BASE_SHA` (`git rev-parse HEAD`), and **`Execution Mode: subagent | inline (source: <user choice | default on approval | autopilot models.json | --inline>)`**.
   - Log `start` and `Delegation` rows via `log_decision.py` (using **plain, single commands** - never `&&` chains):
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --start "Exit Predicate: <exact checks>"
     ```
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --phase ruling --decision "Delegation: subagent (every task -> apex:slice-builder + apex:spec-auditor)" --why "Default subagent execution for multi-task plan" --result kept
     ```
2. **Generate Shared Context, Shared Constraints & Task Briefs (`task_brief.py`)**:
   - Do **not** hand-write `HOUSE-RULES.md`, `AUDITOR.md`, or 7-field briefs, and do **not** read target source files in the orchestrator before dispatch. Run once:
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/task_brief.py" <plan_path> --emit-all .apex/briefs
     ```
   - Emits `.apex/briefs/plan-context.md` (worktree, branch, `BASE_SHA`, and paths to shipped [references/builder-house-rules.md](./references/builder-house-rules.md) & [references/auditor-house-rules.md](./references/auditor-house-rules.md)), `.apex/briefs/constraints.md` (global constraints written once), and `.apex/briefs/task-<N>.md` (inlining only constraint groups tagged for Task `N`), while failing closed to `serial` with stderr warnings if any `Files` line yields no path or matches another task by bare filename.
3. **Plain Single Git Commands & Opt-In `.apex/worktrees/`**:
   - Worktree-isolated sessions refuse compound git commands (`&&`, `;`, `||`, `$(...)`, or `cd <dir> && git ...`). Always run **one plain git command per Bash call** (`git -C <dir> <subcommand>`).
   - Stay in the active checkout by default. When `--worktree`, `/apex:arena`, or per-builder git-index isolation is needed, branch explicitly from `HEAD` (`git worktree add -b <branch> .apex/worktrees/<branch> HEAD`) - never built-in `isolation: worktree` - and never `--force` delete uncommitted user files.

---

## 2. Literal Dispatch Loop & Parallel-Wave Commit Protocol

Resolve role models from `.apex/models.json` (`roles.scout.claude`, `roles.builder.claude`, `roles.judge.claude`; **omit `model` if set to `"inherit"`**; `balanced` defaults: `"haiku"`, `"sonnet"`, `"opus"`). For **every** wave produced by `task_brief.py`:

1. **Dispatch `apex:slice-builder`** (one call for `serial` waves; concurrent `Agent` calls in the same turn for `parallel-wave` tasks):
   ```json
   {
     "subagent_type": "apex:slice-builder",
     "model": "sonnet",
     "description": "Implement Task 1 slice",
     "prompt": "Read `.apex/briefs/plan-context.md` and execute `.apex/briefs/task-1.md` (which links shared `constraints.md` and `builder-house-rules.md`). Return your <200-word receipt."
   }
   ```
2. **Commit Cleanly Per Task (Who Commits in `serial` vs `parallel-wave`)**:
   - **In `parallel-wave` (builders share one checkout & one `.git/index`)**: Builders run **only their own target test(s)** and **leave all edits uncommitted on disk** (zero `git add` / `git commit` inside builders; alternative if a task itself mutates git state: one `.apex/worktrees/task-<N>` per builder). At wave join, the **orchestrator**:
     1. Runs the integrated suite gate once.
     2. Verifies `git status --short` shows only declared `Files Owned`.
     3. Commits **each task's `Files Owned` separately** using plain single git commands so every task gets its own clean `<task_base>..<task_head>` range in `.apex/ledger/<plan-slug>.md`:
        - `git add -- <Task 1 Files Owned>` -> `git commit -m "feat(<scope>): <Task 1 title>"`
        - `git add -- <Task 2 Files Owned>` -> `git commit -m "feat(<scope>): <Task 2 title>"`
   - **In `serial`**: After the single builder passes target + suite tests, ensure one atomic commit (`git add -- <Task N Files Owned>`, then `git commit -m "..."`) records `<task_base>..<task_head>` in `.apex/ledger/<plan-slug>.md`.
3. **Dispatch `apex:spec-auditor` on Each Task's `<task_base>..<task_head>` Range**:
   ```json
   {
     "subagent_type": "apex:spec-auditor",
     "model": "opus",
     "description": "Audit Task 1 commit range",
     "prompt": "Read `.apex/briefs/plan-context.md` and audit `git diff <task1_base>..<task1_head>` against `.apex/briefs/task-1.md` and `auditor-house-rules.md`. Return `Verdict: SPEC_PASS | SPEC_FAIL` with `file:line` citations."
   }
   ```
   - Invoke `apex:adversarial-judge` on high-risk slices and final `ARCHITECTURAL` gates. Update `.apex/ledger/<plan-slug>.md`, log rulings via `log_decision.py`, and pause **only** on the 4 Hard Gates.

---

## 3. Rationalization Rebuttal Table (Zero Inline Drift)

| Common Rationalization | Why It Fails & Mandatory Action |
| :--- | :--- |
| *"You approved inline execution"* (inferred from plain `"approved"` or autopilot silence) | Plain `"approved"` and `autopilot` both default to **`subagent`** (`apex:execute`), never `inline`. Inline is allowed **only** on explicit Option 2 / `--inline` or `delegation="inline"`. |
| *"Tasks 2-5 are sequential / share `UploadGate.cs`, so subagents can't help"* | Shared files forbid *parallel* dispatch, NOT *subagent* dispatch. `task_brief.py` schedules them as `serial` waves - one fresh `apex:slice-builder` at a time. |
| *"The judgment calls need the source in front of me"* | Signatures were pinned at plan time (`task_brief.py`). If a worker hits an unpinned contract, it returns `NEEDS_CONTEXT`; make a narrow ruling and re-dispatch `apex:slice-builder`. |
| *"I'll do one subagent review at the end instead of per task"* | Deferring `apex:spec-auditor` lets early interface drift and test bloat compound across downstream tasks. Audit each task's `<base>..<head>` commit range immediately. |
| *"Writing briefs / house rules is overhead"* | `task_brief.py --emit-all .apex/briefs` generates `plan-context.md`, `constraints.md`, and every `task-<N>.md` (linked to shipped `builder-house-rules.md` & `auditor-house-rules.md`) in one command. |
| *"The generic `Agent` tool description says not to spawn unless asked"* | Loading `apex:execute`, `/apex:autopilot`, or an approved subagent-mode plan **is** the user's explicit instruction to dispatch `apex:*` workers. |

---

## 4. Pragmatic Behavioral TDD, Lean Test Admission & Safe Tiered Gates

- **Watch RED First & Test Admission Gate**: Write failing behavioral test first -> confirm RED -> minimal implementation -> confirm GREEN. Every committed test must pin a **real recorded runtime/wire shape** or a **reachable safety/state invariant** (1 parametrized test per behavior; ban language/type/schema tautologies, `TEST-003` mock `return X -> assert X` tautologies, boundary-rejected interior tests, `TEST-002` `2^N` flag grids, and `TEST-001` whole-repo AST caches).
- **Safe Tiered Suite Gate (`verify_evidence.py`)**: Run full suite on fast repos (`<60s`) or without an affected selector; require full suite at `/apex:ship` unless `verify_evidence.py --ship --tier affected` confirms an active CI full-suite workflow.

## References
- [references/builder-house-rules.md](./references/builder-house-rules.md) & [references/auditor-house-rules.md](./references/auditor-house-rules.md) - Shipped standing rules for `apex:slice-builder` and `apex:spec-auditor`
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) - Parallel-wave commit ledger schema, literal `Agent` JSON templates, and 3-round fix loop
- [references/shipping-and-pr-babysit.md](./references/shipping-and-pr-babysit.md) - Branch finish, `<40`-line PR briefing, and `gh` PR babysitting (`/apex:ship`)
