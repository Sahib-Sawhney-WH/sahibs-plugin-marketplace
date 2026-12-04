---
name: apex-lean-and-unslop
description: "Keeps codebases, test suites, and prose razor-lean via Subtract-Before-You-Add, code & test-bloat scanning (lean_diff_check.py), MUST-KILL workaround elimination, and AI writing cleanup. Use on /apex:unslop or before committing."
---

# Lean Code, Lean Tests, Comment Hygiene & Anti-Slop Pass

## 1. Automated Code & Test Slop Scan (`lean_diff_check.py`)

Run [`./scripts/lean_diff_check.py`](./scripts/lean_diff_check.py) against touched files or the active branch diff:
```bash
python "${CLAUDE_SKILL_DIR}/scripts/lean_diff_check.py" --git
```
Catches truncation placeholders (`SLOP-002`), silent swallowed exceptions (`SLOP-003`), AI step-narration comments (`SLOP-001`), debug traps (`SLOP-004`), `>90`-line functions (`SLOP-005`), module/session-scoped whole-repo test memory hogs (`TEST-001`), `2^N` Cartesian boolean flag grids (`TEST-002`), and mock `return X -> assert X` tautologies (`TEST-003`).

---

## 2. Subtract Before You Add - Product & Test Code (`Laziness Protocol`)

Apply inline **only** on `Surgical` diffs (`1-2` known files AND `<30 LOC`); on any diff touching `>=3` files or `>=30 LOC`, dispatch `Agent` (`subagent_type: "apex:deslopper"`, `builder` role model from `.apex/models.json`) to walk `git diff` and enforce:
1. **Collapse 1-Caller Indirection**: Did we add a helper, interface, factory, or config option with only **one** caller? Inline it unless it isolates an external I/O boundary!
2. **Delete Compatibility Shims**: When changing an internal signature, update all callers and delete the old path in the same commit (`Migrate Callers Then Delete Legacy APIs`).
3. **Kill Defensive Interior Clutter**: Parse external inputs once at the boundary (`P-05`); delete redundant `if x is not None` / `typeof x === "string"` checks deep inside typed internal code.
4. **Subtract Zero-Value Test Bloat ([references/lean-test-and-ci-hygiene.md](./references/lean-test-and-ci-hygiene.md))**: Every committed test must pin a real recorded runtime shape or a reachable safety invariant (1 parametrized/table test per behavior). Delete tests of type/schema guarantees, mock `return X -> assert X` tautologies (`TEST-003`), interior tests for boundary-rejected inputs, `2^N` boolean flag grids (`TEST-002`), and session-cached whole-tree AST/text loads (`TEST-001`).

---

## 3. Comment Hygiene & `MUST KILL` Workaround Elimination

Most comments are confessions that the code's shape or naming is surprising. Keep **only** these 5 comment types:
1. License / legal headers
2. Public SDK / API contract docstrings
3. Non-obvious behavior forced by an **external** library, OS, browser, or wire protocol we cannot change (cite issue/RFC/version!)
4. Proven faulty/style-only lint suppressions
5. Mathematical / algorithmic complexity invariants not expressible in types

**Everything else dies** (narration banners, `# Step 1:`, commented-out code corpses, and long `"IMPORTANT: do not remove"` alibis for our own surprising code - reshape/rename the `MUST KILL` symbol so the surprise disappears instead of defending it in prose!). Audit every `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, and `# noqa` - if the rule guards correctness or safety, fix the underlying code!

---

## 4. Technical Writing & Unslopping Prose (Docs, Commits, PRs & Replies)

Apply [references/comment-and-prose-hygiene.md](./references/comment-and-prose-hygiene.md) to pair structural clarity with AI-tell removal: pick one Diataxis mode per doc (`Tutorial`, `How-To`, `Reference`, or `Explanation`), address the reader as *"you"* with conditions before instructions, keep one thought per sentence, and cut filler vocabulary (*"delve"*, *"crucial"*, *"pivotal"*, *"serves as"*).

## References
- [references/comment-and-prose-hygiene.md](./references/comment-and-prose-hygiene.md) - `comment-sicko` audit rules, `unslop` prose checklist, and Diataxis/Google/STE technical writing rules
- [references/lean-test-and-ci-hygiene.md](./references/lean-test-and-ci-hygiene.md) - Test Admission Gate, 4 banned zero-value test classes, source-scan memory hygiene, tiered CI gates, duration-balanced sharding, and coverage-equivalence pruning
