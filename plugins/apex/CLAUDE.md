# CLAUDE.md - Apex

Follow [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **21 Slash Commands**: `/apex:go`, `/apex:autopilot`, `/apex:catchup`, `/apex:pause`, `/apex:ship`, `/apex:setup`, `/apex:spec`, `/apex:sharpen`, `/apex:plan`, `/apex:execute`, `/apex:arena`, `/apex:debug`, `/apex:statechart`, `/apex:interrogate`, `/apex:prove`, `/apex:unslop`, `/apex:how`, `/apex:why`, `/apex:teach`, `/apex:reflect`, `/apex:codify`.
- **7 Subagents (`apex:<name>`)**: `apex:scout`, `apex:investigator`, `apex:spec-challenger`, `apex:slice-builder`, `apex:spec-auditor`, `apex:adversarial-judge`, and `apex:deslopper` (1-worker floor above `Surgical`; every plan task extracted via `task_brief.py` dispatches to `apex:slice-builder` + `apex:spec-auditor`).
- **Lifecycle Hooks & Scanners**: `SessionStart` (`hooks/session-bootstrap.mjs`) loads minimal router bootstrap (`adaptive` | `autopilot` | `collaborative`, Subagent Bypass, and binary `delegation` rule from `.apex/models.json`); `PostToolUse` (`hooks/post-edit-lean-guard.mjs`) checks edits in Node.js (~30-40ms) for truncation stubs, swallowed exceptions, `debugger;` traps, and vague plan steps, paired with `task_brief.py`, `lean_diff_check.py` (`SLOP-001..005` + `TEST-001..003`), and `verify_evidence.py` (`EVD-001..002`).
