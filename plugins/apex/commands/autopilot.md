---
description: "Opt-in 'Never Block on the Human' autonomous runner - self-grounds via scout + spec-challenger, defines a falsifiable Exit Predicate, logs decisions to .apex/decisions.tsv, proves runtime behavior, and pauses ONLY on the 4 Hard Gates"
argument-hint: "<goal_or_task>"
---

# `/apex:autopilot` - Never-Block Autonomous Execution

Execute the target goal end-to-end under the **`autopilot`** gear (`skills/apex-router/references/playbooks.md`) without blocking on human Q&A for design forks or mid-run hurdles:

1. **Self-Ground & Define Falsifiable Exit Predicate**:
   - Dispatch `scout` to inspect referenced files, existing patterns, types, and `git log` (`Look Before You Ask`).
   - Log a session `start` row in `.apex/decisions.tsv`:
     ```bash
     python "${CLAUDE_PLUGIN_ROOT}/skills/apex-execute-and-tdd/scripts/log_decision.py" --start "Exit Predicate: <exact checks>"
     ```
2. **Prevent Dumb Shapes Internally (`spec-challenger`)**:
   - Sketch a **Minimal Baseline** vs **Clean Domain Shape**. On multi-file or architectural scope, run `spec-challenger` cold against your draft plan to catch uncovered failure inputs, then record explicit rulings in `.apex/decisions.tsv` instead of waiting on `AskUserQuestion`.
3. **Thin-Orchestrator Execution & Prototype Over Asking**:
   - Maintain `.apex/ledger/` + `.apex/decisions.tsv`, read exact `file:line` signature spans before locking `Consumes` / `Produces`, and dispatch `slice-builder` (target tests only during `parallel-wave`; integrated gate at join), `investigator` (noisy bug traces), and `deslopper` (`>=80`-LOC diffs) so verbose logs stay out of main context.
   - Settle empirical trade-offs (performance, compatibility, ergonomics) by running bounded spikes/benchmarks rather than guessing or stalling, and fix broken local fixtures or missing imports yourself (`log_decision.py`).
4. **Pause ONLY on the 4 Hard Gates**:
   - (1) Destructive/irreversible data, schema, or git-history operations, (2) credential/auth/security exposure, (3) unapproved shared `git push`, deploy, or PR merge, or (4) genuine dead-end after 3 distinct approach pivots.
5. **Prove, Unslop & Present Catch-Up Receipt**:
   - Run `verify_evidence.py --ship` and `lean_diff_check.py`, run `spec-auditor` (+ `adversarial-judge` on high-risk or architectural diffs), and conclude with a **Verification Proof** block plus `log_decision.py --summary` so the human can audit every assumption on return.
