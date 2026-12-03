---
description: "Run lean_diff_check.py, Subtract-Before-Add refactoring, MUST-KILL comment/workaround cleanup, and AI prose unslopping across the current diff"
argument-hint: "[path_or_--git]"
---

# `/apex:unslop` — Lean Diff, Comment Sicko & Prose Cleanup

Strip AI bloat, dead abstractions, and narration noise (`skills/apex-lean-and-unslop/SKILL.md`):

1. Run automated code slop scan:
   ```bash
   python skills/apex-lean-and-unslop/scripts/lean_diff_check.py --git
   ```
2. Dispatch `deslopper` (or apply directly on small diffs) to:
   - Delete AI step-narration comments, commented-out corpses, debug prints, and unapproved `@ts-ignore` / `# noqa` suppressions.
   - Reshape `MUST KILL` internal surprises so the code needs zero prose alibis.
   - Inline single-caller pass-through wrappers and delete legacy compatibility shims while keeping all pinned tests green!
3. Rewrite modified docs/PR text through the `unslop` prose rules (zero AI buzzwords, active voice, concrete numbers).
