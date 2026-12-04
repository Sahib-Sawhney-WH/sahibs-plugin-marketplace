---
name: apex-verify-and-prove
description: "Enforces hard runtime evidence before completion (verify_evidence.py), rejects vacuous 0-test runs, vets performance claims with the 7-Question Benchmark Checklist, and maps statechart failure invariants (/apex:statechart). Use on /apex:prove or before completion."
---

# Deep Runtime Verification, Benchmark Vetting & Statechart Proof Gates

## 1. The Iron Law of Completion
```text
NO COMPLETION CLAIMS WITHOUT FRESH, NON-VACUOUS RUNTIME EVIDENCE IN THIS TURN.
```
Never say *"should work"*, *"looks good"*, or trust a previous run or a subagent's unverified claim. Run [`./scripts/verify_evidence.py`](./scripts/verify_evidence.py) (or execute the full commands directly and inspect exit code + test counts):

```bash
python "${CLAUDE_SKILL_DIR}/scripts/verify_evidence.py" --ship --cmd "pytest -q" --cmd "python app.py --healthcheck"
```

### What Counts vs What Fails
| Claim | Required Proof | Rejected as Insufficient |
| :--- | :--- | :--- |
| "Tests pass" | Fresh exit `0` with `N > 0` tests executed (`EVD-001` blocks `collected 0 items`; `EVD-002` blocks `--ship --tier affected` when no CI test workflow exists) | Linter/typecheck only, or mock-only assertions |
| "Bug fixed" | Original reproduction fails before fix AND passes after fix + suite gate green (full suite by default; `--tier affected` only when a real selector + CI full-suite workflow exist) | "Changed the line, looks right" |
| "Faster / optimized" | Passes all 7 checks in [references/benchmark-checklist.md](./references/benchmark-checklist.md) | Single noisy run, untuned baseline, or unawaited async work |
| "Service / UI works" | Driven on the matching surface (HTTP response, CLI stdout, DB row count, DOM state) | Unit test calling internal helper only |
| "Subagent finished" | Coordinator inspected `git diff` + test output receipt | Subagent self-reported `"Done"` |

---

## 2. Statechart & Failure-Invariant Verification (`/apex:statechart`)

Whenever code manages stateful lifecycles (auth flows, retries, leases, queues, UI wizards, distributed workflows):
1. Extract explicit **States**, **Events**, **Guards (`[when ...]`)**, and **Terminal States** into a Mermaid `stateDiagram-v2` chart (using operator-readable state labels).
2. Check 4 formal invariant classes against the transition table:
   - **Deadlock / Stranded States**: Can every non-terminal state reach a terminal state if an external callback times out or fails?
   - **Duplicate / Out-of-Order Events**: What happens when the same event/webhook arrives twice?
   - **Partial Failure**: If step 2 of 3 throws, is state rolled back or left corrupted?
   - **Illegal State Reachability**: Can a race put two parallel regions into a mutually exclusive combination?
3. Replay every discovered bug path as an executable test against the real code.

---

## 3. Performance Proof Gate ([references/benchmark-checklist.md](./references/benchmark-checklist.md))

Before claiming any latency, throughput, memory, or token-cost improvement, walk all **7 Benchmark Sanity Questions**: name the physical/system limiter, confirm equal baseline tuning, check Amdahl/hardware arithmetic, verify zero silent errors masquerading as fast runs, run `>=5` alternating `A/B/A/B` trials (reporting median + min/max range), report end-to-end wall-clock share, and confirm lazy/async work actually executed inside the timer.

---

## 4. Project Verification Harness (`Launch -> Doctor -> Drive -> Evidence -> Cleanup`)

When a repository lacks a repeatable way to prove end-to-end app behavior, interview the **repo** (not the user) and create `.apex/verify-app.md` with 5 executable sections ([references/statechart-and-control-harnesses.md](./references/statechart-and-control-harnesses.md)).

## References
- [references/benchmark-checklist.md](./references/benchmark-checklist.md) - 7-Question Benchmark Sanity Checklist for performance claims
- [references/statechart-and-control-harnesses.md](./references/statechart-and-control-harnesses.md) - Mermaid statechart invariant recipe, TLA+/Lean formal check patterns, and `Launch/Doctor/Drive/Evidence/Cleanup` harness template
