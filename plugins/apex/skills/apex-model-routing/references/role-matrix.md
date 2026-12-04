# Task-to-Model Routing & Escalation Matrix

## 1. Granular Task Routing

| Engineering Subtask | Recommended Role | Reasoning Effort | Why |
| :--- | :--- | :--- | :--- |
| Repo map (`>3` unfamiliar files), call-graph trace (`/apex:how`), git blame archaeology (`/apex:why`) | `scout` | `low` | Read-only distillation; keeps 50K tokens of raw file reads out of the coordinator context. |
| 1-file mechanical rename or verbatim spec transcription | `scout` / fast `builder` | `low` | Fully specified; zero design ambiguity. |
| Multi-file feature slice, noisy bug forensics/bisect, Red-Green-Refactor TDD, hillclimb iterations | `builder` (`slice-builder`) | `medium`-`high` | Absorbs compiler/test/stack-trace churn in a disposable window and returns a 5-line receipt. |
| Anti-slop pass, diff test-bloat pruning & `MUST KILL` cleanup (`>=3` files or `>=80` LOC, `/apex:unslop`) | `builder` (`deslopper`) | `medium` | Scoped subtraction against pinned tiered test gates. |
| Spec gap & Lean Test Admission audit (`spec-auditor`) | `judge` (or mid-high `builder` on small diffs) | `high` | Checks 1:1 requirement coverage and blocks zero-value test bloat (`SPEC_FAIL`). |
| Contested architecture, entry-point-reachable `/apex:interrogate`, `/apex:arena` | `judge` (`adversarial-judge`) | `high` / `xhigh` | Demands deep multi-hop state & reachability reasoning. |

---

## 2. Fix-Loop Escalation & Anti-Test-Compounding Rule
- **Rounds 1-2**: Dispatch `builder` with the verified, entry-point-reachable finding. Fix at the highest structural level (`type/boundary > 1 row in existing parametrized table > narrow new test`) rather than adding a standalone test function per review round.
- **Round 3 (Breaker)**: Escalate one full model tier to `judge` (`opus` / `pro` / `xhigh`). If Round 3 still fails to converge, **stop looping** - the plan/interface boundary is structurally flawed; adjudicate from first principles!
