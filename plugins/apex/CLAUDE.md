# CLAUDE.md - Apex

Follow [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **21 Slash Commands**: `/apex:go`, `/apex:autopilot`, `/apex:catchup`, `/apex:pause`, `/apex:ship`, `/apex:setup`, `/apex:spec`, `/apex:sharpen`, `/apex:plan`, `/apex:execute`, `/apex:arena`, `/apex:debug`, `/apex:statechart`, `/apex:interrogate`, `/apex:prove`, `/apex:unslop`, `/apex:how`, `/apex:why`, `/apex:teach`, `/apex:reflect`, `/apex:codify`.
- **6 Subagents**: `scout`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, and `deslopper`.
- **Lifecycle Hooks**: `SessionStart` (`hooks/session-bootstrap.mjs`) loads 3-gear autonomy (`adaptive` | `autopilot` | `collaborative`) & `.apex/models.json` routing; `PostToolUse` (`hooks/post-edit-lean-guard.mjs`) checks edits in Node.js for truncation stubs, swallowed exceptions, `debugger;` traps, and vague plan steps.
