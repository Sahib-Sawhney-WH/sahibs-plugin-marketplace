---
description: "Adaptive master orchestrator - triages Surgical vs Tactical vs Architectural work (or runs --auto for Never-Block Autopilot), picks the right playbook, routes Scout/Builder/Judge subagents, proves runtime behavior, and unslops the diff"
argument-hint: "[--auto] <task_or_goal>"
---

# `/apex:go` - Adaptive Engineering Orchestrator

Run the full Apex workflow (`skills/apex-router/SKILL.md`) scaled proportionally to the task and active autonomy gear:

1. **Check Autonomy Gear (`adaptive` default | `--auto` -> `autopilot` | `collaborative`)**:
   - If `--auto` is passed (or `.apex/models.json` sets `"autonomy": "autopilot"`), run `/apex:autopilot` (Thin Orchestrator: `scout` + falsifiable Exit Predicate + internal `spec-challenger` + contract-pinned `slice-builder` briefs + `.apex/decisions.tsv`, pausing only on the 4 Hard Gates).
   - Otherwise (`adaptive` default), triage by blast radius and ambiguity:
     - `Surgical` (`1-2` already-known files, `<30 LOC`, unambiguous): Restate goal + smallest fix -> implement inline -> run proof -> unslop -> report.
     - `Tactical` (`3-5` files or `30-250 LOC`, clear): Post 3-line **Inline Contract** (*Goal / Non-Goals / Proof*) + task checklist, verify exact `file:line` signatures before locking `Consumes` / `Produces`, and delegate high-output phases (`scout` for unfamiliar sweeps, `investigator` for noisy bug traces, `slice-builder` for test-heavy/independent slices, `deslopper` for `>=80`-LOC cleanup).
     - `Architectural` (ambiguous why/scope, `6+` files / `>250 LOC`, or cross-cutting boundary): Run `/apex:spec` first (`Look Before You Ask` -> domain reframing -> Socratic discovery -> 2-3 approaches -> sign-off), then `/apex:plan` -> `/apex:execute`.
2. **Route by Cognitive Role**: Keep task lists, `.apex/ledger/`, and verified `file:line` interfaces in the orchestrator; use `scout` (`<400` words), `investigator` (`<250` words, read+Bash forensics), `slice-builder` (target tests only in `parallel-wave`, integrated gate at join), `deslopper`, `spec-auditor`, and risk-gated `adversarial-judge`.
3. **Prove & Unslop**: Run `verify_evidence.py` (`--ship` when finishing a branch) + `lean_diff_check.py` before reporting completion with a **Verification Proof** block.
