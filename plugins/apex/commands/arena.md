---
description: "Spawn 2-3 parallel candidate implementations in isolated worktrees/dirs, score against an objective rubric via cross-judge, and graft the strongest parts"
argument-hint: "<problem_or_module>"
---

# `/apex:arena` - Parallel Multi-Candidate Bake-Off & Grafting

Avoid locking into a suboptimal first shape (`${CLAUDE_PLUGIN_ROOT}/skills/apex-review-and-arena/SKILL.md`):

1. **Frame**: Define one shared prompt contract + a hidden 3-6 criterion grading rubric.
2. **Fan Out**: Create isolated `.apex/worktrees/arena-<k>` worktrees anchored explicitly to `HEAD` (`git worktree add -b apex-arena-<k> .apex/worktrees/arena-<k> HEAD` - never built-in `isolation: worktree`, which branches from the default branch instead of `HEAD`) and spawn 2-3 parallel `apex:slice-builder` (`subagent_type: "apex:slice-builder"`) candidates (`Minimal Baseline`, `Clean Domain Redesign`, `Performance-First`).
3. **Cross-Judge**: Score every candidate criterion-by-criterion via `apex:adversarial-judge` (`subagent_type: "apex:adversarial-judge"`).
4. **Pick, Graft & Clean Up**: Select the cleanest extensible base, manually graft the best 1-2 insights/tests from the runners-up, verify with `verify_evidence.py`, and remove temporary worktrees.
