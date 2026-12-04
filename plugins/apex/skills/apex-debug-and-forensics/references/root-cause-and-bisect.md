# Backward Tracing, `git bisect`, Race Forensics & CPU/Heap/Trace Profiling

## 1. Backward Call-Stack Tracing (Fix at Source, Not Symptom)
When an error explodes deep inside a helper (`TypeError: NoneType` at Layer 4):
1. Do **not** slap `if x is None: return` at Layer 4 unless `None` is a documented valid domain state.
2. Walk upward (`Layer 4 <- Layer 3 <- Layer 2 <- Boundary Layer 1`) to find the exact boundary where an unvalidated input, swallowed error, or uninitialized field introduced the illegal value, and enforce the invariant there (`P-05 Parse, Don't Validate`).

---

## 2. Automated Regression Hunting (`git bisect run`)
When a behavior worked previously and broke across recent history:
```bash
git bisect start HEAD <known-good-sha>
git bisect run pytest tests/test_repro.py -q
git bisect reset
```
Finds the exact offending commit in `O(log N)` steps with zero guesswork.

---

## 3. Flaky Test & Concurrency Forensics
- **Never mask flakes with `sleep(2)` or `retry=3`**.
- Look for shared module-level state, unsorted `set`/`dict` iteration order (`PYTHONHASHSEED`), wall-clock boundaries, port/tempdir collisions across parallel workers, or missing `await` / transaction isolation.

---

## 4. Live Runtime Forensics (`runtime-forensics`)
When diagnosing a live symptom (idle CPU spin, memory growth, event-loop stall, UI glitch), instrument the running process rather than guessing from source:
1. **Capture on the Matching Surface**: Collect a real CPU profile, heap snapshot, flamegraph, or Chrome DevTools Protocol (CDP) trace from the live target.
2. **Parse Large Captures in `apex:investigator`**: Never dump multi-megabyte profiles into the main thread (`P-08 Binary Subagent Delegation & Plan-Time Signature Pinning`); dispatch `apex:investigator` (`subagent_type: "apex:investigator"`) to reduce the capture to the hot function, GC retainer chain, or runaway timer.
3. **Confirm Mechanism Live**: Prove the hypothesis via targeted runtime instrumentation before writing a source patch, then map back to the exact `file:symbol:line` that allocates or schedules the work.

---

## 5. Captured Trace & Heap Dump Forensics (`trace-forensics`)
When handed an existing profiling artifact (`.cpuprofile`, `.heapsnapshot`, `.json.gz` trace, `pprof`, spindump):
1. **Load into a Queryable Shape First**: Inside `apex:investigator`, load raw JSON/profile rows into SQLite (one row per sample, frame, edge, or heap node) so you query exact aggregates instead of eyeballing raw JSON.
2. **Walk to the Root**:
   - *CPU / Latency trace*: Query top self-time and total-time frames, then walk callers to the hot path.
   - *Memory leak*: Follow the retainer edge chain from leaked instances back to the GC root holding them alive.
   - *Deadlock / Hang*: Find the stuck thread and its exact lock or wait reason.
3. **Resolve Source Symbols**: Map frames back to `file:line` via source maps or debug symbols (if symbols are absent, say so plainly rather than guessing). Diff paired before/after captures when available.
