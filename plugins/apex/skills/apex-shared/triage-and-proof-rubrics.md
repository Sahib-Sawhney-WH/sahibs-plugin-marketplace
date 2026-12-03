# Adaptive Triage Matrix, Proof Artifact Schema & Review Rubrics

## 1. Adaptive Complexity Triage Matrix

| Dimension | Tier 0: `SURGICAL` | Tier 1: `TACTICAL` | Tier 2: `ARCHITECTURAL` |
| :--- | :--- | :--- | :--- |
| **Typical Size** | `<30 LOC`, 1–2 files | `30–250 LOC`, 2–6 files | `>250 LOC`, 6+ files, or cross-service |
| **Ambiguity** | Clear, single interpretation | Minor implementation choices | Product/UX trade-offs, new API/schema/state machine |
| **Upfront Gate** | None — execute directly | 3-bullet **Inline Contract** | **Socratic Spec + Bite-Sized Plan + User Sign-Off** |
| **Subagents** | Direct in main context | Optional `scout` + 1-pass review | `scout` -> `slice-builder`(s) -> `spec-auditor` + `adversarial-judge` |
| **Worktree** | Current checkout | Current checkout | Current checkout (or `--worktree` for `/apex:arena`) |
| **Exit Gate** | Proof command + zero-slop diff | Proof command + `lean_diff_check.py` | `verify_evidence.py` + `lean_diff_check.py` + 2-stage review |

---

## 2. Canonical Proof Block (Required Before Declaring Completion)

```markdown
### Verification Proof
- **Commands Executed**: `<exact command(s)>` -> `exit 0` (`<N> passed`, `0 skipped/vacuous`)
- **Runtime / Edge Check**: `<real CLI / HTTP / state transition verified>`
- **Diff Footprint**: `+<added> / -<removed>` across `<F>` files (`lean_diff_check.py`: 0 critical, 0 warnings)
```

---

## 3. Two-Stage Independent Review Rubric

### Stage A — `spec-auditor` (Did We Build the Right Thing?)
1. Every explicit requirement and acceptance criterion from the prompt/spec is implemented and tested.
2. Zero unrequested features, config knobs, or speculative abstractions crept into the diff.
3. Backward-compatibility and error contracts match what callers expect.

### Stage B — `adversarial-judge` (Is It Sound, Safe, and Lean?)
1. **State & Failure Invariants**: Timeouts, retries, empty inputs, concurrent races, partial failures, and rollback paths behave deterministically.
2. **Security Boundaries**: Authz, path containment, secret handling, injection/SSRF surfaces checked.
3. **Subtract-Before-Add**: Can any new helper, class, flag, or 30% of added lines be deleted while preserving clarity and behavior?
