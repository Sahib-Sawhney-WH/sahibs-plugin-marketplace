# Apex Spec & Verifiable Plan Templates

## 1. Tier 1 `TACTICAL` Inline Contract (In-Chat, 3 Lines)
```markdown
**Contract**
- **Goal**: <one sentence outcome>
- **Non-Goals / Anti-Goals**: <what stays untouched / what must not regress>
- **Proof**: `<exact test + runtime probe command>`
```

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

## 4. Core Types, State & Boundaries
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
**Global Constraints**:
- <Exact constraint 1>

## Review Focus (Top Failure Modes Pinned to Tasks)
1. <Empty/malformed boundary input> -> pinned in Task 1 test
2. <Concurrent/duplicate retry idempotency> -> pinned in Task 2 test
3. <Downstream timeout / partial failure rollback> -> pinned in Task 2 test

---

### Task 1: <Focused Deliverable>
- **Files**: Create `src/module/parser.py`, Test `tests/test_parser.py`
- **Entry-Point Boundary**: Public HTTP/CLI JSON payload (upstream router enforces UTF-8 & max body size)
- **Interfaces**:
  - Consumes: raw `dict[str, Any]` boundary payload
  - Produces: `parse_config(raw: dict[str, Any]) -> ValidatedConfig` (raises `ConfigError`)
- [ ] Write 1 parametrized behavioral test covering valid shape + Review Focus #1 (under Test Admission Gate)
- [ ] Verify RED: `pytest tests/test_parser.py -q` (fails on missing `parse_config`)
- [ ] Implement `parse_config` with narrow boundary types
- [ ] Verify GREEN: `pytest tests/test_parser.py -q`
```
