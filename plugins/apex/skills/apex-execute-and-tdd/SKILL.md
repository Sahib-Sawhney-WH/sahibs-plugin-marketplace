---
name: apex-execute-and-tdd
description: "Executes implementation plans via compaction-proof ledgers, append-only decision trails (log_decision.py), file-scoped slice-builder subagents, pragmatic TDD, and provenance-safe opt-in worktrees. Use on /apex:execute or multi-step implementation."
---

# Subagent Plan Execution, Decision Trails & Pragmatic TDD

## 1. Compaction-Proof Ledger & Append-Only Decision Trail

Context compaction erases chat memory; git commits, `.apex/ledger/<plan-slug>.md`, and `.apex/decisions.tsv` survive forever:
1. Before Task 1 of any multi-task plan or `autopilot` run, create `.apex/ledger/<plan-slug>.md` recording `# Apex Ledger - Plan: <path>` and `BASE_SHA: <git rev-parse HEAD>`, and initialize `.apex/decisions.tsv`:
   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/log_decision.py" --start "Exit Predicate: <exact checks>"
   ```
2. **Continuous Execution (`Rulings, Not Stalls`)**: Do **not** pause between tasks to ask *"Should I continue?"*. Resolve minor ambiguities against the Spec, log each ruling via [`./scripts/log_decision.py`](./scripts/log_decision.py), and keep moving. Stop **only** on the 4 Hard Gates (destructive/irreversible ops, security/credential exposure, unapproved shared push/deploy/merge, or 3-pivot dead-end).
3. **Opt-In Worktrees & Provenance-Safe Finish**:
   - Work in the current checkout by default so the user's IDE stays live. Create `.apex/worktrees/<branch>` only when `--worktree` is requested, running parallel `/apex:arena` arms, or isolating concurrent subagent writes.
   - Before closing a branch or removing a worktree, verify the tiered test gate on the target commit and inspect `git status --porcelain`: **never** run `git worktree remove --force` or delete uncommitted user files without explicit permission.

---

## 2. Thin-Orchestrator Dispatch & Zero-Drift Briefs ([references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md))

1. **Briefs + Ledgers Prevent Telephone-Game Drift**:
   - The orchestrator owns the task checklist, `.apex/ledger/<plan-slug>.md`, `.apex/decisions.tsv`, and exact `Consumes` / `Produces` interface contracts. Because every `slice-builder` receives those exact signatures verbatim in its brief, workers stay 100% aligned while absorbing raw file reads, compiler iterations, and verbose test logs inside their own disposable context windows.
2. **Crisp Parallel Fan-Out Rule**:
   - Dispatch multiple `slice-builder` workers in parallel **only** when their `Files Owned` sets are strictly disjoint (or isolated in separate `.apex/worktrees/`), and run the integrated test gate once all waves join.
   - **Serialize** any tasks that touch shared files, shared schemas, or sequential producer/consumer contracts.
3. **Zero Session-History Dumps & 5-Line Receipts**: Pass `slice-builder` **only**: (a) 1-line project goal, (b) its single Task block (`Files Owned`, `Consumes`, `Produces`, `Boundary & Test Admission Rules`, steps), (c) Global Constraints, and (d) compact `<200`-word receipt format.
4. **Forbid Worker-Spawned Reviewers & Never Pre-Judge**: `slice-builder` workers never spawn nested reviewers. Hand `spec-auditor` and `adversarial-judge` the exact `git diff <task_base>..<task_head>` + entry-point boundary without `"do not flag X"` coaching.

---

## 3. Pragmatic Behavioral TDD, Lean Test Admission & Tiered Gates

- **Watch RED First**: Whenever a clean unit/component/integration test path exists, write the failing behavioral test **first** and confirm it fails for the expected missing behavior. When testing would only assert against mocks for a tiny UI/config surface, run and cite a real CLI/HTTP/browser reproduction check instead.
- **Test Admission Gate (Zero Test-Suite Bloat)**:
  - Every newly committed test must pin either a **real recorded runtime/wire shape** or a **reachable safety/state invariant**, consolidated into **one parametrized/table-driven test per behavior**.
  - **Ban 4 Zero-Value Test Classes**: (1) guarantees already enforced by language semantics, static types, or boundary schemas, (2) mock `return X -> assert X` tautologies, (3) interior unit tests for malformed inputs the outer boundary parser already refuses, and (4) `2^N` Cartesian boolean flag grids.
  - **No Review-Loop Test Compounding**: Ephemeral review repros do **not** auto-graduate into committed test functions on every review round; prefer tightening a type/boundary or adding 1 row to an existing parametrized table.
- **Tiered Suite Gate**:
  - **Fast Suites (`<60s`)**: Run the project's full test command before marking any task complete (using summary flags like `-q --tb=short` when run in the orchestrator).
  - **Large Suites (`>=60s` or `10k+` tests)**: Inner slice and PR gates run **affected tests** covering changed modules **plus** three untracked buckets: (a) `tests/infra`, (b) tests scanning source files as text/AST, and (c) tests referencing modified fixtures, schemas, or golden files. Reserve the full suite (across duration-balanced shards) for merge queues, nightly runs, and release gates.

## References
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) - Exact `slice-builder` dispatch brief, ledger format, and bounded 3-round fix loop
- [references/shipping-and-pr-babysit.md](./references/shipping-and-pr-babysit.md) - 4-option branch finish, `<40`-line PR briefing template, and `gh` PR babysitting (`/apex:ship`)
