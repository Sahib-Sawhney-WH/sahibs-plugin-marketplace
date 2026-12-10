---
name: apex-review-and-arena
description: "Runs two-stage independent code review (spec-auditor + adversarial-judge), proof-only /apex:interrogate fault-finding, /apex:arena parallel multi-model bake-offs with grafting, and anti-sycophancy review reception. Use on /apex:interrogate, /apex:arena, or pre-merge review."
---

# Two-Stage Review, Proof-Only `Interrogate` & Parallel `Arena`

## 1. Two-Stage Independent Review

Never collapse spec checking and code-quality critique into one rubber-stamp pass:
- **Stage 1 - `apex:spec-auditor`** (`subagent_type: "apex:spec-auditor"`, `judge` role model): Compares `BASE..HEAD` diff against the Spec, Short Contract, or `.apex/briefs/task-<N>.md` line-by-line. Flags missing requirements, unrequested YAGNI scope creep, AND zero-value test bloat (`return X -> assert X` mocks, type/schema-guaranteed tests, `2^N` boolean flag grids, or session-scoped repo-walk AST memory hogs).
- **Stage 2 - `apex:adversarial-judge`** (`subagent_type: "apex:adversarial-judge"`, `judge` high-reasoning tier): Probes concurrency races, partial-failure corruption, security trust boundaries, entry-point reachability, and `Subtract-Before-Add` deletions.

---

## 2. Proof-Only & Reachability-Classified Adversarial Review (`/apex:interrogate`)

When stress-testing a critical diff or contested design:
1. Spawn 1-3 fresh `apex:adversarial-judge` workers (`subagent_type: "apex:adversarial-judge"`, across diverse model families when available) with a strict mandate:
   > **"Try to break this change. A finding survives ONLY when you prove it with a real run (a failing test, repro script, or command output). Classify reachability honestly: (a) Blocking = reachable via a public entry point / boundary parser, on an exported public helper, OR any security, authz, injection, secret-leak, or data-loss defect (exempt for defense-in-depth); (b) Latent (Not Reachable Today) = non-security internal-helper issues currently blocked by upstream boundary parsing (downgrade rather than silently deleting OR demanding synthetic unit tests). Omit style opinions, naming nits, and unexecuted hypotheticals. 'Zero verified findings' is a valid result."**
2. Re-run every reported repro command yourself; keep blocking breaks + concise `Latent (Not Reachable Today)` notes, merge duplicates sharing a root cause, delete ephemeral repro scripts unless a fix merits a committed test under the Test Admission Gate, and report dropped unproven claims count.

---

## 3. Parallel Candidate Bake-Off & Grafting (`/apex:arena`)

When a non-trivial design or implementation admits multiple valid shapes and picking one upfront risks local-optimum lock-in ([references/interrogate-and-arena-protocol.md](./references/interrogate-and-arena-protocol.md)):
1. **Frame**: Write one identical task prompt + a hidden 3–6 criterion grading rubric.
2. **Fan Out**: Spawn 2-3 parallel `apex:slice-builder` candidates (`subagent_type: "apex:slice-builder"`) in isolated output dirs or opt-in git worktrees (`.apex/worktrees/arena-1`, `.apex/worktrees/arena-2`).
3. **Cross-Judge**: Have an independent `apex:adversarial-judge` (`subagent_type: "apex:adversarial-judge"`) score each candidate criterion-by-criterion (never holistic vibes!).
4. **Pick & Graft**: Select the cleanest extensible base (smallest API / clearest ownership wins ties), then **manually graft** the 1–2 best ideas/tests from the losing candidates so the result reads as one coherent mental model.
5. **Verify**: Prove the grafted artifact via `verify_evidence.py` and clean up scratch worktrees.

---

## 4. Receiving External Review Feedback (Anti-Sycophancy)

When a human or bot reviewer posts comments:
- Check the code before you reply, and open each reply with what you checked and found. Agreement is not a finding.
- Verify each comment against actual code, version targets, and callers. If a suggestion breaks compatibility or adds unused YAGNI bloat, push back concisely with `file:line` or test evidence; if valid, state the technical fix (`"Fixed in parser.py:48 - added empty-token guard"`) and test each item individually.

## References
- [references/interrogate-and-arena-protocol.md](./references/interrogate-and-arena-protocol.md) - Step-by-step prompts and worktree isolation cleanup for `/apex:interrogate` and `/apex:arena`
