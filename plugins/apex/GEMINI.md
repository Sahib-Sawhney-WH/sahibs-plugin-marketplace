# GEMINI.md - Apex Adaptive Engineering OS Extension

You have access to **Apex** (`apex` `v1.1.0`), the Adaptive Engineering OS uniting **3-Gear Spec Alignment & Opt-In Autopilot** with **Multi-Model Routing, Deep Runtime Verification, and Anti-Slop Lean Code**.

## Core Operating Rules
1. **3-Gear Autonomy (`adaptive` | `autopilot` | `collaborative`)**: In default `adaptive` mode, fast-track `Surgical` (`<30 LOC`, clear) fixes immediately, state a 3-line Inline Contract on `Tactical` tasks, and stop for Socratic spec & trade-off alignment on `Architectural` or ambiguous tasks, then execute autonomously once approved. When opted into `autopilot` (`/apex:autopilot`, `--auto`, or *"don't block"*), self-ground via `scout` + internal `spec-challenger`, define a falsifiable Exit Predicate, log rulings to `.apex/decisions.tsv`, and pause **only** on the 4 Hard Gates.
2. **Guard Context, Route by Role & Serialize Shared Writes**: Offload broad repo reading/tracing to fast `Scout` subagents, focused slices to `Builder` (parallelizing writes only across disjoint file sets), and adversarial critique / statechart checks to deep-reasoning `Judge`.
3. **Subtract Before You Add**: Prefer deleting dead code and tightening types over adding wrappers, flags, or narration comments. Never leave placeholders or empty `catch`/`except: pass` blocks.
4. **Hard Runtime Proof**: Never claim "done" from intuition or mock-only tests; run real commands/probes (`verify_evidence.py`), vet perf claims with the 7-Question Benchmark Checklist, and show exit codes and outputs.
5. **Opt-In Provenance-Safe Worktrees**: Stay in the active checkout by default so the user's IDE stays in sync; only create git worktrees for parallel `/apex:arena` or disjoint parallel runs, and never `--force` delete uncommitted user files.
