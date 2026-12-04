# CLAUDE.md - Apex

Follow [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **21 Slash Commands**: `/apex:go`, `/apex:autopilot`, `/apex:catchup`, `/apex:pause`, `/apex:ship`, `/apex:setup`, `/apex:spec`, `/apex:sharpen`, `/apex:plan`, `/apex:execute`, `/apex:arena`, `/apex:debug`, `/apex:statechart`, `/apex:interrogate`, `/apex:prove`, `/apex:unslop`, `/apex:how`, `/apex:why`, `/apex:teach`, `/apex:reflect`, `/apex:codify`.
- **7 Subagents**: `scout`, `investigator`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, and `deslopper` (each with lean startup context, tuned `effort:`, and on-demand `Skill` access).
- **Lifecycle Hooks & Scanners**: `SessionStart` (`hooks/session-bootstrap.mjs`) loads 3-gear Thin-Orchestrator autonomy (`adaptive` | `autopilot` | `collaborative`), `.apex/models.json` routing, and Lean Test Admission rules; `PostToolUse` (`hooks/post-edit-lean-guard.mjs`) checks edits in Node.js (~30-40ms) for truncation stubs, swallowed exceptions, `debugger;` traps, and vague plan steps, paired with `lean_diff_check.py` (`SLOP-001..005` + `TEST-001..003`) and `verify_evidence.py` (`EVD-001..002`).
