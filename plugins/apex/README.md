# Apex (`v1.2.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

Scales spec and verification rigor to task size, with role-based multi-model routing, anti-slop code checks, and an opt-in autopilot that logs every decision.

Built from [`obra/superpowers`](https://github.com/obra/superpowers) and [`cursor/plugins/pstack`](https://github.com/cursor/plugins/tree/main/pstack) for Claude Code, Antigravity, Cursor, Gemini CLI, Codex, Copilot, Windsurf, Cline, and OpenCode.

---

## Install

```bash
# Claude Code Marketplace
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install apex@sahibs-plugin-marketplace

# Universal Skills CLI (Claude Code, Cursor, Codex, Antigravity, Copilot, Windsurf, Cline, OpenCode)
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/apex

# Gemini CLI
gemini extensions install https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace --path plugins/apex
```

For Cursor marketplace installs, add `Sahib-Sawhney-WH/sahibs-plugin-marketplace` via `.cursor-plugin/marketplace.json`.

> **Migrating from `superpowers` or `pstack`**: Apex replaces both. Disable or uninstall `superpowers` first (`/plugin disable superpowers`) so its startup hook does not conflict with Apex's fast-track rules on small edits.

---

## How It Works (`v1.2.1`)

Small changes should not get stuck in a 20-minute spec loop, and large changes should not start coding on a guess. By default (`adaptive`), Apex sizes the workflow to the task:

| Tier / Mode | When It Runs | What Happens |
| :--- | :--- | :--- |
| `Surgical` | `<30 LOC`, 1-2 files, clear fix | Edit directly, run a real verification command, strip slop, report. |
| `Tactical` | `2-6` files, clear goal | State a 3-line Goal / Non-Goals / Proof contract, run the matching playbook, verify. |
| `Architectural` | Ambiguous scope, API/schema boundary, `6+` files | Read the repo first, align on a short spec and trade-offs, write a file-scoped plan, then execute without stopping on reversible steps. |
| `Autopilot` (opt-in) | `/apex:autopilot`, `/apex:go --auto`, or *"don't block"* | Self-grounds in the repo, runs a cold `spec-challenger` pass on its own plan, prototypes empirical forks, logs every choice to `.apex/decisions.tsv`, and pauses only on destructive, security, shared-deploy, or 3-pivot dead-end gates. |

Guardrails are active by default (`--activation always`), and the edit hook runs in Node.js (~30-40ms per edit, no Python startup). To keep Apex dormant in a repo until you type `/apex:*`, run `/apex:setup --activation on-demand`.

---

## Commands (`21`)

| Command | Purpose |
| :--- | :--- |
| `/apex:go` | Triage task size, pick a playbook, route subagents, and verify (`--auto` runs autopilot) |
| `/apex:autopilot` | Run end-to-end without blocking on Q&A, logging rulings to `.apex/decisions.tsv` |
| `/apex:catchup` | Read-only plain-English summary of what changed, what passed, and any open calls |
| `/apex:pause` | Stop at a clean boundary and write a cold-start resume note in `.apex/ledger/` |
| `/apex:ship` | Finish a branch safely, open a `<40`-line PR briefing, or `--babysit <pr>` through CI and review threads |
| `/apex:setup` | Configure model presets (`balanced`, `max-rigor`, `fast`, `inherit`), `--activation`, and `--autonomy` |
| `/apex:spec` | Clarify goals, non-goals, domain terms, and competing designs before coding |
| `/apex:sharpen` | Rewrite a rough prompt to go deeper (expert checks, primary artifacts, and empirical prototypes) |
| `/apex:plan` | Write and validate file-scoped task plans (`validate_plan.py`) |
| `/apex:execute` | Execute a plan via scoped `slice-builder` workers and two-stage review |
| `/apex:arena` | Compare 2-3 parallel implementations in isolated worktrees and keep the best parts |
| `/apex:debug` | Reproduce, trace boundaries, binary-search root cause, or inspect live CPU/heap/SQLite profile captures |
| `/apex:statechart` | Map Mermaid state transitions and check deadlocks, duplicate events, and partial failures |
| `/apex:interrogate` | Adversarial review where findings survive only when proven by a real run |
| `/apex:prove` | Run `verify_evidence.py` (rejects `0 tests` runs) and check benchmark claims |
| `/apex:unslop` | Remove narration comments, dead wrappers, and swallowed errors (`lean_diff_check.py`) + clean up doc/PR prose |
| `/apex:how` | Trace runtime behavior and module boundaries via a read-only `scout` subagent |
| `/apex:why` | Trace `git log` / blame history, separating commit evidence from inference |
| `/apex:teach` | Explain how and why a subsystem works in plain English with progressive build-up diagrams |
| `/apex:reflect` | Mine the current session for durable lessons and route them to structural checks or local skill updates |
| `/apex:codify` | Turn recurring bugs or corrections into types, lint checks, or tests |

---

## Components

- **10 skills (`skills/`)**: `apex-router`, `apex-spec-and-plan`, `apex-model-routing`, `apex-execute-and-tdd`, `apex-debug-and-forensics`, `apex-verify-and-prove`, `apex-lean-and-unslop`, `apex-review-and-arena`, `apex-understand-and-codify`, `apex-shared`.
- **6 subagents (`agents/`)**: `scout`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, `deslopper`.
- **2 hooks (`hooks/`)**: `session-bootstrap.mjs` (`SessionStart` for Claude Code, Cursor, and Copilot CLI) and `post-edit-lean-guard.mjs` (`PostToolUse`, Node.js).
- **5 stdlib Python CLI scripts**: `configure_models.py`, `log_decision.py`, `lean_diff_check.py`, `verify_evidence.py`, `validate_plan.py`.

---

## Verify Locally

```bash
node scripts/validate-plugin.mjs
python scripts/configure_models.py --self-test
python skills/apex-execute-and-tdd/scripts/log_decision.py --self-test
python skills/apex-lean-and-unslop/scripts/lean_diff_check.py --self-test
python skills/apex-verify-and-prove/scripts/verify_evidence.py --self-test
python skills/apex-spec-and-plan/scripts/validate_plan.py --self-test
python -m pytest tests
```

See [COMPATIBILITY.md](./COMPATIBILITY.md), [CONTRIBUTING.md](./CONTRIBUTING.md), and [LICENSE](./LICENSE) (MIT, with credit to Jesse Vincent's `obra/superpowers` and Lauren Tan's `cursor/plugins/pstack`).
