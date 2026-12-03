#!/usr/bin/env node
/**
 * Apex Real-Time PostToolUse Lean Guardrail (`hooks/post-edit-lean-guard.mjs`)
 * ============================================================================
 * Runs after `Write`, `Edit`, and `MultiEdit`.
 * - Respects `activation="on-demand"` in `.apex/models.json` or `APEX_ACTIVATION=on-demand`
 *   so `/poteto-mode`-style explicit workspaces stay completely silent until invoked.
 * - Non-code files exit in <5ms with zero output.
 * - Code files run `lean_diff_check.py` and surface CRITICAL / high-signal slop
 *   (truncation stubs `SLOP-002`, silent exception swallowing `SLOP-003`,
 *   leftover `debugger;`/`breakpoint()` `SLOP-004`) immediately.
 * - Plan files under `docs/apex/plans/*.md` run `validate_plan.py`.
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

function resolveActivationMode() {
  const envMode = (process.env.APEX_ACTIVATION || '').trim().toLowerCase();
  if (envMode === 'on-demand' || envMode === 'always') return envMode;
  const modelsPath = join(process.cwd(), '.apex', 'models.json');
  if (existsSync(modelsPath)) {
    try {
      const cfg = JSON.parse(readFileSync(modelsPath, 'utf8'));
      if (cfg.activation === 'on-demand') return 'on-demand';
    } catch {
      return 'always';
    }
  }
  return 'always';
}

if (resolveActivationMode() === 'on-demand') {
  process.exit(0);
}

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const leanChecker = join(pluginRoot, 'skills', 'apex-lean-and-unslop', 'scripts', 'lean_diff_check.py');
const planChecker = join(pluginRoot, 'skills', 'apex-spec-and-plan', 'scripts', 'validate_plan.py');

let rawStdin = '';
try {
  rawStdin = readFileSync(0, 'utf8');
} catch {
  process.exit(0);
}
if (!rawStdin.trim()) process.exit(0);

let event;
try {
  event = JSON.parse(rawStdin);
} catch {
  process.exit(0);
}

const toolInput = event?.tool_input || {};
const filePath = toolInput.file_path || toolInput.path || '';
if (!filePath || !existsSync(filePath)) process.exit(0);

const normalized = filePath.replace(/\\/g, '/').toLowerCase();
const ext = extname(filePath).toLowerCase();
const codeExts = new Set(['.py', '.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.cs', '.go', '.rs', '.java']);

function runPythonJson(script, target) {
  for (const pyCmd of ['python3', 'python']) {
    const res = spawnSync(pyCmd, [script, target, '--json'], {
      encoding: 'utf8',
      timeout: 8000,
    });
    if (!res.error && res.stdout) {
      try {
        return JSON.parse(res.stdout);
      } catch {
        return null;
      }
    }
  }
  return null;
}

let findings = [];
if (normalized.includes('/plans/') && ext === '.md') {
  const report = runPythonJson(planChecker, filePath);
  findings = (report?.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');
} else if (codeExts.has(ext) && basename(filePath) !== 'lean_diff_check.py') {
  const report = runPythonJson(leanChecker, filePath);
  // Surface critical stubs/swallowed errors + debug traps immediately; save soft style checks for /apex:unslop
  findings = (report?.findings || []).filter(
    (f) => f.severity === 'CRITICAL' || f.code === 'SLOP-004',
  );
}

if (findings.length === 0) process.exit(0);

const lines = findings.slice(0, 5).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
const out = {
  hookSpecificOutput: {
    hookEventName: 'PostToolUse',
    additionalContext: `Apex Lean Guardrail flagged ${findings.length} issue(s) in ${basename(filePath)}:\n${lines.join('\n')}`,
  },
};
process.stdout.write(JSON.stringify(out));
