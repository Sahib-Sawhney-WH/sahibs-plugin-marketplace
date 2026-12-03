#!/usr/bin/env node
/**
 * Apex SessionStart Bootstrap Hook (`hooks/session-bootstrap.mjs`)
 * ================================================================
 * Injects a lean (<190-token) Adaptive Triage / Autopilot + Multi-Model Routing +
 * Proof-Before-Completion reminder on startup/resume/compaction.
 * If `.apex/models.json` or `APEX_ACTIVATION` sets `activation="on-demand"`,
 * exits silently (`poteto-mode`-style explicit activation via `/apex:*`).
 */

import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const VALID_AUTONOMY = new Set(['adaptive', 'autopilot', 'collaborative']);
const VALID_ACTIVATION = new Set(['always', 'on-demand']);

let activation = 'always';
let autonomy = 'adaptive';
let modelLine = 'Model Routing: default `balanced` (fast `scout` for repo tracing, `slice-builder` for scoped TDD, high-reasoning `adversarial-judge` for trade-offs & review; run `/apex:setup` to customize).';

const modelsPath = join(process.cwd(), '.apex', 'models.json');
if (existsSync(modelsPath)) {
  try {
    const cfg = JSON.parse(readFileSync(modelsPath, 'utf8'));
    const r = cfg.roles || {};
    if (VALID_ACTIVATION.has(cfg.activation)) {
      activation = cfg.activation;
    }
    if (VALID_AUTONOMY.has(cfg.autonomy)) {
      autonomy = cfg.autonomy;
    }
    modelLine = `Active .apex/models.json preset="${cfg.preset}" activation="${activation}" autonomy="${autonomy}": scout=${r.scout?.claude || 'haiku'}, builder=${r.builder?.claude || 'sonnet'}, judge=${r.judge?.claude || 'opus'}.`;
  } catch (err) {
    modelLine = `Warning: .apex/models.json could not be parsed (${err.message}); using balanced/adaptive defaults.`;
  }
}

const envActivation = (process.env.APEX_ACTIVATION || '').trim().toLowerCase();
if (VALID_ACTIVATION.has(envActivation)) {
  activation = envActivation;
}
if (activation === 'on-demand') {
  process.exit(0);
}

const envAutonomy = (process.env.APEX_AUTONOMY || '').trim().toLowerCase();
if (VALID_AUTONOMY.has(envAutonomy)) {
  autonomy = envAutonomy;
}

const alignmentByGear = {
  adaptive:
    '1. ADAPTIVE TRIAGE (gear=`adaptive`; opt into `autopilot` anytime via `/apex:autopilot` or "don\'t block"): Surgical (<30 LOC, clear) -> execute & prove directly. Tactical (2-6 files) -> state 3-line Goal / Non-Goals / Proof Contract, then execute. Architectural or ambiguous -> Look Before You Ask, run Socratic spec + trade-offs (`apex-spec-and-plan`), get approval, then execute autonomously (`Rulings, not stalls`; log key forks in `.apex/decisions.tsv`). Stay in current checkout unless parallel isolation requires `.apex/worktrees/`.',
  autopilot:
    '1. AUTOPILOT ACTIVE (gear=`autopilot` - NEVER BLOCK ON THE HUMAN): Self-ground via `scout`, state a falsifiable Exit Predicate, run internal `spec-challenger` to prevent building dumb shapes, prototype empirical forks, own mid-run blockers, and append choices to `.apex/decisions.tsv` (`log_decision.py`). Pause ONLY on the 4 Hard Gates: (a) destructive/irreversible data/history ops, (b) credential/auth/security exposure, (c) unapproved shared push/deploy/PR merge, or (d) genuine dead-end after 3 approach pivots.',
  collaborative:
    '1. COLLABORATIVE ALIGNMENT (gear=`collaborative`): Surgical (<30 LOC, unambiguous) -> execute & prove directly. Tactical & Architectural -> Look Before You Ask, present concise spec + trade-offs + verification contract (`apex-spec-and-plan`), and wait for explicit human approval before writing code.',
};

const context = [
  'Apex Adaptive Engineering OS active:',
  alignmentByGear[autonomy],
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
