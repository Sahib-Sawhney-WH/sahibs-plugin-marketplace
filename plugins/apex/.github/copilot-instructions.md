# GitHub Copilot Instructions — Apex Adaptive Engineering OS

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md), and load the workflow skills under [`skills/`](../skills/):

- **Adaptive Alignment**: Fast-track small surgical fixes; use Socratic spec & option trade-offs before coding when requirements are ambiguous or architectural.
- **Multi-Model & Context Discipline**: Offload broad repo tracing to fast `scout` subagents, scope `slice-builder` tasks to explicit file lists, and separate `spec-auditor` checks from `adversarial-judge` critique.
- **Lean Code & Hard Proof**: Subtract before adding, strip AI narration comments and silent `catch`/`except: pass` blocks (`lean_diff_check.py`), fix root causes rather than symptoms, and prove completion with concrete runtime command outputs (`verify_evidence.py`).
