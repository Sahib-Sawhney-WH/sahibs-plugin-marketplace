# Ledger Format, Wave-Join Commits, Literal `apex:*` Calls & Fix Loop

## 1. `.apex/ledger/<plan-slug>.md` Template (Including 2-Builder `parallel-wave` Commit Ranges)
**Keep the ledger lean**: it holds state, not narrative, and every edit, compaction and resume re-reads it. A task line is name, `<base>..<head>`, verdict and next step (under ~200 characters). Test counts, concerns and how-it-works belong in the commit message, the audit receipt or `.apex/decisions.tsv`; anything else gets one short bullet under `## Notes`. Edit only the line that changed. The edit hook warns on lines over 280 characters (`LEDGER-006`) and ledgers over 16 KB (`LEDGER-007`).

```markdown
# Apex Ledger - Plan: docs/apex/plans/2026-12-04-feature.md
Initial BASE_SHA: a1b2c3d
Execution Mode: subagent (source: payoff rule - 4 tasks, ~320 LOC, auth middleware)
Brief Bundle: `.apex/briefs/plan-context.md` | `.apex/briefs/constraints.md`

## Rulings
- Execution Mode: subagent - each task dispatches to `apex:slice-builder` + `apex:spec-auditor` - logged to `.apex/decisions.tsv`.
- Ruling: Use UTC ISO-8601 strings on wire - matches existing `orders.py:42` - low cost if changed.

## Task Log
- [x] Task 1: Token parser (`a1b2c3d..f4e5d6c`, Wave 1 `parallel-wave`, brief=`.apex/briefs/task-1.md`) - `apex:slice-builder` DONE (left uncommitted), committed at wave join, `apex:spec-auditor` SPEC_PASS
- [x] Task 2: Slug formatter (`f4e5d6c..9a8b7c6`, Wave 1 `parallel-wave`, brief=`.apex/briefs/task-2.md`) - `apex:slice-builder` DONE (left uncommitted), committed at wave join, `apex:spec-auditor` SPEC_PASS (suite gate: 24 passed)
- [ ] Task 3: Auth middleware (in progress, base `9a8b7c6`, Wave 2 `serial`, brief=`.apex/briefs/task-3.md`)
- [ ] Task 4: Rate limiter (`9a8b7c6..4d3e2f1`, Wave 2 `serial`) - `apex:spec-auditor` AUDIT_PENDING
```

A `lean` ledger (short Tactical work, built in the main session) looks like this:
```markdown
# Apex Ledger - Short Contract: retry header parsing
Initial BASE_SHA: 7c1d2e3
Execution Mode: lean (source: payoff rule - 2 tasks, ~90 LOC, no risky area)

## Task Log
- [x] Task 1: Parse Retry-After seconds and dates (`7c1d2e3..8d2e3f4`)
- [x] Task 2: Use it in the backoff loop (`8d2e3f4..9e3f4a5`)
- [x] Plan audit (`7c1d2e3..9e3f4a5`) - `apex:spec-auditor` SPEC_PASS
```

When you dispatch `apex:spec-auditor` on a commit range, append `AUDIT_PENDING` to that task line; when a builder is working a `SPEC_FAIL` fix round, append `FIXING`. Replace the marker with the verdict when the worker returns. Keep one checklist line per task (`- [ ] Task 5b: ...` labels are fine) and write the mode as `Execution Mode: subagent|inline`; table-format ledgers cannot be checked. The `Stop` hook (`ledger-stop`) treats a range with no verdict, or with `SPEC_FAIL` as its latest verdict, as unfinished unless `AUDIT_PENDING` comes after that verdict.

---

## 2. Mechanical Brief Bundle & Wave-Join Commit Sequence

### A. Generate Shared Context + Constraints + Task Briefs (`task_brief.py`)
Run once before Wave 1 (never hand-write `HOUSE-RULES.md`, `AUDITOR.md`, or repeated global constraints):
```bash
python "${CLAUDE_SKILL_DIR}/scripts/task_brief.py" docs/apex/plans/2026-12-04-feature.md --emit-all .apex/briefs
```
- Writes `.apex/briefs/plan-context.md` (worktree, branch, `BASE_SHA`, and exact paths to `builder-house-rules.md` & `auditor-house-rules.md`).
- Writes `.apex/briefs/constraints.md` once and links it from every `task-<N>.md`, inlining **only** constraint groups tagged for Task `N`.
- Fails closed to `serial` (with line-numbered stderr warnings) if any `Files` line yields no path or matches another task by bare filename.

### A2. Suite Gate Timing
Builders run only their task tests. The orchestrator runs the suite gate once at each `parallel-wave` join (below) and once after the last `serial` task, before the final audits and `/apex:ship`.

### B. Committing a `parallel-wave` Cleanly (Plain Single Git Commands Only)
Builders sharing one checkout share one `.git/index`, so `parallel-wave` builders **leave edits uncommitted**. Once all builders in the wave return `DONE`:
1. Run the project's suite gate in one plain command.
2. Inspect `git status --short` (confirming only declared `Files Owned` changed).
3. Stage and commit **Task 1's `Files Owned` alone** using separate plain commands (never `&&` chains):
   - `git add -- src/auth/parser.py tests/test_parser.py`
   - `git commit -m "feat(auth): add token parser (Task 1)"`
   - `git rev-parse --short HEAD` -> record `a1b2c3d..f4e5d6c` on Task 1 in `.apex/ledger/<slug>.md`.
4. Stage and commit **Task 2's `Files Owned` alone**:
   - `git add -- src/util/slug.py tests/test_slug.py`
   - `git commit -m "feat(util): add slug formatter (Task 2)"`
   - `git rev-parse --short HEAD` -> record `f4e5d6c..9a8b7c6` on Task 2 in `.apex/ledger/<slug>.md`.
5. Dispatch `apex:spec-auditor` against each task's clean `<base>..<head>` range!
*(Alternative when a task itself requires git index/branch operations: create one `.apex/worktrees/task-<N>` per builder from `HEAD` and cherry-pick each commit at wave join.)*

### C. For Planless `Tactical` Work
In `lean` mode, build it yourself and record one `- [ ] Plan audit (<base>..<head>)` line for the single `apex:spec-auditor` pass (see `SKILL.md` section 2b). In `subagent` mode, write `.apex/briefs/tactical-1.md` (`Goal`, `Execution Mode: serial`, `Builder House Rules` path, `Files Owned`, `Entry-Point Boundary`, `Consumes / Produces`, `Verify`) and pass that path to `apex:slice-builder`.

---

## 3. Literal `Agent` Tool Invocations for All 7 `apex:*` Subagents

Read role models from `.apex/models.json` (`roles.scout.claude`, `roles.builder.claude`, `roles.judge.claude`; **omit `"model"` when set to `"inherit"`**; `balanced` defaults shown below):

### 1. `apex:scout` (`scout` role - plan/spec signature sweep, `/apex:how`, `/apex:why`)
```json
{
  "subagent_type": "apex:scout",
  "model": "haiku",
  "description": "Map auth boundaries and signatures",
  "prompt": "Locate token verification entry points, tests, and config types. Quote exact function/type signatures verbatim with `file:line` in <400 words."
}
```

### 2. `apex:spec-challenger` (`judge` role - cold spec & plan stress-test)
```json
{
  "subagent_type": "apex:spec-challenger",
  "model": "opus",
  "description": "Stress-test draft spec cold",
  "prompt": "Read `docs/apex/specs/2026-12-04-feature.md` cold as tomorrow's implementer. Surface missing boundary invariants, ambiguous state transitions, top reachable failure inputs, and data-shape traps in stored data and contracts (one-vs-many, impossible states, inputs checked in more than one place)."
}
```

### 3. `apex:slice-builder` (`builder` role - each task in `subagent` mode)
```json
{
  "subagent_type": "apex:slice-builder",
  "model": "sonnet",
  "description": "Execute Task 1 brief",
  "prompt": "Read `.apex/briefs/plan-context.md` and execute `.apex/briefs/task-1.md` (following linked `constraints.md` and `builder-house-rules.md`). Stay strictly inside `Files Owned`, use plain single git commands only, leave changes uncommitted if `parallel-wave`, and return a <200-word receipt."
}
```

### 4. `apex:spec-auditor` (`judge` role - audits each task's `<base>..<head>` commit range)
```json
{
  "subagent_type": "apex:spec-auditor",
  "model": "opus",
  "description": "Audit Task 1 commit range",
  "prompt": "Read `.apex/briefs/plan-context.md` and audit `git diff a1b2c3d..f4e5d6c` against `.apex/briefs/task-1.md` and `auditor-house-rules.md` using plain single git commands. Return `Verdict: SPEC_PASS | SPEC_FAIL` with `file:line` citations."
}
```

### 5. `apex:adversarial-judge` (`judge` role - high-risk slices, `/apex:interrogate`, `/apex:arena` & final Architectural gate)
```json
{
  "subagent_type": "apex:adversarial-judge",
  "model": "opus",
  "description": "Adversarial safety & invariant review",
  "prompt": "Audit `git diff a1b2c3d..HEAD` against `docs/apex/specs/2026-12-04-feature.md` using plain single git commands for concurrency races, security/data-loss defects, and reachability-classified edge cases."
}
```

### 6. `apex:investigator` (`builder` role - read+Bash noisy bug traces, `git bisect` & profiles)
```json
{
  "subagent_type": "apex:investigator",
  "model": "sonnet",
  "description": "Isolate failing test root cause",
  "prompt": "Reproduce the failure in `tests/test_sync.py`, binary-search the mechanism without editing tracked source files, and return a <250-word brief with `Root Cause file:line` and `Deterministic Repro`."
}
```

### 7. `apex:deslopper` (`builder` role - diff subtraction & anti-slop cleanup above Surgical)
```json
{
  "subagent_type": "apex:deslopper",
  "model": "sonnet",
  "description": "Unslop branch diff",
  "prompt": "Run `lean_diff_check.py --git`, remove narration comments, dead wrappers, and zero-value test bloat while keeping the suite gate green, and return +/- LOC delta in <150 words."
}
```

---

## 4. Bounded 3-Round Fix Loop (Zero Test Compounding)
When `apex:spec-auditor` or `apex:adversarial-judge` reports a `Critical` or `Important` blocking defect (entry-point reachable, public helper, or security/data-loss):
- **Round 1-2**: Dispatch fix to `apex:slice-builder` -> commit fix on owned files -> run scoped `apex:spec-auditor` re-review on the new commit range. Fix at the highest structural level (`type/boundary > 1 added row in existing parametrized table > new test`); delete ephemeral review repro scripts!
- **Round 3 (Escalation Cap)**: Escalate `apex:slice-builder` to the `judge` model tier (`opus`). If still unresolved after Round 3, **halt loop**, record open ruling in `.apex/ledger/<plan-slug>.md`, and surface the architectural conflict cleanly.
