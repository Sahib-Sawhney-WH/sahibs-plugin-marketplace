#!/usr/bin/env node
/**
 * Apex PostToolUse Edit Guardrail (`hooks/post-edit-lean-guard.mjs`)
 * ==================================================================
 * Runs in Node.js (~30-40ms end-to-end, no Python startup) after
 * `Write`, `Edit`, and `MultiEdit`:
 * - Honors `activation="on-demand"` in `.apex/models.json` or `APEX_ACTIVATION=on-demand`.
 * - Flags truncation stubs (`SLOP-002`), silent swallowed exceptions (`SLOP-003`),
 *   and leftover debug traps (`SLOP-004`) on code edits.
 * - Flags missing task structure, file paths, proof commands, or vague placeholders
 *   (`PLAN-001..004`) strictly on `docs/apex/plans/*.md` and `.apex/plans/*.md` edits.
 * - Flags bloated ledgers (`LEDGER-006` lines over 280 characters, `LEDGER-007` files over 16 KB)
 *   on `.apex/ledger/*.md` edits, since every later edit and resume re-reads them.
 * - In Claude Code, a plan edit with any CRITICAL finding returns `decision: "block"` so the
 *   plan is fixed before work continues; code and ledger findings stay advisory.
 */

import { existsSync, readFileSync, statSync } from 'node:fs';
import { basename, extname, isAbsolute, resolve } from 'node:path';
import { loadConfig } from './core/checks.mjs';
import { detectHost, emitPostEdit, normalize, readEvent } from './core/host.mjs';

const host = detectHost();
const event = readEvent();
if (!event) process.exit(0);
const call = normalize(host, event);
const cfg = loadConfig(call.cwd);
if (cfg.activation === 'on-demand' || call.kind !== 'edit') process.exit(0);

const SELF_FILES = new Set(['lean_diff_check.py', 'post-edit-lean-guard.mjs', 'test_apex_suite.py']);
const codeExts = new Set(['.py', '.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.cs', '.go', '.rs', '.java']);
const jsLikeExts = new Set(['.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.cs', '.java']);

const TRUNCATION_STUB_RE =
  /(?:(?:#|\/\/|\/\*)\s*\.\.\.\s*(?:existing|rest\s+of|previous|remaining|unchanged)\s+code|^\s*\.\.\.\s*(?:#|\/\/)\s*existing|\bpass\s*#\s*(?:todo|placeholder|implement\s+me)\b|\braise\s+NotImplementedError\s*\(\s*["']TODO|\bthrow\s+new\s+Error\s*\(\s*["']TODO:\s*implement)/i;

const DEBUG_ARTIFACT_RE =
  /(?:\bdebugger\s*;|\bbreakpoint\s*\(\s*\)|\bconsole\.log\s*\(\s*["'`]DEBUG\b|\bprint\s*\(\s*[f"']*DEBUG\b)/;

const EMPTY_JS_CATCH_RE = /\bcatch\s*(?:\([^)]*\))?\s*\{(?:\s|\/\/[^\n]*|\/\*[\s\S]*?\*\/)*\}/gm;
const INLINE_PY_EXCEPT_PASS_RE =
  /^(\s*)except(?:\s+(?:Exception|BaseException|\([^)]*\b(?:Exception|BaseException)\b[^)]*\))(?:\s+as\s+[A-Za-z_]\w*)?)?\s*:\s*(?:pass|\.\.\.)\s*(?:#.*)?$/;
const BLOCK_PY_EXCEPT_RE =
  /^(\s*)except(?:\s+(?:Exception|BaseException|\([^)]*\b(?:Exception|BaseException)\b[^)]*\))(?:\s+as\s+[A-Za-z_]\w*)?)?\s*:\s*(?:#.*)?$/;

const TASK_HEADER_RE = /^(#{2,4})\s+(Task|Step|Slice)\s+\d+/gim;
const CHECKBOX_RE = /^\s*-\s*\[[ xX]\]\s+/m;
const FILE_PATH_RE = /(?:\bFiles?\s*:|`[A-Za-z0-9_./\\[\]+@-]+\.[a-zA-Z0-9]{1,8}(?::\d+(?:-\d+)?)?`)/i;
const VERIFY_CMD_RE = /(?:\b(?:Verify(?:\s+(?:RED|GREEN))?|Verification|Proof|Test\s+Command)\s*:\s*\S+|```(?:bash|sh|powershell|cmd)\s*\r?\n\s*\S+)/i;
const VAGUE_PHRASE_RE =
  /\b(?:TBD|TODO:\s*fill\s+in|update\s+as\s+needed|handle\s+edge\s+cases\s+appropriately|adjust\s+accordingly|etc\.\s+as\s+necessary)\b/i;

function maskFences(text) {
  let fenceChar = '';
  let fenceLen = 0;
  return text
    .split(/(\r?\n)/)
    .map((part) => {
      if (part === '\n' || part === '\r\n') return part;
      const m = part.match(/^\s{0,3}(`{3,}|~{3,})/);
      if (!fenceChar) {
        if (m) {
          fenceChar = m[1][0];
          fenceLen = m[1].length;
        }
        return part;
      }
      const closeRe = new RegExp(`^\\s{0,3}${fenceChar === '`' ? '`' : '~'}{${fenceLen},}\\s*$`);
      if (closeRe.test(part)) {
        fenceChar = '';
        fenceLen = 0;
      }
      return ' '.repeat(part.length);
    })
    .join('');
}

function scanPythonSwallowedExcept(lines, label, out) {
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (INLINE_PY_EXCEPT_PASS_RE.test(line)) {
      out.push({
        code: 'SLOP-003',
        severity: 'CRITICAL',
        location: `${label}:${i + 1}`,
        message: 'Broad `except Exception: pass` or bare `except: pass` silently swallows failures',
        fix: 'Catch only the narrow expected exception type or log/re-raise.',
      });
      continue;
    }
    const header = line.match(BLOCK_PY_EXCEPT_RE);
    if (!header) continue;
    const exceptIndent = header[1].length;
    const bodyLines = [];
    for (let j = i + 1; j < lines.length; j += 1) {
      const trimmed = lines[j].trim();
      if (!trimmed || trimmed.startsWith('#')) continue;
      const indent = lines[j].match(/^(\s*)/)[1].length;
      if (indent <= exceptIndent) break;
      bodyLines.push(trimmed.replace(/\s+#.*$/, ''));
    }
    if (bodyLines.length === 1 && (bodyLines[0] === 'pass' || bodyLines[0] === '...')) {
      out.push({
        code: 'SLOP-003',
        severity: 'CRITICAL',
        location: `${label}:${i + 1}`,
        message: 'Broad `except Exception: pass` or bare `except: pass` silently swallows failures',
        fix: 'Catch only the narrow expected exception type or log/re-raise.',
      });
    }
  }
}

function scanCodeText(text, label, extension) {
  const out = [];
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (TRUNCATION_STUB_RE.test(line)) {
      out.push({
        code: 'SLOP-002',
        severity: 'CRITICAL',
        location: `${label}:${i + 1}`,
        message: 'Truncation or unimplemented placeholder stub left in code',
        fix: 'Write the complete implementation or delete the unused stub.',
      });
    }
    const isComment = /^\s*(?:#|\/\/|\*|\/\*)/.test(line);
    if (!isComment && DEBUG_ARTIFACT_RE.test(line)) {
      out.push({
        code: 'SLOP-004',
        severity: 'WARNING',
        location: `${label}:${i + 1}`,
        message: 'Leftover interactive debug statement or `DEBUG` print',
        fix: 'Remove interactive debug traps and `DEBUG` print statements.',
      });
    }
  }
  if (extension === '.py') {
    scanPythonSwallowedExcept(lines, label, out);
  } else if (jsLikeExts.has(extension)) {
    EMPTY_JS_CATCH_RE.lastIndex = 0;
    let m;
    while ((m = EMPTY_JS_CATCH_RE.exec(text)) !== null) {
      const prefix = text.slice(0, m.index);
      const currentLine = prefix.slice(prefix.lastIndexOf('\n') + 1);
      if (/^\s*\/\//.test(currentLine)) continue;
      const lineno = prefix.split('\n').length;
      out.push({
        code: 'SLOP-003',
        severity: 'CRITICAL',
        location: `${label}:${lineno}`,
        message: 'Empty catch block silently swallows runtime exceptions',
        fix: 'Propagate the error, handle a specific error code, or log context.',
      });
    }
  }
  return out;
}

function scanPlanText(text, label) {
  const out = [];
  const masked = maskFences(text);
  TASK_HEADER_RE.lastIndex = 0;
  const rawMatches = [...masked.matchAll(TASK_HEADER_RE)];
  const primary = rawMatches.filter((m) => m[2].toLowerCase() === 'task' || m[2].toLowerCase() === 'slice');
  const chosen = primary.length > 0 ? primary : rawMatches;
  const topLevel = chosen.length > 0 ? Math.min(...chosen.map((m) => m[1].length)) : 0;
  const matches = chosen.filter((m) => m[1].length === topLevel);
  if (matches.length === 0 && !CHECKBOX_RE.test(masked)) {
    out.push({
      code: 'PLAN-001',
      severity: 'CRITICAL',
      location: label,
      message: 'Plan contains no structured task headings (`### Task N: ...`) or checklist items',
      fix: 'Break the plan into numbered, file-scoped tasks (`### Task 1: ...`).',
    });
  }
  if (!VERIFY_CMD_RE.test(text)) {
    out.push({
      code: 'PLAN-003',
      severity: 'CRITICAL',
      location: label,
      message: 'Plan defines no `Verify:` / `Proof:` command block',
      fix: 'Add exact test or CLI verification commands to each task.',
    });
  }
  for (let i = 0; i < matches.length; i += 1) {
    const start = matches[i].index;
    const end = i + 1 < matches.length ? matches[i + 1].index : text.length;
    const block = text.slice(start, end);
    const lineno = text.slice(0, start).split('\n').length;
    const title = matches[i][0].trim();
    if (!FILE_PATH_RE.test(block)) {
      out.push({
        code: 'PLAN-002',
        severity: 'WARNING',
        location: `${label}:${lineno}`,
        message: `\`${title}\` lists no explicit target file path`,
        fix: 'List exact files to create or modify so subagents stay scoped.',
      });
    }
    if (!VERIFY_CMD_RE.test(block)) {
      out.push({
        code: 'PLAN-003',
        severity: 'CRITICAL',
        location: `${label}:${lineno}`,
        message: `\`${title}\` lists no \`Verify:\` command`,
        fix: 'Include an exact runnable command proving the task works.',
      });
    }
  }
  const lines = masked.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const vm = lines[i].match(VAGUE_PHRASE_RE);
    if (vm) {
      out.push({
        code: 'PLAN-004',
        severity: 'WARNING',
        location: `${label}:${i + 1}`,
        message: `Vague placeholder \`${vm[0]}\` leaves ambiguity for implementers`,
        fix: 'State the exact behavior, edge condition, or file change.',
      });
    }
  }
  return out;
}

const LEDGER_LINE_MAX = 280;
const LEDGER_FILE_MAX = 16 * 1024;

/** Ledgers hold state, not narrative: each task line is name + range + verdict + next step. */
function scanLedgerText(text, label) {
  const out = [];
  const long = [];
  let fenced = false;
  text.split(/\r?\n/).forEach((line, i) => {
    if (/^\s*```/.test(line)) fenced = !fenced;
    if (!fenced && line.length > LEDGER_LINE_MAX) long.push(`${i + 1} (${line.length} chars)`);
  });
  if (long.length > 0) {
    out.push({
      code: 'LEDGER-006',
      severity: 'WARNING',
      location: `${label}:${long.slice(0, 3).join(', ')}${long.length > 3 ? ` +${long.length - 3} more` : ''}`,
      message: `${long.length} ledger line(s) over ${LEDGER_LINE_MAX} characters; every later edit and resume re-reads them`,
      fix: 'Cut each task line to name, `<base>..<head>`, verdict and next step. Drop what git log, decisions.tsv or the audit receipt already hold; keep anything else as one short bullet under `## Notes`.',
    });
  }
  const bytes = Buffer.byteLength(text, 'utf8');
  if (bytes > LEDGER_FILE_MAX) {
    out.push({
      code: 'LEDGER-007',
      severity: 'WARNING',
      location: label,
      message: `ledger is ${(bytes / 1024).toFixed(1)} KB (over ${LEDGER_FILE_MAX / 1024} KB)`,
      fix: 'Collapse finished tasks to one line each (name, range, verdict) and move closed history out of the ledger.',
    });
  }
  return out;
}

function scanFile(rawPath) {
  const filePath = isAbsolute(rawPath) ? rawPath : resolve(call.cwd, rawPath);
  const base = basename(filePath);
  if (SELF_FILES.has(base) || !existsSync(filePath)) return null;
  let text;
  try {
    if (statSync(filePath).size > 2 * 1024 * 1024) return null;
    text = readFileSync(filePath, 'utf8');
  } catch {
    return null;
  }
  const normalized = filePath.replace(/\\/g, '/').toLowerCase();
  const ext = extname(filePath).toLowerCase();
  const isApexPlan = ext === '.md' && (normalized.includes('/docs/apex/plans/') || normalized.includes('/.apex/plans/'));
  const isLedger = ext === '.md' && normalized.includes('/.apex/ledger/');
  let findings = [];
  if (isApexPlan) findings = scanPlanText(text, base);
  else if (isLedger) findings = scanLedgerText(text, base);
  else if (codeExts.has(ext)) findings = scanCodeText(text, base, ext);
  if (findings.length === 0) return null;
  const lines = findings.slice(0, 5).map((f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`);
  return {
    msg: `Apex edit check flagged ${findings.length} issue(s) in ${base}:\n${lines.join('\n')}`,
    block: isApexPlan && findings.some((f) => f.severity === 'CRITICAL'),
    base,
  };
}

const reports = call.paths.map(scanFile).filter(Boolean);
if (reports.length === 0) process.exit(0);

const block = cfg.enabled('plan-block') && reports.some((r) => r.block);
let message = reports.map((r) => r.msg).join('\n');
if (block) {
  const plans = reports.filter((r) => r.block).map((r) => r.base).join(', ');
  message += `\nFix the CRITICAL plan findings in ${plans} before dispatching or editing any task.`;
}
emitPostEdit(host, message, block);
