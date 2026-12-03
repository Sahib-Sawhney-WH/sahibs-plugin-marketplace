---
name: apex-execute-and-tdd
description: "Executes implementation plans via compaction-proof ledgers, append-only decision trails (log_decision.py), file-scoped slice-builder subagents, pragmatic TDD, and provenance-safe opt-in worktrees. Use on /apex:execute or multi-step implementation."
---

# Subagent Plan Execution, Decision Trails & Pragmatic TDD

## 1. Compaction-Proof Ledger & Append-Only Decision Trail

Context compaction erases chat memory; git commits, `.apex/ledger/<plan-slug>.md`, and `.apex/decisions.tsv` survive forever:
1. Before Task 1 of any multi-task plan or `autopilot` run, create `.apex/ledger/<plan-slug>.md` recording `# Apex Ledger - Plan: <path>` and `BASE_SHA: <git rev-parse HEAD>`, and initialize `.apex/decisions.tsv`:
   ```bash
   python skills/apex-execute-and-tdd/scripts/log_decision.py --start "Exit Predicate: <exact checks>"
   ```
2. **Continuous Execution (`Rulings, Not Stalls`)**: Do **not** pause between tasks to ask *"Should I continue?"*. Resolve minor ambiguities against the Spec, log each ruling via [`./scripts/log_decision.py`](./scripts/log_decision.py), and keep moving. Stop **only** on the 4 Hard Gates (destructive/irreversible ops, security/credential exposure, unapproved shared push/deploy/merge, or 3-pivot dead-end).
3. **Opt-In Worktrees & Provenance-Safe Finish**:
   - Work in the current checkout by default so the user's IDE stays live. Create `.apex/worktrees/<branch>` only when `--worktree` is requested, running parallel `/apex:arena` arms, or isolating concurrent subagent writes.
   - Before closing a branch or removing a worktree, verify the full test suite on the target commit and inspect `git status --porcelain`: **never** run `git worktree remove --force` or delete uncommitted user files without explicit permission.

---

## 2. Scoped Subagent Dispatch & Parallelism Protocol ([references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md))

1. **Crisp Parallel Fan-Out Rule**:
   - Dispatch multiple `slice-builder` workers in parallel **only** when their `Files Owned` sets are strictly disjoint (or isolated in separate `.apex/worktrees/`), and run the integrated test suite once all waves join.
   - **Serialize** any tasks that touch shared files, shared schemas, or sequential producer/consumer contracts.
2. **Zero Session-History Dumps**: Pass `slice-builder` **only**: (a) 1-line project goal, (b) its single Task block (`Files`, `Consumes`, `Produces`, steps), (c) Global Constraints, and (d) structured return format.
3. **Forbid Worker-Spawned Reviewers & Never Pre-Judge**: `slice-builder` workers never spawn nested reviewers. Hand `spec-auditor` and `adversarial-judge` the exact `git diff <task_base>..<task_head>` without `"do not flag X"` coaching.

---

## 3. Pragmatic Behavioral TDD

- **Watch RED First**: Whenever a clean unit/component/integration test path exists, write the failing behavioral test **first** and run it to confirm it fails for the expected missing behavior (not a syntax error).
- **Test Behavior, Never Mocks**: Assert observable outputs and side effects; mocking the system under test and asserting `mock.toHaveBeenCalled()` proves nothing.
- **No Dogmatic Fake Tests**: When a tiny UI/config/infra tweak has no practical unit harness without hundreds of lines of brittle mock scaffolding, run and cite an executable CLI/HTTP/browser reproduction check on the real surface instead of writing tautological mock slop.
- **Full Suite Gate**: Before marking any task complete, run the **project's full test command** (not just your single new test file) so cross-module regressions are caught immediately.

## References
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) - Exact `slice-builder` dispatch brief, ledger format, and bounded 3-round fix loop
- [references/shipping-and-pr-babysit.md](./references/shipping-and-pr-babysit.md) - 4-option branch finish, `<40`-line PR briefing template, and `gh` PR babysitting (`/apex:ship`)
