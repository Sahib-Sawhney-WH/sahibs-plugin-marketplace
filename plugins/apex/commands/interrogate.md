---
description: "Run a proof-only adversarial review panel where findings survive ONLY when backed by a failing test, repro script, or real command output"
argument-hint: "[files_or_diff_scope]"
---

# `/apex:interrogate` - Proof-Only Adversarial Stress Test

Break a diff or design before production (`skills/apex-review-and-arena/SKILL.md`):

1. Restate the intended contract of the target diff/module.
2. Dispatch 1–3 high-reasoning `adversarial-judge` reviewers instructed to **break the change using executable repros** - no style nitpicks, no naming opinions, no unexecuted hypotheticals!
3. Re-run each candidate repro command; report **only** verified contract-breaking failures (plus the count of dropped unproven claims). Do not auto-edit code unless asked to fix the verified breaks.
