# Lean Test Hygiene, CI Gate Architecture & Anti-Bloat Ratchets

Unchecked review/fix loops turn test suites into multi-hour liabilities: every review nit becomes a standalone test function, reviewers invent impossible internal inputs, source-scanning tests pin gigabytes of ASTs in session RAM, and test code grows to 2x+ the size of product code. Apply these rules whenever writing, reviewing, or pruning tests.

---

## 1. Test Admission Gate & Banned Zero-Value Tests

Every newly committed test must earn its maintenance and CI runtime cost by pinning **at least one** of:
1. **Recorded Runtime / Wire Shape**: A payload, edge case, or regression captured from a real execution path, wire protocol, or production incident.
2. **Reachable Safety / State Invariant**: Authz enforcement, data-loss prevention, concurrency/idempotency safety, statechart failure recovery, or boundary rejection.

### Consolidation & Review-Loop Rules
- **One Behavior = One Parametrized / Table-Driven Test**: Express input/output variations of one behavior as rows in a single `@pytest.mark.parametrize`, `test.each`, or Go table test rather than cloning N near-identical test functions.
- **Entry-Point Reachability on Reviews**: A review finding on an internal helper is invalid unless a real input can pass the public entry point / boundary parser (`P-05`) to trigger it. Delete ephemeral review repro scripts once verified unless the fix merits a committed test under the Admission Gate above (prefer tightening a type/schema or adding 1 row to an existing parametrized table).

### The 4 Banned Zero-Value Test Categories
1. **Language / Type / Schema Guarantees**: Asserting invariants that runtime semantics, `mypy`/`pyright`/`tsc`, or `Pydantic`/`Zod`/JSON Schema already enforce at parse/compile time.
2. **Mock `return X -> assert X` Tautologies (`TEST-003`)**: Setting `mock.return_value = X`, calling the mock (or a trivial pass-through), and asserting `== X` with zero real domain transformation or state transition in between.
3. **Boundary-Refused Interior Inputs**: Calling private/internal functions directly with malformed inputs (such as control characters in a validated identifier) that the outer boundary parser already rejects.
4. **Combinatorial `2^N` Boolean Flag Grids (`TEST-002`)**: Generating `itertools.product([True, False], repeat=K)` across independent flags instead of testing each independent flag linearly (`K + 1` rows) plus only genuinely coupled flag pairs.

---

## 2. Test Memory Hygiene (`TEST-001`)

Static-analysis and architecture tests that walk the repository (`rglob`, `os.walk`) frequently blow up CI worker RAM by 1+ GB when cached at module or session scope:
- **Never retain whole-repo ASTs or file contents in module globals or `scope="session"` / `"module"` fixtures.**
- Stream file-by-file inside the test function so each file's `ast.AST` and source string is garbage-collected immediately, or cache **only** compact scalar tuples (`(rel_path, symbol_name, lineno)`) if multiple tests query the same index.
- Narrow globs to the specific target package (`src/auth/**/*.py`) rather than scanning the entire workspace tree.

---

## 3. Tiered CI Test Gates & Duration-Balanced Sharding

Running 50k-100k tests on every slice edit or PR push starves developer feedback loops:

1. **Fast Suites (`<60s`)**: Run the full suite on every slice and PR.
2. **Large Suites (`>=60s` or `10k+` tests)**:
   - **Inner Slice & PR Push Gate**: Run **affected tests** covering changed files (via coverage mapping / `--testmon` / package graph) **PLUS three mandatory untracked buckets** that code-coverage maps cannot see:
     1. `tests/infra` and test-runner/harness self-tests,
     2. Tests that read or scan source files as raw text or AST,
     3. Tests touching modified fixtures, schemas, migrations, or golden files.
   - **Merge Queue / Nightly / Pre-Release Gate**: Run the **entire suite** end-to-end.
3. **Duration-Balanced Sharding (Never Split by Test Count)**:
   - Splitting shards by test count piles slow integration or repo-scanning files into a single straggler shard. Balance shards using **measured historical test durations** (JUnit XML timings) and isolate extreme outlier slow files into dedicated shards.

---

## 4. Test-Count Ratchets & Delete-Only Coverage-Equivalence Audits

- **Audit Trigger**: Treat `test LOC > product LOC` or surging CI wall-clock times as an immediate test-hygiene smell.
- **Downward-Only Collected-Item Ratchet**: Enforce ratchets on **total collected test items** (counting expanded parametrized rows so bloat cannot hide inside giant tables), ratcheting the ceiling downward as duplicates are removed. **Never** enforce naive `"max 3-5 tests per function"` caps, which gut legitimate parser, security, and state-machine invariants.
- **Delete-Only Coverage-Equivalence Pruning**: When cleaning up a bloated suite, group tests with identical line/branch coverage footprints - starting with the **slowest test files first** - and surface redundant duplicates as **human-reviewed, delete-only PRs** (zero behavior edits mixed in).
