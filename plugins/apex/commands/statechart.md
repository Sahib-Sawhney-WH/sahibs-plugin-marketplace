---
description: "Extract states, events, and guards into a Mermaid statechart and check deadlock, duplicate-event, race, and partial-failure invariants"
argument-hint: "<module_or_flow>"
---

# `/apex:statechart` - State Machine & Invariant Analyzer

Audit stateful workflows, UIs, protocols, or retry loops (`${CLAUDE_PLUGIN_ROOT}/skills/apex-verify-and-prove/SKILL.md`):

1. Map all **States**, **Events**, **Guards (`[when ...]`)**, and **Terminal States** from the code or spec into a clean Mermaid `stateDiagram-v2`.
2. Check every state against 4 failure classes: (a) Deadlock / missing timeout exit, (b) Duplicate or out-of-order event delivery, (c) Partial failure mid-transition, and (d) Illegal concurrent state combinations.
3. Replay any broken invariant path as a concrete test against the real code.
