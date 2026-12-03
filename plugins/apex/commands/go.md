---
description: "Adaptive master orchestrator - triages Surgical vs Tactical vs Architectural work (or runs --auto for Never-Block Autopilot), picks the right playbook, routes Scout/Builder/Judge subagents, proves runtime behavior, and unslops the diff"
argument-hint: "[--auto] <task_or_goal>"
---

# `/apex:go` - Adaptive Engineering Orchestrator

Run the full Apex workflow (`skills/apex-router/SKILL.md`) scaled proportionally to the task and active autonomy gear:

1. **Check Autonomy Gear (`adaptive` default | `--auto` -> `autopilot` | `collaborative`)**:
   - If `--auto` is passed (or `.apex/models.json` sets `"autonomy": "autopilot"`), run `/apex:autopilot` (`scout` + falsifiable Exit Predicate + internal `spec-challenger` + `.apex/decisions.tsv`, pausing only on the 4 Hard Gates).
   - Otherwise (`adaptive` default), triage by blast radius and ambiguity:
     - `Surgical` (`<30 LOC`, clear): Restate goal + smallest fix -> implement -> run proof -> unslop -> report.
     - `Tactical` (`2-6` files, clear): Post 3-line **Inline Contract** (*Goal / Non-Goals / Proof*), load playbook (`feature`, `bugfix`, `refactor`, `perf`, `hillclimb`, `blast-radius`), and execute autonomously.
     - `Architectural` (ambiguous why/scope or cross-cutting boundary): Run `/apex:spec` first (`Look Before You Ask` -> domain reframing -> Socratic discovery -> 2-3 approaches -> sign-off), then `/apex:plan` -> `/apex:execute`.
2. **Route by Cognitive Role**: Use `scout` to trace code without bloating main context, `slice-builder` for file-scoped TDD slices (parallelizing writes only across disjoint file sets), and `spec-auditor` + `adversarial-judge` for review.
3. **Prove & Unslop**: Run `verify_evidence.py` + `lean_diff_check.py` before reporting completion with a **Verification Proof** block.
