# Ledger Format, Literal `apex:*` Agent Calls & Bounded Fix Loop

## 1. `.apex/ledger/<plan-slug>.md` Template
```markdown
# Apex Ledger - Plan: docs/apex/plans/2026-12-04-feature.md
Initial BASE_SHA: a1b2c3d
Execution Mode: subagent (source: default on approval | user selected subagent | autopilot models.json)

## Rulings
- Delegation: subagent - every plan task dispatches to `apex:slice-builder` + `apex:spec-auditor` - logged to `.apex/decisions.tsv`.
- Ruling: Use UTC ISO-8601 strings on wire - matches existing `orders.py:42` - low cost if changed.

## Task Log
- [x] Task 1: Token parser (`a1b2c3d..f4e5d6c`, mode=`serial`, brief=`.apex/briefs/task-1.md`) - `apex:slice-builder` DONE, `apex:spec-auditor` SPEC_PASS (pytest: 18 passed)
- [ ] Task 2: Refresh middleware (in progress, base `f4e5d6c`, mode=`serial`, brief=`.apex/briefs/task-2.md`)
```

---

## 2. Mechanical Brief Generation & Ad-Hoc Tactical Pointer Brief

### A. For Saved Plans (`task_brief.py`)
Never hand-copy 7-field briefs or read target source files in the orchestrator. Run once before Task 1:
```bash
python "${CLAUDE_SKILL_DIR}/scripts/task_brief.py" docs/apex/plans/2026-12-04-feature.md --emit-all .apex/briefs
```
Each generated `.apex/briefs/task-<N>.md` file contains `Goal`, `Execution Mode` (`serial` | `parallel-wave`), `Files Owned`, `Global Constraints`, `Pinned Review Focus`, the full `Task N` specification with plan-time `Consumes` / `Produces` signatures, and the `<200`-word return contract.

### B. For Planless `Tactical` Work (1-Worker Floor Above `Surgical`)
Write `.apex/briefs/tactical-1.md` (10 lines: `Goal`, `Execution Mode: serial`, `Files Owned`, `Entry-Point Boundary`, `Consumes / Produces`, `Verify`, and `<200`-word receipt rule) and pass that path to `apex:slice-builder`.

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
  "prompt": "Read `docs/apex/specs/2026-12-04-feature.md` cold as tomorrow's implementer. Surface missing boundary invariants, ambiguous state transitions, and top reachable failure inputs."
}
```

### 3. `apex:slice-builder` (`builder` role - every plan task & Tactical 1-worker floor)
```json
{
  "subagent_type": "apex:slice-builder",
  "model": "sonnet",
  "description": "Execute Task 1 brief",
  "prompt": "Read and execute `.apex/briefs/task-1.md`. Stay strictly inside `Files Owned`, follow RED -> GREEN TDD and Lean Test Admission, and return a <200-word receipt."
}
```

### 4. `apex:spec-auditor` (`judge` role - after EVERY task or joined parallel wave)
```json
{
  "subagent_type": "apex:spec-auditor",
  "model": "opus",
  "description": "Audit Task 1 diff against brief",
  "prompt": "Compare `git diff a1b2c3d..f4e5d6c` against `.apex/briefs/task-1.md` and the Short Contract/Spec. Flag missing requirements, YAGNI scope creep, or zero-value test bloat. Return `Verdict: SPEC_PASS | SPEC_FAIL` with `file:line` citations."
}
```

### 5. `apex:adversarial-judge` (`judge` role - high-risk slices, `/apex:interrogate`, `/apex:arena` & final Architectural gate)
```json
{
  "subagent_type": "apex:adversarial-judge",
  "model": "opus",
  "description": "Adversarial safety & invariant review",
  "prompt": "Audit `git diff a1b2c3d..HEAD` against `docs/apex/specs/2026-12-04-feature.md` for concurrency races, security/data-loss defects, and reachability-classified edge cases."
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
- **Round 1-2**: Dispatch fix to `apex:slice-builder` -> run scoped `apex:spec-auditor` re-review on the new diff. Fix at the highest structural level (`type/boundary > 1 added row in existing parametrized table > new test`); delete ephemeral review repro scripts instead of committing one new test function per review nit!
- **Round 3 (Escalation Cap)**: Escalate `apex:slice-builder` to the `judge` model tier (`opus`). If still unresolved after Round 3, **halt loop**, record open ruling in `.apex/ledger/<plan-slug>.md`, and surface the architectural conflict cleanly.
