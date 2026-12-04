---
description: "Run a proof-only adversarial review panel where findings survive ONLY when backed by a failing test, repro script, or real command output"
argument-hint: "[files_or_diff_scope]"
---

# `/apex:interrogate` - Proof-Only Adversarial Stress Test

Break a diff or design before production (`${CLAUDE_PLUGIN_ROOT}/skills/apex-review-and-arena/SKILL.md`):

1. Restate the intended contract and public entry-point / boundary validation surface of the target diff/module.
2. Dispatch 1-3 high-reasoning `apex:adversarial-judge` (`subagent_type: "apex:adversarial-judge"`) reviewers instructed to **break the change using executable repros** and classify reachability: keep reachable breaks, public-helper breaks, AND security/data-loss findings as **Blocking**, downgrade non-security internal-helper issues blocked upstream to **Latent (Not Reachable Today)** (zero synthetic unit tests), and drop style/naming/unexecuted opinions!
3. Re-run each candidate repro command; report verified Blocking breaks, brief Latent notes, and the count of dropped unproven claims, deleting ephemeral repro scripts unless asked to fix the verified breaks.
