---
name: apex-understand-and-codify
description: "Builds deep codebase mental models (/apex:how, /apex:why, /apex:teach with progressive diagrams), mines session lessons (/apex:reflect), and encodes recurring fixes into types, lints, or tests (/apex:codify)."
---

# Codebase Comprehension (`How` / `Why` / `Teach`), Reflection & `Codify`

## 1. `/apex:how` - Runtime Architecture & Ownership Walkthrough

Delegate read-only exploration to `Agent` (`subagent_type: "apex:scout"`, `scout` model from `.apex/models.json`) so raw file dumps stay out of the main thread:
- Trace entry point -> boundary validation -> core state transitions -> persistence/side effects with exact `file:line` citations.
- Answer placement questions (*"Where should X live? Which module owns Y?"*) from actual dependency direction, not folder-name guesses.

---

## 2. `/apex:why` - Git & Design Archaeology

Answer *why* code is shaped a puzzling way **from the historical record, not speculation** by dispatching a read-only `apex:scout` subagent (keeping verbose `git log -p` / `-L` diffs out of main context):
1. Inside `apex:scout`, run `git log -S "<symbol>" -p`, `git log -L <start>,<end>:<file>`, and inspect commit messages, PR descriptions, and linked test cases.
2. Cite what the original authors recorded verbatim, explicitly label any inference of yours as `[Inference]`, and state plainly what the commit record leaves unanswered.

---

## 3. `/apex:teach` - Plain-English Explanations & Progressive Diagrams

Explain unfamiliar subsystems so a colleague genuinely understands how and why they work:
1. Run `/apex:how` and `/apex:why` in parallel via `apex:scout` subagents, then open with a plain 1-2 sentence definition before adding layers. Skip lecture theater (no quizzes, no `"Pause"`, no `"here is the key insight"` banners).
2. **Build-Up Diagrams**: For flows with 3+ moving parts, do **not** dump one giant diagram all at once. Draw a short sequence where each Mermaid diagram adds **one** new part (`A -> B`, then `A -> B -> C`, then add the failure/return edge) so the reader watches the system assemble step by step.

---

## 4. `/apex:codify` & `/apex:reflect` - Structural Ratcheting & Skill TDD

Assume every future contributor is an agent that opens only 2 files, copies the nearest pattern, and takes the shortest path that compiles. Whenever the user corrects a mistake, or at session end via `/apex:reflect`, fix recurring issues at the **highest level in this hierarchy** ([references/codify-hierarchy.md](./references/codify-hierarchy.md)):

1. **Level 1 - Architecture (Best)**: Give state one owner, hide internal constructors/imports so the wrong call fails to resolve, and **delete legacy patterns** an agent might copy.
2. **Level 2 - Types**: Narrow signatures (`NewType`, discriminated unions, non-empty collections) so the invalid state cannot compile.
3. **Level 3 - Automated Lint / AST Check & Ratchets (Self-Fixing Error Message)**: Add a fast check in CI / `PostToolUse` whose error message **names the exact replacement file/function to use instead**, and prove the check fails against the real past mistake. When ratcheting test-suite size, ratchet **downward on total collected test items** (counting expanded parametrized rows) rather than naive `"3-5 tests per function"` caps that gut legitimate safety invariants.
4. **Level 4 - Behavioral Regression Test**: Pin a real recorded runtime shape or reachable safety invariant in 1 parametrized/table test per behavior so regressions fail loudly without zero-value test bloat.
5. **Level 5 - Skill / Rule Prose (Blinded TDD)**: Save prose for judgment calls (`Accepted / Rejected / Backlog` via `/apex:reflect`), and test new `SKILL.md` instructions with baseline-vs-skill subagent runs.

## References
- [references/codify-hierarchy.md](./references/codify-hierarchy.md) - 4-level `/apex:codify` examples, `/apex:reflect` session mining, and blinded Skill TDD
