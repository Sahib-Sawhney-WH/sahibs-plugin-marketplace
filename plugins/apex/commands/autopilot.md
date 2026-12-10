---
description: "Opt-in 'Never Block on the Human' autonomous runner - logs delegation ruling to .apex/decisions.tsv, runs plans or goals via per-task apex:slice-builder + apex:spec-auditor workers, proves runtime behavior, and pauses ONLY on the 4 Hard Gates"
argument-hint: "[--inline] <goal_or_plan_path>"
---

# `/apex:autopilot` - Never-Block Autonomous Execution

> **Ownership**: You own the architecture, plan, `.apex/ledger/`, `.apex/decisions.tsv`, and verdicts - **NEVER write multi-task or above-`Surgical` implementation code in the main chat** (unless `--inline` is passed or `.apex/models.json` sets `"delegation": "inline"`).

Execute the target goal or plan end-to-end under the **`autopilot`** gear (`${CLAUDE_PLUGIN_ROOT}/skills/apex-router/references/playbooks.md`) without blocking on human Q&A:

1. **Log Exit Predicate & Delegation Ruling First**:
   - Resolve `delegation` (`"subagent"` default from `.apex/models.json`, or `"inline"` if `--inline` is passed) and log both `start` and `ruling` rows immediately via separate plain commands:
     ```bash
     python "${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/scripts/log_decision.py" --start "Exit Predicate: <exact checks>"
     ```
     ```bash
     python "${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/scripts/log_decision.py" --phase ruling --decision "Execution Mode: subagent (per-task apex:slice-builder + apex:spec-auditor)" --why "Delegation Payoff Rule: 4 tasks, ~300 LOC, past the lean limit" --result kept
     ```
   - **If given an existing plan path (`docs/apex/plans/...` or `.superpowers/...`)**: Load `apex:execute`, initialize `.apex/ledger/<plan-slug>.md` (`Execution Mode: subagent (source: autopilot)`), emit `.apex/briefs/{plan-context,constraints,task-*}.md` via `task_brief.py <plan_path> --emit-all .apex/briefs`, and jump directly to Step 3 (never call `superpowers:*` skills)!
2. **Self-Ground & Prevent Dumb Shapes (`apex:scout` + `apex:spec-challenger`)**:
   - Resolve role models from `.apex/models.json` (`roles.scout.claude`, `roles.builder.claude`, `roles.judge.claude`; omit `model` when `"inherit"`, `balanced` defaults `"haiku"` / `"sonnet"` / `"opus"`).
   - Dispatch `apex:scout` (`subagent_type: "apex:scout"`) to inspect referenced files, verbatim `file:line` boundary signatures, conventions, and `git log` (`Look Before You Ask`).
   - Sketch a **Minimal Baseline** vs **Clean Domain Shape**. Above `Surgical`, run `apex:spec-challenger` (`subagent_type: "apex:spec-challenger"`) cold against your draft plan/contract, record rulings in `.apex/decisions.tsv`, and save a verifiable plan (`docs/apex/plans/YYYY-MM-DD-<slug>.md`) when multi-task (`validate_plan.py`).
3. **Execute Every Task via `apex:slice-builder` -> Per-Task Commit -> `apex:spec-auditor`**:
   - Emit shared context, constraints, and task briefs (`python "${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/scripts/task_brief.py" <plan> --emit-all .apex/briefs`), and use **plain, single git commands only** (never `&&` chains).
   - Above `Surgical` (`1-2` known files, `<30 LOC`), pick the mode by the Delegation Payoff Rule: in `lean`, build it yourself and run one `apex:spec-auditor` plan audit; in `subagent`, dispatch each task via `Agent` (`subagent_type: "apex:slice-builder"`, `builder` role model). In `parallel-wave`, builders run only their target test(s) and **leave changes uncommitted**; at wave join, the orchestrator runs the suite gate and commits **each task's `Files Owned` individually** so every task gets one clean `<base>..<head>` commit range in `.apex/ledger/`, followed by `Agent` (`subagent_type: "apex:spec-auditor"`, `judge` role model) on each task's commit range.
   - Settle empirical forks via bounded spikes/benchmarks and fix mid-run fixture/import hurdles via `apex:slice-builder`, logging every ruling in `.apex/decisions.tsv`. A `--why` that leans on users, customers, production data, deployments or compatibility needs `--evidence` or `--assumption` (`DEC-001`); never invent one.
4. **Pause ONLY on the 4 Hard Gates**:
   - (1) Destructive/irreversible data, schema, or git-history operations, (2) credential/auth/security exposure, (3) unapproved shared `git push`, deploy, or PR merge, or (4) genuine dead-end after 3 distinct approach pivots.
5. **Prove, Unslop & Present Catch-Up Receipt**:
   - Dispatch `apex:deslopper` on diffs `>=80` LOC (or run `lean_diff_check.py --git` directly on smaller diffs), invoke `apex:adversarial-judge` on high-risk or `Architectural` diffs, run `verify_evidence.py --ship`, and conclude with a **Verification Proof** block plus `log_decision.py --summary`.
