---
description: "Adaptive master orchestrator - triages Surgical vs Tactical vs Architectural work (or runs --auto for Never-Block Autopilot), picks the right playbook, routes Scout/Builder/Judge subagents, proves runtime behavior, and unslops the diff"
argument-hint: "[--auto] <task_or_goal>"
---

# `/apex:go` - Adaptive Engineering Orchestrator

Run the full Apex workflow (`skills/apex-router/SKILL.md`) scaled proportionally to the task and active autonomy gear:

1. **Check Autonomy Gear (`adaptive` default | `--auto` -> `autopilot` | `collaborative`)**:
   - If `--auto` is passed (or `.apex/models.json` sets `"autonomy": "autopilot"`), run `/apex:autopilot` (Thin Orchestrator: `scout` + falsifiable Exit Predicate + internal `spec-challenger` + contract-pinned `slice-builder` briefs + `.apex/decisions.tsv`, pausing only on the 4 Hard Gates).
   - Otherwise (`adaptive` default), triage by blast radius and ambiguity:
     - `Surgical` (`<30 LOC`, `<=2` already-known files, unambiguous): Restate goal + smallest fix -> implement inline -> run proof -> unslop -> report.
     - `Tactical` (`2-6` files, clear): Post 3-line **Inline Contract** (*Goal / Non-Goals / Proof*) + task checklist, lock `Consumes` / `Produces` signatures, and act as a **Thin Orchestrator** (`scout` for `>3` unfamiliar files, isolated investigator for noisy bug traces, `slice-builder` for `3+`-file/verbose-test slices, `deslopper` for `>=3`-file cleanup).
     - `Architectural` (ambiguous why/scope or cross-cutting boundary): Run `/apex:spec` first (`Look Before You Ask` -> domain reframing -> Socratic discovery -> 2-3 approaches -> sign-off), then `/apex:plan` -> `/apex:execute`.
2. **Route by Cognitive Role**: Keep task lists, `.apex/ledger/`, and locked interfaces in the orchestrator; use `scout` to trace code, isolated subagents for noisy bug forensics, `slice-builder` for file-scoped TDD slices with Lean Test Admission (parallelizing writes only across disjoint file sets), `deslopper` for diff/test subtraction, and `spec-auditor` + `adversarial-judge` (entry-point reachability gated) for review.
3. **Prove & Unslop**: Run tiered `verify_evidence.py` + `lean_diff_check.py` before reporting completion with a **Verification Proof** block.
