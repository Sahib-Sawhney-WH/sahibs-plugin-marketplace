#!/usr/bin/env node
/**
 * Real-Time Dataverse PostToolUse Guardrail Hook (`hooks/post-edit-guardrail.mjs`)
 * ===============================================================================
 * Runs after `Write`, `Edit`, and `MultiEdit`.
 * - Non-Dataverse files exit in <5ms with zero output.
 * - Solution XML / PCF `ControlManifest.Input.xml` / deployment settings JSON run `validate_dataverse_xml.py`.
 * - Dataverse Python, C# (`IPlugin` / `ServiceClient`), JS/TS (`Xrm.WebApi` / PCF), and dep pins run `validate_dataverse_code.py`.
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = process.env.CLAUDE_PLUGIN_ROOT || resolve(dirname(fileURLToPath(import.meta.url)), '..');
const codeValidator = join(pluginRoot, 'skills', 'dataverse-review-and-validate', 'scripts', 'validate_dataverse_code.py');
const xmlValidator = join(pluginRoot, 'skills', 'dataverse-review-and-validate', 'scripts', 'validate_dataverse_xml.py');
const isWin = process.platform === 'win32';
const pyCandidates = [];
for (const venvRoot of [
  process.env.CLAUDE_PLUGIN_DATA ? join(resolve(process.env.CLAUDE_PLUGIN_DATA), '.venv') : '',
  join(homedir(), '.dataverse-mcp-venv'),
]) {
  if (!venvRoot) continue;
  const bin = isWin ? join(venvRoot, 'Scripts', 'python.exe') : join(venvRoot, 'bin', 'python');
  if (existsSync(bin)) pyCandidates.push(bin);
}
pyCandidates.push(...(isWin ? ['python', 'python3'] : ['python3', 'python']));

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

const base = basename(filePath).toLowerCase();
const ext = extname(filePath).toLowerCase();

function runPythonValidator(scriptPath, targetPath) {
  for (const pyCmd of pyCandidates) {
    const res = spawnSync(pyCmd, [scriptPath, targetPath, '--json'], {
      encoding: 'utf8',
      timeout: 4500,
    });
    if (res.error) continue;
    if (res.stdout) {
      try {
        return JSON.parse(res.stdout);
      } catch {
        continue;
      }
    }
  }
  return null;
}

let report = null;
if (
  base === 'solution.xml' ||
  base === 'controlmanifest.input.xml' ||
  base === 'environmentvariabledefinition.xml' ||
  base === 'environmentvariablevalues.json' ||
  base.includes('deploymentsettings') ||
  base.includes('deployment-settings')
) {
  report = runPythonValidator(xmlValidator, filePath);
} else if (
  base === 'pyproject.toml' ||
  (base.startsWith('requirements') && ext === '.txt') ||
  ['.py', '.cs', '.ts', '.tsx', '.js', '.jsx'].includes(ext)
) {
  let content = '';
  try {
    content = readFileSync(filePath, 'utf8');
  } catch {
    process.exit(0);
  }
  const looksLikeDataverse =
    content.includes('Dataverse') ||
    content.includes('PowerPlatform') ||
    content.includes('crm.dynamics.com') ||
    content.includes('@odata.bind') ||
    content.includes('/api/data/v9.') ||
    content.includes('IPlugin') ||
    content.includes('PluginBase') ||
    content.includes('ILocalPluginContext') ||
    content.includes('ServiceClient') ||
    content.includes('IOrganizationService') ||
    content.includes('QueryExpression') ||
    content.includes('ComponentFramework') ||
    content.includes('getFormContext') ||
    content.includes('Xrm.Page') ||
    content.includes('Xrm.WebApi');
  if (looksLikeDataverse) {
    report = runPythonValidator(codeValidator, filePath);
  }
}

const findings = (report?.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');
if (findings.length === 0) process.exit(0);

const summaryLines = findings.slice(0, 6).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
const msg = `Dataverse Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`;

if (process.env.CURSOR_PLUGIN_ROOT && !process.env.CLAUDE_PLUGIN_ROOT) {
  process.stdout.write(JSON.stringify({ additional_context: msg }));
} else if (process.env.COPILOT_CLI) {
  process.stdout.write(JSON.stringify({ additionalContext: msg }));
} else {
  process.stdout.write(
    JSON.stringify({
      hookSpecificOutput: {
        hookEventName: 'PostToolUse',
        additionalContext: msg,
      },
    }),
  );
}
