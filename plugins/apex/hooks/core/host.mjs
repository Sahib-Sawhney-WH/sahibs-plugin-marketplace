/**
 * Apex host adapter (`hooks/core/host.mjs`)
 * ========================================
 * Normalizes hook input from Claude Code, Codex, Copilot CLI, Cursor, Gemini CLI, and
 * Antigravity into one shape, and writes each host's own decision JSON back out.
 * The host comes from `--host <name>` (written by `scripts/install_hooks.py`), else from env.
 */

import { readFileSync } from 'node:fs';

export const HOSTS = new Set(['claude', 'codex', 'copilot', 'cursor', 'gemini', 'antigravity']);

export function detectHost(argv = process.argv) {
  const i = argv.indexOf('--host');
  const named = i >= 0 ? String(argv[i + 1] || '').toLowerCase() : '';
  if (HOSTS.has(named)) return named;
  if (process.env.COPILOT_CLI) return 'copilot';
  if (process.env.CURSOR_PLUGIN_ROOT && !process.env.CLAUDE_PLUGIN_ROOT) return 'cursor';
  return 'claude';
}

export function readEvent() {
  try {
    const raw = readFileSync(0, 'utf8');
    return raw.trim() ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function parseArgs(value) {
  if (value && typeof value === 'object') return value;
  if (typeof value === 'string') {
    try {
      const parsed = JSON.parse(value);
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch {
      return {};
    }
  }
  return {};
}

function firstString(...values) {
  for (const v of values) if (typeof v === 'string' && v) return v;
  return '';
}

/** Paths named in a Codex `apply_patch` body (`*** Add File: x`, `*** Update File: x`, `*** Move to: x`). */
function patchPaths(patch) {
  if (typeof patch !== 'string') return [];
  return [...patch.matchAll(/^\*\*\* (?:Add File|Update File|Move to): (.+)$/gm)].map((m) => m[1].trim());
}

/**
 * Returns { kind: 'shell'|'edit'|'other', command, paths, cwd, agentId, agentType, stopActive, input }.
 */
export function normalize(host, event) {
  const e = event || {};
  const out = {
    kind: 'other',
    command: '',
    paths: [],
    cwd: firstString(e.cwd, Array.isArray(e.workspace_roots) ? e.workspace_roots[0] : '', Array.isArray(e.workspacePaths) ? e.workspacePaths[0] : '') || process.cwd(),
    agentId: firstString(e.agent_id),
    agentType: firstString(e.agent_type),
    stopActive: e.stop_hook_active === true,
    input: {},
  };

  if (host === 'claude' || host === 'codex') {
    const name = firstString(e.tool_name);
    const input = parseArgs(e.tool_input);
    if (name === 'Bash' || name === 'shell') {
      out.kind = 'shell';
      out.command = firstString(input.command);
    } else if (name === 'Write' || name === 'Edit' || name === 'MultiEdit' || name === 'NotebookEdit') {
      out.kind = 'edit';
      out.paths = [firstString(input.file_path, input.notebook_path, input.path)].filter(Boolean);
      out.input = input;
    } else if (name === 'apply_patch') {
      out.kind = 'edit';
      out.paths = patchPaths(firstString(input.command, input.patch, input.input));
      out.input = input;
    }
  } else if (host === 'copilot') {
    const name = firstString(e.toolName, e.tool_name).toLowerCase();
    const args = parseArgs(e.toolArgs ?? e.tool_input);
    if (name === 'bash' || name === 'powershell') {
      out.kind = 'shell';
      out.command = firstString(args.command);
    } else if (name === 'edit' || name === 'create') {
      out.kind = 'edit';
      out.paths = [firstString(args.path, args.file_path, args.filePath)].filter(Boolean);
      out.input = args;
    }
  } else if (host === 'cursor') {
    const hook = firstString(e.hook_event_name);
    const input = parseArgs(e.tool_input);
    if (hook === 'beforeShellExecution') {
      out.kind = 'shell';
      out.command = firstString(e.command);
    } else if (hook === 'afterFileEdit') {
      out.kind = 'edit';
      out.paths = [firstString(e.file_path)].filter(Boolean);
    } else if (firstString(e.tool_name) === 'Write') {
      out.kind = 'edit';
      out.paths = [firstString(input.file_path, input.path, input.target_file)].filter(Boolean);
      out.input = input;
    }
    out.stopActive = Number(e.loop_count || 0) > 0;
  } else if (host === 'gemini') {
    const name = firstString(e.tool_name);
    const input = parseArgs(e.tool_input);
    if (name === 'run_shell_command') {
      out.kind = 'shell';
      out.command = firstString(input.command);
    } else if (name === 'write_file' || name === 'replace') {
      out.kind = 'edit';
      out.paths = [firstString(input.file_path, input.path)].filter(Boolean);
      out.input = input;
    }
  } else if (host === 'antigravity') {
    const call = e.toolCall || {};
    const name = firstString(call.name);
    const args = parseArgs(call.args);
    if (name === 'run_command') {
      out.kind = 'shell';
      out.command = firstString(args.CommandLine, args.command);
    } else if (name === 'write_file' || name === 'edit_file') {
      out.kind = 'edit';
      out.paths = [firstString(args.Path, args.TargetFile)].filter(Boolean);
      out.input = args;
    }
    out.stopActive = e.continuationActive === true;
  }
  return out;
}

function emit(obj) {
  process.stdout.write(JSON.stringify(obj));
}

/** Hosts whose "ask" result is not reliably enforced fall back to deny. */
const ASK_SUPPORTED = new Set(['claude', 'copilot', 'gemini', 'antigravity']);

export function emitPreDecision(host, decision, reason) {
  const d = decision === 'ask' && !ASK_SUPPORTED.has(host) ? 'deny' : decision;
  const text =
    decision === 'ask' && d === 'deny'
      ? `${reason}\nThis host cannot prompt for approval from a hook, so the call is blocked. Ask the user to approve it in chat and run it themselves.`
      : reason;
  if (host === 'claude' || host === 'codex') {
    emit({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: d, permissionDecisionReason: text } });
  } else if (host === 'copilot') {
    emit({ permissionDecision: d, permissionDecisionReason: text });
  } else if (host === 'cursor') {
    emit({ permission: d, agent_message: text, user_message: text.split('\n')[0] });
  } else {
    emit({ decision: d, reason: text });
  }
}

/** After-edit feedback. `block` asks the host to stop and fix before continuing where it can. */
export function emitPostEdit(host, message, block) {
  if (host === 'claude' || host === 'codex') {
    const out = { hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: message } };
    if (block) {
      out.decision = 'block';
      out.reason = message;
    }
    emit(out);
  } else if (host === 'copilot') {
    emit({ additionalContext: message });
  } else if (host === 'cursor') {
    emit({ additional_context: message });
  } else if (host === 'gemini') {
    emit(block ? { decision: 'deny', reason: message } : { hookSpecificOutput: { additionalContext: message } });
  }
}

export function emitStopBlock(host, reason) {
  if (host === 'cursor') emit({ followup_message: reason });
  else if (host === 'gemini') emit({ decision: 'deny', reason });
  else if (host === 'antigravity') emit({ decision: 'continue', reason });
  else emit({ decision: 'block', reason });
}
