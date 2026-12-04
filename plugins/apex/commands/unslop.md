---
description: "Run lean_diff_check.py, Subtract-Before-Add cleanup, MUST-KILL workaround removal, and Diataxis/Google Style technical writing unslop"
argument-hint: "[path_or_--git]"
---

# `/apex:unslop` - Lean Diff, Lean Tests, Comment Hygiene & Technical Writing Cleanup

Strip AI bloat, zero-value tests, dead abstractions, and prose slop (`${CLAUDE_PLUGIN_ROOT}/skills/apex-lean-and-unslop/SKILL.md`, `${CLAUDE_PLUGIN_ROOT}/skills/apex-lean-and-unslop/references/lean-test-and-ci-hygiene.md`, and `${CLAUDE_PLUGIN_ROOT}/skills/apex-lean-and-unslop/references/comment-and-prose-hygiene.md`):

1. Run automated code & test-bloat scan:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/apex-lean-and-unslop/scripts/lean_diff_check.py" --git
   ```
2. Dispatch `apex:deslopper` (`subagent_type: "apex:deslopper"`) on diffs touching `>=3` files or `>=30 LOC` (applying inline only on `1-2` file, `<30 LOC` `Surgical` diffs) to:
   - Delete AI step-narration comments, commented-out corpses, debug prints, and unapproved `@ts-ignore` / `# noqa` suppressions.
   - Reshape `MUST KILL` internal surprises so the code needs zero prose alibis.
   - Inline single-caller pass-through wrappers and delete legacy compatibility shims while keeping all pinned tests green.
   - In touched test files, collapse newly added copy-pasted per-case tests into single parametrized tables and remove mock tautologies (`TEST-003`), `2^N` boolean flag grids (`TEST-002`), boundary-refused interior tests, and session-scoped whole-tree AST caches (`TEST-001`). (For pre-existing legacy suite bloat, propose a separate human-reviewed, **delete-only** coverage-equivalence PR ordered slowest files first.)
3. Rewrite modified docs, RFCs, and PR bodies through the `unslop` + `technical-writing` rules: one Diataxis mode per doc, condition before instruction, one thought per sentence, concrete numbers, and zero AI filler vocabulary.
