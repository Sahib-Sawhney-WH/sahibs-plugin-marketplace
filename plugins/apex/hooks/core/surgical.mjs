/**
 * Apex Surgical ceiling (`hooks/core/surgical.mjs`)
 * =================================================
 * Check id `surgical-ceiling` (Claude Code only, main session only, `delegation="subagent"`).
 * The router lets the main session edit inline only for `Surgical` work: 1-2 files and <30 LOC.
 * This tracks the main session's own code/config edits since the last commit and denies the edit
 * that would cross that ceiling, so `Tactical` work goes to `apex:slice-builder`.
 *
 * - Counts per task, not per session: the tally resets when HEAD moves or after 2h without edits.
 * - Ignores docs (`.md`, `.mdx`, `.rst`, `.txt`, `.adoc`), `.apex/`, `docs/apex/`, and files
 *   outside the repo.
 * - Off when a recent ledger records `Execution Mode: inline`, when `.apex/models.json` sets
 *   `delegation: "inline"`, or while a subagent plan is mid-run (`orchestrator-edits` owns that).
 * State lives in the OS temp folder (`apex-hooks/`), never in the repo.
 */

import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { extname, isAbsolute, join, relative, resolve } from 'node:path';
import { ledgerMode, recentLedgers } from './checks.mjs';

const MAX_FILES = 2;
const MAX_LINES = 30;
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

function inlineChosen(cwd, delegation) {
  if (delegation === 'inline') return true;
  return recentLedgers(cwd).some(({ text }) => ledgerMode(text, '') === 'inline');
}

/**
 * Returns a deny result when this main-session edit crosses the Surgical ceiling, else records
 * it and returns null.
 */
export function checkSurgicalCeiling(event, call, delegation) {
  if (call.agentId || call.paths.length === 0) return null;
  const files = call.paths.map((p) => countedPath(call.cwd, p)).filter(Boolean);
  if (files.length === 0 || inlineChosen(call.cwd, delegation)) return null;

  const path = stateFile(call.cwd, event.session_id);
  const now = Date.now();
  const currentHead = head(call.cwd);
  let state = { head: currentHead, last: now, files: [], lines: 0 };
  const saved = readState(path);
  if (saved && saved.head === currentHead && now - saved.last < IDLE_RESET_MS) state = { ...state, files: saved.files || [], lines: saved.lines || 0 };

  const nextFiles = [...new Set([...state.files, ...files])];
  const nextLines = state.lines + editLines(event, call.cwd);
  if (nextFiles.length > MAX_FILES || nextLines >= MAX_LINES) {
    return {
      id: 'surgical-ceiling',
      decision: 'deny',
      reason:
        `Apex: this edit takes the main session to ${nextFiles.length} file(s) and ~${nextLines} changed lines since the last commit ` +
        `(${nextFiles.join(', ')}). That is past Surgical (1-2 files, <30 LOC), so it is Tactical work: post a Short Contract ` +
        '(Goal, Non-Goals, Proof Command) and dispatch `apex:slice-builder`. To work inline instead, ask the user; if they choose inline, ' +
        'record `Execution Mode: inline (source: user choice)` in `.apex/ledger/<slug>.md`.',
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
