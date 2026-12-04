---
description: "Run a proof-only adversarial review panel where findings survive ONLY when backed by a failing test, repro script, or real command output"
argument-hint: "[files_or_diff_scope]"
---

# `/apex:interrogate` - Proof-Only Adversarial Stress Test

Break a diff or design before production (`skills/apex-review-and-arena/SKILL.md`):

1. Restate the intended contract and public entry-point / boundary validation surface of the target diff/module.
2. Dispatch 1-3 high-reasoning `adversarial-judge` reviewers instructed to **break the change using entry-point-reachable executable repros** - drop style nitpicks, naming opinions, unexecuted hypotheticals, and synthetic internal-helper calls blocked by upstream boundary parsing!
3. Re-run each candidate repro command; report **only** verified, reachable contract-breaking failures (plus the count of dropped unproven/unreachable claims), and delete ephemeral repro scripts unless asked to fix the verified breaks.
