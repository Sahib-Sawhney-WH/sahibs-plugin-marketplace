---
name: apex-router
description: "Triages incoming tasks across Surgical, Tactical, and Architectural tiers, enforces 3-gear autonomy (adaptive, autopilot, collaborative) and the Delegation Payoff Rule (lean, subagent, or inline execution), and selects the execution playbook. Use on /apex:go, /apex:autopilot, or at task start."
---

# Apex Adaptive Router, 3-Gear Autonomy & Delegation Payoff Rule

> **Ownership Rule (`delegation="subagent"` default)**: You own the architecture, Short Contract or Spec/Plan, `.apex/ledger/`, `.apex/decisions.tsv`, and final verdicts. Who writes the code follows the Delegation Payoff Rule below. When it says `subagent`, invoke the `apex:*` subagents via `Agent`, even if the harness's generic `Agent` description discourages unprompted spawning.

## Delegation Payoff Rule

Each subagent costs a cold start (it re-reads the brief, house rules and code) plus a receipt you re-read, so delegate only where that pays: long plans that would flood the main context, disjoint tasks that can run in parallel, and risky work that needs an independent audit. Record the mode in `.apex/ledger/<slug>.md` as `Execution Mode: <mode> (source: ...)`.

| Work | Execution Mode | Who builds | Who audits |
| :--- | :--- | :--- | :--- |
| `Surgical` (`1-2` known files, `<30 LOC`) | none | main session | nobody |
| Short `Tactical`: `1-2` tasks, `<=150` changed LOC, no risky area | `lean` | main session, one commit per task | one `apex:spec-auditor` pass over the whole `<base>..<head>` range before you report done |
| Long `Tactical` (`3+` tasks or `>150` LOC), disjoint tasks worth a `parallel-wave`, any risky area, every `Architectural` plan | `subagent` | `apex:slice-builder` per task | `apex:spec-auditor` per task |
| User chose `--inline` or `delegation="inline"` | `inline` | main session | nobody |

- **Risky areas** always get `subagent`: auth and permissions, schema or data migrations, money and billing, concurrency and locking, deletes, and security boundaries.
- **`lean` is not self-review.** The plan audit is an independent `apex:spec-auditor` on a fresh context. Do not add other subagents to re-check your own `lean` work.
- **Outgrowing `lean`**: past `5` files or `~150` changed lines since the last commit, switch the ledger to `Execution Mode: subagent` and dispatch the rest (in Claude Code the `surgical-ceiling` hook stops the crossing edit).

## Step 1: Resolve Autonomy Gear, Tier & Execution Mode

Check `.apex/models.json` (`autonomy`, `delegation`), `APEX_AUTONOMY` / `APEX_DELEGATION`, or prompt flags (`--auto`, `--inline`):

- **Gear `adaptive` (Default)**:
  1. **`SURGICAL` (`1-2` already-known files AND `<30 LOC`, unambiguous request)**: Restate the goal and smallest change in one line -> execute inline -> prove -> unslop -> report. Zero spec loops, plan files, or `Agent` calls.
  2. **`TACTICAL` (`3-5` files OR `30-250 LOC`, clear intent, local module boundary)**: Post a 3-bullet **Short Contract** (*Goal*, *Non-Goals*, *Proof Command*) + live checklist, then pick the mode by the Delegation Payoff Rule: `lean` (build it yourself, commit per task, one `apex:spec-auditor` plan audit) for `1-2` tasks under `~150` LOC with no risky area; otherwise `subagent` (`apex:slice-builder` per task, 1 owner when files are coupled or `parallel-wave` when disjoint, plus `apex:spec-auditor` per task). Use `apex:scout` for unfamiliar sweeps and `apex:investigator` for noisy bug traces.
  3. **`ARCHITECTURAL` (ambiguous why/scope, public API/schema/protocol boundary, `6+` files / `>250 LOC`, or contested design)**: Route to [`../apex-spec-and-plan/SKILL.md`](../apex-spec-and-plan/SKILL.md) **before** writing code. At plan handoff, ask **"1. Subagent-driven (Recommended - loads `apex:execute`) or 2. Inline (`--inline`)?"** (plain *"approved"* / silence defaults to **Option 1: `apex:execute`**), record the choice in `.apex/ledger/<slug>.md`, and execute every plan task via `apex:execute` ([`../apex-execute-and-tdd/SKILL.md`](../apex-execute-and-tdd/SKILL.md)) - including any existing plan under `.superpowers/` (never invoke `superpowers:*` skills).
- **Gear `autopilot` (Opt-In "Never Block on the Human")**:
  - Do **not** block on `AskUserQuestion` for design choices or execution mode. Read `delegation` from `.apex/models.json` (default `"subagent"` unless `--inline` is passed) and **log the delegation ruling immediately** in `.apex/decisions.tsv` (`log_decision.py`).
  - **Autopilot on a Plan Path**: If given an existing plan file (e.g. `docs/apex/plans/...` or `.superpowers/...`), skip spec discovery, load `apex:execute` ([`../apex-execute-and-tdd/SKILL.md`](../apex-execute-and-tdd/SKILL.md)), and run it in the mode the Delegation Payoff Rule picks for that plan (`subagent`: `task_brief.py --emit-all .apex/briefs` -> `apex:slice-builder` -> per-task commit -> `apex:spec-auditor` per task).
  - **Autopilot on a Goal**: Run the **Autopilot Playbook** ([references/playbooks.md](./references/playbooks.md)): self-ground via `apex:scout`, log a falsifiable Exit Predicate + delegation ruling in `.apex/decisions.tsv`, run `apex:spec-challenger` on multi-file designs, write a plan when multi-task/`Architectural`, and run each task above `Surgical` in the mode the Delegation Payoff Rule picks (logged as a ruling). Pause **only** on the **4 Hard Gates**.
- **Gear `collaborative`**:
  - `Surgical` runs inline; for `Tactical` (Short Contract) and `Architectural` (Spec + Plan), present the contract/plan **plus** the execution mode the Delegation Payoff Rule picks (`lean` or `subagent`, with `Inline` as the alternative; plain approval accepts the pick), wait for sign-off, record the answer in `.apex/ledger/<slug>.md`, and execute.

## Step 2: Mid-Run Re-Triage Breaker (Stop Inline Creep)

Re-check scope whenever files or diff size grow mid-run (unless `--inline` or `delegation="inline"` was explicitly chosen):
1. **`Surgical` -> `Tactical` (`>=3` files touched OR `>=30 LOC` changed)**: Pause (in Claude Code the `surgical-ceiling` hook denies the crossing edit). Post a 3-bullet **Short Contract** (waiting for sign-off + execution choice if `collaborative`), record `Execution Mode: lean` or `subagent` per the Delegation Payoff Rule, and continue in that mode.
2. **Planless `Tactical` -> `Architectural` (`>5` files OR `>250 LOC`)**: Stop planless work and write a verifiable plan (`docs/apex/plans/YYYY-MM-DD-<slug>.md`). In `adaptive` or `collaborative` gears, present the plan + **1. Subagent-driven (Recommended - loads `apex:execute`) vs 2. Inline** handoff for approval (plain `"approved"` defaults to `apex:execute`); in `autopilot`, log the ruling in `.apex/decisions.tsv` without pausing. Then load `apex:execute`, initialize `.apex/ledger/<slug>.md`, emit briefs via `task_brief.py`, and run the per-task `apex:slice-builder` -> commit -> `apex:spec-auditor` loop.

## Step 3: Pick the Matching Playbook

Consult [references/playbooks.md](./references/playbooks.md) and copy the playbook's steps into your live task checklist:
- **Autopilot** (`autopilot`) - Main chat owns plan, ledger & verdicts; logs delegation ruling in `.apex/decisions.tsv`; runs `lean` or `subagent` per the Delegation Payoff Rule
- **Figure It Out** (`figure-it-out`) - Phased meta-playbook for open-ended migrations (falsifiable Exit Predicate + riskiest-unknown-first + delegated phase slices)
- **Feature** (`feature`) - Types-first shape + 4-item Throughput Checkpoint (mode per the Delegation Payoff Rule) + hard proof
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
- **Plan Dispatch by Payoff**: Under `Execution Mode: subagent`, every task goes to `apex:slice-builder` (`serial` when tasks share files, `parallel-wave` when disjoint) followed by `apex:spec-auditor`; sequential coupling means serial subagents, not main-chat coding. Under `lean`, you build and one `apex:spec-auditor` audits the whole range.
- **Candor Over Sycophancy**: If an idea adds accidental complexity, breaks an invariant, or violates YAGNI, say so plainly with evidence (`P-04`, `P-11`). When you offer options, end with your recommendation.
- **Four Hard Gates Only**: Pause mid-execution **only** for: (1) destructive/irreversible data or history ops, (2) security/credential exposure, (3) unapproved shared side effects (`git push`, deploy, PR merge), or (4) genuine dead-end after 3 approach pivots (`Attack the Premise`).

## References
- [references/playbooks.md](./references/playbooks.md) - Step-by-step execution playbooks with ownership lines and literal `apex:*` agent routing
- [../apex-shared/engineering-principles.md](../apex-shared/engineering-principles.md) & [../apex-shared/triage-and-proof-rubrics.md](../apex-shared/triage-and-proof-rubrics.md)
