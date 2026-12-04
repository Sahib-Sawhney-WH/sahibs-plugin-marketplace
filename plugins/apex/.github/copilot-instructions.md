# GitHub Copilot Instructions - Apex Adaptive Engineering OS

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md), and load the workflow skills under [`skills/`](../skills/):

- **3-Gear Alignment**: Use `adaptive` triage by default (fast-track `<=2`-file surgical fixes inline; run Socratic spec & trade-offs on ambiguous architectural work), or switch to `autopilot` ("Never Block on the Human" with `.apex/decisions.tsv` decision logging and 4 Hard Gates) when requested.
- **Thin Orchestrator & Subagent Discipline**: Keep task lists, `.apex/ledger/`, and locked `Consumes`/`Produces` interfaces in the orchestrator; offload `>3`-file reading to `scout`, noisy bug traces and `3+`-file/verbose-test slices to `slice-builder` (parallelizing writes only across disjoint file sets), cleanup to `deslopper`, and entry-point-reachable critique to `adversarial-judge` separate from `spec-auditor`.
- **Lean Code, Lean Tests & Hard Proof**: Subtract before adding, strip AI narration comments and silent `catch`/`except: pass` blocks (`lean_diff_check.py`), admit only tests pinning recorded runtime shapes or reachable safety invariants (zero mock tautologies, boundary-refused interior tests, or `2^N` flag grids), and prove completion with concrete runtime outputs (`verify_evidence.py`).
