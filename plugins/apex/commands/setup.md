---
description: "Configure cognitive multi-model routing (Scout, Builder, Judge & Arena), session activation (always vs on-demand), and default autonomy gear (adaptive, autopilot, collaborative) in .apex/models.json"
argument-hint: "[--preset balanced|max-rigor|fast|inherit] [--activation always|on-demand] [--autonomy adaptive|autopilot|collaborative]"
---

# `/apex:setup` - Configure Multi-Model Routing, Activation & Autonomy

Configure role-based model assignments, session activation, and workspace alignment defaults (`skills/apex-model-routing/SKILL.md`):

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/configure_models.py" --preset balanced --activation always --autonomy adaptive --emit-rules
```

### Activation Modes (`--activation`)
- `always` (Default): Lightweight `SessionStart` adaptive triage and `PostToolUse` anti-slop guardrails run automatically.
- `on-demand`: `poteto-mode`-style explicit activation per repo; hooks stay completely dormant until you invoke `/apex:go`, `/apex:autopilot`, or another `/apex:*` command (also configurable per shell via `APEX_ACTIVATION=on-demand`).

### Model Presets (`--preset`)
- `balanced` (Default): Fast `scout` (`haiku`/`flash`), balanced `builder` (`sonnet`/`inherit`), high-reasoning `judge` (`opus`/`pro`).
- `max-rigor`: High-reasoning frontier models across both `builder` and `judge` for critical systems.
- `fast`: Low-latency prototyping with a strong `judge` gate at completion.
- `inherit`: All subagents inherit the active session model.

### Autonomy Gears (`--autonomy`)
- `adaptive` (Default): Surgical (`1-2` known files, `<30 LOC`) runs inline; Tactical (`3-5` files or `30-250 LOC`) posts a 3-line contract + task list and delegates high-output phases (`scout`, `investigator`, `slice-builder`, `deslopper`); Architectural (`6+` files / `>250 LOC` / boundary) runs Socratic spec + trade-offs before ledger-backed execution.
- `autopilot`: Opt-in "Never Block on the Human" Thin Orchestrator (`scout` + internal `spec-challenger` + contract-pinned `slice-builder` workers + `.apex/decisions.tsv`, pausing only on the 4 Hard Gates).
- `collaborative`: Presents a concise spec & verification contract and waits for approval on Tactical and Architectural tasks.
