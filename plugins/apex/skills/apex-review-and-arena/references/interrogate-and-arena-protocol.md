# `/apex:interrogate` & `/apex:arena` Execution Protocol

## 1. Opt-In Worktree Isolation for `/apex:arena`

Create isolated scratch worktrees **only** during parallel `/apex:arena` runs so candidates never collide on shared files (`Separate Before Serializing Shared State`):
```bash
git worktree add -b apex-arena-1 .apex/worktrees/arena-1 HEAD
git worktree add -b apex-arena-2 .apex/worktrees/arena-2 HEAD
```
After grafting the winning solution back into the user's primary branch and verifying tests pass, **always** clean up scratch worktrees and temp branches:
```bash
git worktree remove --force .apex/worktrees/arena-1
git worktree remove --force .apex/worktrees/arena-2
git branch -D apex-arena-1 apex-arena-2
```

---

## 2. Arena Synthesis Report Format
```markdown
### Arena Synthesis
- **Rubric**: <3-6 graded criteria>
- **Winner Base**: Candidate <K> - <why its boundary/types won>
- **Grafted Improvements**: <specific test/edge-handling ported from Candidate M>
- **Rejected Approaches**: <what lost and why>
- **Verification**: `<proof command>` -> `exit 0`
```

---

## 3. Interrogate Verdict Format
```markdown
### Interrogate Verdict
- **Intent & Public Entry-Point Boundary Tested**: <1-sentence contract + upstream parser/schema boundary>
- **Blocking Breaks (Reachable or Security / Data-Loss)**:
  1. `<title>` - Repro: `<command>` -> Actual: `<output>` vs Expected: `<expected>`
- **Latent Notes (Not Reachable Today)**:
  - `<internal helper note>` - blocked upstream by `<parser:line>`; optional type-narrowing candidate (no synthetic test needed)
- **Dropped Unproven Claims**: `<count>` (style/speculative items without failing execution proof)
```
