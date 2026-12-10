/**
 * Apex Surgical ceiling (`hooks/core/surgical.mjs`)
 * =================================================
 * Check id `surgical-ceiling` (Claude Code only, main session only, `delegation="subagent"`).
 * The router's Delegation Payoff Rule lets the main session build `Surgical` work (1-2 files,
 * <30 LOC) and, once a ledger records `Execution Mode: lean`, short `Tactical` work (up to 5 files,
 * <150 LOC per commit). This tracks the main session's own code/config edits since the last commit
 * and denies the edit that would cross the active ceiling, so larger work picks a mode or is
 * dispatched to `apex:slice-builder`.
 *
 * - Counts per task, not per session: the tally resets when HEAD moves or after 2h without edits.
 * - Ignores docs (`.md`, `.mdx`, `.rst`, `.txt`, `.adoc`), `.apex/`, `docs/apex/`, and files
 *   outside the repo.
 * - Off when a recent ledger records `Execution Mode: inline`, when `.apex/models.json` sets
 *   `delegation: "inline"`, or while a subagent plan is mid-run (`orchestrator-edits` owns that).
 * - The `lean` ceiling applies only while a `lean` ledger still has an open (`- [ ]`) line.
 * State lives in the OS temp folder (`apex-hooks/`), never in the repo.
 */

import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { extname, isAbsolute, join, relative, resolve } from 'node:path';
import { ledgerMode, recentLedgers } from './checks.mjs';

const CEILINGS = {
  surgical: { files: 2, lines: 30 },
  lean: { files: 5, lines: 150 },
};
const IDLE_RESET_MS = 2 * 60 * 60 * 1000;
const DOC_EXTS = new Set(['.md', '.mdx', '.rst', '.txt', '.adoc']);

function stateFile(cwd, sessionId) {
  const dir = process.env.APEX_STATE_DIR || join(tmpdir(), 'apex-hooks');
  const key = createHash('sha1').update(resolve(cwd)).digest('hex').slice(0, 12);
  return join(dir, `${key}-${String(sessionId || 'nosession').replace(/[^\w.-]/g, '_')}.json`);
}

function head(cwd) {
  try {
    return execFileSync('git', ['rev-parse', 'HEAD'], { cwd, encoding: 'utf8', timeout: 2000, stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  } catch {
    return '';
  }
}

/** Repo-relative path of a counted file, or '' when the file is not counted. */
function countedPath(cwd, p) {
  const rel = relative(cwd, isAbsolute(p) ? p : resolve(cwd, p)).replace(/\\/g, '/');
  if (!rel || rel.startsWith('../') || isAbsolute(rel)) return '';
  if (rel.startsWith('.apex/') || rel.startsWith('docs/apex/')) return '';
  if (DOC_EXTS.has(extname(rel).toLowerCase())) return '';
  return rel;
}

/** Lines that differ between two texts, as a multiset difference (cheap, order-insensitive). */
function changedLines(before, after) {
  const count = new Map();
  for (const l of String(before || '').split('\n')) count.set(l, (count.get(l) || 0) + 1);
  let added = 0;
  for (const l of String(after || '').split('\n')) {
    const n = count.get(l) || 0;
    if (n > 0) count.set(l, n - 1);
    else added += 1;
  }
  let removed = 0;
  for (const n of count.values()) removed += n;
  return Math.max(added, removed);
}

function editLines(event, cwd) {
  const input = event.tool_input || {};
  const name = event.tool_name;
  if (name === 'Edit') return changedLines(input.old_string, input.new_string);
  if (name === 'MultiEdit') return (input.edits || []).reduce((sum, e) => sum + changedLines(e.old_string, e.new_string), 0);
  if (name === 'NotebookEdit') return input.edit_mode === 'delete' ? 1 : changedLines('', input.new_source || '');
  if (name === 'Write') {
    const p = input.file_path ? (isAbsolute(input.file_path) ? input.file_path : resolve(cwd, input.file_path)) : '';
    let current = '';
    try {
      if (p && existsSync(p)) current = readFileSync(p, 'utf8');
    } catch {
      current = '';
    }
    return changedLines(current, input.content);
  }
  return 0;
}

/** Saved tally for this session, or null when there is none yet or it is unreadable. */
function readState(path) {
  if (!existsSync(path)) return null;
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch (err) {
    process.stderr.write(`apex surgical-ceiling: ignoring unreadable ${path} (${err.code || err.message})\n`);
    return null;
  }
}

/** 'inline' (no ceiling), 'lean' (short Tactical ceiling), or 'surgical', from config and recent ledgers. */
function activeMode(cwd, delegation) {
  if (delegation === 'inline') return 'inline';
  const ledgers = recentLedgers(cwd);
  if (ledgers.some(({ text }) => ledgerMode(text, '') === 'inline')) return 'inline';
  // A lean ledger raises the ceiling only while its plan is open (an unchecked task or plan audit line).
  const openLean = ledgers.some(({ text }) => ledgerMode(text, '') === 'lean' && /^\s*[-*]\s*\[ \]/m.test(text));
  return openLean ? 'lean' : 'surgical';
}

/**
 * Returns a deny result when this main-session edit crosses the Surgical ceiling, else records
 * it and returns null.
 */
export function checkSurgicalCeiling(event, call, delegation) {
  if (call.agentId || call.paths.length === 0) return null;
  const files = call.paths.map((p) => countedPath(call.cwd, p)).filter(Boolean);
  if (files.length === 0) return null;
  const mode = activeMode(call.cwd, delegation);
  if (mode === 'inline') return null;
  const ceiling = CEILINGS[mode];

  const path = stateFile(call.cwd, event.session_id);
  const now = Date.now();
  const currentHead = head(call.cwd);
  let state = { head: currentHead, last: now, files: [], lines: 0 };
  const saved = readState(path);
  if (saved && saved.head === currentHead && now - saved.last < IDLE_RESET_MS) state = { ...state, files: saved.files || [], lines: saved.lines || 0 };

  const nextFiles = [...new Set([...state.files, ...files])];
  const nextLines = state.lines + editLines(event, call.cwd);
  if (nextFiles.length > ceiling.files || nextLines >= ceiling.lines) {
    const where = `this edit takes the main session to ${nextFiles.length} file(s) and ~${nextLines} changed lines since the last commit (${nextFiles.join(', ')})`;
    return {
      id: 'surgical-ceiling',
      decision: 'deny',
      reason:
        mode === 'lean'
          ? `Apex: ${where}. That is past \`lean\` (up to 5 files, <150 LOC per commit), so per the Delegation Payoff Rule the rest of this plan runs \`subagent\`: ` +
            'set `Execution Mode: subagent` in `.apex/ledger/<slug>.md`, log the ruling, and dispatch the remaining tasks to `apex:slice-builder` + `apex:spec-auditor`. If you can finish this task smaller, commit what you have first.'
          : `Apex: ${where}. That is past Surgical (1-2 files, <30 LOC), so it is Tactical work: post a Short Contract (Goal, Non-Goals, Proof Command) and pick the mode with the Delegation Payoff Rule. ` +
            'For 1-2 tasks under ~150 LOC with no risky area, record `Execution Mode: lean (source: payoff rule, ...)` in `.apex/ledger/<slug>.md` and keep building, then run one `apex:spec-auditor` plan audit. Otherwise dispatch `apex:slice-builder`. If the user chose inline, record `Execution Mode: inline (source: user choice)`.',
    };
  }

  try {
    mkdirSync(join(path, '..'), { recursive: true });
    writeFileSync(path, JSON.stringify({ head: currentHead, last: now, files: nextFiles, lines: nextLines }));
  } catch (err) {
    process.stderr.write(`apex surgical-ceiling: could not save ${path} (${err.code || err.message}); this edit is not counted\n`);
  }
  return null;
}
