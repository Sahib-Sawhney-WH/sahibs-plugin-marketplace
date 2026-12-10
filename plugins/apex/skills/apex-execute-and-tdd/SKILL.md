---
name: apex-execute-and-tdd
description: "Executes implementation plans via compaction-proof ledgers in lean mode (main session builds, one plan audit) or subagent mode (task_brief.py extraction, per-task apex:slice-builder and apex:spec-auditor, safe wave-join commits). Use on /apex:execute or approved plans."
---

# Subagent Plan Execution, Wave-Join Commits & Pragmatic TDD

> **Ownership Rule**: Pick the mode with the router's Delegation Payoff Rule ([`../apex-router/SKILL.md`](../apex-router/SKILL.md)). Under `Execution Mode: subagent` (every `Architectural` plan, `3+` tasks, `>150` LOC, parallel waves, or any risky area), every task dispatches to `apex:slice-builder` followed by `apex:spec-auditor`, and main chat owns `.apex/ledger/<plan-slug>.md`, `.apex/decisions.tsv`, wave-join commits, and verdicts, never task code. Under `Execution Mode: lean` (`1-2` tasks, `<=150` LOC, no risky area), main chat builds each task and one `apex:spec-auditor` audits the whole range (section 2b). `inline` only on explicit `--inline` or `delegation="inline"`. Never call `superpowers:*` skills, even on plans stored under `.superpowers/`.

## 1. Ledger Initialization, Shared Brief Bundle & Worktree Rules

1. **Initialize Ledger & Decision Trail Before Task 1**:
   - Create `.apex/ledger/<plan-slug>.md` recording `Plan`, `Initial BASE_SHA` (`git rev-parse HEAD`), and **`Execution Mode: lean | subagent | inline (source: <payoff rule: N tasks, ~LOC, risk | user choice | --inline>)`**.
   - **Keep the ledger lean**: it holds state, not narrative, and every edit, compaction and resume re-reads it. A task line is name, `<base>..<head>`, verdict and next step (under ~200 characters). Test counts, concerns and how-it-works belong in the commit message, the audit receipt or `.apex/decisions.tsv`; anything else gets one short bullet under `## Notes`. Edit only the line that changed. The edit hook warns on lines over 280 characters (`LEDGER-006`) and ledgers over 16 KB (`LEDGER-007`).
   - Log `start` and `Delegation` rows via `log_decision.py` (using **plain, single commands** - never `&&` chains):
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --start "Exit Predicate: <exact checks>"
     ```
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --phase ruling --decision "Execution Mode: subagent (each task -> apex:slice-builder + apex:spec-auditor)" --why "4 tasks, ~320 LOC: past the lean limit" --result kept
     ```
2. **Generate Shared Context, Shared Constraints & Task Briefs (`task_brief.py`, `subagent` mode only)**:
   - Do **not** hand-write `HOUSE-RULES.md`, `AUDITOR.md`, or 7-field briefs, and do **not** read target source files in the orchestrator before dispatch. Run once:
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/task_brief.py" <plan_path> --emit-all .apex/briefs
     ```
   - Emits `.apex/briefs/plan-context.md` (worktree, branch, `BASE_SHA`, and paths to shipped [references/builder-house-rules.md](./references/builder-house-rules.md) & [references/auditor-house-rules.md](./references/auditor-house-rules.md)), `.apex/briefs/constraints.md` (global constraints written once), and `.apex/briefs/task-<N>.md` (inlining only constraint groups tagged for Task `N`), while failing closed to `serial` with stderr warnings if any `Files` line yields no path or matches another task by bare filename.
3. **Plain Single Git Commands & Opt-In `.apex/worktrees/`**:
   - Worktree-isolated sessions refuse compound git commands (`&&`, `;`, `||`, `$(...)`, or `cd <dir> && git ...`). Always run **one plain git command per Bash call** (`git -C <dir> <subcommand>`).
   - Stay in the active checkout by default. When `--worktree`, `/apex:arena`, or per-builder git-index isolation is needed, branch explicitly from `HEAD` (`git worktree add -b <branch> .apex/worktrees/<branch> HEAD`) - never built-in `isolation: worktree` - and never `--force` delete uncommitted user files.

---

## 2. Literal Dispatch Loop & Parallel-Wave Commit Protocol (`subagent` mode)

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
   - **In `serial`**: After the builder passes its task tests (target, direct importers, named regression checks), ensure one atomic commit (`git add -- <Task N Files Owned>`, then `git commit -m "..."`) records `<task_base>..<task_head>` in `.apex/ledger/<plan-slug>.md`.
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

## 2b. `lean` Mode: Build Inline, Audit Once

1. Build each task yourself with the TDD loop in section 4, running only the tests for the files you changed, the tests of their direct importers (modules that import what you changed), and any regression or planted-bug check your brief names, and commit each task on its own with plain single git commands, recording `<task_base>..<task_head>` on its ledger line (`- [x] Task 1: ... (\`a1b2c3d..f4e5d6c\`)`).
2. After the last task, run the suite gate once, then add `- [ ] Plan audit (<plan_base>..<plan_head>)` to the ledger and dispatch one `apex:spec-auditor` on that whole range against the plan file and [references/auditor-house-rules.md](./references/auditor-house-rules.md). Record its verdict on that line (`SPEC_PASS` / `SPEC_FAIL`).
3. On `SPEC_FAIL`, fix inline, commit, and re-audit the fix range on the same line until `SPEC_PASS`. The Stop hook sends you back if a `lean` plan finishes without a passing plan audit (`LEDGER-005`).
4. If the work outgrows `lean` (past `5` files or `~150` changed lines since the last commit, or it reaches a risky area), set `Execution Mode: subagent` in the ledger, log the ruling, and dispatch the remaining tasks per section 2.

---

## 3. Rationalization Rebuttal Table (Zero Inline Drift)

| Common Rationalization | Why It Fails & Mandatory Action |
| :--- | :--- |
| *"You approved inline execution"* (inferred from plain `"approved"` or autopilot silence) | Plain `"approved"` and `autopilot` accept the mode the Delegation Payoff Rule picks (`lean` or `subagent`), never `inline`. Inline (no audit) is allowed **only** on explicit Option 2 / `--inline` or `delegation="inline"`. |
| *"This 4-task plan is basically small, I'll run it lean"* | `lean` is `1-2` tasks, `<=150` LOC, no risky area. Past that the main context fills and per-task audits catch drift early, so it runs `subagent`. |
| *"Tasks 2-5 are sequential / share `UploadGate.cs`, so subagents can't help"* | Shared files forbid *parallel* dispatch, NOT *subagent* dispatch. `task_brief.py` schedules them as `serial` waves - one fresh `apex:slice-builder` at a time. |
| *"The judgment calls need the source in front of me"* | Signatures were pinned at plan time (`task_brief.py`). If a worker hits an unpinned contract, it returns `NEEDS_CONTEXT`; make a narrow ruling and re-dispatch `apex:slice-builder`. |
| *"I'll do one subagent review at the end instead of per task"* (in `subagent` mode) | On `3+` tasks, deferring `apex:spec-auditor` lets early interface drift and test bloat compound across downstream tasks. Audit each task's `<base>..<head>` range immediately. The single plan audit is only for `lean`. |
| *"Writing briefs / house rules is overhead"* | `task_brief.py --emit-all .apex/briefs` generates `plan-context.md`, `constraints.md`, and every `task-<N>.md` (linked to shipped `builder-house-rules.md` & `auditor-house-rules.md`) in one command. |
| *"The generic `Agent` tool description says not to spawn unless asked"* | Loading `apex:execute`, `/apex:autopilot`, or an approved subagent-mode plan **is** the user's explicit instruction to dispatch `apex:*` workers. |

---

## 4. Pragmatic Behavioral TDD, Lean Test Admission & Safe Tiered Gates

- **Watch RED First & Test Admission Gate**: Write failing behavioral test first -> confirm RED -> minimal implementation -> confirm GREEN. Every committed test must pin a **real recorded runtime/wire shape** or a **reachable safety/state invariant** (1 parametrized test per behavior; ban language/type/schema tautologies, `TEST-003` mock `return X -> assert X` tautologies, boundary-rejected interior tests, `TEST-002` `2^N` flag grids, and `TEST-001` whole-repo AST caches).
- **Test Scope by Stage**: Each task (builder or `lean`) runs only the tests for the files you changed, the tests of their direct importers (modules that import what you changed), and any regression or planted-bug check your brief names. The orchestrator runs the suite gate once per `parallel-wave` join and once after the last task. `/apex:ship` runs the full suite. Per-task suite runs are the creep this rule exists to stop.
- **Safe Tiered Suite Gate (`verify_evidence.py`)**: The suite gate is the full suite on fast repos (`<60s`) or without an affected selector; require full suite at `/apex:ship` unless `verify_evidence.py --ship --tier affected` confirms an active CI full-suite workflow.

## References
- [references/builder-house-rules.md](./references/builder-house-rules.md) & [references/auditor-house-rules.md](./references/auditor-house-rules.md) - Shipped standing rules for `apex:slice-builder` and `apex:spec-auditor`
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) - Parallel-wave commit ledger schema, literal `Agent` JSON templates, and 3-round fix loop
- [references/shipping-and-pr-babysit.md](./references/shipping-and-pr-babysit.md) - Branch finish, `<40`-line PR briefing, and `gh` PR babysitting (`/apex:ship`)
