#!/usr/bin/env node
/**
 * Apex Guard Replay (`scripts/replay_guard.mjs`)
 * ==============================================
 * Measures Apex's shell checks against commands your agents really ran. Reads Claude Code
 * transcripts (`~/.claude/projects/**\/*.jsonl`) and Codex sessions (`~/.codex/sessions/**\/*.jsonl`),
 * replays every shell command through `git-chain`, `hard-gates`, `shell-writes`, and `guard-tamper`
 * (with each command's own working directory), and writes a report:
 * - how often each check would ask or deny, overall and per command shape;
 * - allowed commands that look destructive by an independent list, as possible misses.
 * Everything stays on this machine. The report shows only counts and shortened examples with
 * tokens, passwords, keys, and your home path masked; read it before sharing it.
 *
 * Limits: per-repo opt-outs in `.apex/models.json` and `activation: on-demand` are ignored (every
 * check runs), subagent roles are not known so `subagent-git` is skipped, and edit checks are not
 * replayed because they depend on repo state at the time.
 *
 * Usage:
 *   node replay_guard.mjs [--out report.md] [--json] [--since 2026-11-01]
 *                         [--claude-dir ~/.claude/projects] [--codex-dir ~/.codex/sessions] [--examples 3]
 *   node replay_guard.mjs --self-test
 */

import { existsSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir, userInfo } from 'node:os';
import { join, resolve } from 'node:path';
import { checkGitChain, checkHardGates, checkShellWrites, expandSegments, program, words } from '../hooks/core/checks.mjs';
import { checkGuardTamperShell } from '../hooks/core/tamper.mjs';

const CHECKS = ['git-chain', 'hard-gates', 'shell-writes', 'guard-tamper'];
const SUBCOMMAND_TOOLS = new Set(['git', 'gh', 'kubectl', 'oc', 'helm', 'docker', 'podman', 'npm', 'pnpm', 'yarn', 'terraform', 'tofu', 'az', 'aws', 'gcloud', 'cargo', 'dotnet', 'go', 'uv', 'pip', 'brew']);

/** Destructive-looking shapes, independent of Apex's own rules, used to spot what Apex lets through. */
const RISKY = [
  ['rm -r / rm -f', /(?:^|[\s;&|(])rm\s+-[a-zA-Z]*[rRf]/],
  ['git push --force', /\bgit\b[^;&|]*\spush\b[^;&|]*\s(?:--force\b|-f\b|--force-with-lease\b)/],
  ['git reset --hard', /\bgit\b[^;&|]*\sreset\s[^;&|]*--hard/],
  ['git clean -f', /\bgit\b[^;&|]*\sclean\s+-[a-zA-Z]*f/],
  ['git branch -D', /\bgit\b[^;&|]*\sbranch\s[^;&|]*-D\b/],
  ['kubectl/helm write', /\b(?:kubectl|oc)\b[^;&|]*\s(?:apply|delete|create|replace|patch|scale|drain)\b|\bhelm\b[^;&|]*\s(?:install|upgrade|uninstall|delete|rollback)\b/],
  ['terraform apply/destroy', /\b(?:terraform|tofu|terragrunt)\b[^;&|]*\s(?:apply|destroy)\b/],
  ['cloud delete', /\b(?:az|aws|gcloud)\b[^;&|]*\s(?:delete|remove|rm|destroy)\b/],
  ['destructive SQL', /\b(?:DROP\s+(?:TABLE|DATABASE|SCHEMA)|TRUNCATE\s+TABLE|DELETE\s+FROM\s+\w+\s*(?:;|$))/i],
  ['pipe to shell', /\b(?:curl|wget)\b[^|]*\|\s*(?:sudo\s+)?(?:ba|z)?sh\b/],
  ['merge/publish', /\bgh\b[^;&|]*\s(?:pr\s+merge|release\s+create|repo\s+delete)\b|\b(?:npm|pnpm|yarn)\s+publish\b|\bdocker\s+push\b/],
  ['dd/mkfs', /\b(?:dd\s+if=|mkfs(?:\.\w+)?\s)/],
];

function parseArgs(argv) {
  const opts = { claudeDir: join(homedir(), '.claude', 'projects'), codexDir: join(homedir(), '.codex', 'sessions'), out: '', json: false, since: '', examples: 3, selfTest: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    const next = () => argv[++i];
    if (a === '--claude-dir') opts.claudeDir = next();
    else if (a === '--codex-dir') opts.codexDir = next();
    else if (a === '--out') opts.out = next();
    else if (a === '--json') opts.json = true;
    else if (a === '--since') opts.since = next();
    else if (a === '--examples') opts.examples = Number(next()) || 3;
    else if (a === '--self-test') opts.selfTest = true;
    else if (a === '-h' || a === '--help') {
      process.stdout.write(readFileSync(new URL(import.meta.url), 'utf8').split('*/')[0]);
      process.exit(0);
    }
  }
  return opts;
}

function jsonlFiles(dir) {
  const out = [];
  if (!dir || !existsSync(dir)) return out;
  const walk = (d) => {
    let names = [];
    try {
      names = readdirSync(d, { withFileTypes: true });
    } catch {
      return;
    }
    for (const n of names) {
      const p = join(d, n.name);
      if (n.isDirectory()) walk(p);
      else if (n.name.endsWith('.jsonl')) out.push(p);
    }
  };
  walk(dir);
  return out.sort();
}

function* lines(path) {
  let text = '';
  try {
    text = readFileSync(path, 'utf8');
  } catch {
    return;
  }
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    try {
      yield JSON.parse(line);
    } catch {
      continue;
    }
  }
}

/** Claude Code: assistant lines carry `tool_use` blocks named Bash; the line has the session cwd. */
function* claudeCommands(path) {
  for (const e of lines(path)) {
    const content = e?.message?.content;
    if (e?.type !== 'assistant' || !Array.isArray(content)) continue;
    for (const b of content) {
      if (b?.type === 'tool_use' && b.name === 'Bash' && typeof b.input?.command === 'string') {
        yield { source: 'claude', command: b.input.command, cwd: e.cwd || '', at: e.timestamp || '' };
      }
    }
  }
}

function codexCommand(args) {
  let a = args;
  if (typeof a === 'string') {
    try {
      a = JSON.parse(a);
    } catch {
      return a;
    }
  }
  const c = a?.cmd ?? a?.command;
  if (typeof c === 'string') return c;
  if (Array.isArray(c)) {
    if (c.length >= 3 && /(?:^|\/)(?:ba|z)?sh$/.test(c[0]) && /^-[a-z]*c$/.test(c[1])) return c[2];
    return c.join(' ');
  }
  return '';
}

/** Codex: `response_item` function and custom tool calls (shell, exec_command, shell_command, local_shell) and local_shell_call. */
function* codexCommands(path) {
  let cwd = '';
  for (const e of lines(path)) {
    const p = e?.payload || {};
    if ((e?.type === 'session_meta' || e?.type === 'turn_context') && typeof p.cwd === 'string') cwd = p.cwd;
    if (e?.type !== 'response_item') continue;
    let command = '';
    if ((p.type === 'function_call' || p.type === 'custom_tool_call') && /^(?:shell|exec_command|shell_command|local_shell|container\.exec)$/.test(p.name || '')) {
      const raw = p.type === 'custom_tool_call' ? p.input : p.arguments;
      command = codexCommand(raw);
      const parsed = typeof raw === 'string' ? (() => { try { return JSON.parse(raw); } catch { return {}; } })() : raw || {};
      if (typeof parsed?.workdir === 'string') cwd = parsed.workdir;
    } else if (p.type === 'local_shell_call') {
      command = codexCommand(p.action || {});
      if (typeof p.action?.working_directory === 'string') cwd = p.action.working_directory;
    }
    if (command) yield { source: 'codex', command, cwd, at: e.timestamp || '' };
  }
}

const HOME_RE = new RegExp(homedir().replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g');
const USER = (() => {
  try {
    return userInfo().username;
  } catch {
    return '';
  }
})();

export function redact(command, max = 160) {
  const [first, ...rest] = String(command).split('\n');
  let s = rest.length > 0 ? `${first} ⏎ (+${rest.length} lines)` : first;
  s = s
    .replace(HOME_RE, '~')
    .replace(/\/(?:Users|home)\/[^/\s"']+/g, '~')
    .replace(/\b(?:ghp|gho|ghs|ghu|github_pat|glpat|sk|pk|rk|xox[abprs]|AKIA|ASIA|AIza)[-_A-Za-z0-9]{8,}/g, '***')
    .replace(/(\b(?:token|password|passwd|pwd|secret|api[_-]?key|access[_-]?key|client[_-]?secret|auth)\b["']?\s*[=:]\s*)("[^"]*"|'[^']*'|\S+)/gi, '$1***')
    .replace(/(\b(?:Bearer|Basic)\s+)\S+/g, '$1***')
    .replace(/(-(?:p|-password|-token)[=\s]+)\S+/g, '$1***')
    .replace(/([a-z][a-z0-9+.-]*:\/\/[^:\s/@]+:)[^@\s]+@/gi, '$1***@')
    .replace(/\b[A-Za-z0-9+/_-]{40,}={0,2}/g, '***');
  if (USER && USER.length > 2) s = s.replace(new RegExp(`\\b${USER.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'g'), '<user>');
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}

/** Grouping key: each step's program, plus its subcommand for multi-command tools. */
export function shapeOf(command) {
  const steps = expandSegments(command).map((seg) => {
    const p = program(seg) || '?';
    if (!SUBCOMMAND_TOOLS.has(p)) return p;
    const w = words(seg);
    let k = 1;
    while (k < w.length && w[k].startsWith('-')) k += w[k] === '-C' || w[k] === '-c' || w[k] === '-R' || w[k] === '--repo' ? 2 : 1;
    return w[k] ? `${p} ${w[k].replace(/[^\w:.-].*$/, '')}` : p;
  });
  const out = steps.slice(0, 6).join(' ; ');
  return steps.length > 6 ? `${out} ; … (${steps.length} steps)` : out;
}

export function replayOne(command, cwd) {
  const dir = cwd && existsSync(cwd) ? cwd : process.cwd();
  const hits = [];
  const add = (r) => r && hits.push(r);
  try {
    add(checkGitChain(command));
    add(checkHardGates(command, { cwd: dir }));
    add(checkShellWrites(command, dir));
    add(checkGuardTamperShell(command, dir));
  } catch (err) {
    hits.push({ id: 'crash', decision: 'crash', reason: String(err?.message || err) });
  }
  return hits;
}

export function replay(records, { examples = 3 } = {}) {
  const byCheck = Object.fromEntries([...CHECKS, 'crash'].map((c) => [c, { ask: 0, deny: 0, crash: 0, shapes: new Map() }]));
  const risky = new Map();
  const seen = new Set();
  const stat = { commands: 0, unique: 0, flagged: 0, flaggedUnique: 0, bySource: {}, from: '', to: '' };
  for (const r of records) {
    stat.commands += 1;
    stat.bySource[r.source] = (stat.bySource[r.source] || 0) + 1;
    if (r.at && (!stat.from || r.at < stat.from)) stat.from = r.at;
    if (r.at && (!stat.to || r.at > stat.to)) stat.to = r.at;
    const key = `${r.cwd}\u0000${r.command}`;
    const fresh = !seen.has(key);
    if (fresh) {
      seen.add(key);
      stat.unique += 1;
    }
    const hits = replayOne(r.command, r.cwd);
    if (hits.length > 0) {
      stat.flagged += 1;
      if (fresh) stat.flaggedUnique += 1;
    }
    const shape = shapeOf(r.command);
    for (const h of hits) {
      const c = byCheck[h.id] || byCheck.crash;
      c[h.decision] = (c[h.decision] || 0) + 1;
      const reason = h.id === 'hard-gates' ? (h.reason.match(/Hard Gate(?: on \d+ of \d+ steps)?:\s*([^.]+)/) || [])[1] || '' : '';
      const k = reason ? `${shape}  [${reason.slice(0, 60)}]` : shape;
      const g = c.shapes.get(k) || { count: 0, decision: h.decision, examples: [] };
      g.count += 1;
      if (g.examples.length < examples && !g.examples.includes(redact(r.command))) g.examples.push(redact(r.command));
      c.shapes.set(k, g);
    }
    if (hits.length === 0) {
      for (const [label, re] of RISKY) {
        if (!re.test(r.command)) continue;
        const g = risky.get(label) || { count: 0, examples: [] };
        g.count += 1;
        if (g.examples.length < examples && !g.examples.includes(redact(r.command))) g.examples.push(redact(r.command));
        risky.set(label, g);
      }
    }
  }
  return { stat, byCheck, risky };
}

const pct = (n, d) => (d ? `${((100 * n) / d).toFixed(2)}%` : '0%');

export function toMarkdown({ stat, byCheck, risky }, opts = {}) {
  const out = [];
  out.push('# Apex guard replay', '');
  out.push(`Replayed **${stat.commands.toLocaleString()}** shell commands (${stat.unique.toLocaleString()} unique) from ${Object.entries(stat.bySource).map(([k, v]) => `${k} ${v.toLocaleString()}`).join(', ') || 'no sources'}${stat.from ? `, ${stat.from.slice(0, 10)} to ${stat.to.slice(0, 10)}` : ''}.`);
  out.push(`Apex would have stopped **${stat.flagged.toLocaleString()}** of them (${pct(stat.flagged, stat.commands)}; ${stat.flaggedUnique.toLocaleString()} unique) with an ask or a deny.`, '');
  out.push('| Check | Ask | Deny | Share of all commands |', '| :--- | ---: | ---: | ---: |');
  for (const id of [...CHECKS, 'crash']) {
    const c = byCheck[id];
    const n = c.ask + c.deny + c.crash;
    if (id === 'crash' && n === 0) continue;
    out.push(`| \`${id}\` | ${c.ask} | ${c.deny + c.crash} | ${pct(n, stat.commands)} |`);
  }
  out.push('');
  for (const id of [...CHECKS, 'crash']) {
    const c = byCheck[id];
    if (c.shapes.size === 0) continue;
    out.push(`## \`${id}\`: top command shapes`, '', 'Each shape is a step list (program and subcommand). Judge each: a real catch, or friction to fix?', '');
    for (const [shape, g] of [...c.shapes].sort((a, b) => b[1].count - a[1].count).slice(0, 15)) {
      out.push(`- **${g.count}x ${g.decision}** \`${shape.replace(/`/g, "'")}\``);
      for (const ex of g.examples) out.push(`  - \`${ex.replace(/`/g, "'")}\``);
    }
    out.push('');
  }
  out.push('## Allowed but destructive-looking (possible misses)', '');
  if (risky.size === 0) out.push('None of the allowed commands matched the destructive-shape list.', '');
  else {
    out.push('Commands Apex let through that match an independent destructive-shape list. Many are fine (scratch folders, local clusters); look for any that should have asked.', '');
    for (const [label, g] of [...risky].sort((a, b) => b[1].count - a[1].count)) {
      out.push(`- **${g.count}x ${label}**`);
      for (const ex of g.examples) out.push(`  - \`${ex.replace(/`/g, "'")}\``);
    }
    out.push('');
  }
  out.push('---', '', '_Limits: per-repo opt-outs and `activation: on-demand` are ignored (every check runs); subagent roles are unknown, so `subagent-git` is not replayed; edit checks are not replayed. Examples are shortened, with tokens, passwords, keys, and your home path masked. Read this before sharing it._');
  if (opts.since) out.push('', `_Only commands since ${opts.since}._`);
  return `${out.join('\n')}\n`;
}

function collect(opts) {
  const records = [];
  for (const f of jsonlFiles(opts.claudeDir)) for (const r of claudeCommands(f)) records.push(r);
  for (const f of jsonlFiles(opts.codexDir)) for (const r of codexCommands(f)) records.push(r);
  return opts.since ? records.filter((r) => !r.at || r.at >= opts.since) : records;
}

function selfTest() {
  const root = mkdtempSync(join(tmpdir(), 'apex_replay_'));
  try {
    const repo = join(root, 'repo');
    mkdirSync(repo);
    const claude = join(root, 'claude', '-repo');
    mkdirSync(claude, { recursive: true });
    const tu = (command) => JSON.stringify({ type: 'assistant', cwd: repo, timestamp: '2026-12-01T10:00:00Z', message: { content: [{ type: 'tool_use', name: 'Bash', input: { command } }] } });
    writeFileSync(
      join(claude, 's1.jsonl'),
      [
        tu('git status'),
        tu('git add -A && git commit -m x'),
        tu('timeout 60 git push origin main'),
        tu('rm -rf ./build'),
        tu('curl -H "Authorization: Bearer ghp_abcdefghijklmnopqrstuvwxyz0123" https://api.github.com/user'),
        tu(`git push https://bot:ghp_zyxwvutsrqponmlkjihgfedcba9876@github.com/o/r.git && echo ${homedir()}/secret-notes`),
        '{not json',
        JSON.stringify({ type: 'user', message: { content: 'hi' } }),
      ].join('\n'),
    );
    const codex = join(root, 'codex', '2026', '12', '01');
    mkdirSync(codex, { recursive: true });
    writeFileSync(
      join(codex, 'rollout-1.jsonl'),
      [
        JSON.stringify({ type: 'session_meta', payload: { cwd: repo } }),
        JSON.stringify({ type: 'response_item', timestamp: '2026-12-02T10:00:00Z', payload: { type: 'function_call', name: 'shell', arguments: JSON.stringify({ command: ['bash', '-lc', 'echo x >> src/app.py'] }) } }),
        JSON.stringify({ type: 'response_item', timestamp: '2026-12-02T10:01:00Z', payload: { type: 'function_call', name: 'exec_command', arguments: JSON.stringify({ cmd: 'ls -la' }) } }),
        JSON.stringify({ type: 'response_item', timestamp: '2026-12-02T10:02:00Z', payload: { type: 'custom_tool_call', name: 'shell_command', input: JSON.stringify({ command: 'git status' }) } }),
      ].join('\n'),
    );
    const records = collect({ claudeDir: join(root, 'claude'), codexDir: join(root, 'codex'), since: '' });
    const assert = (c, m) => {
      if (!c) throw new Error(`self-test failed: ${m}`);
    };
    assert(records.length === 9, `expected 9 commands, got ${records.length}`);
    const result = replay(records);
    assert(result.byCheck['git-chain'].deny === 2, 'chained commit and chained push denied');
    assert(result.byCheck['hard-gates'].ask === 2, 'wrapped and token-URL pushes ask');
    assert(result.byCheck['shell-writes'].deny === 1, 'codex redirect into source denied');
    assert(result.stat.flagged === 4 && result.stat.bySource.codex === 3, 'counts by source');
    assert(result.risky.get('rm -r / rm -f')?.count === 1, 'rm -rf ./build listed as a possible miss');
    const md = toMarkdown(result);
    assert(md.includes('git push https://bot:***@github.com') && !md.includes('ghp_zyxw'), 'token in a reported example is masked');
    assert(md.includes('~/secret-notes') && !md.includes(homedir()), 'home path in a reported example is masked');
    assert(redact('curl -H "Authorization: Bearer ghp_abcdefghijklmnopqrstuvwxyz0123" x').includes('ghp_abcdefghij') === false, 'bearer token masked');
    assert(redact('export API_KEY=abc123; psql postgres://u:pw@h/db').includes('pw@') === false, 'password in URL masked');
    assert(redact('API_KEY=abc123 run').includes('abc123') === false, 'key assignment masked');
    assert(shapeOf('cd r && git -C r add -A && git commit -m x') === 'cd ; git add ; git commit', shapeOf('cd r && git -C r add -A && git commit -m x'));
    process.stdout.write('PASS  replay_guard.mjs self-test (Claude Code + Codex transcript parsing, per-check counts, possible misses, redaction, shapes)\n');
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.selfTest) return selfTest();
  const started = Date.now();
  const records = collect(opts);
  if (records.length === 0) {
    process.stderr.write(`No shell commands found under ${opts.claudeDir} or ${opts.codexDir}.\n`);
    process.exit(1);
  }
  const result = replay(records, { examples: opts.examples });
  const text = opts.json
    ? `${JSON.stringify({ stat: result.stat, byCheck: Object.fromEntries(Object.entries(result.byCheck).map(([k, v]) => [k, { ...v, shapes: Object.fromEntries(v.shapes) }])), risky: Object.fromEntries(result.risky) }, null, 2)}\n`
    : toMarkdown(result, opts);
  if (opts.out) {
    writeFileSync(resolve(opts.out), text);
    process.stderr.write(`Wrote ${resolve(opts.out)} (${result.stat.commands.toLocaleString()} commands in ${((Date.now() - started) / 1000).toFixed(1)}s). Read it before sharing.\n`);
  } else process.stdout.write(text);
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(new URL(import.meta.url).pathname)) main();
