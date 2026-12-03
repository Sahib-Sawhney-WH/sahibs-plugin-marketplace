---
description: "Run 4-stage scientific root-cause debugging (reproduce, boundary trace, binary-search hypothesis test, fail-first regression test & source fix)"
argument-hint: "<bug_or_failing_test>"
---

# `/apex:debug` - Scientific Root-Cause Forensics

Eliminate guess-and-patch debugging (`skills/apex-debug-and-forensics/SKILL.md`):

1. **Reproduce & Instrument**: Trigger the exact failure on the matching surface; log multi-component boundary inputs/outputs on one run to isolate the failing hop.
2. **Binary-Search Cause**: Compare against working paths and `git log -S` (`/apex:why`); split hypotheses until runtime evidence confirms the exact mechanism. Revert refuted probes.
3. **Fail-First Test -> Minimal Source Fix**: Lock a failing regression test first, fix the bug where bad state originates (never a downstream symptom mask), and verify the full test suite passes.
4. **3-Strike Breaker**: After 2 failed fix attempts, **stop patching**, challenge the underlying premise, and report architectural findings.
