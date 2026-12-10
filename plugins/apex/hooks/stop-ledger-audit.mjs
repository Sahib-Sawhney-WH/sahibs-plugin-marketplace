#!/usr/bin/env node
/**
 * Apex Stop Ledger Audit Check (`hooks/stop-ledger-audit.mjs`)
 * ============================================================
 * Inline-mode ledgers are skipped (no auditor runs there). Before the main agent ends a turn (Claude/Codex `Stop`, Copilot `agentStop`, Cursor `stop`,
 * Gemini `AfterAgent`, Antigravity `Stop`), reads `.apex/ledger/*.md` changed in the last 12h
 * and sends the agent back once if any task line shows:
 * - LEDGER-001: a commit range with no `SPEC_PASS` / `SPEC_FAIL` (committed, never audited).
 * - LEDGER-002: a commit range whose latest verdict is `SPEC_FAIL` (fix round not re-audited).
 * - LEDGER-003: `SPEC_PASS` with no commit range (audited uncommitted files).
 * - LEDGER-005: a `lean` plan whose tasks are all done but whose `Plan audit` line has no SPEC_PASS.
 * Fires at most once per stop (each host's loop guard), so a deliberate halt (Hard Gate,
 * Round 3 escalation, `/apex:pause`) still ends after the agent states why.
 * Opt out with check id `ledger-stop` (see `hooks/core/checks.mjs`).
 */

import { ledgerFindings, loadConfig } from './core/checks.mjs';
import { detectHost, emitStopBlock, normalize, readEvent } from './core/host.mjs';

const host = detectHost();
const event = readEvent();
if (!event) process.exit(0);

const call = normalize(host, event);
if (call.stopActive || call.agentId) process.exit(0);
const cfg = loadConfig(call.cwd);
if (!cfg.enabled('ledger-stop')) process.exit(0);

const findings = ledgerFindings(call.cwd, cfg.delegation);
if (findings.length === 0) process.exit(0);

const shown = findings.slice(0, 8).join('\n');
const more = findings.length > 8 ? `\n...and ${findings.length - 8} more.` : '';
emitStopBlock(
  host,
  `Apex ledger check: ${findings.length} task(s) are not in a commit-then-audit state.\n${shown}${more}\n` +
    'Resolve them before finishing. If you are deliberately halting (Hard Gate, Round 3 escalation, or /apex:pause), ' +
    'say so in one line and stop again.',
);
