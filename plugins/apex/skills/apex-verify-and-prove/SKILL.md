---
name: apex-verify-and-prove
description: "Enforces hard runtime evidence before completion (verify_evidence.py), rejects vacuous 0-test runs, maps statechart invariants and deadlock/failure paths (/apex:statechart), and builds reusable app verification harnesses. Use on /apex:prove or before declaring any task done."
---

# Deep Runtime Verification, Statechart Invariants & Proof Gates

## 1. The Iron Law of Completion
```text
NO COMPLETION CLAIMS WITHOUT FRESH, NON-VACUOUS RUNTIME EVIDENCE IN THIS TURN.
```
Never say *"should work"*, *"looks good"*, or trust a previous run or a subagent's unverified claim. Run [`./scripts/verify_evidence.py`](./scripts/verify_evidence.py) (or execute the full commands directly and inspect exit code + test counts):

```bash
python skills/apex-verify-and-prove/scripts/verify_evidence.py --cmd "pytest -q" --cmd "python app.py --healthcheck"
```

### What Counts vs What Fails
| Claim | Required Proof | Rejected as Insufficient |
| :--- | :--- | :--- |
| "Tests pass" | Fresh exit `0` with `N > 0` tests executed (`EVD-001` blocks `collected 0 items`!) | Linter/typecheck only, or mock-only assertions |
| "Bug fixed" | Original reproduction fails before fix AND passes after fix + full suite green | "Changed the line, looks right" |
| "Service / UI works" | Driven on the matching surface (HTTP response, CLI stdout, DB row count, DOM state) | Unit test calling internal helper only |
| "Subagent finished" | Coordinator inspected `git diff` + test output receipt | Subagent self-reported `"Done!"` |

---

## 2. Statechart & Failure-Invariant Verification (`/apex:statechart`)

Whenever code manages stateful lifecycles (auth flows, retries, leases, queues, UI wizards, distributed workflows):
1. Extract explicit **States**, **Events**, **Guards (`[when ...]`)**, and **Terminal States** into a Mermaid `stateDiagram-v2` chart (using operator-readable state labels).
2. Check 4 formal invariant classes against the transition table:
   - **Deadlock / Stranded States**: Can every non-terminal state reach a terminal state if an external callback times out or fails?
   - **Duplicate / Out-of-Order Events**: What happens when the same event/webhook arrives twice?
   - **Partial Failure**: If step 2 of 3 throws, is state rolled back or left corrupted?
   - **Illegal State Reachability**: Can a race put two parallel regions into a mutually exclusive combination?
3. Replay every discovered bug path as an executable test against the real code!

---

## 3. Project Verification Harness (`Launch -> Doctor -> Drive -> Evidence -> Cleanup`)

When a repository lacks a repeatable way to prove end-to-end app behavior, interview the **repo** (not the user) and create `.apex/verify-app.md` with 5 executable sections ([references/statechart-and-control-harnesses.md](./references/statechart-and-control-harnesses.md)).

## References
- [references/statechart-and-control-harnesses.md](./references/statechart-and-control-harnesses.md) — Mermaid statechart invariant recipe, TLA+/Lean formal check patterns, and `Launch/Doctor/Drive/Evidence/Cleanup` harness template
