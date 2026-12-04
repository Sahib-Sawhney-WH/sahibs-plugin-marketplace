# Task-to-Model Routing & Escalation Matrix

## 1. Granular Task Routing

| Engineering Subtask | Recommended Role | Reasoning Effort | Why |
| :--- | :--- | :--- | :--- |
| Unfamiliar repo map, call-graph trace (`/apex:how`), git blame archaeology (`/apex:why`) | `scout` | `low` | Read-only `<400`-word distillation quoting verbatim `file:line` signatures; keeps 50K tokens of raw reads out of main context. |
| Noisy failure logs, `git bisect`, multi-hypothesis repro, CPU/heap/SQLite profile queries (`/apex:debug`) | `builder` (`investigator`) | `medium` | Read+Bash forensics without production writes; keeps 500-line stack traces and dead ends out of main context (`<250` words). |
| Multi-file feature slice, Red-Green-Refactor TDD, hillclimb iterations | `builder` (`slice-builder`) | `medium`-`high` | Absorbs compiler/test churn in a disposable window (target tests only in `parallel-wave`) and returns a `<200`-word receipt. |
| Anti-slop pass, diff test-bloat pruning & `MUST KILL` cleanup (`>=80` LOC, `/apex:unslop`) | `builder` (`deslopper`) | `medium` | Scoped subtraction via `lean_diff_check.py` against pinned suite gates. |
| Spec gap & Lean Test Admission audit (`spec-auditor`) | `judge` (or `builder` on routine Tactical diffs) | `high` | Checks 1:1 requirement coverage and blocks zero-value test bloat (`SPEC_FAIL`). |
| High-risk surfaces (concurrency, auth/security, statecharts, migrations, public APIs), `/apex:interrogate`, `/apex:arena` | `judge` (`adversarial-judge`) | `high` / `xhigh` | Demands deep multi-hop state, security defense-in-depth, and reachability reasoning without wasting Opus cold starts on trivial edits. |

---

## 2. Fix-Loop Escalation & Anti-Test-Compounding Rule
- **Rounds 1-2**: Dispatch `builder` with the verified, entry-point-reachable finding. Fix at the highest structural level (`type/boundary > 1 row in existing parametrized table > narrow new test`) rather than adding a standalone test function per review round.
- **Round 3 (Breaker)**: Escalate one full model tier to `judge` (`opus` / `pro` / `xhigh`). If Round 3 still fails to converge, **stop looping** - the plan/interface boundary is structurally flawed; adjudicate from first principles!
