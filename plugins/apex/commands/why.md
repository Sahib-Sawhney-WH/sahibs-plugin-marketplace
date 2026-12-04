---
description: "Uncover why code or thresholds were designed a specific way from git history, commit messages, blame, and tests rather than guessing"
argument-hint: "<symbol_or_file>"
---

# `/apex:why` - Git & Design Rationale Archaeology

Answer *"why is X built this way?"* from the historical record (`${CLAUDE_PLUGIN_ROOT}/skills/apex-understand-and-codify/SKILL.md`):

1. Dispatch a read-only `apex:scout` (`subagent_type: "apex:scout"`) subagent to inspect `git log -S`, `git log -L`, commit messages, revert history, and regression tests touching the target.
2. Report cited author rationale separately from `[Inference]`, and state clearly what the historical record does not explain before you consider changing that code.
