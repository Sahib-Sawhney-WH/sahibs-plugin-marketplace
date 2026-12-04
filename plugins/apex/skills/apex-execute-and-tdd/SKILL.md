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
3. **Opt-In `.apex/worktrees/` Anchored to `HEAD` & Provenance-Safe Finish**:
   - Work in the current checkout by default so the user's IDE stays live. When `--worktree` is requested, running parallel `/apex:arena` arms, or isolating overlapping writes, create `.apex/worktrees/<branch>` explicitly from `HEAD` (`git worktree add -b <branch> .apex/worktrees/<branch> HEAD`) - **never** rely on built-in `isolation: worktree` defaults, which branch from the repository's default branch instead of the parent's `HEAD`.
   - Before closing a branch or removing a worktree, verify the ship test gate (`verify_evidence.py --ship`) on the target commit and inspect `git status --porcelain`: **never** run `git worktree remove --force` or delete uncommitted user files without explicit permission.

---

## 2. Thin-Orchestrator Dispatch, Verbatim Contract Locking & Parallel Joins ([references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md))

1. **Read Exact Boundary Lines Before Locking Briefs**:
   - When `scout` returns candidate entry points and verbatim signatures (`file:line`), **read those exact `file:line` signature spans directly** in the orchestrator before locking `Consumes` / `Produces` in `.apex/ledger/<plan-slug>.md` and `slice-builder` briefs so contracts are never locked from a paraphrase.
2. **Parallel-Wave Test Isolation (Zero Cross-Worker Races)**:
   - Dispatch multiple `slice-builder` workers in parallel **only** when their `Files Owned` sets are strictly disjoint (or isolated in separate `.apex/worktrees/`).
   - **In a shared-checkout parallel wave (`Execution Mode: parallel-wave`)**: Each `slice-builder` runs **only its own slice's target test(s)** so workers never trip over sibling builders' half-written edits; the **orchestrator runs the integrated suite gate once all workers in the wave join**.
   - **Serialize** any tasks that touch shared files, shared schemas, or sequential producer/consumer contracts (`Execution Mode: serial`).
3. **Zero Session-History Dumps & `<200`-Word Receipts**: Pass `slice-builder` **only**: (a) 1-line project goal, (b) its single Task block (`Execution Mode`, `Files Owned`, `Consumes`, `Produces`, `Entry-Point Boundary`, steps), (c) Global Constraints, and (d) `<200`-word receipt format.
4. **Risk-Proportional Review**: `slice-builder` workers never spawn nested reviewers. Run `spec-auditor` against `git diff <task_base>..<task_head>`, and invoke Opus `adversarial-judge` on high-risk slices (concurrency, auth/security, statecharts, data migrations, public APIs) and final `ARCHITECTURAL` gates rather than burning 5 cold starts on trivial slices.

---

## 3. Pragmatic Behavioral TDD, Lean Test Admission & Safe Tiered Gates

- **Watch RED First**: Whenever a clean unit/component/integration test path exists, write the failing behavioral test **first** and confirm it fails for the expected missing behavior. When testing would only assert against mocks for a tiny UI/config surface, run and cite a real CLI/HTTP/browser reproduction check instead.
- **Test Admission Gate (Zero Test-Suite Bloat)**:
  - Every newly committed test must pin either a **real recorded runtime/wire shape** or a **reachable safety/state invariant**, consolidated into **one parametrized/table-driven test per behavior**.
  - **Ban 4 Zero-Value Test Classes**: (1) guarantees already enforced by language semantics, static types, or boundary schemas, (2) mock `return X -> assert X` tautologies, (3) interior unit tests for malformed inputs the outer boundary parser already refuses, and (4) `2^N` Cartesian boolean flag grids.
  - **No Review-Loop Test Compounding**: Ephemeral review repros do **not** auto-graduate into committed test functions on every review round; prefer tightening a type/boundary or adding 1 row to an existing parametrized table.
- **Safe Tiered Suite Gate (`verify_evidence.py`)**:
  - **Default / Fast Suites (`<60s`) or No Affected Selector**: Run the project's full test command.
  - **Large Suites (`>=60s`) with a Real Affected-Test Selector**: Inner serial slices may run affected tests covering changed modules **plus** three untracked buckets (`tests/infra`, source-text/AST scanners, and touched fixtures/schemas/goldens). At `/apex:ship` / branch finish, **run the full suite** unless an automated CI full-suite workflow is verified in the repo (`verify_evidence.py --ship --tier affected`).

## References
- [references/ledger-and-subagent-protocol.md](./references/ledger-and-subagent-protocol.md) - Exact `slice-builder` dispatch brief, ledger format, and bounded 3-round fix loop
- [references/shipping-and-pr-babysit.md](./references/shipping-and-pr-babysit.md) - 4-option branch finish, `<40`-line PR briefing template, and `gh` PR babysitting (`/apex:ship`)
