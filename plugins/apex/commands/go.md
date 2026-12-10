---
description: "Adaptive master orchestrator - triages Surgical vs Tactical vs Architectural work across adaptive/autopilot/collaborative gears, applies the Delegation Payoff Rule (lean or per-task subagents), proves runtime behavior, and unslops the diff"
argument-hint: "[--auto] [--inline] <task_goal_or_plan_path>"
---

# `/apex:go` - Adaptive Engineering Orchestrator

> **Ownership (`delegation="subagent"` default)**: You own architecture, Short Contracts / Plans, `.apex/ledger/`, `.apex/decisions.tsv`, and verdicts - **NEVER production code above `Surgical`** (unless `--inline` or `.apex/models.json` `delegation="inline"` is set).

Run the full Apex workflow (`${CLAUDE_PLUGIN_ROOT}/skills/apex-router/SKILL.md`) scaled proportionally to the task and active autonomy gear:

1. **Check Autonomy Gear & Plan Fast-Path**:
   - **If `--auto` is passed or `autonomy="autopilot"`**: Run `/apex:autopilot` (log Exit Predicate + delegation ruling in `.apex/decisions.tsv`; if given a plan path, run `task_brief.py` -> `apex:slice-builder` + `apex:spec-auditor` per task or joined wave directly; pause only on the 4 Hard Gates).
   - **If given an already-approved plan path (`docs/apex/plans/...` or `.superpowers/...`)**: Load `apex:execute` directly (never call `superpowers:*` skills).
   - **If `autonomy="collaborative"`**: Run `Surgical` (`1-2` known files, `<30 LOC`) inline (`0` `Agent` calls). On `Tactical` (Short Contract) and `Architectural` (Spec + Plan), present the contract/plan **plus** the **1. Subagent-driven (Recommended - loads `apex:execute`) vs 2. Inline (`--inline`)** execution choice, wait for explicit sign-off (plain `"approved"` defaults to Option 1: `apex:execute`), record the choice in `.apex/ledger/<slug>.md`, and execute.
   - **Otherwise (`adaptive` default)**, triage by blast radius and ambiguity:
     - `Surgical` (`1-2` already-known files AND `<30 LOC`, unambiguous): Restate goal + smallest fix -> implement inline (`0` `Agent` calls) -> run proof -> unslop -> report.
     - `Tactical` (`3-5` files OR `30-250 LOC`, clear): Post a 3-line **Short Contract** (*Goal / Non-Goals / Proof & Decomposition*) + checklist, then pick the mode by the Delegation Payoff Rule: `lean` for 1-2 tasks under ~150 LOC with no risky area (build inline, commit per task, one `apex:spec-auditor` plan audit), otherwise `subagent` (`apex:slice-builder` + `apex:spec-auditor` per task). `--inline` opts out.
     - `Architectural` (ambiguous why/scope, `6+` files / `>250 LOC`, or cross-cutting boundary): Run `/apex:spec` -> `/apex:plan` (ending with **1. Subagent-driven [Recommended - loads `apex:execute`] vs 2. Inline**; plain `"approved"` defaults to `apex:execute`) -> `/apex:execute`.
2. **Mid-Run Re-Triage**: If a `Surgical` edit touches a 3rd file or `>=30 LOC`, stop editing inline, post a **Short Contract** (waiting for sign-off if `collaborative`), and dispatch `apex:slice-builder`. If planless `Tactical` work passes `5` files or `250 LOC`, write a plan, get plan/mode approval (`adaptive`/`collaborative`), initialize `.apex/ledger/`, and switch to `/apex:execute`.
3. **Prove & Unslop**: Run `verify_evidence.py` (`--ship` when finishing a branch) + `lean_diff_check.py` (dispatching `apex:deslopper` above `Surgical`) before reporting completion with a **Verification Proof** block.
