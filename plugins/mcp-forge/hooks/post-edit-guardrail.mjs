#!/usr/bin/env node
/**
 * Real-Time MCP Forge PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs` v1.1.0)
 * Delegates to `validate_mcp_server.py --json` for zero-false-positive AST & protocol checks,
 * covering MCP-PROTO-001/002, MCP-SEC-001..003, MCP-SDK-001 (retired mcp.server.fastmcp),
 * MCP-TOOL-001/002, MCP-CTX-001, and MCP-CFG-001.
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = process.env.CLAUDE_PLUGIN_ROOT || resolve(dirname(fileURLToPath(import.meta.url)), '..');
const mcpValidator = join(pluginRoot, 'skills', 'mcp-review-and-validate', 'scripts', 'validate_mcp_server.py');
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
  content.includes('fastmcp') ||
  content.includes('MCPServer') ||
  content.includes('mcp.server') ||
  content.includes('@modelcontextprotocol/') ||
  content.includes('McpServer') ||
  content.includes('McpServerTool') ||
  content.includes('ModelContextProtocol') ||
  content.includes('NewMCPServer') ||
  content.includes('mcp.NewServer') ||
  content.includes('StdioServerTransport') ||
  content.includes('StreamableHTTPServerTransport') ||
  content.includes('WithStdioServerTransport') ||
  content.includes('ServeStdio') ||
  content.includes('mcpServers');

if (!shouldScan) process.exit(0);

let report = null;
for (const pyCmd of pyCandidates) {
  const res = spawnSync(pyCmd, [mcpValidator, filePath, '--json'], {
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

const summaryLines = findings.slice(0, 8).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
const msg = `MCP Forge Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`;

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
