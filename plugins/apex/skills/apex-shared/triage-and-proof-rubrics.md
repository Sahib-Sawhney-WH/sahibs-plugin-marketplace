# Adaptive Triage Matrix, 3-Gear Autonomy, Proof Schema & Review Rubrics

## 1. Adaptive Complexity Triage Matrix (`adaptive` Default Gear)

| Dimension | Tier 0: `SURGICAL` | Tier 1: `TACTICAL` | Tier 2: `ARCHITECTURAL` |
| :--- | :--- | :--- | :--- |
| **Typical Size** | `<30 LOC`, `1-2` known files | `30-250 LOC`, `3-5` files | `>250 LOC`, `6+` files, or cross-service |
| **Ambiguity** | Clear, single interpretation | Minor implementation choices | Product/UX trade-offs, new API/schema/state machine |
| **Upfront Gate (`adaptive`)** | None - execute inline | 3-bullet **Short Contract** + checklist | **Socratic Spec + Plan + Execution Choice (`Subagent-driven` default vs `Inline`)** |
| **Upfront Gate (`autopilot`)** | None - execute inline | Falsifiable Exit Predicate + delegation ruling in `.apex/decisions.tsv` | `apex:scout` + `apex:spec-challenger` + Plan + delegation ruling in `.apex/decisions.tsv` |
| **Upfront Gate (`collaborative`)** | None - execute inline | **Short Contract** + Execution Choice + Sign-Off | Full Spec + Plan + Execution Choice + Sign-Off |
| **Subagents (`delegation="subagent"`)** | `0` `Agent` calls (inline) | **Payoff Rule**: `lean` (1-2 tasks, `<=150` LOC, no risky area: build inline, 1 `apex:spec-auditor` plan audit) or `subagent` (`apex:slice-builder` + `apex:spec-auditor` per task), plus `apex:scout` / `apex:investigator` as needed | **Every Plan Task**: `task_brief.py` -> `apex:slice-builder` + `apex:spec-auditor` (+ `apex:adversarial-judge` + `apex:deslopper`) |
| **Worktree** | Current checkout | Current checkout | Current checkout (or opt-in `.apex/worktrees/<branch>` anchored to `HEAD` - never built-in `isolation: worktree`) |
| **Exit Gate** | Proof command + zero-slop diff | Safe suite gate + `lean_diff_check.py` | `verify_evidence.py --ship` + `lean_diff_check.py` + 2-stage review |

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

### Stage A - `apex:spec-auditor` (Did We Build the Right Thing Without Bloat?)
1. Every explicit requirement and acceptance criterion from the prompt/spec is implemented and tested.
2. Zero unrequested features, config knobs, or speculative abstractions crept into the diff.
3. **Lean Test Admission**: Every newly committed test pins a real recorded runtime/wire shape or a reachable safety invariant (1 parametrized test per behavior; zero mock `return X -> assert X` tautologies, type/schema-guaranteed tests, boundary-refused interior tests, `2^N` boolean flag grids, or session-scoped repo-walk AST memory hogs).

### Stage B - `apex:adversarial-judge` (Is It Sound, Safe, and Lean? - Risk-Gated on Tactical, Mandatory on Architectural)
1. **State Invariants & Reachability Classification**: Timeouts, retries, empty inputs, concurrent races, partial failures, and rollback paths behave deterministically. Security and data-loss defects remain blocking everywhere; non-security internal-helper issues blocked by upstream boundary parsing are downgraded to `Latent (Not Reachable Today)` rather than turned into synthetic tests.
2. **Security Boundaries**: Authz, path containment, secret handling, injection/SSRF surfaces checked.
3. **Subtract-Before-Add (Code & Tests)**: Can any new helper, class, flag, zero-value test, or 30% of added lines be deleted or folded into types/boundaries while preserving clarity and behavior?
