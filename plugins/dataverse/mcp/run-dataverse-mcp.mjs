#!/usr/bin/env node
/**
 * Hardened Cross-Platform Python Bootstrapper for the Dataverse MCP Server (`mcp/run-dataverse-mcp.mjs`)
 *
 * Security & Persistence invariants:
 *   1. NEVER executes `.venv` or binaries from the open user project (`process.cwd()`), preventing
 *      a malicious cloned repository from running arbitrary code or exfiltrating `AZURE_*` secrets.
 *   2. Probes trusted interpreters in strict priority order:
 *        a) `DATAVERSE_PYTHON` (explicit user override)
 *        b) `${CLAUDE_PLUGIN_DATA}/.venv` (persistent plugin data directory preserved across plugin updates)
 *        c) `~/.dataverse-mcp-venv` (persistent user-home fallback outside Claude Code)
 *        d) `<plugin>/mcp/.venv` or `<plugin>/.venv` (legacy plugin-local fallback)
 *        e) System Python (`python3` / `python` / `py -3`)
 *   3. Verifies `mcp`, `requests`, and `azure.identity` imports in live mode before selecting an interpreter.
 *   4. Strips `PYTHONPATH` / `PYTHONSTARTUP` / `PYTHONHOME`, sets `PYTHONSAFEPATH=1` and
 *      `NoDefaultCurrentDirectoryInExePath=1`, and runs Python with `cwd: mcpDir` while passing the
 *      caller's workspace directory via `DATAVERSE_WORKSPACE_ROOT`.
 */

import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const mcpDir = dirname(fileURLToPath(import.meta.url));
const pluginRoot = resolve(mcpDir, '..');
const serverScript = join(mcpDir, 'dataverse_server.py');
const passthroughArgs = process.argv.slice(2);
const isSelfTest = passthroughArgs.includes('--self-test');
const isWin = process.platform === 'win32';

function cleanEnvPlaceholder(val) {
  if (!val) return '';
  const trimmed = String(val).trim();
  if (trimmed.startsWith('${') && trimmed.endsWith('}')) return '';
  return trimmed;
}

function venvPythonPath(venvDir) {
  return isWin ? join(venvDir, 'Scripts', 'python.exe') : join(venvDir, 'bin', 'python');
}

const safeEnv = { ...process.env };
delete safeEnv.PYTHONPATH;
delete safeEnv.PYTHONSTARTUP;
delete safeEnv.PYTHONHOME;
safeEnv.PYTHONSAFEPATH = '1';
safeEnv.NoDefaultCurrentDirectoryInExePath = '1';
if (!cleanEnvPlaceholder(safeEnv.DATAVERSE_WORKSPACE_ROOT)) {
  safeEnv.DATAVERSE_WORKSPACE_ROOT = process.cwd();
}

const pluginDataDir = cleanEnvPlaceholder(process.env.CLAUDE_PLUGIN_DATA);
const homeFallbackVenv = join(homedir(), '.dataverse-mcp-venv');

function candidateInterpreters() {
  const explicitPy = cleanEnvPlaceholder(process.env.DATAVERSE_PYTHON);
  if (explicitPy) {
    return [{ cmd: explicitPy, prefixArgs: [], explicit: true }];
  }

  const list = [];
  const trustedVenvDirs = [];
  if (pluginDataDir) {
    trustedVenvDirs.push(join(resolve(pluginDataDir), '.venv'));
  }
  trustedVenvDirs.push(homeFallbackVenv);
  trustedVenvDirs.push(join(mcpDir, '.venv'));
  trustedVenvDirs.push(join(pluginRoot, '.venv'));

  for (const venvDir of trustedVenvDirs) {
    const venvPy = venvPythonPath(venvDir);
    if (existsSync(venvPy)) {
      list.push({ cmd: venvPy, prefixArgs: [], explicit: false });
    }
  }

  if (isWin) {
    list.push({ cmd: 'python3', prefixArgs: [], explicit: false });
    list.push({ cmd: 'python', prefixArgs: [], explicit: false });
    list.push({ cmd: 'py', prefixArgs: ['-3'], explicit: false });
  } else {
    list.push({ cmd: 'python3', prefixArgs: [], explicit: false });
    list.push({ cmd: 'python', prefixArgs: [], explicit: false });
  }
  return list;
}

const probeCode = isSelfTest
  ? 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)'
  : 'import sys, mcp, requests, azure.identity; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)';

let chosen = null;
let sawPythonWithoutDeps = false;

for (const cand of candidateInterpreters()) {
  const probe = spawnSync(cand.cmd, [...cand.prefixArgs, '-c', probeCode], {
    cwd: mcpDir,
    env: safeEnv,
    encoding: 'utf8',
    timeout: 5000,
  });
  if (!probe.error && probe.status === 0) {
    chosen = cand;
    break;
  }
  if (!isSelfTest && !probe.error) {
    const verCheck = spawnSync(
      cand.cmd,
      [...cand.prefixArgs, '-c', 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)'],
      { cwd: mcpDir, env: safeEnv, encoding: 'utf8', timeout: 3000 },
    );
    if (!verCheck.error && verCheck.status === 0) {
      sawPythonWithoutDeps = true;
    }
  }
  if (cand.explicit) {
    process.stderr.write(
      `Dataverse MCP Error: Configured DATAVERSE_PYTHON (${cand.cmd}) is missing or lacks required packages (mcp, requests, azure-identity).\n`,
    );
    process.exit(1);
  }
}

if (!chosen) {
  const reqPath = join(mcpDir, 'requirements.txt');
  const preferredVenv = pluginDataDir ? join(resolve(pluginDataDir), '.venv') : homeFallbackVenv;
  const venvHint = isWin
    ? `python -m venv "${preferredVenv}" && "${join(preferredVenv, 'Scripts', 'pip.exe')}" install -r "${reqPath}"`
    : `python3 -m venv "${preferredVenv}" && "${join(preferredVenv, 'bin', 'pip')}" install -r "${reqPath}"`;
  if (sawPythonWithoutDeps) {
    process.stderr.write(
      `Dataverse MCP Error: Python 3.10+ found, but MCP dependencies (mcp, requests, azure-identity) are not installed.\nCreate a persistent plugin virtualenv (preserved across plugin updates) with:\n  ${venvHint}\n`,
    );
  } else {
    process.stderr.write(
      `Dataverse MCP Error: No Python 3.10+ interpreter with Dataverse MCP dependencies found.\nInstall Python 3.10+ and run:\n  ${venvHint}\n`,
    );
  }
  process.exit(1);
}

const child = spawn(chosen.cmd, [...chosen.prefixArgs, serverScript, ...passthroughArgs], {
  cwd: mcpDir,
  stdio: 'inherit',
  env: safeEnv,
});

child.on('exit', (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
  } else {
    process.exit(code ?? 0);
  }
});
