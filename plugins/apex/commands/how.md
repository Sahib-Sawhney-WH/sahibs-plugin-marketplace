---
description: "Trace how a subsystem works at runtime (entry points, data shapes, state transitions, and ownership boundaries) via a context-guarded Scout walkthrough"
argument-hint: "<question_or_subsystem>"
---

# `/apex:how` — Runtime Architecture & Ownership Trace

Answer *"how does X work?"* or *"where should Y live?"* (`skills/apex-understand-and-codify/SKILL.md`):

1. Dispatch a read-only `scout` subagent to trace the subsystem end-to-end (keeping bulk file reads out of the main chat context).
2. Return a clear senior-engineer mental model covering **Entry Points**, **Core Data Shapes**, **Execution & State Flow** (with `file:line` citations), and **Module Ownership Boundaries**.
