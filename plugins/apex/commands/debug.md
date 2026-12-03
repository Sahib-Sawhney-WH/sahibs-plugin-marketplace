---
description: "Run 4-stage scientific root-cause debugging, parallel independent-domain triage, or live CPU/heap/SQLite trace forensics"
argument-hint: "<bug_failing_test_or_profile_path>"
---

# `/apex:debug` - Root-Cause & Runtime/Trace Forensics

Eliminate guess-and-patch debugging (`skills/apex-debug-and-forensics/SKILL.md` and `references/root-cause-and-bisect.md`):

1. **Reproduce & Instrument (or Profile)**:
   - Standard bug/test failure: Trigger on the matching surface and log boundary inputs/outputs on one run (if 3+ unrelated test domains fail independently, fan out one scoped agent per domain).
   - Live CPU spin / memory leak / UI jank (`runtime-forensics`): Capture a live CPU profile, heap snapshot, or CDP trace and reduce it inside a subagent.
   - Captured `.cpuprofile` / `.heapsnapshot` / `.json.gz` (`trace-forensics`): Load frames/nodes into SQLite inside a subagent, query hot paths or GC retainer chains to roots, and map back to `file:line`.
2. **Binary-Search Cause**: Compare against working paths and `git log -S` (`/apex:why`); split hypotheses until runtime evidence confirms the exact mechanism. Revert refuted probes.
3. **Fail-First Test -> Minimal Source Fix**: Lock a failing regression test first, fix the bug where bad state originates, and verify the full test suite passes.
4. **3-Strike Breaker**: After 2 failed fix attempts, **stop patching**, challenge the underlying premise, and report architectural findings.
