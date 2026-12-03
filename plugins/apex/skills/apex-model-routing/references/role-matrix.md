# Task-to-Model Routing & Escalation Matrix

## 1. Granular Task Routing

| Engineering Subtask | Recommended Role | Reasoning Effort | Why |
| :--- | :--- | :--- | :--- |
| Repo map, call-graph trace (`/apex:how`), git blame archaeology (`/apex:why`) | `scout` | `low` | Read-only distillation; keeps 50K tokens of raw file reads out of the coordinator context. |
| 1-file mechanical rename or verbatim spec transcription | `scout` / fast `builder` | `low` | Fully specified; zero design ambiguity. |
| Multi-file feature slice, Red-Green-Refactor TDD, characterization tests | `builder` | `medium`–`high` | Mid-to-high coding model finishes in 3–5 clean turns instead of 15 thrashing turns. |
| Anti-slop pass & `MUST KILL` comment/workaround cleanup (`/apex:unslop`) | `builder` (`deslopper`) | `medium` | Scoped refactoring against pinned tests. |
| Spec gap audit (`spec-auditor`) | `judge` (or mid-high `builder` on small diffs) | `high` | Checks 1:1 requirement coverage without rubber-stamping. |
| Contested architecture, concurrency/security review, `/apex:interrogate`, `/apex:arena` | `judge` | `high` / `xhigh` | Demands deep multi-hop state reasoning. |

---

## 2. Fix-Loop Escalation Rule
- **Rounds 1–2**: Resume or dispatch `builder` with the exact reviewer finding and failing command.
- **Round 3 (Breaker)**: Escalate one full model tier to `judge` (`opus` / `pro` / `xhigh`). If Round 3 still fails to converge, **stop looping** - the plan/interface boundary is structurally flawed; adjudicate from first principles!
