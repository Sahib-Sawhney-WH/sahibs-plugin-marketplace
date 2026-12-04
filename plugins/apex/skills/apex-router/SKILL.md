---
name: apex-router
description: "Triages incoming engineering tasks across Surgical, Tactical, and Architectural tiers, enforces the active autonomy gear (adaptive, autopilot, or collaborative), and selects the right execution playbook. Use on /apex:go, /apex:autopilot, or at task start."
---

# Apex Adaptive Router, 3-Gear Autonomy & Playbook Engine

Every request enters through two fast checks so you **never build the wrong thing** on complex work AND **never drown small fixes or autonomous runs in ceremony**:

## Step 1: Resolve Autonomy Gear & Task Tier

Check `.apex/models.json` (`autonomy`), `APEX_AUTONOMY`, or user intent (`/apex:autopilot`, `--auto`, *"don't block"*, *"run until done"*):

- **Gear `adaptive` (Default)**:
  1. **`SURGICAL` (`1-2` already-known files, `<30 LOC`, unambiguous request)**: Restate the goal and smallest change in one line -> execute inline -> prove -> unslop -> report. Zero spec loops, plan files, or subagent cold starts.
  2. **`TACTICAL` (`3-5` files or `30-250 LOC`, clear intent, local module boundary)**: Open with a 3-bullet **Inline Contract** (*Goal*, *Non-Goals*, *Proof Command*) + live task checklist. Delegate based on **expected output volume** (`scout` for unfamiliar sweeps, `investigator` for noisy bug traces/bisect, `slice-builder` for independent or test-heavy slices after verifying exact `file:line` signatures, `deslopper` for `>=80`-LOC cleanup) while keeping quick, low-output coupled edits inline ([references/playbooks.md](./references/playbooks.md)).
  3. **`ARCHITECTURAL` (ambiguous why/scope, public API/schema/protocol boundary, `6+` files / `>250 LOC`, or contested design)**: Route to [`../apex-spec-and-plan/SKILL.md`](../apex-spec-and-plan/SKILL.md) **before** writing production code. Once approved (or if the user says *"dive in"*), execute via `.apex/ledger/` + contract-pinned subagent briefs (`Rulings, not stalls`).
- **Gear `autopilot` (Opt-In "Never Block on the Human")**:
  - Do **not** block on `AskUserQuestion` for design choices or mid-run hurdles. Run the **Autopilot Playbook** in [references/playbooks.md](./references/playbooks.md): self-ground via `scout`, state a **falsifiable Exit Predicate**, run an internal `spec-challenger` self-review to catch dumb shapes early, settle empirical forks via prototypes/benchmarks, log choices in `.apex/decisions.tsv`, and pause **only** on the **4 Hard Gates**.
- **Gear `collaborative`**:
  - Present a concise spec, trade-offs, and verification contract and wait for explicit approval on both Tactical and Architectural work.

## Step 2: Pick the Matching Playbook

Consult [references/playbooks.md](./references/playbooks.md) and copy the playbook's steps into your live task checklist:
- **Autopilot** (`autopilot`) - Self-grounded spec + internal `spec-challenger` + `.apex/decisions.tsv` + zero non-gate stops
- **Figure It Out** (`figure-it-out`) - Custom phased meta-playbook for open-ended migrations (falsifiable Exit Predicate + riskiest-unknown-first)
- **Feature** (`feature`) - Types-first shape + 4-item Throughput Checkpoint + scoped slices + hard proof
- **Bug Fix** (`bugfix`) - Reproduce on real surface -> binary-search root cause -> fail-first test -> minimal fix
- **Refactoring** (`refactor`) - Pin behavior contract first -> subtract dead weight -> reshape & delete legacy API in one wave -> prove equivalence
- **Performance** (`perf`) - Baseline measurement -> **7 Performance Mantras** -> 7-Question Benchmark Checklist -> delta proof
- **Hillclimb** (`hillclimb`) - Frozen benchmark harness + `.apex/decisions.tsv` single-variable keep-or-revert loop
- **Blast Radius** (`blast-radius`) - Identify *the one fact safety depends on* and climb the 5-step proof ladder
- **Investigation** (`how` / `why`) - Read-only `scout` trace + git commit archaeology
- **Statechart** (`statechart`) - States, guards, deadlocks, and unreachable/broken invariant paths
- **Arena** (`arena`) - Parallel candidate bake-off in isolated dirs/worktrees + cross-judge + manual grafting
- **Handoff & Pickup** (`pause` / `catchup` / `pickup`) - Clean checkpointing, plain-English outcome summaries, and cold-start resume

## Non-Negotiable Operating Posture
- **Candor Over Sycophancy**: Agreement is not the default. If an idea adds accidental complexity, breaks an invariant, or violates YAGNI, say so plainly with evidence (`P-04`, `P-11`).
- **Four Hard Gates Only**: Once executing (or throughout `autopilot`), pause **only** for: (1) destructive/irreversible data or history ops, (2) security/credential exposure, (3) unapproved shared side effects (`git push`, deploy, PR merge), or (4) genuine dead-end after 3 approach pivots (`Attack the Premise`).

## References
- [references/playbooks.md](./references/playbooks.md) - Step-by-step execution playbooks
- [../apex-shared/engineering-principles.md](../apex-shared/engineering-principles.md) & [../apex-shared/triage-and-proof-rubrics.md](../apex-shared/triage-and-proof-rubrics.md)
