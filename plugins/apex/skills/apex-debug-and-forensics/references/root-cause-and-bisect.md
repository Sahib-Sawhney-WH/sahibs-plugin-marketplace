# Backward Data-Flow Tracing, Automated `git bisect` & Flaky Race Forensics

## 1. Backward Call-Stack Tracing (Fix at Source, Not Symptom)
When an error explodes deep inside a helper (`TypeError: NoneType` at Layer 4):
1. Do **not** slap `if x is None: return` at Layer 4 unless `None` is a documented valid domain state!
2. Walk upward (`Layer 4 <- Layer 3 <- Layer 2 <- Boundary Layer 1`) to find the exact boundary where an unvalidated input, swallowed error, or uninitialized field introduced the illegal value - and enforce the invariant there (`P-05 Parse, Don't Validate`).

---

## 2. Automated Regression Hunting (`git bisect run`)
When a behavior worked previously and broke across recent history:
```bash
git bisect start HEAD <known-good-sha>
git bisect run pytest tests/test_repro.py -q
git bisect reset
```
Finds the exact offending commit in `O(log N)` steps with zero guesswork!

---

## 3. Flaky Test & Concurrency Forensics
- **Never mask flakes with `sleep(2)` or `retry=3`**.
- Look for shared module-level state, unsorted `set`/`dict` iteration order (`PYTHONHASHSEED`), wall-clock boundaries, port/tempdir collisions across parallel workers, or missing `await` / transaction isolation.
