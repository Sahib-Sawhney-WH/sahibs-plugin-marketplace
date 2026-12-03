#!/usr/bin/env node
/**
 * Real-Time Auth Zero-Trust PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs`)
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const authValidator = join(pluginRoot, 'skills', 'auth-review-and-validate', 'scripts', 'validate_auth.py');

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
if (!['.py', '.cs', '.ts', '.tsx', '.js', '.jsx', '.go', '.rego', '.cedar', '.fga'].includes(ext)) process.exit(0);

let content = '';
try {
  content = readFileSync(filePath, 'utf8');
} catch {
  process.exit(0);
}

const isPolicy = ['.rego', '.cedar', '.fga'].includes(ext);
const looksLikeAuth =
  isPolicy ||
  content.includes('jwt.') ||
  content.includes('msal') ||
  content.includes('ConfidentialClientApplication') ||
  content.includes('TokenValidationParameters') ||
  content.includes('response_type=') ||
  content.includes('grant_type=') ||
  content.includes('access_token');

if (!looksLikeAuth) process.exit(0);

let report = null;
for (const pyCmd of ['python3', 'python']) {
  const res = spawnSync(pyCmd, [authValidator, filePath, '--json'], {
    encoding: 'utf8',
    timeout: 8000,
  });
  if (!res.error && res.stdout) {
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
process.stdout.write(
  JSON.stringify({
    hookSpecificOutput: {
      hookEventName: 'PostToolUse',
      additionalContext: `Auth Zero-Trust Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`,
    },
  }),
);
