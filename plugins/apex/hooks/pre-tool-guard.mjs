#!/usr/bin/env node
/**
 * Apex PreToolUse Guard (`hooks/pre-tool-guard.mjs`)
 * ==================================================
 * Runs before shell and file-edit tool calls on every supported host (`--host claude|codex|
 * copilot|cursor|gemini|antigravity`) and turns Apex rules into decisions instead of advice:
 * - Shell: `subagent-git`, `hard-gates` (ask), `git-chain`, `shell-writes`.
 * - Edits: `orchestrator-edits` while a subagent-mode plan is mid-run.
 * Rules and opt-outs live in `hooks/core/checks.mjs`. Dormant under `activation="on-demand"`
 * except for checks that only fire inside an active Apex plan or subagent.
 */

import {
  checkGitChain,
  checkHardGates,
  checkOrchestratorEdit,
  checkShellWrites,
  checkSubagentGit,
  loadConfig,
} from './core/checks.mjs';
import { detectHost, emitPreDecision, normalize, readEvent } from './core/host.mjs';

const host = detectHost();
const event = readEvent();
if (!event) process.exit(0);

const call = normalize(host, event);
const cfg = loadConfig(call.cwd);
const dormant = cfg.activation === 'on-demand';

const results = [];
if (call.kind === 'shell' && call.command) {
  if (cfg.enabled('subagent-git')) results.push(checkSubagentGit(call.command, call.agentType));
  if (!dormant && cfg.enabled('hard-gates')) results.push(checkHardGates(call.command));
  if (!dormant && cfg.enabled('git-chain')) results.push(checkGitChain(call.command));
  if (!dormant && cfg.enabled('shell-writes')) results.push(checkShellWrites(call.command));
} else if (call.kind === 'edit' && cfg.enabled('orchestrator-edits')) {
  results.push(checkOrchestratorEdit(call.paths, call.cwd, call.agentId, cfg.delegation));
}

const hits = results.filter(Boolean);
if (hits.length === 0) process.exit(0);

const denies = hits.filter((h) => h.decision === 'deny');
const decision = denies.length > 0 ? 'deny' : 'ask';
const reason = (denies.length > 0 ? denies : hits).map((h) => `[${h.id}] ${h.reason}`).join('\n');
emitPreDecision(host, decision, reason);
