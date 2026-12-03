---
name: apex-execute-and-tdd
description: "Executes implementation plans via compaction-proof ledgers, file-scoped slice-builder subagents, pragmatic Red-Green-Refactor TDD, continuous Rulings-Not-Stalls momentum, and opt-in git worktrees. Use on /apex:execute or multi-step implementation."
---

# Subagent Plan Execution, Compaction-Proof Ledgers & Pragmatic TDD

## 1. Compaction-Proof Ledger (`.apex/ledger/<plan-slug>.md`)

Context compaction erases chat memory; git commits and a disk ledger survive forever! Before starting Task 1 of any multi-task plan:
1. Create `.apex/ledger/<plan-slug>.md` (gitignored scratch) recording `# Apex Ledger — Plan: <path>` and `BASE_SHA: <git rev-parse HEAD>`.
2. **Continuous Execution (`Rulings, Not Stalls`)**: Do **not** pause between tasks to ask *"Should I continue?"*. Resolve minor plan ambiguities against the Spec, log `Ruling: <decision> — <why> — <cost if wrong>` in the ledger, and keep moving! Stop **only** for the 4 hard gates (destructive/irreversible, security boundary, shared push/deploy, or broken premise).
3. **Opt-In Worktrees**: Execute in the current checkout by default so the user's IDE stays live. Only create `.worktrees/<branch>` when `--worktree` is requested or running parallel `/apex:arena` arms.

---

## 2. Scoped Subagent Dispatch Protocol ([references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md))

1. **Zero Session-History Dumps**: Never paste accumulated chat history into a `slice-builder` prompt! Pass **only**: (a) 1-line project goal, (b) the single Task block (`Files`, `Consumes`, `Produces`, steps), (c) Global Constraints, and (d) report format.
2. **Forbid Worker-Spawned Reviewers**: `slice-builder` workers implement, run tests, and return `DONE` / `DONE_WITH_CONCERNS` / `NEEDS_CONTEXT` / `BLOCKED`—they **never** spawn nested reviewers (you coordinate review centrally!).
3. **Never Pre-Judge Reviewers**: Hand `spec-auditor` and `adversarial-judge` the exact `BASE..HEAD` diff (`git diff <task_base>..<task_head>`) and spec requirements. Never write `"do not flag X"` in a reviewer prompt!

---

## 3. Pragmatic Red-Green-Refactor TDD

- **Watch RED First**: Whenever a clean unit/component/integration test path exists, write the failing behavioral test **first** and run it to confirm it fails for the expected missing behavior (not a syntax typo!).
- **Test Behavior, Never Mocks**: Assert observable outputs and side effects; a test that mocks the system under test and asserts `mock.toHaveBeenCalled()` proves nothing.
- **No Dogmatic Bad Tests**: When a tiny UI/infra tweak has no practical unit harness without 300 lines of brittle mock scaffolding, prefer an executable CLI/HTTP/browser reproduction script over a fake mock test—and state the exact check run.
- **Full Suite Gate**: Before marking any task complete, run the **project's full test command** (not just your single new test file!) so cross-module regressions are caught immediately.

## References
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) — Exact `slice-builder` dispatch brief, ledger format, and bounded 3-round fix loop
