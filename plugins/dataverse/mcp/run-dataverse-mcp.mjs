#!/usr/bin/env node
/**
 * Cross-Platform Python Bootstrapper for the Dataverse MCP Server (`mcp/run-dataverse-mcp.mjs`)
 * Resolves `DATAVERSE_PYTHON`, active/workspace `.venv`, `python3` (macOS/Linux), or `python`/`py` (Windows)
 * so `.mcp.json` starts reliably across macOS, Linux, and Windows without assuming `python` is on PATH.
 */

import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const mcpDir = dirname(fileURLToPath(import.meta.url));
const pluginRoot = resolve(mcpDir, '..');
const serverScript = join(mcpDir, 'dataverse_server.py');
const passthroughArgs = process.argv.slice(2);

function candidateInterpreters() {
  const list = [];
  if (process.env.DATAVERSE_PYTHON) {
    list.push({ cmd: process.env.DATAVERSE_PYTHON, prefixArgs: [] });
  }
  const isWin = process.platform === 'win32';
  for (const base of [process.cwd(), pluginRoot]) {
    const venvPy = isWin
      ? join(base, '.venv', 'Scripts', 'python.exe')
      : join(base, '.venv', 'bin', 'python');
    if (existsSync(venvPy)) {
      list.push({ cmd: venvPy, prefixArgs: [] });
    }
  }
  if (isWin) {
    list.push({ cmd: 'python', prefixArgs: [] });
    list.push({ cmd: 'py', prefixArgs: ['-3'] });
    list.push({ cmd: 'python3', prefixArgs: [] });
  } else {
    list.push({ cmd: 'python3', prefixArgs: [] });
    list.push({ cmd: 'python', prefixArgs: [] });
  }
  return list;
}

let chosen = null;
for (const cand of candidateInterpreters()) {
  const probe = spawnSync(cand.cmd, [...cand.prefixArgs, '-c', 'import sys; print(sys.version_info[0])'], {
    encoding: 'utf8',
    timeout: 4000,
  });
  if (!probe.error && probe.status === 0 && (probe.stdout || '').trim() === '3') {
    chosen = cand;
    break;
  }
}

if (!chosen) {
  process.stderr.write(
    'Dataverse MCP Error: No Python 3 interpreter found. Install Python 3.10+ (or set DATAVERSE_PYTHON) and run: pip install -r mcp/requirements.txt\n',
  );
  process.exit(1);
}

const child = spawn(chosen.cmd, [...chosen.prefixArgs, serverScript, ...passthroughArgs], {
  stdio: 'inherit',
  env: process.env,
});

child.on('exit', (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
  } else {
    process.exit(code ?? 0);
  }
});
