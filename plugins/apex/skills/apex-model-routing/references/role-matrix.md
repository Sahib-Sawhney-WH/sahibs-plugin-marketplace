# Task-to-Model Routing & Escalation Matrix

## 1. Granular Task Routing

| Engineering Subtask | `subagent_type` & Role | Reasoning Effort | Why |
| :--- | :--- | :--- | :--- |
| Unfamiliar repo map, call-graph trace (`/apex:how`), git blame archaeology (`/apex:why`), plan-time signature pinning | `apex:scout` (`scout`) | `low` | Read-only `<400`-word distillation quoting verbatim `file:line` signatures; keeps 50K tokens of raw reads out of main context. |
| Noisy failure logs, `git bisect`, multi-hypothesis repro, CPU/heap/SQLite profile queries (`/apex:debug`) | `apex:investigator` (`builder`) | `medium` | Read+Bash forensics without production writes; keeps 500-line stack traces and dead ends out of main context (`<250` words). |
| Each task in `subagent` mode (`task_brief.py`: long, parallel, risky, or `Architectural` plans), Red-Green-Refactor TDD, hillclimb iterations | `apex:slice-builder` (`builder`) | `medium`-`high` | Absorbs file edits and compiler/test churn in a fresh window (target tests only in `parallel-wave`) and returns a `<200`-word receipt. |
| Anti-slop pass, diff test-bloat pruning & `MUST KILL` cleanup (`>=80` LOC, `/apex:unslop`) | `apex:deslopper` (`builder`) | `medium` | Scoped subtraction via `lean_diff_check.py` against pinned suite gates. |
| Per-task Stage-1 Spec & Lean Test Admission audit (runs after each task in `subagent` mode and once per `lean` plan) | `apex:spec-auditor` (`judge`) | `high` | Checks 1:1 requirement coverage against `.apex/briefs/task-<N>.md` and blocks zero-value test bloat (`SPEC_FAIL`) before drift compounds. |
| Cold spec stress-test (`/apex:spec`, `autopilot` Step 2) | `apex:spec-challenger` (`judge`) | `high` | Surfaces missing boundary invariants and failure inputs before implementation starts. |
| High-risk surfaces (concurrency, auth/security, statecharts, migrations, public APIs), final `Architectural` gates, `/apex:interrogate`, `/apex:arena` | `apex:adversarial-judge` (`judge`) | `high` / `xhigh` | Deep multi-hop state, security defense-in-depth, and reachability-classified safety review. |

---

## 2. Fix-Loop Escalation & Anti-Test-Compounding Rule
- **Rounds 1-2**: Dispatch `apex:slice-builder` with the verified, entry-point-reachable finding, then re-run `apex:spec-auditor` on the new diff. Fix at the highest structural level (`type/boundary > 1 row in existing parametrized table > narrow new test`) rather than adding a standalone test function per review round.
- **Round 3 (Breaker)**: Escalate `apex:slice-builder` one full model tier to `judge` (`opus` / `pro` / `xhigh`). If Round 3 still fails to converge, **stop looping** - the plan/interface boundary is structurally flawed; adjudicate from first principles!
