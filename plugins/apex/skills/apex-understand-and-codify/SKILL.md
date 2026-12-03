---
name: apex-understand-and-codify
description: "Builds deep codebase mental models (/apex:how runtime flow tracing, /apex:why git/PR rationale archaeology) and permanently eliminates recurring agent or human mistakes via the 4-level structural hierarchy (/apex:codify). Use on /apex:how, /apex:why, or /apex:codify."
---

# Codebase Comprehension (`How` / `Why`) & Structural Ratcheting (`Codify`)

## 1. `/apex:how` - Runtime Architecture & Ownership Walkthrough

Delegate read-only exploration to a `scout` subagent so raw file dumps stay out of the main thread:
- Trace entry point -> boundary validation -> core state transitions -> persistence/side effects with exact `file:line` citations.
- Answer placement questions (*"Where should X live? Which module owns Y?"*) from actual dependency direction, not folder-name guesses.

---

## 2. `/apex:why` - Git & Design Archaeology

Answer *why* code is shaped a puzzling way **from the historical record, not speculation**:
1. Run `git log -S "<symbol>" -p`, `git log -L <start>,<end>:<file>`, and inspect commit messages, PR descriptions, and linked test cases.
2. Cite what the original authors recorded verbatim, explicitly label any inference of yours as `[Inference]`, and state plainly what the commit record leaves unanswered.

---

## 3. `/apex:codify` - Make Recurring Mistakes Structurally Impossible

Assume every future contributor is an agent that opens only 2 files, copies the nearest pattern, and takes the shortest path that compiles. Whenever the user corrects a mistake - or a bug class appears twice - fix it at the **highest level in this 4-tier hierarchy** ([references/codify-hierarchy.md](./references/codify-hierarchy.md)):

1. **Level 1 - Architecture (Best)**: Give state one owner, hide internal constructors/imports so the wrong call fails to resolve, and **delete legacy patterns** an agent might copy!
2. **Level 2 - Types**: Narrow signatures (`NewType`, discriminated unions, non-empty collections) so the invalid state cannot compile.
3. **Level 3 - Automated Lint / AST Check (Self-Fixing Error Message)**: Add a fast check in CI / `PostToolUse` whose error message **names the exact replacement file/function to use instead** - and prove the check fails against the real past mistake!
4. **Level 4 - Behavioral Regression Test**: Pin observable behavior so regressions fail loudly.
5. *(Level 5 - Prose Rules Last)*: Write `AGENTS.md` / doc rules **only** for judgment calls that Levels 1–4 cannot express mechanically - and pair each rule with what enforces it!

## References
- [references/codify-hierarchy.md](./references/codify-hierarchy.md) - Worked examples of turning prose rules into Level 1–3 structural guarantees
