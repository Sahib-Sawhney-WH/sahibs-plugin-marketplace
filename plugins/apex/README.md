# Apex - Adaptive Engineering OS (`v1.1.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Primary engineering workflow plugin** for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, GitHub Copilot, Windsurf, Cline, and OpenCode**.

**Apex** fuses the best of two worlds into one conflict-free system:
- **Never Build the Wrong Thing** (*Superpowers* lineage): `Look Before You Ask` Socratic discovery, domain-vocabulary reframing, `Goals / Non-Goals / Anti-Goals`, cold-reader `spec-challenger` Builder Checks, bite-sized plans with `Interfaces` & `Review Focus` failure modes, compaction-proof ledgers, and 4-stage scientific root-cause debugging, **scaled adaptively** so 5-line fixes never drown in ceremony.
- **Autonomy, Multi-Model Rigor, Hard Proof & Lean Code** (*pstack* lineage): First-class opt-in **"Never Block on the Human" (`autopilot`)** gear with append-only `.apex/decisions.tsv` audit trails (`log_decision.py`), role-based cognitive model routing (`Scout` / `Builder` / `Judge` / `Arena`), 12 battle-tested playbooks (including `Figure-It-Out`, the **7 Performance Mantras**, **Hillclimb**, and the **5-Step Blast-Radius Proof Ladder**), **7-Question Benchmark Vetting**, proof-only `/apex:interrogate`, statechart invariant checking, `Subtract-Before-You-Add` (`lean_diff_check.py`), and 4-level structural ratcheting (`/apex:codify`).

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

## What's Inside (`v1.1.0`)

### 1. Three-Gear Autonomy, Adaptive Triage & On-Demand Activation

Configure persistently per repo via `/apex:setup --activation <always|on-demand> --autonomy <adaptive|autopilot|collaborative>` (default: `always` + `adaptive`; switch to `--activation on-demand` for `poteto-mode`-style explicit `/apex:*` activation only) or invoke per-session:

| Gear / Tier | Scope | What Happens |
| :--- | :--- | :--- |
| **`adaptive` - `SURGICAL`** | `<30 LOC`, 1-2 files, clear fix | Zero ceremony -> minimal root-cause edit -> runtime proof -> unslop -> report |
| **`adaptive` - `TACTICAL`** | `2-6` files, clear goal | 3-line **Inline Contract** (*Goal / Non-Goals / Proof*) -> playbook execution -> proof -> unslop |
| **`adaptive` - `ARCHITECTURAL`** | Ambiguous why/scope, API/schema boundary, 6+ files | **Socratic Spec Gate** (`Look Before You Ask` -> domain reframing -> 2-3 approaches -> sign-off) -> **Plan** -> **Continuous Execution** (`Rulings, not stalls`) |
| **`autopilot` (Opt-In)** | `/apex:autopilot`, `/apex:go --auto`, or *"don't block"* | **Never Block on the Human**: `scout` + falsifiable **Exit Predicate** + internal `spec-challenger` self-review + prototype empirical forks + `.apex/decisions.tsv` trail; pauses **only** on the **4 Hard Gates** |
| **`collaborative` (Opt-In)** | `--autonomy collaborative` | Human sign-off on spec & verification contract before Tactical and Architectural edits |

### 2. 17 Slash Commands (`commands/`)

| Command | Purpose |
| :--- | :--- |
| `/apex:go` | Master adaptive orchestrator (`--auto` switches directly into Never-Block Autopilot) |
| `/apex:autopilot` | Opt-in "Never Block on the Human" end-to-end runner (`scout` + `spec-challenger` + `.apex/decisions.tsv` + 4 Hard Gates) |
| `/apex:catchup` | Plain-English read-only summary since your last message (shipped outcomes, proof, `.apex/decisions.tsv` rulings, and open human calls) |
| `/apex:pause` | Stop cleanly at an atomic boundary, cancel child tasks, log a `pause` marker, and write a cold-start resume note |
| `/apex:setup` | Configure multi-model presets (`balanced`, `max-rigor`, `fast`, `inherit`) and `--autonomy` in `.apex/models.json` |
| `/apex:spec` | Socratic requirements discovery, domain-vocabulary reframing, `Anti-Goals`, types-first options & Builder Check |
| `/apex:plan` | Write & validate file-scoped plans with `Consumes/Produces` interfaces & `Review Focus` (`validate_plan.py`) |
| `/apex:execute` | Run a plan continuously with `.apex/ledger/` compaction recovery, `.apex/decisions.tsv` logging & 2-stage reviews |
| `/apex:arena` | Spawn 2-3 parallel candidates in isolated worktrees, score via Cross-Judge, and graft the winner |
| `/apex:debug` | 4-stage scientific root-cause debugging + parallel independent-domain triage + 3-strike architecture reset |
| `/apex:statechart` | Render Mermaid statecharts and verify deadlock, duplicate-event, race, and partial-failure invariants |
| `/apex:interrogate` | Proof-only adversarial review where findings survive **only** when backed by a real failing execution |
| `/apex:prove` | Run `verify_evidence.py` (blocks vacuous `0 tests` runs), vet perf claims via the 7-Question Benchmark Checklist, or scaffold `.apex/verify-app.md` |
| `/apex:unslop` | Run `lean_diff_check.py` + `deslopper` (`Subtract-Before-Add`, `MUST KILL` comment cleanup, prose unslop) |
| `/apex:how` | Context-guarded `scout` walkthrough of runtime architecture, data flow & module ownership |
| `/apex:why` | Git blame/commit archaeology separating recorded author rationale from `[Inference]` |
| `/apex:codify` | Eliminate recurring mistakes via the 4-level hierarchy (`Architecture -> Types -> Self-Fixing Lint -> Test`) |

### 3. 10 Modular Skills (`skills/`) & 6 Specialized Subagents (`agents/`)

- **Skills**: `apex-router`, `apex-spec-and-plan`, `apex-model-routing`, `apex-execute-and-tdd`, `apex-debug-and-forensics`, `apex-verify-and-prove`, `apex-lean-and-unslop`, `apex-review-and-arena`, `apex-understand-and-codify`, and `apex-shared`.
- **Subagents**: `scout`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, and `deslopper`.

### 4. Dual Lifecycle Hooks & Zero-Dependency CLI Tools

- `hooks/session-bootstrap.mjs` (`SessionStart`) + `hooks/post-edit-lean-guard.mjs` (`PostToolUse` real-time truncation stub, swallowed-exception & plan validator).
- `configure_models.py`, `log_decision.py`, `lean_diff_check.py`, `verify_evidence.py`, `validate_plan.py`, and `validate-plugin.mjs`.

---

## Verification & Self-Tests

```bash
node scripts/validate-plugin.mjs
python scripts/configure_models.py --self-test
python skills/apex-execute-and-tdd/scripts/log_decision.py --self-test
python skills/apex-lean-and-unslop/scripts/lean_diff_check.py --self-test
python skills/apex-verify-and-prove/scripts/verify_evidence.py --self-test
python skills/apex-spec-and-plan/scripts/validate_plan.py --self-test
python -m pytest tests
```

See [COMPATIBILITY.md](./COMPATIBILITY.md), [CONTRIBUTING.md](./CONTRIBUTING.md), and [LICENSE](./LICENSE) (MIT, with upstream inspiration credits to Jesse Vincent's `obra/superpowers` and Lauren Tan's `cursor/plugins/pstack`).
