#!/usr/bin/env node
/**
 * Real-Time MCP Forge PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs`)
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const mcpValidator = join(pluginRoot, 'skills', 'mcp-review-and-validate', 'scripts', 'validate_mcp_server.py');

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
if (!['.py', '.ts', '.js', '.cs', '.go', '.json'].includes(ext)) process.exit(0);

let content = '';
try {
  content = readFileSync(filePath, 'utf8');
} catch {
  process.exit(0);
}

const shouldScan =
  base === '.mcp.json' ||
  base === 'mcp.json' ||
  base === 'claude_desktop_config.json' ||
  base === 'server.json' ||
  content.includes('FastMCP') ||
  content.includes('mcp.server') ||
  content.includes('@modelcontextprotocol/sdk') ||
  content.includes('McpServer') ||
  content.includes('mcpServers');

if (!shouldScan) process.exit(0);

let report = null;
for (const pyCmd of ['python3', 'python']) {
  const res = spawnSync(pyCmd, [mcpValidator, filePath, '--json'], {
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
      additionalContext: `MCP Forge Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`,
    },
  }),
);
