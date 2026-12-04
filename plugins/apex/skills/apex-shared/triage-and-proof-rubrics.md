# Adaptive Triage Matrix, 3-Gear Autonomy, Proof Schema & Review Rubrics

## 1. Adaptive Complexity Triage Matrix (`adaptive` Default Gear)

| Dimension | Tier 0: `SURGICAL` | Tier 1: `TACTICAL` | Tier 2: `ARCHITECTURAL` |
| :--- | :--- | :--- | :--- |
| **Typical Size** | `<30 LOC`, 1-2 files | `30-250 LOC`, 2-6 files | `>250 LOC`, 6+ files, or cross-service |
| **Ambiguity** | Clear, single interpretation | Minor implementation choices | Product/UX trade-offs, new API/schema/state machine |
| **Upfront Gate (`adaptive`)** | None - execute directly | 3-bullet **Inline Contract** | **Socratic Spec + Bite-Sized Plan + User Sign-Off** |
| **Upfront Gate (`autopilot`)** | None - execute directly | Falsifiable Exit Predicate + `.apex/decisions.tsv` | `scout` + internal `spec-challenger` + `.apex/decisions.tsv` (zero human block unless Hard Gate) |
| **Upfront Gate (`collaborative`)** | None - execute directly | Concise Spec + User Sign-Off | Full Spec + Plan + User Sign-Off |
| **Subagents** | Direct inline (`<=2` known files) | Thin Orchestrator: `scout` (`>3` unfamiliar files) + contract-briefed `slice-builder` (`3+` files / noisy tests) + `deslopper` | `scout` -> `slice-builder`(s) -> `spec-auditor` + `adversarial-judge` + `deslopper` |
| **Worktree** | Current checkout | Current checkout | Current checkout (or opt-in `.apex/worktrees/` for disjoint parallel/arena runs) |
| **Exit Gate** | Proof command + zero-slop diff | Tiered proof command + `lean_diff_check.py` | Tiered `verify_evidence.py` + `lean_diff_check.py` + 2-stage review |

---

## 2. The 4 Hard Gates (Only Valid Reasons to Pause Mid-Execution or in `autopilot`)

1. **Destructive / Irreversible Action**: Dropping tables/data, `git reset --hard` over user work, `git push --force`, or deleting untracked user files.
2. **Security / Credential Boundary**: Secret rotation, authz relaxation, production keys, or opening public network/firewall surfaces.
3. **Unapproved Shared Side Effect**: Pushing to a shared remote, publishing packages, merging PRs, messaging external channels, or deploying to shared environments.
4. **3-Pivot Dead-End (`Attack the Premise`)**: Three distinct root-cause/architecture pivots have failed with concrete evidence and every remaining option changes core user intent.

---

## 3. Canonical Proof Block (Required Before Declaring Completion)

```markdown
### Verification Proof
- **Commands Executed**: `<exact command(s)>` -> `exit 0` (`<N> passed`, `0 vacuous`)
- **Runtime / Edge Check**: `<real CLI / HTTP / state transition / 7-question benchmark verified>`
- **Decision Trail**: `<.apex/decisions.tsv summary or key rulings>`
- **Diff Footprint**: `+<added> / -<removed>` across `<F>` files (`lean_diff_check.py`: 0 critical, 0 warnings)
```

---

## 4. Two-Stage Independent Review Rubric

### Stage A - `spec-auditor` (Did We Build the Right Thing Without Bloat?)
1. Every explicit requirement and acceptance criterion from the prompt/spec is implemented and tested.
2. Zero unrequested features, config knobs, or speculative abstractions crept into the diff.
3. **Lean Test Admission**: Every newly committed test pins a real recorded runtime/wire shape or a reachable safety invariant (1 parametrized test per behavior; zero mock `return X -> assert X` tautologies, type/schema-guaranteed tests, boundary-refused interior tests, `2^N` boolean flag grids, or session-scoped repo-walk AST memory hogs).

### Stage B - `adversarial-judge` (Is It Sound, Reachable, Safe, and Lean?)
1. **Entry-Point Reachability & State Invariants**: Timeouts, retries, empty inputs, concurrent races, partial failures, and rollback paths behave deterministically on inputs that actually pass the public entry-point/boundary parser (synthetic internal-helper calls blocked upstream are dropped).
2. **Security Boundaries**: Authz, path containment, secret handling, injection/SSRF surfaces checked.
3. **Subtract-Before-Add (Code & Tests)**: Can any new helper, class, flag, zero-value test, or 30% of added lines be deleted or folded into types/boundaries while preserving clarity and behavior?
