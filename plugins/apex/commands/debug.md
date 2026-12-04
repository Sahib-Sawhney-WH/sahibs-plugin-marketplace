---
description: "Run 4-stage scientific root-cause debugging, parallel independent-domain triage, or live CPU/heap/SQLite trace forensics"
argument-hint: "<bug_failing_test_or_profile_path>"
---

# `/apex:debug` - Root-Cause & Runtime/Trace Forensics

Eliminate guess-and-patch debugging (`skills/apex-debug-and-forensics/SKILL.md` and `references/root-cause-and-bisect.md`):

1. **Context-Firewalled Reproduce & Instrument (`investigator`)**:
   - Standard bug/test failure: Whenever verbose stack traces/test logs, unfamiliar modules, or `git bisect` are involved, dispatch **`investigator`** (`Read`/`Glob`/`Grep`/`Bash`, `<250` words) to run Phases 1-2 inside an isolated window so 500-line traces and refuted hypotheses stay out of main context (if 3+ unrelated test domains fail independently, fan out one `investigator` per domain).
   - Live CPU spin / memory leak / UI jank (`runtime-forensics`): Capture a live CPU profile, heap snapshot, or CDP trace and reduce it inside `investigator`.
   - Captured `.cpuprofile` / `.heapsnapshot` / `.json.gz` (`trace-forensics`): Load frames/nodes into SQLite inside `investigator`, query hot paths or GC retainer chains to roots, and map back to `file:line`.
2. **Binary-Search Cause**: Compare against working paths and `git log -S` (`/apex:why`); split hypotheses until runtime evidence confirms the exact mechanism. Revert refuted probes.
3. **Fail-First Test -> Minimal Source Fix**: Lock a narrow regression test passing the Test Admission Gate (or 1 row in an existing parametrized table), fix the bug where bad state originates, and verify the tiered test gate passes.
4. **3-Strike Breaker**: After 2 failed fix attempts, **stop patching**, challenge the underlying premise, and report architectural findings.
