# CLAUDE.md - Apex Adaptive Engineering OS

Follow [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **17 Slash Commands**: `/apex:go`, `/apex:autopilot`, `/apex:catchup`, `/apex:pause`, `/apex:setup`, `/apex:spec`, `/apex:plan`, `/apex:execute`, `/apex:arena`, `/apex:debug`, `/apex:statechart`, `/apex:interrogate`, `/apex:prove`, `/apex:unslop`, `/apex:how`, `/apex:why`, `/apex:codify`.
- **6 Specialized Subagents**: `scout`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, and `deslopper`.
- **Lifecycle Hooks**: `SessionStart` (`hooks/session-bootstrap.mjs`) loads 3-gear autonomy (`adaptive` | `autopilot` | `collaborative`) & `.apex/models.json` routing; `PostToolUse` (`hooks/post-edit-lean-guard.mjs`) blocks truncation placeholders, silent swallowed exceptions, and `debugger;` artifacts in real time.
