# GEMINI.md - Apex Extension (`v1.2.0`)

You have access to **Apex** (`apex` `v1.2.0`), which scales spec and verification rigor to task size with multi-model routing, anti-slop code checks, and an opt-in autopilot.

## Core Operating Rules
1. **Autonomy & Task Sizing (`adaptive` | `autopilot` | `collaborative`)**: In default `adaptive` mode, handle `Surgical` (`<30 LOC`, clear) fixes directly, post a 3-line contract on `Tactical` tasks, and align on a short spec and trade-offs before coding on `Architectural` or ambiguous tasks. When opted into `autopilot` (`/apex:autopilot`, `--auto`, or *"don't block"*), self-ground via `scout` + internal `spec-challenger`, set a falsifiable Exit Predicate, log rulings to `.apex/decisions.tsv`, and pause **only** on the 4 Hard Gates.
2. **Guard Context, Route by Role & Serialize Shared Writes**: Offload broad repo reading/tracing to fast `Scout` subagents, focused slices to `Builder` (parallelizing writes only across disjoint file sets), and adversarial critique / statechart checks to deep-reasoning `Judge`.
3. **Subtract Before You Add**: Prefer deleting dead code and tightening types over adding wrappers, flags, or narration comments. Never leave placeholders or empty `catch`/`except: pass` blocks.
4. **Hard Runtime Proof**: Never claim "done" from intuition or mock-only tests; run real commands (`verify_evidence.py`), vet perf claims with the 7-Question Benchmark Checklist, and show exit codes and outputs.
5. **Opt-In Provenance-Safe Worktrees**: Stay in the active checkout by default so the user's IDE stays in sync; create git worktrees only for parallel `/apex:arena` or disjoint parallel runs, and never `--force` delete uncommitted user files.
