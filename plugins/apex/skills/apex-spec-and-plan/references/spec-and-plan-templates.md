# Apex Spec & Verifiable Plan Templates

## 1. Tier 1 `TACTICAL` Short Contract (In-Chat, 3 Lines + Execution Mode)
```markdown
**Short Contract**
- **Goal**: <one sentence outcome>
- **Non-Goals / Anti-Goals**: <what stays untouched / what must not regress>
- **Proof & Mode**: `<exact test + runtime probe command>` | `lean` (<reason, e.g. "2 tasks, ~90 LOC, no risky area">: I build it, then one `apex:spec-auditor` plan audit) or `subagent` (<reason, e.g. "3 tasks touching auth">: `<1 | N>` `apex:slice-builder` worker(s) + `apex:spec-auditor` per task)
```
*(In `collaborative` gear, append the Execution Mode handoff prompt below and wait for sign-off before dispatching.)*

---

## 2. Tier 2 `ARCHITECTURAL` Spec Template (`docs/apex/specs/YYYY-MM-DD-<slug>.md`)
```markdown
# <Feature / Change Title> - Design Spec

## 1. Intent & Why
<Problem being solved, who hits it, and observable end state.>

## 2. Goals, Non-Goals & Anti-Goals
- **Goals**: ...
- **Non-Goals**: ...
- **Anti-Goals** (failure even if tests pass): ...

## 3. Approaches Considered
| Option | Data Shape & Boundary | Pros | Cons / Cost |
| :--- | :--- | :--- | :--- |
| **A: Minimal Baseline** | ... | ... | ... |
| **B: Clean Domain Model (Chosen)** | ... | ... | ... |

## 4. Core Types, State & Boundaries (Pinned from `apex:scout` `file:line`)
<Exact types, state transitions, error contracts, and ownership rules.>

## 5. Explicit Builder Calls (Defaults Chosen)
- <Default 1 + rationale>
```

---

## 3. Verifiable Implementation Plan Template (`docs/apex/plans/YYYY-MM-DD-<slug>.md`)
```markdown
# <Feature Name> Implementation Plan

**Goal**: <One sentence>
**Spec**: `docs/apex/specs/YYYY-MM-DD-<slug>.md`

## Global Constraints
- <Workspace-wide constraint written once into `.apex/briefs/constraints.md`>

### [backend] Backend / Boundary Rules (Tasks 1-2)
- <Inlined by `task_brief.py` ONLY into Tasks 1-2 (and any task declaring `Constraint Tags: backend`)>

### [ui] Frontend Accessibility Rules (Task 3)
- <Inlined by `task_brief.py` ONLY into Task 3>

## Review Focus (Top Failure Modes Pinned to Tasks)
1. <Empty/malformed boundary input> -> pinned in Task 1 test
2. <Concurrent/duplicate retry idempotency> -> pinned in Task 2 test
3. <Downstream timeout / partial failure rollback> -> pinned in Task 2 test

---

### Task 1: <Focused Deliverable>
- **Files**: Create `src/module/parser.py`, Extend `src/module/registry.py`,
  and Test `tests/test_parser.py`
- **Constraint Tags**: `backend`
- **Entry-Point Boundary**: Public HTTP/CLI JSON payload (upstream router enforces UTF-8 & max body size at `src/http/router.py:48`)
- **Interfaces**:
  - Consumes: raw `dict[str, Any]` boundary payload (`src/http/router.py:52`)
  - Produces: `parse_config(raw: dict[str, Any]) -> ValidatedConfig` (raises `ConfigError`)
- [ ] Write 1 parametrized behavioral test covering valid shape + Review Focus #1 (under Test Admission Gate)
- [ ] Verify RED: `pytest tests/test_parser.py -q` (fails on missing `parse_config`)
- [ ] Implement `parse_config` with narrow boundary types
- [ ] Verify GREEN: `pytest tests/test_parser.py -q`
```

---

## 4. Approval & Execution Handoff Prompt (`adaptive` & `collaborative`)
```markdown
Plan validated (`validate_plan.py` PASS) at `docs/apex/plans/YYYY-MM-DD-<slug>.md`.

**Choose execution mode**:
1. **Subagent-driven (Recommended - loads `apex:execute`)** - Loads `apex:execute`, emits `.apex/briefs/{plan-context,constraints,task-*}.md` via `task_brief.py`, and dispatches every task to `apex:slice-builder` + `apex:spec-auditor`.
2. **Inline (`--inline`)** - Run tasks sequentially in this conversation.

*(Plain "approved" / "go ahead" defaults to **Option 1: Subagent-driven (`apex:execute`)** and records the choice in `.apex/ledger/<slug>.md`.)*
```
