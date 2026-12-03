# Apex Execution Playbooks

## 1. Feature Playbook (`feature`)
1. **Trace & Shape**: Trace touched subsystems via `scout`; sketch data shapes & boundaries first (`Model the Domain`: state machine over scattered booleans, table/registry over branching, narrow types at boundaries).
2. **Throughput Checkpoint** (evaluate all 4; mark `n/a: <reason>` if single-file):
   - *Blocking first steps*: Types/contracts/migrations that must land before fan-out.
   - *Independent workstreams*: Disjoint files/modules that can run in parallel vs shared files that must serialize.
   - *Shared mutable state*: Split targets first (`Separate Before Serializing Shared State`).
   - *Smallest safe decomposition*: Why 1 vs N `slice-builder` workers is optimal.
3. **Implement**: Execute TDD slices (or run `/apex:arena` if multiple competing shapes exist).
4. **Prove & Unslop**: Verify on the real runtime surface (`verify_evidence.py`) and run `lean_diff_check.py`.

---

## 2. Bug Fix Playbook (`bugfix`)
1. **Reproduce on Matching Surface**: Trigger the failure deterministically yourself before touching code.
2. **Binary-Search the Mechanism**: Seed hypotheses from code trace + `git log -S` (`/apex:why`), split the problem space in half with runtime observations/logs, and confirm the exact root mechanism. Revert refuted diagnostic edits.
3. **Fail-First Pin -> Minimal Fix**: Add the narrowest regression test that fails for the right reason, then apply the smallest root-cause fix (`no belt-and-suspenders "might help" guards`).
4. **Verify**: Confirm original repro passes AND the project's full test suite stays green.

---

## 3. Refactoring Playbook (`refactor`)
*Structure changes; observable behavior does NOT.* (If you uncover a real bug or missing feature, split it out—ship structural refactor against the pinned contract first.)
1. **Pin Behavior Contract**: Write characterization tests, output snapshots, or an old-vs-new equivalence harness *before* moving structure (typecheck/lint alone is NOT a behavior pin!).
2. **Subtract Before You Add**: Delete dead code, collapse 1-caller wrappers, and drop redundant internal validators first.
3. **Migrate & Delete in One Wave**: Move callers to the new shape and delete the legacy API in the same wave—zero lingering compatibility shims or dual paths! Spot-check string/config references grep might miss.
4. **Reader-Load Gate**: If the finished diff does not measurably reduce reader load or illegal states, revert it.

---

## 4. Performance Playbook (`perf`)
*Never optimize from code reading alone—own the measurement story.*
1. **Baseline**: Capture a repeatable baseline number (median of N, plus work count & error count; rule out measurement noise).
2. **Apply the 7 Performance Mantras (Cheapest First — Stop When Target Met!)**:
   1. *Don't do it* — Drop work whose output nothing uses.
   2. *Do it, but don't do it again* — Memoize, cache, or hoist invariants out of loops.
   3. *Do it less* — Batch, coalesce, debounce, project fewer columns.
   4. *Do it later* — Lazy-init or defer off the critical startup/render path.
   5. *Do it when they're not looking* — Precompute or background-index.
   6. *Do it concurrently* — Bounded parallelism across independent partitions.
   7. *Do it cheaper* — Faster algorithm, zero-copy buffer, narrower data representation.
3. **Verify Delta**: Re-run the exact benchmark + full regression suite; report baseline, post-fix, and `%` delta.

---

## 5. Hillclimb Playbook (`hillclimb`)
For sustained multi-iteration metric optimization:
1. Freeze one repeatable benchmark script + green regression test gate + explicit stop predicate (e.g., `>=40% latency drop AND >=6 iterations`).
2. Track every attempt in gitignored `.apex/decision.tsv`: `id | hypothesis | change | before | after | delta | tests | verdict (kept/reverted)`.
3. **One hypothesis per iteration**: Measure -> keep *only* if metric improves past noise AND tests pass; otherwise `git checkout -- <files>` in full. Simplicity wins ties!

---

## 6. Blast Radius Playbook (`blast-radius`)
*Listing grep callers is worthless—find breakage grep misses (wire formats, DB schemas, teardown ordering, version skew) and prove the **one safety fact**.*
Climb the **5-Step Safety Proof Ladder** as far as possible and state where you stopped:
1. *Said so* (worthless alone) -> 2. *Pointed at `file:line`* -> 3. *Walked why failure path can't reach* -> 4. *Ran a real script/test importing real code that fails loud if wrong* -> 5. *Verified in the running app*.
