# Apex Execution Playbooks

## 1. Autopilot Playbook (`autopilot` - "Never Block on the Human")
> **Ownership**: You own the architecture, plan, `.apex/ledger/`, `.apex/decisions.tsv`, and final verdicts - **NEVER write multi-task or above-`Surgical` implementation code in the main chat** (unless `--inline` or `.apex/models.json` `delegation="inline"` is set).

1. **Log Exit Predicate & Delegation Ruling First**:
   - Initialize `.apex/decisions.tsv` (`log_decision.py --start "Exit Predicate: <exact checks>"`) and immediately log a `ruling` row recording `Delegation: subagent` (default from `.apex/models.json`) or `Delegation: inline` (only if `--inline` or `delegation="inline"`).
   - **If given an existing plan path (`docs/apex/plans/...` or `.superpowers/...`)**: Load `apex:execute`, create `.apex/ledger/<plan-slug>.md`, run `task_brief.py <plan> --emit-all .apex/briefs`, and jump straight to Step 3's per-task dispatch loop (never invoke `superpowers:*` skills).
2. **Self-Ground & Run `apex:spec-challenger` (When Starting From a Goal)**:
   - Resolve role models from `.apex/models.json` (`roles.<role>.claude`; omit `model` when `"inherit"`, `balanced` defaults `"haiku"` / `"sonnet"` / `"opus"`).
   - Dispatch `apex:scout` (`subagent_type: "apex:scout"`) to trace affected files, verbatim `file:line` signatures, conventions, and recent commits (`Look Before You Ask`).
   - Sketch a **Minimal Baseline** vs **Clean Domain Shape**. Above `Surgical`, run `apex:spec-challenger` (`subagent_type: "apex:spec-challenger"`) cold against your draft plan/contract to surface uncovered failure inputs, log rulings in `.apex/decisions.tsv`, and save a verifiable plan (`docs/apex/plans/YYYY-MM-DD-<slug>.md`) when multi-task (`validate_plan.py`).
3. **Execute Through `apex:slice-builder` -> Per-Task Commit -> `apex:spec-auditor`**:
   - Emit `.apex/briefs/{plan-context,constraints,task-*}.md` via `task_brief.py --emit-all .apex/briefs` (never hand-write `HOUSE-RULES.md`, `AUDITOR.md`, or repeated global constraints), and run **plain, single git commands only** (never `&&` chains).
   - Run each task in the mode the Delegation Payoff Rule picks. In `subagent` mode, dispatch each task via `Agent` (`subagent_type: "apex:slice-builder"`). In `parallel-wave`, builders run only target tests and **leave changes uncommitted**; at wave join, the orchestrator runs the suite gate and commits **each task's `Files Owned` individually** (`<task_base>..<task_head>`), then runs `Agent` (`subagent_type: "apex:spec-auditor"`) on each task's commit range.
   - Settle empirical forks via bounded spikes/benchmarks, fix local fixture/import hurdles via `apex:slice-builder`, and log every ruling in `.apex/decisions.tsv`.
4. **Pause Only on the 4 Hard Gates**:
   - (a) Destructive/irreversible data, schema, or git-history operations, (b) credential/auth/security exposure, (c) unapproved shared `git push`, deploy, or PR merge, or (d) genuine dead-end after 3 distinct approach pivots.
5. **Prove, Unslop & Leave a Catch-Up Receipt**:
   - Dispatch `apex:deslopper` on diffs `>=80` LOC (or run `lean_diff_check.py --git` directly on smaller diffs), run `apex:adversarial-judge` on high-risk or `Architectural` diffs, run `verify_evidence.py --ship`, and present outcomes + `log_decision.py --summary`.

---

## 2. Figure-It-Out Meta-Playbook (`figure-it-out`)
> **Ownership**: You own the phased strategy, falsifiable Exit Predicate, and `.apex/decisions.tsv` rulings. Delegate exploration to `apex:scout` and every implementation phase above `Surgical` to `apex:slice-builder` + `apex:spec-auditor`.

1. **Falsifiable Exit Predicate**: Write the exact automated check that must turn green at the end (never *"migrate auth"*; instead *"all 42 integration tests pass with JWT verifier and legacy session middleware is deleted"*).
2. **Riskiest Unknown First**: Test the highest-entropy unknown (wire compatibility, perf ceiling, third-party quirk) in Phase 1 with a bounded probe (`apex:investigator` or `apex:slice-builder`) before investing in surrounding plumbing.
3. **Baseline Harness Before Edits**: Capture current test pass counts, snapshots, or latency numbers before editing production files.
4. **Append-Only Trail & Per-Phase Dispatch**: Log each phase's hypothesis, evidence, and keep/revert verdict in `.apex/decisions.tsv`, dispatching each phase slice to `apex:slice-builder` + `apex:spec-auditor`.

---

## 3. Feature Playbook (`feature`)
> **Ownership**: You own the domain design, Short Contract / Plan, and verification verdicts. Above `Surgical` (`1-2` known files, `<30 LOC`), the Delegation Payoff Rule decides who builds: you in `lean` mode (1-2 tasks, `<=150` LOC, no risky area, one plan audit), `apex:slice-builder` in `subagent` mode.

1. **Trace & Pin Signatures at Plan/Contract Time**: Trace unfamiliar subsystems via `Agent(subagent_type="apex:scout", model="haiku", ...)` (`<400`-word brief quoting verbatim signatures + `file:line`) and pin `Consumes` / `Produces` directly in the Short Contract or Plan so dispatch never reloads source files.
2. **Throughput Checkpoint** (evaluate all 4; mark `n/a: Surgical (<30 LOC, 1-2 files)` only on `Surgical`):
   - *Blocking first steps*: Shared types/contracts/migrations (`Consumes` / `Produces`) pinned from `apex:scout`'s verbatim `file:line` quotes before fan-out.
   - *Independent workstreams*: Disjoint file sets that run in a `parallel-wave` (target tests only per worker; integrated gate at join) vs shared files that **serialize across sequential `apex:slice-builder` calls**.
   - *Shared mutable state*: Split targets first (`Separate Before Serializing Shared State`), or create `.apex/worktrees/<branch>` anchored to `HEAD` (never built-in `isolation: worktree`).
   - *Decomposition*: In `subagent` mode, the smallest decomposition is **one `apex:slice-builder` worker** owning the coupled files (state why it is 1 worker vs N workers, e.g., *"1 worker: 4 coupled files sharing `SessionStore`"*); coupling decides serial vs parallel, not whether to delegate. In `lean` mode, name the tasks and their commits.
3. **Implement & Audit**: Dispatch `apex:slice-builder` slices with Lean Test Admission (or `/apex:arena` for competing shapes), followed by `apex:spec-auditor` after each slice.
4. **Prove & Unslop**: Verify on the real runtime surface (`verify_evidence.py`) and dispatch `apex:deslopper` (`lean_diff_check.py`) on diffs `>=80` LOC (or run `lean_diff_check.py --git` on smaller diffs).

---

## 4. Bug Fix Playbook (`bugfix`)
> **Ownership**: You own root-cause adjudication and proof. Keep `Surgical` fixes (`1-2` known files, `<30 LOC`, short error) inline; delegate noisy reproduction/bisect to `apex:investigator` and any `>=3`-file or `>=30-LOC` fix to `apex:slice-builder` + `apex:spec-auditor`.

1. **Isolate Noisy Forensics (`apex:investigator`) & Reproduce**: When a bug emits verbose stack traces/logs, spans unfamiliar modules, requires `git bisect` / profiler queries, or has 3+ unrelated test domains failing independently, dispatch `Agent(subagent_type="apex:investigator", model="sonnet", ...)` (`Read`/`Grep`/`Bash`, `<250` words) so 500-line traces stay out of main context. Trigger the failure deterministically before touching production code.
2. **Binary-Search the Mechanism**: Seed hypotheses from code trace + `git log -S` (`/apex:why`), split the problem space in half with runtime observations, and confirm the exact root mechanism (`file:line`).
3. **Fail-First Pin -> Minimal Fix**: For `Surgical` (`1-2` known files, `<30 LOC`), apply test + fix inline; for `Tactical`/`Architectural` fixes (`>=3` files or `>=30 LOC`), dispatch `apex:slice-builder` to write the fail-first test (under the Test Admission Gate) and minimal root-cause fix, followed by `apex:spec-auditor`.
4. **Verify**: Confirm original repro passes AND the project's suite gate stays green (`verify_evidence.py`).

---

## 5. Refactoring Playbook (`refactor`)
> **Ownership**: You own the equivalence contract and reader-load verdict. Above `Surgical`, delegate subtraction and caller migration waves to `apex:deslopper` and `apex:slice-builder`.

*Structure changes; observable behavior does NOT.* (Split out real bugs or new features; ship structural refactor against the pinned contract first.)
1. **Pin Behavior Contract**: Ensure characterization tests, output snapshots, or an old-vs-new equivalence harness exist *before* moving structure.
2. **Subtract Before You Add**: Dispatch `apex:deslopper` to delete dead code, collapse 1-caller wrappers, and prune zero-value test bloat first.
3. **Migrate & Delete in One Wave**: Dispatch `apex:slice-builder` slices against pinned target signatures to move callers to the new shape and delete the legacy API in the same wave, verified by `apex:spec-auditor`.
4. **Reader-Load Gate**: If the finished diff does not measurably reduce reader load or illegal states, revert it.

---

## 6. Performance Playbook (`perf`)
> **Ownership**: You own the measurement harness and 7-Question Benchmark verdict. Above `Surgical`, delegate candidate optimizations to `apex:slice-builder`.

1. **Baseline**: Capture a repeatable baseline number (alternating A/B or >=5 runs median + range, plus work count & error count).
2. **Apply the 7 Performance Mantras (Cheapest First - Stop When Target Met)**:
   1. *Don't do it* - Drop work whose output nothing uses.
   2. *Do it, but don't do it again* - Memoize, cache, or hoist invariants out of loops.
   3. *Do it less* - Batch, coalesce, debounce, project fewer columns.
   4. *Do it later* - Lazy-init or defer off the critical startup/render path.
   5. *Do it when they're not looking* - Precompute or background-index.
   6. *Do it concurrently* - Bounded parallelism across independent partitions.
   7. *Do it cheaper* - Faster algorithm, zero-copy buffer, narrower data representation.
3. **Vet & Verify Delta**: Audit the win against [`../../apex-verify-and-prove/references/benchmark-checklist.md`](../../apex-verify-and-prove/references/benchmark-checklist.md) and run the tiered regression gate; report baseline, post-fix, and `%` delta.

---

## 7. Hillclimb Playbook (`hillclimb`)
> **Ownership**: You own the frozen benchmark harness and `.apex/decisions.tsv` keep/revert ledger; `apex:slice-builder` executes each single-variable experiment.

1. Freeze one repeatable benchmark script + green regression test gate + explicit stop predicate (e.g., `>=40% latency drop AND >=6 iterations`).
2. Track every attempt in `.apex/decisions.tsv` (`log_decision.py`): hypothesis, evidence (`before -> after`), and `kept` vs `reverted`.
3. **One hypothesis per iteration (`apex:slice-builder`)**: Dispatch bounded `apex:slice-builder` iterations so verbose profiler/test stdout stays out of main context; keep *only* if metric improves past noise AND tests pass, otherwise `git checkout -- <files>` in full. Simplicity wins ties.

---

## 8. Blast Radius Playbook (`blast-radius`)
*Listing grep callers is worthless; find breakage grep misses (wire formats, DB schemas, teardown ordering, version skew) and prove the **one safety fact**.*
Climb the **5-Step Safety Proof Ladder** as far as possible and state where you stopped:
1. *Said so* (worthless alone) -> 2. *Pointed at `file:line`* -> 3. *Walked why failure path can't reach* -> 4. *Ran a real script/test importing real code that fails loud if wrong* -> 5. *Verified in the running app*.

---

## 9. Shipping, PR Briefing & Handoff (`ship` / `pause` / `catchup`)
- **`/apex:ship`**: Verify the tiered suite gate + `lean_diff_check.py --git`, offer the 4 branch-finish options (`merge locally`, `open <40-line PR`, `keep`, `discard`), or run `--babysit <pr>` (`Conflicts -> Review Threads -> CI` with skeptical, anti-test-compounding bot triage) per [`../../apex-execute-and-tdd/references/shipping-and-pr-babysit.md`](../../apex-execute-and-tdd/references/shipping-and-pr-babysit.md).
- **`/apex:pause`**: Stop at an atomic boundary: start nothing new, let running subagents finish and record their results (cancel only when the user says stop now or a task is stuck), take zero external/destructive actions, record a `pause` row in `.apex/decisions.tsv`, and write `.apex/ledger/resume-<slug>.md` with current `HEAD`, dirty state, verified facts, and exact next command.
- **`/apex:catchup`**: Read-only plain-English summary since the human's last message: lead with outcomes (what shipped/changed and what passed), summarize key rulings from `.apex/decisions.tsv`, and surface only genuine human-owned forks with recommended picks.
