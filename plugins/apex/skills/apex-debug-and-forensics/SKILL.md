---
name: apex-debug-and-forensics
description: "Eliminates guess-and-patch thrashing on bugs, test failures, race conditions, and multi-domain breakages via 4-stage scientific root-cause forensics, parallel independent-domain triage, and a 3-strike architecture reset. Use on /apex:debug or unexpected failures."
---

# Systematic Root-Cause Debugging & Runtime Forensics

## The Iron Law
```text
NO PRODUCTION FIXES WITHOUT PROVEN ROOT CAUSE FIRST.
```
Belt-and-suspenders guards that *"might help"* are unverified hypotheses; they do **not** ship.

## Subagent Context Firewall (`apex:investigator`) & Binary Fix Delegation
- **Noisy-Log Context Firewall (`apex:investigator`)**: Whenever a bug emits verbose stack traces/test logs, spans unfamiliar modules, requires `git bisect`, or inspects CPU/heap/SQLite profiles, dispatch `Agent` (`subagent_type: "apex:investigator"`, `builder` role model from `.apex/models.json`; omit `model` if `"inherit"`) (`Read`/`Glob`/`Grep`/`Bash`, zero production writes) to run Phases 1-3 inside its own disposable context window and return a `<250`-word brief (`Root Cause file:line`, `Deterministic Repro`, `Refuted Hypotheses`, `Minimal Source Fix Shape`). Keep only `Surgical` bugs (`1-2` already-known files, `<30 LOC`, short error output) inline; once root cause is proven, any fix touching `>=3` files or `>=30 LOC` dispatches `apex:slice-builder` + `apex:spec-auditor`.
- **Parallel Triage When 3+ Unrelated Domains Fail**: When a test run exposes **3 or more independent failures** across unrelated subsystems/files (with no shared state or common root exception):
  1. Group failures by independent subsystem/file ownership in the orchestrator's task list.
  2. Dispatch one `apex:investigator` (to isolate root causes) or `apex:slice-builder` (`Execution Mode: parallel-wave`, running only its own target test) per independent domain concurrently.
  3. Once all domain workers return, verify zero file overlap and run the integrated suite gate in the orchestrator.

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
1. Write a focused behavioral test (or add 1 row to an existing parametrized table under the Test Admission Gate) reproducing the exact failure -> watch it **FAIL**.
2. Fix the bug **at the source** where bad state originated (not a downstream symptom null-check).
3. Verify the regression test **PASSES** and the project's tiered test gate stays green (`verify_evidence.py`).

---

## 3-Strike Anti-Thrashing Breaker
If **2 consecutive fix attempts** fail (or fix A breaks B):
- **STOP PATCHING IMMEDIATELY.** Two failed fixes sharing a premise mean **the premise itself is false** (`Attack the Premise`).
- Revert speculative edits, step back to question the data/ownership architecture from first principles, log the pivot in `.apex/decisions.tsv` if running on autopilot, and present evidence if all 3 approach pivots hit a dead end.

## References
- [references/root-cause-and-bisect.md](./references/root-cause-and-bisect.md) - Backward tracing, `git bisect run`, flaky race checks, live CPU/heap runtime forensics, and SQLite trace/heapsnapshot forensics
