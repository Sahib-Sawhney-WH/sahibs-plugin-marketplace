# Ledger Format, `slice-builder` Brief & Bounded Fix Loop

## 1. `.apex/ledger/<plan-slug>.md` Template
```markdown
# Apex Ledger — Plan: docs/apex/plans/2026-12-02-feature.md
Initial BASE_SHA: a1b2c3d

## Rulings
- Ruling: Use UTC ISO-8601 strings on wire — matches existing `orders.py:42` — low cost if changed.

## Task Log
- [x] Task 1: Token parser (`a1b2c3d..f4e5d6c`) — Spec PASS, Judge PASS (pytest: 18 passed)
- [ ] Task 2: Refresh middleware (in progress, base `f4e5d6c`)
```

---

## 2. `slice-builder` Dispatch Brief Template
```markdown
Goal: <1-sentence project goal>
Your Slice (Task <N>):
- Files Owned: <exact file paths — do NOT edit outside these files without reporting NEEDS_CONTEXT>
- Interfaces Consumed: <signatures>
- Interfaces Produced: <signatures>
- Global Constraints: <verbatim constraints>
- Required Steps & Proof Command: <steps + exact test command>

Rules:
1. Write failing behavioral test first -> verify RED -> implement minimal code -> verify GREEN on both target test and full suite.
2. Do NOT spawn subagents or reviewers; do NOT leave AI narration comments, placeholders, or swallowed exceptions.
3. Return: Status (DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED), files changed, exact test output summary, and any concerns.
```

---

## 3. Bounded 3-Round Fix Loop
When `spec-auditor` or `adversarial-judge` reports a `Critical` or `Important` defect:
- **Round 1–2**: Dispatch fix to `slice-builder` -> run scoped re-review on the new diff.
- **Round 3 (Escalation Cap)**: Escalate to high-reasoning `judge` tier. If still unresolved after Round 3, **halt loop**, record open ruling in ledger, and surface the architectural conflict cleanly.
