# GitHub Copilot Instructions - Apex Adaptive Engineering OS

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md), and load the workflow skills under [`skills/`](../skills/):

- **3-Gear Alignment**: Use `adaptive` triage by default (fast-track small surgical fixes; run Socratic spec & trade-offs on ambiguous architectural work), or switch to `autopilot` ("Never Block on the Human" with `.apex/decisions.tsv` decision logging and 4 Hard Gates) when requested.
- **Multi-Model & Parallel Discipline**: Offload broad repo tracing to fast `scout` subagents, parallelize `slice-builder` writes only across disjoint file sets, and separate `spec-auditor` checks from `adversarial-judge` critique.
- **Lean Code & Hard Proof**: Subtract before adding, strip AI narration comments and silent `catch`/`except: pass` blocks (`lean_diff_check.py`), fix root causes rather than symptoms, and prove completion with concrete runtime command outputs (`verify_evidence.py`).
