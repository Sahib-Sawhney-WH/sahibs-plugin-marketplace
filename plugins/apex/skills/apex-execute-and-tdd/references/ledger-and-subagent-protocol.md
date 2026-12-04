# Ledger Format, `slice-builder` Brief & Bounded Fix Loop

## 1. `.apex/ledger/<plan-slug>.md` Template
```markdown
# Apex Ledger - Plan: docs/apex/plans/2026-12-02-feature.md
Initial BASE_SHA: a1b2c3d

## Rulings
- Ruling: Use UTC ISO-8601 strings on wire - matches existing `orders.py:42` - low cost if changed.

## Task Log
- [x] Task 1: Token parser (`a1b2c3d..f4e5d6c`) - Spec PASS, Judge PASS (pytest: 18 passed)
- [ ] Task 2: Refresh middleware (in progress, base `f4e5d6c`)
```

---

## 2. `slice-builder` Dispatch Brief Template
```markdown
Goal: <1-sentence project goal>
Your Slice (Task <N>):
- Execution Mode: <serial | parallel-wave (if parallel-wave in shared checkout, run ONLY your target test; orchestrator runs suite gate at join)>
- Files Owned: <exact file paths - do NOT edit outside these files without reporting NEEDS_CONTEXT>
- Interfaces Consumed: <exact types/signatures verified from file:line>
- Interfaces Produced: <exact types/signatures verified from file:line>
- Entry-Point Boundary: <what public parser/schema already validates upstream>
- Global Constraints: <verbatim constraints>
- Required Steps & Proof Command: <steps + exact target test & (if serial) suite command>

Rules:
1. Write failing behavioral test first -> verify RED -> implement minimal code -> verify GREEN (target test only during parallel-wave; target + suite gate during serial).
2. Test Admission: Pin ONLY real recorded runtime shapes or reachable safety invariants (1 parametrized/table test per behavior; zero mock tautologies, zero type/schema-guaranteed tests, zero boundary-rejected interior tests, zero 2^N flag grids).
3. Do NOT spawn subagents or reviewers; do NOT leave AI narration comments, placeholders, module-global repo-walk AST caches, or swallowed exceptions.
4. Absorb verbose logs inside your own context; return a <200-word receipt: Status (DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED), files + +/- LOC, exact test command + pass count, and any concerns.
```

---

## 3. Bounded 3-Round Fix Loop (Zero Test Compounding)
When `spec-auditor` or `adversarial-judge` reports a `Critical` or `Important` blocking defect (entry-point reachable, public helper, or security/data-loss):
- **Round 1-2**: Dispatch fix to `slice-builder` -> run scoped re-review on the new diff. Fix at the highest structural level (`type/boundary > 1 added row in existing parametrized table > new test`); delete ephemeral review repro scripts instead of committing one new test function per review nit!
- **Round 3 (Escalation Cap)**: Escalate to high-reasoning `judge` tier. If still unresolved after Round 3, **halt loop**, record open ruling in ledger, and surface the architectural conflict cleanly.
