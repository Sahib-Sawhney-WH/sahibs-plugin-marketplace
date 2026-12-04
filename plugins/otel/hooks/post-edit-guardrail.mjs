#!/usr/bin/env node
/**
 * Real-Time OpenTelemetry & Structured Logging PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs`)
 * Runs after `Write`, `Edit`, and `MultiEdit` (v1.1.0).
 * - Non-telemetry/non-logging files exit in <5ms with zero output.
 * - OTel Collector YAML, OpenTelemetryCollector CRDs, ConfigMaps, and PrometheusRules run `validate_otel_config.py`.
 * - Application code touching logging or OpenTelemetry (Python, C#/.NET, TypeScript/Node.js, Go, Java) runs `validate_otel_code.py`.
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = process.env.CLAUDE_PLUGIN_ROOT || resolve(dirname(fileURLToPath(import.meta.url)), '..');
const codeValidator = join(pluginRoot, 'skills', 'otel-review-and-validate', 'scripts', 'validate_otel_code.py');
const cfgValidator = join(pluginRoot, 'skills', 'otel-review-and-validate', 'scripts', 'validate_otel_config.py');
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

let content = '';
try {
  content = readFileSync(filePath, 'utf8');
} catch {
  process.exit(0);
}

let report = null;
if (ext === '.yaml' || ext === '.yml') {
  const looksLikeOtelOrRules =
    ((content.includes('receivers:') || content.includes('exporters:')) && content.includes('service:')) ||
    content.includes('kind: OpenTelemetryCollector') ||
    content.includes('kind: PrometheusRule');
  if (looksLikeOtelOrRules) {
    report = runPythonValidator(cfgValidator, filePath);
  }
} else if (['.py', '.cs', '.ts', '.tsx', '.js', '.jsx', '.go', '.java'].includes(ext)) {
  const looksLikeLoggingOrOtel =
    content.includes('opentelemetry') ||
    content.includes('OpenTelemetry') ||
    content.includes('TracerProvider') ||
    content.includes('MeterProvider') ||
    content.includes('NodeSDK') ||
    content.includes('SimpleSpanProcessor') ||
    content.includes('startSpan(') ||
    content.includes('startActiveSpan(') ||
    content.includes('ActivitySource') ||
    content.includes('StartActivity(') ||
    content.includes('Activity.Current') ||
    content.includes('RecordException(') ||
    content.includes('AddException(') ||
    content.includes('structlog') ||
    content.includes('logging.') ||
    content.includes('logger.') ||
    content.includes('_logger.') ||
    content.includes('log.info(') ||
    content.includes('log.warn(') ||
    content.includes('log.warning(') ||
    content.includes('log.error(') ||
    content.includes('log.exception(') ||
    content.includes('console.log(') ||
    content.includes('console.info(') ||
    content.includes('console.warn(') ||
    content.includes('console.error(') ||
    content.includes('console.debug(') ||
    content.includes('ILogger') ||
    content.includes('LogInformation') ||
    content.includes('LogWarning') ||
    content.includes('LogError') ||
    content.includes('LogCritical') ||
    content.includes('LogDebug') ||
    content.includes('pino(') ||
    content.includes('slog.') ||
    content.includes('LoggerFactory');
  if (looksLikeLoggingOrOtel) {
    report = runPythonValidator(codeValidator, filePath);
  }
}

const findings = (report?.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');
if (findings.length === 0) process.exit(0);

const summaryLines = findings.slice(0, 8).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
const out = {
  hookSpecificOutput: {
    hookEventName: 'PostToolUse',
    additionalContext: `OpenTelemetry & Logging Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`,
  },
};
process.stdout.write(JSON.stringify(out));
