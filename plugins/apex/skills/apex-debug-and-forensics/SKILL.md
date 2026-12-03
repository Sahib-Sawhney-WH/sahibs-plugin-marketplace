---
name: apex-debug-and-forensics
description: "Eliminates guess-and-patch thrashing on bugs, test failures, race conditions, and production incidents via 4-stage scientific root-cause forensics, boundary instrumentation, binary-search hypothesis splits, and a 3-strike architecture reset. Use on /apex:debug or any unexpected failure."
---

# Systematic Root-Cause Debugging & Runtime Forensics

## The Iron Law
```text
NO PRODUCTION FIXES WITHOUT PROVEN ROOT CAUSE FIRST.
```
Belt-and-suspenders guards that *"might help"* are unverified hypotheses—they do **not** ship!

## The 4 Mandatory Phases

### Phase 1: Reproduce & Instrument Boundaries
1. **Read the Complete Error / Trace**: Exact exception type, error code, stack frames, and line numbers.
2. **Reproduce Deterministically**: Trigger the failure on the matching surface yourself. If intermittent/flaky, tighten concurrency/inputs or replace `sleep()` with deterministic condition synchronization until reproducible.
3. **Check Recent Delta**: Inspect `git diff`, `git log -n 10`, dependency/env/config drift (`/apex:why`).
4. **Multi-Layer Boundary Instrumentation**: In multi-component pipelines (`Client -> API -> Worker -> DB`), log what enters and exits each boundary on **one diagnostic run** to pinpoint the exact failing hop before reading 20 files.

### Phase 2: Binary-Search & Pattern Diff
1. Compare the failing path line-by-line against a working sibling path in the same codebase.
2. List candidate hypotheses and design **one split check** that eliminates half the remaining search space using runtime evidence. Revert diagnostic probes that refuted a hypothesis.

### Phase 3: Single-Variable Hypothesis Test (`Attack the Premise`)
1. Write down explicitly: *"Root cause is `<X>` at `<file:line>` because `<evidence>`."*
2. Test **one** variable at a time. Never bundle 3 speculative tweaks into one run.

### Phase 4: Fail-First Regression Test & Minimal Source Fix
1. Write a focused test reproducing the exact failure -> watch it **FAIL**.
2. Fix the bug **at the source** where bad state originated (not a downstream symptom null-check!).
3. Verify the regression test **PASSES** and the full suite stays green (`verify_evidence.py`).

---

## 3-Strike Anti-Thrashing Breaker
If **2 consecutive fix attempts** fail (or fix A breaks B):
- **STOP PATCHING IMMEDIATELY.** Two failed fixes sharing a premise mean **the premise itself is false** (`Attack the Premise`).
- Revert speculative edits, step back to question the data/ownership architecture from first principles, and present the evidence before attempting Fix #3.

## References
- [references/root-cause-and-bisect.md](./references/root-cause-and-bisect.md) — Backward data-flow tracing, `git bisect run`, and flaky/race condition forensics
