#!/usr/bin/env node
/**
 * Apex SessionStart Bootstrap Hook (`hooks/session-bootstrap.mjs`)
 * ================================================================
 * Minimal router bootstrap (~140 tokens) across Claude Code, Cursor, and Copilot CLI:
 * 1. Subagent bypass line so `apex:*` workers execute their brief directly.
 * 2. Active autonomy gear (`adaptive` | `autopilot` | `collaborative`) + instruction to load `apex-router` first.
 * 3. Binary delegation rule (`delegation="subagent"` default vs `"inline"`), strictly allowlisted via `SAFE_SLUG_RE`.
 * 4. Optional `superpowers` collision warning.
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

function detectSuperpowersCollision() {
  const settingsPath =
    process.env.APEX_CLAUDE_SETTINGS_PATH || join(homedir(), '.claude', 'settings.json');
  if (!existsSync(settingsPath)) return null;
  try {
    const settings = JSON.parse(readFileSync(settingsPath, 'utf8'));
    const enabled = settings?.enabledPlugins || {};
    if (Object.entries(enabled).some(([k, v]) => v === true && k.toLowerCase().startsWith('superpowers'))) {
      return 'Note: `superpowers` is enabled alongside Apex; run `/plugin disable superpowers` to avoid ceremony conflicts.';
    }
  } catch {
    return null;
  }
  return null;
}

const gearSummary = {
  adaptive:
    '1. ADAPTIVE TRIAGE (`autonomy="adaptive"`): Load `apex:apex-router` first. Surgical (1-2 known files, <30 LOC) runs inline; Tactical (3-5 files or 30-250 LOC) posts a Short Contract; Architectural (6+ files / >250 LOC / boundary) aligns on a spec + plan first.',
  autopilot:
    '1. AUTOPILOT ACTIVE (`autonomy="autopilot"` - NEVER BLOCK ON THE HUMAN except the 4 Hard Gates): Load `apex:apex-router` first. Main chat owns plan, ledger, and verdicts - NEVER multi-task code. Log rulings (including delegation) to `.apex/decisions.tsv`.',
  collaborative:
    '1. COLLABORATIVE (`autonomy="collaborative"`): Load `apex:apex-router` first. Surgical (1-2 known files, <30 LOC) runs inline; present Short Contract or Spec/Plan + execution choice and wait for explicit sign-off before Tactical or Architectural edits.',
};

const delegationLine =
  delegation === 'inline'
    ? `2. DELEGATION (\`delegation="inline"\`, preset="${preset}": scout=${scoutModel}, builder=${builderModel}, judge=${judgeModel}): Run inline unless \`--subagents\`, \`/apex:execute\`, or \`/apex:arena\` is invoked.`
    : `2. DELEGATION (\`delegation="subagent"\`, preset="${preset}": scout=${scoutModel}, builder=${builderModel}, judge=${judgeModel}): Above Surgical, dispatch EVERY plan task and Tactical slice via the Agent tool to \`apex:slice-builder\` (1-worker floor; serial when sharing files, parallel-wave when disjoint) + \`apex:spec-auditor\` after each task or joined wave (\`--inline\` opts out). Branch \`.apex/worktrees/<slug>\` from \`HEAD\` if isolation is needed.`;

const collisionNote = detectSuperpowersCollision();
const lines = [
  'Apex active (Subagent Bypass: if spawned as an `apex:*` subagent, skip startup routing and execute your assigned brief directly without spawning subagents):',
  gearSummary[autonomy],
  delegationLine,
];
if (collisionNote) lines.push(`3. ${collisionNote}`);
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
