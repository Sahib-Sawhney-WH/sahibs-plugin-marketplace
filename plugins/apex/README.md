# Apex — Adaptive Engineering OS (`v1.0.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Primary engineering workflow plugin** for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, GitHub Copilot, Windsurf, Cline, and OpenCode**.

**Apex** fuses the best of two worlds while eliminating their failure modes:
- **Never Build the Wrong Thing** (*Superpowers* lineage): `Look Before You Ask` Socratic discovery, `Goals / Non-Goals / Anti-Goals`, single-round Builder Checks, bite-sized plans with `Interfaces` & `Review Focus` failure modes, compaction-proof ledgers, and 4-stage scientific root-cause debugging—**scaled adaptively** so 5-line fixes aren't trapped in 25-minute planning loops!
- **Multi-Model Rigor, Hard Runtime Proof & Lean Code** (*pstack* lineage): Role-based cognitive model routing (`Scout` / `Builder` / `Judge` / `Arena`), 10 battle-tested playbooks (including the **7 Performance Mantras**, **Hillclimb** `decision.tsv` loops, and **5-Step Blast-Radius Proof Ladder**), proof-only `/apex:interrogate`, statechart invariant checking, `Subtract-Before-You-Add` (`comment-sicko` + `unslop`), and 4-level structural ratcheting (`/apex:codify`).

---

## Installation Across Coding Agents

### Claude Code (Marketplace)
```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install apex
```

### Universal Skills CLI (Claude Code, Cursor, Codex, Antigravity, Windsurf, Cline, Copilot, OpenCode)
```bash
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/apex
```

### Cursor Marketplace / Gemini CLI
- **Cursor**: Add `Sahib-Sawhney-WH/sahibs-plugin-marketplace` via `.cursor-plugin/marketplace.json`.
- **Gemini CLI**: `gemini extensions install https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace --path plugins/apex`

---

## What's Inside (`v1.0.0`)

### 1. Adaptive Complexity Triage (Always-On, Zero Friction)

| Tier | Scope | What Happens |
| :--- | :--- | :--- |
| **`SURGICAL`** | `<30 LOC`, 1–2 files, clear fix | Zero ceremony -> minimal root-cause edit -> runtime proof -> unslop -> report |
| **`TACTICAL`** | 2–6 files, clear goal | 3-line **Inline Contract** (*Goal / Non-Goals / Proof*) -> playbook execution -> proof -> unslop |
| **`ARCHITECTURAL`** | Ambiguous why/scope, API/schema boundary, 6+ files | **Socratic Spec Gate** (`Look Before You Ask` -> 2–3 approaches -> sign-off) -> **Plan** -> **Continuous Autonomous Execution** (`Rulings, not stalls`; opt-in worktrees only) |

### 2. 14 Slash Commands (`commands/`)

| Command | Purpose |
| :--- | :--- |
| `/apex:go` | Master adaptive orchestrator (triage -> playbook -> multi-model routing -> proof -> unslop) |
| `/apex:setup` | Configure cognitive multi-model routing (`balanced`, `max-rigor`, `fast`, `inherit`) via `configure_models.py` |
| `/apex:spec` | Socratic requirements discovery, `Anti-Goals`, competing types-first options & Builder Check |
| `/apex:plan` | Write & validate file-scoped plans with `Consumes/Produces` interfaces & `Review Focus` (`validate_plan.py`) |
| `/apex:execute` | Run a plan continuously with `.apex/ledger/` compaction recovery & 2-stage Spec + Judge reviews |
| `/apex:arena` | Spawn 2–3 parallel candidates in isolated worktrees, score via Cross-Judge, and graft the winner |
| `/apex:debug` | 4-stage scientific root-cause debugging + boundary instrumentation + 3-strike architecture reset |
| `/apex:statechart` | Render Mermaid statecharts and verify deadlock, duplicate-event, race, and partial-failure invariants |
| `/apex:interrogate` | Proof-only adversarial review where findings survive **only** when backed by a real failing execution |
| `/apex:prove` | Run `verify_evidence.py` (blocks vacuous `0 tests` runs), prove blast-radius safety facts, or scaffold `.apex/verify-app.md` |
| `/apex:unslop` | Run `lean_diff_check.py` + `deslopper` (`Subtract-Before-Add`, `MUST KILL` comment cleanup, prose unslop) |
| `/apex:how` | Context-guarded `scout` walkthrough of runtime architecture, data flow & module ownership |
| `/apex:why` | Git blame/commit archaeology separating recorded author rationale from `[Inference]` |
| `/apex:codify` | Eliminate recurring mistakes via the 4-level hierarchy (`Architecture -> Types -> Self-Fixing Lint -> Test`) |

### 3. 10 Modular Skills (`skills/`) & 6 Specialized Subagents (`agents/`)

- **Skills**: `apex-router`, `apex-spec-and-plan`, `apex-model-routing`, `apex-execute-and-tdd`, `apex-debug-and-forensics`, `apex-verify-and-prove`, `apex-lean-and-unslop`, `apex-review-and-arena`, `apex-understand-and-codify`, and `apex-shared`.
- **Subagents**: `scout`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, and `deslopper`.

### 4. Dual Lifecycle Hooks & CLI Verification Tools

- `hooks/session-bootstrap.mjs` (`SessionStart`) + `hooks/post-edit-lean-guard.mjs` (`PostToolUse` real-time truncation stub, swallowed-exception & plan validator).
- `lean_diff_check.py`, `verify_evidence.py`, `validate_plan.py`, `configure_models.py`, and `validate-plugin.mjs`.

---

## Verification & Self-Tests

```bash
node scripts/validate-plugin.mjs
python scripts/configure_models.py --self-test
python skills/apex-lean-and-unslop/scripts/lean_diff_check.py --self-test
python skills/apex-verify-and-prove/scripts/verify_evidence.py --self-test
python skills/apex-spec-and-plan/scripts/validate_plan.py --self-test
python -m pytest tests
```

See [COMPATIBILITY.md](./COMPATIBILITY.md), [CONTRIBUTING.md](./CONTRIBUTING.md), and [LICENSE](./LICENSE) (MIT, with upstream inspiration credits to Jesse Vincent's `obra/superpowers` and Lauren Tan's `cursor/plugins/pstack`).
