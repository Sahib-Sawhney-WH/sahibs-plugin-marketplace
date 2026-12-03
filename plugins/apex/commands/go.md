---
description: "Adaptive master orchestrator — triages Surgical vs Tactical vs Architectural work, picks the right playbook, routes Scout/Builder/Judge subagents, proves runtime behavior, and unslops the diff"
argument-hint: "<task_or_goal>"
---

# `/apex:go` — Adaptive Engineering Orchestrator

Run the full Apex workflow (`skills/apex-router/SKILL.md`) scaled proportionally to the task:

1. **Triage (`Surgical` | `Tactical` | `Architectural`)**:
   - `Surgical` (`<30 LOC`, clear): Restate goal + smallest fix -> implement -> run proof -> unslop -> report.
   - `Tactical` (2–6 files, clear): Post 3-line **Inline Contract** (*Goal / Non-Goals / Proof*), load playbook (`feature`, `bugfix`, `refactor`, `perf`, `hillclimb`, `blast-radius`), and execute autonomously.
   - `Architectural` (ambiguous why/scope or cross-cutting boundary): Run `/apex:spec` first (`Look Before You Ask` -> Socratic discovery -> 2–3 approaches -> sign-off), then `/apex:plan` -> `/apex:execute`.
2. **Route by Cognitive Role**: Use `scout` to trace code without bloating main context, `slice-builder` for file-scoped TDD slices, and `spec-auditor` + `adversarial-judge` for review.
3. **Prove & Unslop**: Run `verify_evidence.py` + `lean_diff_check.py` before reporting completion with a **Verification Proof** block.
