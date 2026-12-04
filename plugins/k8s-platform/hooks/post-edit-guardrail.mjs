#!/usr/bin/env node
/**
 * Real-Time K8s Platform PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs`, v1.1.0)
 * Delegates YAML validation to `validate_k8s_platform.py` (Gateway API v1.5 ReferenceGrant v1/v1beta1,
 * Kyverno CEL policies.kyverno.io/v1 & K8S-POL-001, PSS, PDB, KEDA, Karpenter v1, Argo CD, and ESO v1).
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = process.env.CLAUDE_PLUGIN_ROOT || resolve(dirname(fileURLToPath(import.meta.url)), '..');
const k8sValidator = join(pluginRoot, 'skills', 'k8s-platform-review-and-validate', 'scripts', 'validate_k8s_platform.py');
const pyCandidates = process.platform === 'win32' ? ['python', 'python3'] : ['python3', 'python'];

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

const ext = extname(filePath).toLowerCase();
if (!['.yaml', '.yml'].includes(ext)) process.exit(0);

let content = '';
try {
  content = readFileSync(filePath, 'utf8');
} catch {
  process.exit(0);
}
if (!content.includes('apiVersion:') || !content.includes('kind:')) process.exit(0);

let report = null;
for (const pyCmd of pyCandidates) {
  const res = spawnSync(pyCmd, [k8sValidator, filePath, '--json'], {
    encoding: 'utf8',
    timeout: 4500,
  });
  if (res.error) continue;
  if (res.stdout) {
    try {
      report = JSON.parse(res.stdout);
      break;
    } catch {
      report = null;
    }
  }
}

const findings = (report?.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');
if (findings.length === 0) process.exit(0);

const summaryLines = findings.slice(0, 6).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
const msg = `K8s Platform Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`;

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
