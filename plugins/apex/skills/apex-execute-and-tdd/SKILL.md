---
name: apex-execute-and-tdd
description: "Executes implementation plans via compaction-proof ledgers, mechanical task_brief.py extraction, per-task apex:slice-builder and apex:spec-auditor subagents, decision trails (log_decision.py), and pragmatic TDD. Use on /apex:execute or multi-step implementation."
---

# Subagent Plan Execution, Mechanical Task Briefs & Pragmatic TDD

> **Ownership Rule**: Once a plan exists and `Execution Mode: subagent` is active (the default on plain `"approved"`, `/apex:execute`, and `autopilot` unless `--inline` or `delegation="inline"` was explicitly chosen), **every single task** in the plan dispatches to `apex:slice-builder` followed by `apex:spec-auditor`. Main chat owns `.apex/ledger/<plan-slug>.md`, `.apex/decisions.tsv`, wave joins, and verdicts - **never task implementation code**.

## 1. Ledger Initialization, Delegation Receipt & Mechanical Brief Extraction

1. **Initialize Ledger & Decision Trail Before Task 1**:
   - Create `.apex/ledger/<plan-slug>.md` recording `Plan`, `Initial BASE_SHA` (`git rev-parse HEAD`), and **`Execution Mode: subagent | inline (source: <user choice | default on approval | autopilot models.json | --inline>)`**.
   - Initialize `.apex/decisions.tsv` and log the execution/delegation ruling:
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --start "Exit Predicate: <exact checks>"
     python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --phase ruling --decision "Delegation: subagent (every task -> apex:slice-builder + apex:spec-auditor)" --why "Default subagent execution for multi-task plan" --result kept
     ```
2. **Extract All Task Briefs Mechanically (`task_brief.py` - Zero Source Reads at Dispatch)**:
   - Because `Consumes` / `Produces` signatures were already pinned at plan time (`apex:scout`), **do NOT read target source files in the orchestrator before dispatching**. Generate all scoped briefs and compute disjoint vs shared waves in one command:
     ```bash
     python "${CLAUDE_SKILL_DIR}/scripts/task_brief.py" docs/apex/plans/YYYY-MM-DD-<slug>.md --emit-all .apex/briefs
     ```
   - Or extract a single task on demand: `python "${CLAUDE_SKILL_DIR}/scripts/task_brief.py" <plan> --task <N> --mode <serial|parallel-wave> --out .apex/briefs/task-<N>.md`.
3. **Opt-In `.apex/worktrees/` Anchored to `HEAD`**:
   - Stay in the current checkout by default. When `--worktree`, parallel `/apex:arena` arms, or overlapping writes require isolation, branch explicitly from `HEAD` (`git worktree add -b <branch> .apex/worktrees/<branch> HEAD`) - **never** built-in `isolation: worktree`. Inspect `git status --porcelain` and never `--force` delete uncommitted user files.

---

## 2. Literal Per-Task Dispatch Loop (`apex:slice-builder` -> `apex:spec-auditor`)

Resolve model slugs from `.apex/models.json` (`roles.scout.claude`, `roles.builder.claude`, `roles.judge.claude`; omit the `model` field if set to `"inherit"`, `balanced` defaults shown below: `scout="haiku"`, `builder="sonnet"`, `judge="opus"`). For **every** wave produced by `task_brief.py`:

1. **Dispatch `apex:slice-builder`** (one call for `serial` waves; parallel `Agent` calls in the same turn for `parallel-wave` tasks with strictly disjoint `Files Owned`):
   ```json
   {
     "subagent_type": "apex:slice-builder",
     "model": "sonnet",
     "description": "Implement Task 1 slice",
     "prompt": "Read and execute `.apex/briefs/task-1.md`. Follow every constraint and return your <200-word receipt (Status, files +/- LOC, exact test command + pass count, concerns)."
   }
   ```
   - In a `parallel-wave`, each `apex:slice-builder` runs **only its own target test(s)**; once all workers in the wave return, the **orchestrator runs the integrated suite gate at wave join**.
2. **Dispatch `apex:spec-auditor` After Each Task / Joined Wave** (never defer review until the end of a 9-task plan):
   ```json
   {
     "subagent_type": "apex:spec-auditor",
     "model": "opus",
     "description": "Audit Task 1 diff against spec",
     "prompt": "Audit `git diff <task_base_sha>..<task_head_sha>` against `.apex/briefs/task-1.md`. Check 1:1 requirement coverage, YAGNI scope creep, and Lean Test Admission. Return `Verdict: SPEC_PASS | SPEC_FAIL` with `file:line` citations."
   }
   ```
   - On high-risk slices (concurrency, auth/security, statecharts, data migrations, public APIs) and at the final `ARCHITECTURAL` gate, also invoke `Agent(subagent_type="apex:adversarial-judge", model="opus", ...)`.
3. **Update `.apex/ledger/<plan-slug>.md` & Continue (`Rulings, Not Stalls`)**:
   - Mark `[x] Task <N> (<base>..<head>) - Spec PASS`, log any mid-run rulings via `log_decision.py`, and immediately dispatch Task `<N+1>`. Pause **only** on the 4 Hard Gates.

---

## 3. Rationalization Rebuttal Table (Zero Inline Drift)

If you catch yourself thinking any excuse below while `Execution Mode: subagent` is active, **STOP** and invoke `Agent`:

| Common Rationalization | Why It Fails & Mandatory Action |
| :--- | :--- |
| *"You approved inline execution"* (inferred from plain `"approved"` or autopilot silence) | Plain `"approved"` and `autopilot` both default to **`subagent`**, never `inline`. Inline is allowed **only** when the user explicitly chose Option 2 / `--inline` or `.apex/models.json` sets `"delegation": "inline"`, recorded in `.apex/ledger/<slug>.md`. |
| *"Tasks 2-5 are sequential / share files, so subagents can't help"* | Shared files forbid *parallel* dispatch, NOT *subagent* dispatch. Run `Execution Mode: serial` - one fresh `apex:slice-builder` at a time, keeping 9 tasks of raw file reads and test churn out of main context. |
| *"The judgment calls need the source in front of me"* | Signatures were pinned in the plan (`task_brief.py`). If a worker hits an unpinned external contract, it returns `NEEDS_CONTEXT`; you make a narrow ruling and re-dispatch `apex:slice-builder`, rather than coding Tasks 2-9 yourself. |
| *"I'll do one subagent review at the end instead of per task"* | Deferring `apex:spec-auditor` lets early interface drift and zero-value test bloat compound across 8 downstream tasks. Audit each task/wave immediately (`<task_base>..<task_head>`). |
| *"This task is small / dispatching `task_brief.py` is overhead"* | `.apex/briefs/task-<N>.md` is already written on disk; a 3-line pointer prompt costs seconds and prevents cumulative context degradation across long plans. Only standalone `Surgical` work (no plan, `1-2` files, `<30 LOC`) runs inline. |
| *"The generic `Agent` tool description says not to spawn unless asked"* | Loading an Apex playbook, `/apex:autopilot`, `/apex:execute`, or an approved subagent-mode plan **is** the user's explicit instruction to dispatch `apex:*` workers. |

---

## 4. Pragmatic Behavioral TDD, Lean Test Admission & Safe Tiered Gates

- **Watch RED First**: Write the failing behavioral test **first** and confirm it fails for the expected missing behavior (or cite a real CLI/HTTP/browser repro for mock-only UI/config surfaces).
- **Test Admission Gate (Zero Test-Suite Bloat)**:
  - Every newly committed test must pin either a **real recorded runtime/wire shape** or a **reachable safety/state invariant**, consolidated into **one parametrized/table-driven test per behavior**.
  - **Ban 4 Zero-Value Test Classes**: (1) language/type/schema guarantees, (2) mock `return X -> assert X` tautologies, (3) interior tests for malformed inputs already rejected by the outer boundary parser, and (4) `2^N` Cartesian boolean flag grids.
  - **No Review-Loop Test Compounding**: Fix review findings at the highest structural level (`type/boundary > 1 row in existing parametrized table > narrow new test`).
- **Safe Tiered Suite Gate (`verify_evidence.py`)**:
  - Run the full suite on fast repos (`<60s`) or when no affected-test selector exists. On large suites (`>=60s`) with a real selector, inner serial slices may run affected tests + untracked buckets (`tests/infra`, source-text/AST scanners, touched fixtures/schemas/goldens), while `/apex:ship` **requires the full suite** unless `verify_evidence.py --ship --tier affected` confirms an active CI full-suite workflow.

## References
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) - Ledger schema, literal `Agent` JSON templates for all `apex:*` roles, and bounded 3-round fix loop
- [references/shipping-and-pr-babysit.md](./references/shipping-and-pr-babysit.md) - 4-option branch finish, `<40`-line PR briefing template, and `gh` PR babysitting (`/apex:ship`)
