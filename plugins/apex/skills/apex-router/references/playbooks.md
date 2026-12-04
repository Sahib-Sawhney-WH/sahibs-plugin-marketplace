# Apex Execution Playbooks

## 1. Autopilot Playbook (`autopilot` - "Never Block on the Human")
*Prevent building the wrong thing WITHOUT blocking on human Q&A, while keeping main context razor-lean.*
1. **Self-Ground & State Falsifiable Exit Predicate**:
   - Dispatch `scout` to trace affected files, conventions, and recent commits (`Look Before You Ask`).
   - Initialize `.apex/ledger/<slug>.md` (on multi-slice work) and log a `start` row in `.apex/decisions.tsv` (`log_decision.py --start "<Exit Predicate>"`) naming the exact commands/assertions that prove the goal is met.
2. **Internal `spec-challenger` Check (No Dumb Shapes)**:
   - Compare a **Minimal Baseline** vs **Clean Domain Shape**. On multi-file work, run `spec-challenger` cold against your draft approach to expose missing failure modes, then record explicit rulings in `.apex/decisions.tsv` instead of pausing.
3. **Thin-Orchestrator Slices & Prototype Over Asking**:
   - Lock `Consumes` / `Produces` interfaces from verified `file:line` spans in the orchestrator and dispatch contract-pinned `slice-builder` workers (target tests only in `parallel-wave`, integrated gate at join; `deslopper` on `>=80`-LOC diffs) so verbose compiler/test logs stay out of main context.
   - When two approaches compete on speed, ergonomics, or compatibility, run a bounded spike or benchmark and let numbers decide; fix local fixture/import hurdles yourself and log the ruling.
4. **Pause Only on the 4 Hard Gates**:
   - (a) Destructive/irreversible data, schema, or git-history operations, (b) credential/auth/security exposure, (c) unapproved shared `git push`, deploy, or PR merge, or (d) genuine dead-end after 3 distinct approach pivots.
5. **Prove, Unslop & Leave a Catch-Up Receipt**:
   - Run tiered `verify_evidence.py` and `lean_diff_check.py`, then present outcomes + `log_decision.py --summary` so the human can review every assumption in 30 seconds.

---

## 2. Figure-It-Out Meta-Playbook (`figure-it-out`)
*When an open-ended migration, greenfield subsystem, or ambiguous research-to-prod run fits no standard playbook, design the workflow before touching code:*
1. **Falsifiable Exit Predicate**: Write the exact automated check that must turn green at the end (never *"migrate auth"*; instead *"all 42 integration tests pass with JWT verifier and legacy session middleware is deleted"*).
2. **Riskiest Unknown First**: Order phases so the highest-entropy unknown (wire compatibility, perf ceiling, third-party quirk) is tested in Phase 1 with a 20-line probe before investing in surrounding plumbing.
3. **Baseline Harness Before Edits**: Capture current test pass counts, snapshots, or latency numbers before editing production files.
4. **Append-Only Trail**: Log each phase's hypothesis, evidence, and keep/revert verdict in `.apex/decisions.tsv`.

---

## 3. Feature Playbook (`feature`)
1. **Trace & Shape**: Trace unfamiliar subsystems via `scout` (`<400`-word brief with verbatim signatures + `file:line`), then **read those exact `file:line` signature spans directly** in the orchestrator before locking `Consumes` / `Produces` contracts.
2. **Throughput Checkpoint** (evaluate all 4; mark `n/a: <reason>` if single-file):
   - *Blocking first steps*: Shared types/contracts/migrations (`Consumes` / `Produces`) verified from `file:line` before fan-out so zero telephone-game drift occurs.
   - *Independent workstreams*: Strictly disjoint file sets that can run in a `parallel-wave` (target tests only per worker; integrated gate at join) vs shared files that **must serialize**.
   - *Shared mutable state*: Split targets first (`Separate Before Serializing Shared State`), or use `.apex/worktrees/<branch>` anchored to `HEAD` (never built-in `isolation: worktree`).
   - *Right-sized decomposition*: Delegate when expected read/test output volume is high; keep quick, tightly coupled edits inline to avoid needless cold-start chains.
3. **Implement**: Execute contract-pinned `slice-builder` slices with Lean Test Admission (or run `/apex:arena` if multiple competing shapes exist).
4. **Prove & Unslop**: Verify on the real runtime surface (`verify_evidence.py`) and dispatch `deslopper` (`lean_diff_check.py`) on diffs `>=80` LOC (or run `lean_diff_check.py --git` directly on smaller diffs).

---

## 4. Bug Fix Playbook (`bugfix`)
1. **Isolate Noisy Forensics (`investigator`) & Reproduce**: When a bug emits verbose stack traces/logs, spans unfamiliar modules, or requires `git bisect` / profiler queries (or when 3+ unrelated test domains fail independently), dispatch `investigator` (`Read`/`Grep`/`Bash`, `<250` words) so 500-line traces and refuted hypotheses stay out of main context. Trigger the failure deterministically before touching production code.
2. **Binary-Search the Mechanism**: Seed hypotheses from code trace + `git log -S` (`/apex:why`), split the problem space in half with runtime observations/logs, and confirm the exact root mechanism (`file:line`). Revert refuted diagnostic edits.
3. **Fail-First Pin -> Minimal Fix**: Add a narrow regression test (or fold 1 row into an existing parametrized table) that fails for the right reason and passes the Test Admission Gate, then apply the smallest root-cause fix (`no belt-and-suspenders "might help" guards`).
4. **Verify**: Confirm original repro passes AND the project's suite gate stays green (`verify_evidence.py`).

---

## 5. Refactoring Playbook (`refactor`)
*Structure changes; observable behavior does NOT.* (If you uncover a real bug or missing feature, split it out; ship structural refactor against the pinned contract first.)
1. **Pin Behavior Contract**: Write characterization tests, output snapshots, or an old-vs-new equivalence harness *before* moving structure (typecheck/lint alone is NOT a behavior pin).
2. **Subtract Before You Add**: Delete dead code, collapse 1-caller wrappers, prune zero-value test bloat, and drop redundant internal validators first (`deslopper`).
3. **Migrate & Delete in One Wave**: Dispatch `slice-builder` slices against locked target signatures to move callers to the new shape and delete the legacy API in the same wave, leaving zero lingering compatibility shims or dual paths. Spot-check string/config references grep might miss.
4. **Reader-Load Gate**: If the finished diff does not measurably reduce reader load or illegal states, revert it.

---

## 6. Performance Playbook (`perf`)
*Never optimize from code reading alone; own the measurement story.*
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
For sustained multi-iteration metric optimization:
1. Freeze one repeatable benchmark script + green regression test gate + explicit stop predicate (e.g., `>=40% latency drop AND >=6 iterations`).
2. Track every attempt in `.apex/decisions.tsv` (`log_decision.py`): hypothesis, evidence (`before -> after`), and `kept` vs `reverted`.
3. **One hypothesis per iteration (Subagent-Isolated Churn)**: Dispatch bounded `slice-builder` / benchmark iterations so verbose profiler/test stdout stays out of main context; keep *only* if metric improves past noise AND tests pass, otherwise `git checkout -- <files>` in full. Simplicity wins ties.

---

## 8. Blast Radius Playbook (`blast-radius`)
*Listing grep callers is worthless; find breakage grep misses (wire formats, DB schemas, teardown ordering, version skew) and prove the **one safety fact**.*
Climb the **5-Step Safety Proof Ladder** as far as possible and state where you stopped:
1. *Said so* (worthless alone) -> 2. *Pointed at `file:line`* -> 3. *Walked why failure path can't reach* -> 4. *Ran a real script/test importing real code that fails loud if wrong* -> 5. *Verified in the running app*.

---

## 9. Shipping, PR Briefing & Handoff (`ship` / `pause` / `catchup`)
- **`/apex:ship`**: Verify the tiered suite gate + `lean_diff_check.py --git`, offer the 4 branch-finish options (`merge locally`, `open <40-line PR`, `keep`, `discard`), or run `--babysit <pr>` (`Conflicts -> Review Threads -> CI` with skeptical, anti-test-compounding bot triage) per [`../../apex-execute-and-tdd/references/shipping-and-pr-babysit.md`](../../apex-execute-and-tdd/references/shipping-and-pr-babysit.md).
- **`/apex:pause`**: Stop at an atomic boundary, cancel child tasks, take zero external/destructive actions, record a `pause` row in `.apex/decisions.tsv`, and write `.apex/ledger/resume-<slug>.md` with current `HEAD`, dirty state, verified facts, and exact next command.
- **`/apex:catchup`**: Read-only plain-English summary since the human's last message: lead with outcomes (what shipped/changed and what passed), summarize key rulings from `.apex/decisions.tsv`, and surface only genuine human-owned forks with recommended picks.
