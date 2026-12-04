---
description: "Run lean_diff_check.py, Subtract-Before-Add cleanup, MUST-KILL workaround removal, and Diataxis/Google Style technical writing unslop"
argument-hint: "[path_or_--git]"
---

# `/apex:unslop` - Lean Diff, Comment Hygiene & Technical Writing Cleanup

Strip AI bloat, dead abstractions, and prose slop (`skills/apex-lean-and-unslop/SKILL.md` and `references/comment-and-prose-hygiene.md`):

1. Run automated code slop scan:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/apex-lean-and-unslop/scripts/lean_diff_check.py" --git
   ```
2. Dispatch `deslopper` (or apply directly on small diffs) to:
   - Delete AI step-narration comments, commented-out corpses, debug prints, and unapproved `@ts-ignore` / `# noqa` suppressions.
   - Reshape `MUST KILL` internal surprises so the code needs zero prose alibis.
   - Inline single-caller pass-through wrappers and delete legacy compatibility shims while keeping all pinned tests green.
3. Rewrite modified docs, RFCs, and PR bodies through the `unslop` + `technical-writing` rules: one Diataxis mode per doc, condition before instruction, one thought per sentence, concrete numbers, and zero AI filler vocabulary.
