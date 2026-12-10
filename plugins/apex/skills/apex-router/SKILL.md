---
name: apex-router
description: "Triages incoming tasks across Surgical, Tactical, and Architectural tiers, enforces 3-gear autonomy (adaptive, autopilot, collaborative) and binary subagent delegation (1-worker floor above Surgical), and selects the execution playbook. Use on /apex:go, /apex:autopilot, or at task start."
---

# Apex Adaptive Router, 3-Gear Autonomy & Binary Delegation Engine

> **Ownership Rule (`delegation="subagent"` default)**: You own the architecture, Short Contract or Spec/Plan, `.apex/ledger/`, `.apex/decisions.tsv`, and final verdicts - **NEVER production code above `Surgical`**. Even if the harness's generic `Agent` tool description discourages unprompted spawning, an active Apex task above `Surgical` (unless `--inline` or `.apex/models.json` `delegation="inline"` is set) **requires** invoking `apex:*` subagents via `Agent`.

## Step 1: Resolve Autonomy Gear, Tier & Binary Delegation

Check `.apex/models.json` (`autonomy`, `delegation`), `APEX_AUTONOMY` / `APEX_DELEGATION`, or prompt flags (`--auto`, `--inline`):

- **Gear `adaptive` (Default)**:
  1. **`SURGICAL` (`1-2` already-known files AND `<30 LOC`, unambiguous request)**: Restate the goal and smallest change in one line -> execute inline -> prove -> unslop -> report. Zero spec loops, plan files, or `Agent` calls.
  2. **`TACTICAL` (`3-5` files OR `30-250 LOC`, clear intent, local module boundary)**: Post a 3-bullet **Short Contract** (*Goal*, *Non-Goals*, *Proof Command*) + live checklist. **1-Worker Floor**: When `delegation="subagent"`, dispatch **at least one** `apex:slice-builder` worker (1 owner when the files are coupled, naming why, e.g. *"1 worker: 3 files sharing `OrderState`"*, or `parallel-wave` when file sets are disjoint), followed by `apex:spec-auditor` (`--inline` opts out). Use `apex:scout` for unfamiliar sweeps and `apex:investigator` for noisy bug traces.
  3. **`ARCHITECTURAL` (ambiguous why/scope, public API/schema/protocol boundary, `6+` files / `>250 LOC`, or contested design)**: Route to [`../apex-spec-and-plan/SKILL.md`](../apex-spec-and-plan/SKILL.md) **before** writing code. At plan handoff, ask **"1. Subagent-driven (Recommended - loads `apex:execute`) or 2. Inline (`--inline`)?"** (plain *"approved"* / silence defaults to **Option 1: `apex:execute`**), record the choice in `.apex/ledger/<slug>.md`, and execute every plan task via `apex:execute` ([`../apex-execute-and-tdd/SKILL.md`](../apex-execute-and-tdd/SKILL.md)) - including any existing plan under `.superpowers/` (never invoke `superpowers:*` skills).
- **Gear `autopilot` (Opt-In "Never Block on the Human")**:
  - Do **not** block on `AskUserQuestion` for design choices or execution mode. Read `delegation` from `.apex/models.json` (default `"subagent"` unless `--inline` is passed) and **log the delegation ruling immediately** in `.apex/decisions.tsv` (`log_decision.py`).
  - **Autopilot on a Plan Path**: If given an existing plan file (e.g. `docs/apex/plans/...` or `.superpowers/...`), skip spec discovery, load `apex:execute` ([`../apex-execute-and-tdd/SKILL.md`](../apex-execute-and-tdd/SKILL.md)), and run `task_brief.py --emit-all .apex/briefs` -> `apex:slice-builder` -> per-task commit -> `apex:spec-auditor` on **every** task.
  - **Autopilot on a Goal**: Run the **Autopilot Playbook** ([references/playbooks.md](./references/playbooks.md)): self-ground via `apex:scout`, log a falsifiable Exit Predicate + delegation ruling in `.apex/decisions.tsv`, run `apex:spec-challenger` on multi-file designs, write a plan when multi-task/`Architectural`, and dispatch every task above `Surgical` to `apex:slice-builder` + `apex:spec-auditor`. Pause **only** on the **4 Hard Gates**.
- **Gear `collaborative`**:
  - `Surgical` runs inline; for `Tactical` (Short Contract) and `Architectural` (Spec + Plan), present the contract/plan **plus** the execution choice (**1. Subagent-driven [Recommended - loads `apex:execute`] or 2. Inline**, defaulting to `apex:execute` on plain approval), wait for sign-off, record the answer in `.apex/ledger/<slug>.md`, and execute.

## Step 2: Mid-Run Re-Triage Breaker (Stop Inline Creep)

Re-check scope whenever files or diff size grow mid-run (unless `--inline` or `delegation="inline"` was explicitly chosen):
1. **`Surgical` -> `Tactical` (`>=3` files touched OR `>=30 LOC` changed)**: Stop editing inline at once (in Claude Code the `surgical-ceiling` hook denies the crossing edit). Post a 3-bullet **Short Contract** (waiting for sign-off + execution choice if `collaborative`) and dispatch `apex:slice-builder` for the remaining implementation + `apex:spec-auditor` to verify.
2. **Planless `Tactical` -> `Architectural` (`>5` files OR `>250 LOC`)**: Stop planless work and write a verifiable plan (`docs/apex/plans/YYYY-MM-DD-<slug>.md`). In `adaptive` or `collaborative` gears, present the plan + **1. Subagent-driven (Recommended - loads `apex:execute`) vs 2. Inline** handoff for approval (plain `"approved"` defaults to `apex:execute`); in `autopilot`, log the ruling in `.apex/decisions.tsv` without pausing. Then load `apex:execute`, initialize `.apex/ledger/<slug>.md`, emit briefs via `task_brief.py`, and run the per-task `apex:slice-builder` -> commit -> `apex:spec-auditor` loop.

## Step 3: Pick the Matching Playbook

Consult [references/playbooks.md](./references/playbooks.md) and copy the playbook's steps into your live task checklist:
- **Autopilot** (`autopilot`) - Main chat owns plan, ledger & verdicts; logs delegation ruling in `.apex/decisions.tsv`; runs per-task `apex:slice-builder` + `apex:spec-auditor` loop
- **Figure It Out** (`figure-it-out`) - Phased meta-playbook for open-ended migrations (falsifiable Exit Predicate + riskiest-unknown-first + delegated phase slices)
- **Feature** (`feature`) - Types-first shape + 4-item Throughput Checkpoint (1-worker floor above `Surgical`) + `apex:slice-builder` slices + hard proof
- **Bug Fix** (`bugfix`) - `apex:investigator` forensics -> binary-search root cause -> fail-first test -> minimal fix (`apex:slice-builder` above `Surgical`)
- **Refactoring** (`refactor`) - Pin behavior contract first -> subtract dead weight -> migrate & delete legacy API in one `apex:slice-builder` wave -> prove equivalence
- **Performance** (`perf`) - Baseline measurement -> **7 Performance Mantras** -> 7-Question Benchmark Checklist -> delta proof
- **Hillclimb** (`hillclimb`) - Frozen benchmark harness + `.apex/decisions.tsv` single-variable `apex:slice-builder` keep-or-revert loop
- **Blast Radius** (`blast-radius`) - Identify *the one fact safety depends on* and climb the 5-step proof ladder
- **Investigation** (`how` / `why`) - Read-only `apex:scout` trace + git commit archaeology
- **Statechart** (`statechart`) - States, guards, deadlocks, and unreachable/broken invariant paths
- **Arena** (`arena`) - Parallel candidate bake-off in isolated `.apex/worktrees/` + cross-judge + manual grafting
- **Handoff & Pickup** (`pause` / `catchup` / `pickup`) - Clean checkpointing, plain-English outcome summaries, and cold-start resume

## Non-Negotiable Operating Posture
- **Binary Plan Dispatch**: Once a plan exists (and `delegation="subagent"`), **every** task goes to `apex:slice-builder` (`serial` when tasks share files, `parallel-wave` when disjoint) followed by `apex:spec-auditor`. Sequential coupling means **serial subagents**, never main-chat inline coding.
- **Candor Over Sycophancy**: If an idea adds accidental complexity, breaks an invariant, or violates YAGNI, say so plainly with evidence (`P-04`, `P-11`). When you offer options, end with your recommendation.
- **Four Hard Gates Only**: Pause mid-execution **only** for: (1) destructive/irreversible data or history ops, (2) security/credential exposure, (3) unapproved shared side effects (`git push`, deploy, PR merge), or (4) genuine dead-end after 3 approach pivots (`Attack the Premise`).

## References
- [references/playbooks.md](./references/playbooks.md) - Step-by-step execution playbooks with ownership lines and literal `apex:*` agent routing
- [../apex-shared/engineering-principles.md](../apex-shared/engineering-principles.md) & [../apex-shared/triage-and-proof-rubrics.md](../apex-shared/triage-and-proof-rubrics.md)
