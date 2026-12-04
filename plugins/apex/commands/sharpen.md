---
description: "Make a rough prompt deeper (not bigger) by naming expert checks, raw source artifacts, empirical prototypes, and external proof criteria"
argument-hint: "<draft_prompt_or_goal>"
---

# `/apex:sharpen` - Deepen a Task Prompt

Upgrade the user's draft prompt so the task goes deeper rather than broader (`${CLAUDE_PLUGIN_ROOT}/skills/apex-spec-and-plan/SKILL.md` Part 3):

1. State what a top specialist in this domain would verify here that the draft prompt leaves out.
2. Name the rawest primary artifact to inspect (live wire payload, schema, profile capture, git history, benchmark) instead of pre-digested summaries.
3. Name the specific tools and checks to use, and state what independent signal proves the result is right.
4. Rewrite the prompt to ask for that depth, instructing the agent to prototype any choice an experiment can settle and leave only genuine product/preference calls for the human.
