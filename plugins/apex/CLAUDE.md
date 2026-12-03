# CLAUDE.md — Apex Adaptive Engineering OS

Follow [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **14 Slash Commands**: `/apex:go`, `/apex:setup`, `/apex:spec`, `/apex:plan`, `/apex:execute`, `/apex:arena`, `/apex:debug`, `/apex:statechart`, `/apex:interrogate`, `/apex:prove`, `/apex:unslop`, `/apex:how`, `/apex:why`, `/apex:codify`.
- **6 Specialized Subagents**: `scout`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, and `deslopper`.
- **Lifecycle Hooks**: `SessionStart` (`hooks/session-bootstrap.mjs`) loads adaptive triage & `.apex/models.json` routing; `PostToolUse` (`hooks/post-edit-lean-guard.mjs`) blocks truncation placeholders, silent swallowed exceptions, and `debugger;` artifacts in real time.
