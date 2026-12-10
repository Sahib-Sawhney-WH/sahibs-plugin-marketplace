---
description: "Configure cognitive multi-model routing (Scout, Builder, Judge & Arena), session activation (always vs on-demand), default autonomy gear (adaptive, autopilot, collaborative), and binary delegation (subagent vs inline) in .apex/models.json"
argument-hint: "[--preset balanced|max-rigor|fast|inherit] [--activation always|on-demand] [--autonomy adaptive|autopilot|collaborative] [--delegation subagent|inline]"
---

# `/apex:setup` - Configure Multi-Model Routing, Activation, Autonomy & Delegation

Configure role-based model assignments, session activation, workspace alignment gear, and binary delegation mode (`${CLAUDE_PLUGIN_ROOT}/skills/apex-model-routing/SKILL.md`):

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/configure_models.py" --preset balanced --activation always --autonomy adaptive --delegation subagent --emit-rules
```

### Enforcement Hooks on Other Agents
Claude Code enforces Apex rules through the plugin's hooks. To get the same guards (single git commands, Hard Gate approvals, shell-write and subagent-git blocks, orchestrator edit block mid-plan, plan block, ledger stop check) in Codex, Copilot CLI, Cursor, or Gemini CLI, install them once per machine (user-level config, nothing written into the repo; re-run after updating Apex):

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py" --host all
```

That is user scope (you, every repo). For everyone who clones the repo, use `--scope project --repo .` and commit `.apex/hooks/` and the agent configs; for you in this repo only, use `--scope local --repo .`. Antigravity has no user-level hook file, so it needs project or local scope.

Skip individual checks with `.apex/models.json` `"enforce": ["!<check-id>"]` (ids: `git-chain`, `hard-gates`, `shell-writes`, `subagent-git`, `orchestrator-edits`, `surgical-ceiling`, `plan-block`, `ledger-stop`) or turn all off with `"enforce": "off"`. Mark extra clusters as local for the `hard-gates` check with `"localKube": ["<context-name>", "~/path/to/kubeconfig-or-folder/"]`; clusters whose API server is loopback (`127.0.0.1`, `localhost`) are already local. Rerunning setup keeps `enforce` and `localKube`.

### Delegation Modes (`--delegation`)
- `subagent` (Default): `Surgical` (`1-2` known files, `<30 LOC`) runs inline (`0` `Agent` calls); above it the **Delegation Payoff Rule** applies: short `Tactical` work (1-2 tasks, `<=150` LOC, no risky area) runs `lean` (main session builds, one `apex:spec-auditor` plan audit), and longer, parallel, risky, or `Architectural` plans dispatch each task via `task_brief.py` to `apex:slice-builder` + `apex:spec-auditor`. `--inline` opts out per run. Also overridable per shell via `APEX_DELEGATION=subagent|inline`.
- `inline`: Executes tasks inline in the main conversation unless `--subagents`, `/apex:execute`, or `/apex:arena` is explicitly requested.

### Activation Modes (`--activation`)
- `always` (Default): Lightweight `SessionStart` router bootstrap and `PostToolUse` anti-slop guardrails run automatically.
- `on-demand`: `poteto-mode`-style explicit activation per repo; hooks stay dormant until you invoke `/apex:go`, `/apex:autopilot`, or another `/apex:*` command (also configurable via `APEX_ACTIVATION=on-demand`).

### Model Presets (`--preset`)
- `balanced` (Default): Fast `scout` (`haiku`/`flash`), balanced `builder` (`sonnet`/`inherit`), high-reasoning `judge` (`opus`/`pro`).
- `max-rigor`: High-reasoning frontier models across both `builder` and `judge` for critical systems.
- `fast`: Low-latency prototyping with a strong `judge` gate at completion.
- `inherit`: All subagents inherit the active session model.

### Autonomy Gears (`--autonomy`)
- `adaptive` (Default): `Surgical` (`1-2` known files, `<30 LOC`) runs inline; `Tactical` (`3-5` files or `30-250 LOC`) posts a 3-line **Short Contract** + dispatches `>=1` `apex:slice-builder` worker; `Architectural` (`6+` files / `>250 LOC` / boundary) runs Socratic spec + plan approval (asking *Subagent-driven [Recommended] vs Inline*, defaulting to Subagent-driven on plain approval).
- `autopilot`: Opt-in "Never Block on the Human" orchestrator (logs Exit Predicate + delegation ruling in `.apex/decisions.tsv`, runs `apex:scout` + `apex:spec-challenger` + per-task `apex:slice-builder` + `apex:spec-auditor`, pausing only on the 4 Hard Gates).
- `collaborative`: Presents a Short Contract or Spec/Plan + execution choice and waits for explicit approval on Tactical and Architectural tasks.
