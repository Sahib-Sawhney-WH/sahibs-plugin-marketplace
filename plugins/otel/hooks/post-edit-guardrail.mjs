#!/usr/bin/env node
/**
 * Real-Time OpenTelemetry & Structured Logging PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs`)
 * Runs after `Write`, `Edit`, and `MultiEdit`.
 * - Non-telemetry/non-logging files exit in <5ms with zero output.
 * - OTel Collector YAML, OpenTelemetryCollector CRDs, and PrometheusRules run `validate_otel_config.py`.
 * - Application code touching logging or OpenTelemetry runs `validate_otel_code.py`.
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const codeValidator = join(pluginRoot, 'skills', 'otel-review-and-validate', 'scripts', 'validate_otel_code.py');
const cfgValidator = join(pluginRoot, 'skills', 'otel-review-and-validate', 'scripts', 'validate_otel_config.py');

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

function runPythonValidator(scriptPath, targetPath) {
  for (const pyCmd of ['python3', 'python']) {
    const res = spawnSync(pyCmd, [scriptPath, targetPath, '--json'], {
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

let content = '';
try {
  content = readFileSync(filePath, 'utf8');
} catch {
  process.exit(0);
}

let report = null;
if (ext === '.yaml' || ext === '.yml') {
  const looksLikeOtelOrRules =
    (content.includes('receivers:') && content.includes('pipelines:')) ||
    content.includes('kind: OpenTelemetryCollector') ||
    content.includes('kind: PrometheusRule');
  if (looksLikeOtelOrRules) {
    report = runPythonValidator(cfgValidator, filePath);
  }
} else if (['.py', '.cs', '.ts', '.tsx', '.js', '.jsx', '.go', '.java'].includes(ext)) {
  const looksLikeLoggingOrOtel =
    content.includes('opentelemetry') ||
    content.includes('OpenTelemetry') ||
    content.includes('structlog') ||
    content.includes('logging.') ||
    content.includes('logger.') ||
    content.includes('log.') ||
    content.includes('ILogger') ||
    content.includes('pino') ||
    content.includes('slog.');
  if (looksLikeLoggingOrOtel) {
    report = runPythonValidator(codeValidator, filePath);
  }
}

const findings = (report?.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');
if (findings.length === 0) process.exit(0);

const summaryLines = findings.slice(0, 6).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
const out = {
  hookSpecificOutput: {
    hookEventName: 'PostToolUse',
    additionalContext: `OpenTelemetry & Logging Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`,
  },
};
process.stdout.write(JSON.stringify(out));
