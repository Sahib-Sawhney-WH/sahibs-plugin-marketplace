#!/usr/bin/env node
/**
 * Apex SessionStart Bootstrap Hook (`hooks/session-bootstrap.mjs`)
 * ================================================================
 * Injects a ultra-lean (<170-token) Adaptive Triage + Multi-Model Routing +
 * Proof-Before-Completion reminder on startup/resume/compaction, plus active
 * `.apex/models.json` role mappings if configured in the workspace.
 */

import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

let modelLine = 'Model Routing: default `balanced` (fast `scout` for repo tracing, `slice-builder` for scoped TDD, high-reasoning `adversarial-judge` for trade-offs & review; run `/apex:setup` to customize).';
const modelsPath = join(process.cwd(), '.apex', 'models.json');
if (existsSync(modelsPath)) {
  try {
    const cfg = JSON.parse(readFileSync(modelsPath, 'utf8'));
    const r = cfg.roles || {};
    modelLine = `Active .apex/models.json preset="${cfg.preset}": scout=${r.scout?.claude || 'haiku'}, builder=${r.builder?.claude || 'sonnet'}, judge=${r.judge?.claude || 'opus'}.`;
  } catch (err) {
    modelLine = `Warning: .apex/models.json could not be parsed (${err.message}); using balanced defaults.`;
  }
}

const context = [
  'Apex Adaptive Engineering OS active:',
  '1. TRIAGE FIRST: Surgical (<30 LOC, clear) -> execute & prove directly with zero spec ceremony. Tactical (2-6 files) -> state 3-line Goal / Non-Goals / Proof Contract, then execute. Architectural or ambiguous -> Look Before You Ask, run Socratic spec + trade-off options (`apex-spec-and-plan`), get approval, then execute autonomously (`Rulings, not stalls`) in current checkout (worktrees opt-in only).',
  `2. ${modelLine}`,
  '3. RIGOR & LEAN CODE: Fix root causes (never guess-and-patch; 3-strike architecture reset). Subtract before adding, strip AI narration comments & silent `catch`/`except: pass` (`lean_diff_check.py`), and NEVER claim completion without fresh non-vacuous runtime proof (`verify_evidence.py`). Candor over sycophancy.',
].join('\n');

const output = {
  hookSpecificOutput: {
    hookEventName: 'SessionStart',
    additionalContext: context,
  },
};

process.stdout.write(JSON.stringify(output));
