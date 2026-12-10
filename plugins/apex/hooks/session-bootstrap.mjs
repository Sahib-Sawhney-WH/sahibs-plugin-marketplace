#!/usr/bin/env node
/**
 * Apex SessionStart Bootstrap Hook (`hooks/session-bootstrap.mjs`)
 * ================================================================
 * Minimal router bootstrap across Claude Code, Cursor, and Copilot CLI:
 * 1. Subagent bypass line so `apex:*` workers execute their brief directly.
 * 2. Active autonomy gear (`adaptive` | `autopilot` | `collaborative`) + instruction to load `apex-router` first.
 * 3. Binary delegation rule (`delegation="subagent"` default vs `"inline"`), strictly allowlisted via `SAFE_SLUG_RE`.
 * 4. Superpowers plugin collision AND `.superpowers/` leftover directory routing (`apex:execute`).
 */

import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const VALID_AUTONOMY = new Set(['adaptive', 'autopilot', 'collaborative']);
const VALID_ACTIVATION = new Set(['always', 'on-demand']);
const VALID_DELEGATION = new Set(['subagent', 'inline']);
const SAFE_SLUG_RE = /^[A-Za-z0-9._:-]{1,48}$/;

function safeSlug(val, fallback) {
  return typeof val === 'string' && SAFE_SLUG_RE.test(val.trim()) ? val.trim() : fallback;
}

let activation = 'always';
let autonomy = 'adaptive';
let delegation = 'subagent';
let preset = 'balanced';
let scoutModel = 'haiku';
let builderModel = 'sonnet';
let judgeModel = 'opus';

const modelsPath = join(process.cwd(), '.apex', 'models.json');
if (existsSync(modelsPath)) {
  try {
    const cfg = JSON.parse(readFileSync(modelsPath, 'utf8'));
    const r = cfg?.roles && typeof cfg.roles === 'object' ? cfg.roles : {};
    if (VALID_ACTIVATION.has(cfg?.activation)) activation = cfg.activation;
    if (VALID_AUTONOMY.has(cfg?.autonomy)) autonomy = cfg.autonomy;
    if (VALID_DELEGATION.has(cfg?.delegation)) delegation = cfg.delegation;
    preset = safeSlug(cfg?.preset, 'custom');
    scoutModel = safeSlug(r.scout?.claude, 'haiku');
    builderModel = safeSlug(r.builder?.claude, 'sonnet');
    judgeModel = safeSlug(r.judge?.claude, 'opus');
  } catch {
    preset = 'balanced';
  }
}

const envActivation = (process.env.APEX_ACTIVATION || '').trim().toLowerCase();
if (VALID_ACTIVATION.has(envActivation)) activation = envActivation;
if (activation === 'on-demand') process.exit(0);

const envAutonomy = (process.env.APEX_AUTONOMY || '').trim().toLowerCase();
if (VALID_AUTONOMY.has(envAutonomy)) autonomy = envAutonomy;

const envDelegation = (process.env.APEX_DELEGATION || '').trim().toLowerCase();
if (VALID_DELEGATION.has(envDelegation)) delegation = envDelegation;

function detectSuperpowersState() {
  let pluginEnabled = false;
  const settingsPath =
    process.env.APEX_CLAUDE_SETTINGS_PATH || join(homedir(), '.claude', 'settings.json');
  if (existsSync(settingsPath)) {
    try {
      const settings = JSON.parse(readFileSync(settingsPath, 'utf8'));
      const enabled = settings?.enabledPlugins || {};
      pluginEnabled = Object.entries(enabled).some(
        ([k, v]) => v === true && k.toLowerCase().startsWith('superpowers')
      );
    } catch {
      pluginEnabled = false;
    }
  }
  const hasDotSuperpowers = existsSync(join(process.cwd(), '.superpowers'));
  if (pluginEnabled && hasDotSuperpowers) {
    return 'Note: `superpowers` is enabled alongside Apex (run `/plugin disable superpowers`), and `.superpowers/` exists in this repo - execute all approved plans (including plans in `.superpowers/`) by loading `apex:execute` first (NEVER call `superpowers:*` skills).';
  }
  if (pluginEnabled) {
    return 'Note: `superpowers` is enabled alongside Apex; run `/plugin disable superpowers` to avoid ceremony conflicts, and load `apex:execute` (never `superpowers:*`) for approved plans.';
  }
  if (hasDotSuperpowers) {
    return 'Note: `.superpowers/` folder detected - run any plan there (and any approved plan) through `apex:execute` first (NEVER call `superpowers:*` skills).';
  }
  return null;
}

const gearSummary = {
  adaptive:
    '1. ADAPTIVE TRIAGE (`autonomy="adaptive"`): On an approved plan (including under `docs/apex/plans/` or `.superpowers/`), load `apex:execute` FIRST (never `superpowers:*`); otherwise load `apex:apex-router` first. Surgical (1-2 known files, <30 LOC) runs inline; Tactical (3-5 files or 30-250 LOC) posts a Short Contract; Architectural (6+ files / >250 LOC / boundary) aligns on a spec + plan first.',
  autopilot:
    '1. AUTOPILOT ACTIVE (`autonomy="autopilot"` - NEVER BLOCK ON THE HUMAN except the 4 Hard Gates): Load `apex:execute` first when given a plan path (including `.superpowers/`), otherwise load `apex:apex-router` first. Main chat owns plan, ledger, and verdicts - NEVER multi-task code. Log rulings (including delegation) to `.apex/decisions.tsv`.',
  collaborative:
    '1. COLLABORATIVE (`autonomy="collaborative"`): On an approved plan, load `apex:execute` FIRST (never `superpowers:*`); otherwise load `apex:apex-router` first. Surgical (1-2 known files, <30 LOC) runs inline; present Short Contract or Spec/Plan + execution choice and wait for sign-off.',
};

const delegationLine =
  delegation === 'inline'
    ? `2. DELEGATION (\`delegation="inline"\`, preset="${preset}": scout=${scoutModel}, builder=${builderModel}, judge=${judgeModel}): Run inline unless \`--subagents\`, \`/apex:execute\`, or \`/apex:arena\` is invoked.`
    : `2. DELEGATION (\`delegation="subagent"\`, preset="${preset}": scout=${scoutModel}, builder=${builderModel}, judge=${judgeModel}): Above Surgical, pick the Execution Mode by the Delegation Payoff Rule (apex:apex-router) and record it in the ledger: \`lean\` for 1-2 tasks under ~150 LOC with no risky area (you build, commit per task, then one \`apex:spec-auditor\` audits the whole range); otherwise \`subagent\`: load \`apex:execute\` and dispatch each task via the Agent tool to \`apex:slice-builder\` (serial on shared files, parallel-wave on disjoint files) + \`apex:spec-auditor\` per task. \`--inline\` opts out. Use plain single git commands only; branch \`.apex/worktrees/<slug>\` from \`HEAD\` if isolation is needed.`;

const superpowersNote = detectSuperpowersState();
const lines = [
  'Apex active (Subagent Bypass: if spawned as an `apex:*` subagent, skip startup routing and execute your assigned brief directly without spawning subagents):',
  gearSummary[autonomy],
  delegationLine,
];
if (superpowersNote) lines.push(`3. ${superpowersNote}`);
const context = lines.join('\n');

let output;
if (process.env.CURSOR_PLUGIN_ROOT) {
  output = { additional_context: context };
} else if (process.env.COPILOT_CLI) {
  output = { additionalContext: context };
} else {
  output = {
    hookSpecificOutput: {
      hookEventName: 'SessionStart',
      additionalContext: context,
    },
  };
}

process.stdout.write(JSON.stringify(output));
