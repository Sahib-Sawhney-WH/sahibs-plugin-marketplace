---
description: "Explain how and why a subsystem or change works in plain English using scout traces, git archaeology, and step-by-step progressive diagrams"
argument-hint: "<subsystem_file_or_change>"
---

# `/apex:teach` - Plain-English Subsystem Walkthrough

Explain what the target is, how it works, and why it is shaped that way (`${CLAUDE_PLUGIN_ROOT}/skills/apex-understand-and-codify/SKILL.md`):

1. Run `/apex:how` (runtime flow) and `/apex:why` (`git log -S` / blame history) in parallel via read-only `apex:scout` (`subagent_type: "apex:scout"`) subagents, preserving confidence labels (`[Inference]`) from `/apex:why`.
2. Open with a plain 1-2 sentence definition in everyday engineering language, then tie it to the exact code in front of you. Skip lecture/quiz filler (`"Pause"`, `"the key insight"`).
3. For systems with 3+ moving parts, draw **progressive build-up Mermaid diagrams** (`A -> B`, then redraw `A -> B -> C`, then add the failure/return edge) instead of dumping one dense all-at-once diagram.
