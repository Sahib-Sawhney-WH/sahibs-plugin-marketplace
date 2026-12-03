#!/usr/bin/env node
/**
 * Cross-Platform Dapr PostToolUse Guardrail Hook (Windows / macOS / Linux)
 * Invoked by Claude Code (or compatible hook runners) after Write / Edit / MultiEdit.
 *
 * Design guarantees:
 *   - Pure Node.js launcher (always present alongside Claude Code; no bash/python3 OS mismatch)
 *   - Fast-exits in <5ms when the edited file has no Dapr markers
 *   - Runs `validate_dapr.py` on Dapr YAML/JSON manifests and `validate_dapr_code.py` on Dapr code/deps
 *   - Never crashes or blocks edits if Python/PyYAML is unavailable; injects concise `additionalContext`
 *     when Dapr schema, security, or workflow-determinism issues are detected.
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, extname, basename, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = process.env.CLAUDE_PLUGIN_ROOT
  ? resolve(process.env.CLAUDE_PLUGIN_ROOT)
  : resolve(dirname(fileURLToPath(import.meta.url)), '..');

const yamlValidator = join(
  pluginRoot,
  'skills',
  'dapr-review-and-validate',
  'scripts',
  'validate_dapr.py',
);
const codeValidator = join(
  pluginRoot,
  'skills',
  'dapr-review-and-validate',
  'scripts',
  'validate_dapr_code.py',
);

function readStdin() {
  try {
    return readFileSync(0, 'utf8');
  } catch {
    return '';
  }
}

function findPython() {
  for (const bin of ['python', 'python3', 'py']) {
    const res = spawnSync(bin, ['--version'], { encoding: 'utf8', timeout: 2000 });
    if (res.status === 0) return bin;
  }
  return null;
}

function runValidator(pyBin, scriptPath, targetPath) {
  if (!existsSync(scriptPath)) return [];
  const res = spawnSync(pyBin, [scriptPath, targetPath, '--json'], {
    encoding: 'utf8',
    timeout: 5000,
  });
  if (!res.stdout) return [];
  try {
    const parsed = JSON.parse(res.stdout);
    return Array.isArray(parsed.findings) ? parsed.findings : [];
  } catch {
    return [];
  }
}

function main() {
  const raw = readStdin().trim();
  if (!raw) process.exit(0);

  let payload;
  try {
    payload = JSON.parse(raw);
  } catch {
    process.exit(0);
  }

  const input = payload.tool_input || payload.input || {};
  const filePath = input.file_path || input.path || input.TargetFile;
  if (!filePath || typeof filePath !== 'string' || !existsSync(filePath)) {
    process.exit(0);
  }

  const ext = extname(filePath).toLowerCase();
  const base = basename(filePath).toLowerCase();

  let content = '';
  try {
    content = readFileSync(filePath, 'utf8');
  } catch {
    process.exit(0);
  }

  const isYamlOrJson = ext === '.yaml' || ext === '.yml' || (ext === '.json' && base.includes('dapr'));
  const isDaprManifest =
    isYamlOrJson &&
    (base === 'dapr.yaml' ||
      (base === 'values.yaml' && content.includes('dapr')) ||
      content.includes('dapr.io/') ||
      content.includes('componentType:') ||
      content.includes('"componentType"'));

  const isCodeOrDeps =
    ['.py', '.cs', '.ts', '.js', '.go', '.java', '.csproj'].includes(ext) ||
    base === 'pyproject.toml' ||
    (base.startsWith('requirements') && ext === '.txt');
  const isDaprCode =
    isCodeOrDeps &&
    (content.includes('dapr') ||
      content.includes('Dapr') ||
      content.includes('durabletask') ||
      content.includes('OrchestrationContext') ||
      content.includes('call_activity') ||
      content.includes('call_child_workflow') ||
      content.includes('wait_for_external_event') ||
      content.includes('create_timer') ||
      content.includes('DurableAgent') ||
      content.includes('diagrid') ||
      content.includes('Diagrid') ||
      content.includes('Workflow'));

  if (!isDaprManifest && !isDaprCode) {
    process.exit(0);
  }

  const pyBin = findPython();
  if (!pyBin) process.exit(0);

  const findings = [
    ...(isDaprManifest ? runValidator(pyBin, yamlValidator, filePath) : []),
    ...(isDaprCode ? runValidator(pyBin, codeValidator, filePath) : []),
  ].filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');

  if (findings.length === 0) {
    process.exit(0);
  }

  const lines = findings
    .slice(0, 8)
    .map((f) => `- [${f.severity} ${f.code}] ${f.location}: ${f.message} -> Fix: ${f.fix}`);
  const summary = [
    `Dapr Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:`,
    ...lines,
  ].join('\n');

  process.stdout.write(
    JSON.stringify({
      hookSpecificOutput: {
        hookEventName: 'PostToolUse',
        additionalContext: summary,
      },
    }),
  );
  process.exit(0);
}

main();
