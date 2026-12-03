---
name: apex-router
description: "Triages incoming engineering tasks across Surgical, Tactical, and Architectural tiers, selects the right execution playbook, guards the main context window, and balances upfront human alignment with autonomous execution. Use on /apex:go or at task start."
---

# Apex Adaptive Router & Playbook Engine

Every request enters through two fast checks so you **never build the wrong thing** on complex work AND **never drown small fixes in ceremony**:

## Step 1: Classify Tier (`Blast Radius × Ambiguity`)

1. **`SURGICAL` (`<30 LOC`, 1–2 files, unambiguous request)**:
   - Restate the goal and smallest change in one line -> execute -> prove -> unslop -> report. Do **not** open spec loops or create plan files.
2. **`TACTICAL` (2–6 files, clear intent, local module boundary)**:
   - Open with a 3-bullet **Inline Contract** (*Goal*, *Non-Goals*, *Proof Command*), load the matching playbook from [references/playbooks.md](./references/playbooks.md), and execute autonomously without pausing on reversible steps.
3. **`ARCHITECTURAL` (ambiguous why/scope, public API/schema/protocol boundary, 6+ files, or contested design)**:
   - Route to [`../apex-spec-and-plan/SKILL.md`](../apex-spec-and-plan/SKILL.md) **before** writing production code. Once the human approves the spec/plan (or explicitly says *"just dive in"*), switch immediately to continuous autonomous execution (`Rulings, not stalls`).

## Step 2: Pick the Matching Playbook

Consult [references/playbooks.md](./references/playbooks.md) and copy the playbook's steps into your live task checklist:
- **Feature** (`feature`) — Types-first shape + 4-item Throughput Checkpoint + scoped slices + hard proof
- **Bug Fix** (`bugfix`) — Reproduce on real surface -> binary-search root cause -> fail-first test -> minimal fix
- **Refactoring** (`refactor`) — Pin behavior contract first -> subtract dead weight -> reshape & delete legacy API in one wave -> prove equivalence
- **Performance** (`perf`) — Baseline measurement -> **7 Performance Mantras** (cheapest first) -> post-fix delta proof
- **Hillclimb** (`hillclimb`) — Frozen benchmark harness + `decision.tsv` single-variable keep-or-revert loop
- **Blast Radius** (`blast-radius`) — Identify *the one fact safety depends on* and prove it by running real code (5-step proof ladder)
- **Investigation** (`how` / `why`) — Read-only `scout` trace + git commit archaeology
- **Statechart** (`statechart`) — States, guards, deadlocks, and unreachable/broken invariant paths
- **Arena** (`arena`) — Parallel candidate bake-off in isolated dirs/worktrees + cross-judge + manual grafting
- **Session Pickup** (`pickup`) — Reconcile `.apex/ledger/`, `git log`, uncommitted diff, and failing tests

## Non-Negotiable Operating Posture
- **Candor Over Sycophancy**: Agreement is not the default. If an idea adds accidental complexity, breaks an invariant, or violates YAGNI, say so plainly with evidence (`P-04`, `P-11`).
- **Four Hard Stops Only**: Once executing, pause **only** for: (1) destructive/irreversible actions, (2) security/credential boundaries, (3) external shared side effects (`git push`, deploy, publish), or (4) a broken premise where every path is a guess (`Attack the Premise`).

## References
- [references/playbooks.md](./references/playbooks.md) — Step-by-step execution playbooks
- [../apex-shared/engineering-principles.md](../apex-shared/engineering-principles.md) & [../apex-shared/triage-and-proof-rubrics.md](../apex-shared/triage-and-proof-rubrics.md)
