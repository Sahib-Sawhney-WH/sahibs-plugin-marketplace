/**
 * Guard-tamper check (`hooks/core/tamper.mjs`)
 * ============================================
 * Agents never change their own guardrails. Denies edits and shell writes to:
 * - Apex's guard code: the hooks folder this check runs from (the plugin, or a copy made by
 *   `install_hooks.py`), `~/.apex/hooks/`, and `<repo>/.apex/hooks/`.
 * - The user-only keys in `.apex/models.json`: `enforce` (which could switch every check off) and
 *   `localKube` (which decides which clusters skip the Hard Gate). Other keys there stay editable.
 * Reading, running, and `install_hooks.py` itself (it writes from inside a committed script) are fine.
 * Only the user's environment turns this off (`APEX_ENFORCE_SKIP=guard-tamper`, `APEX_ENFORCE=off`),
 * never `.apex/models.json`, since that file is one of the things it protects.
 */

import { existsSync, readFileSync, realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, isAbsolute, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { WRITE_API_RE, expandSegments, pipelineParts, program, redirectTargets, words } from './checks.mjs';

const RUNNING_HOOKS = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const USER_ONLY_KEYS = ['enforce', 'localKube'];
const GUARD_TEXT_RE = /(?:^|[\s"'=:(/\\~])\.apex[\\/](?:hooks(?:[\\/]|\b)|models\.json\b)/;
const WRITERS = new Set(['rm', 'rmdir', 'mv', 'ln', 'chmod', 'chown', 'truncate', 'tee', 'dd', 'touch', 'patch', 'unlink', 'shred', 'mkdir']);
const COPIERS = new Set(['cp', 'install', 'rsync']);
const SCRIPT_RUNNERS_RE = /^(?:python[0-9.]*|py|node|deno|bun|ruby|perl|php|pwsh|powershell)$/;

const withReal = (dir) => {
  try {
    return [dir, realpathSync(dir)];
  } catch {
    return [dir];
  }
};

function guardDirs(cwd) {
  return [RUNNING_HOOKS, resolve(homedir(), '.apex', 'hooks'), resolve(cwd, '.apex', 'hooks')].flatMap(withReal);
}

/** Absolute path, or '' when a shell variable other than $HOME leaves it unknown. */
function expand(p, cwd) {
  const home = homedir();
  const raw = String(p || '')
    .replace(/^["']|["']$/g, '')
    .replace(/^~(?=[\\/]|$)/, home)
    .replace(/\$\{HOME\}|\$HOME\b/g, home);
  if (!raw || /[$%]/.test(raw)) return '';
  return resolve(cwd, raw);
}

const inside = (abs, dir) => {
  const rel = relative(dir, abs);
  return rel === '' || (!rel.startsWith('..') && !isAbsolute(rel));
};

function isGuardPath(p, cwd) {
  const abs = expand(p, cwd);
  if (!abs) return /(?:^|[\\/])\.apex[\\/]hooks(?:[\\/]|$)/.test(String(p));
  return guardDirs(cwd).some((d) => inside(abs, d));
}

function isModelsJson(p, cwd) {
  const abs = expand(p, cwd);
  if (!abs) return /(?:^|[\\/])\.apex[\\/]models\.json$/.test(String(p));
  return abs === resolve(cwd, '.apex', 'models.json');
}

function changesUserKeys(path, cwd, input) {
  if (typeof input.content === 'string') {
    let next;
    try {
      next = JSON.parse(input.content);
    } catch {
      return USER_ONLY_KEYS.some((k) => input.content.includes(`"${k}"`));
    }
    let current = {};
    try {
      const abs = expand(path, cwd);
      if (abs && existsSync(abs)) current = JSON.parse(readFileSync(abs, 'utf8'));
    } catch {
      current = {};
    }
    return USER_ONLY_KEYS.some((k) => JSON.stringify(next?.[k]) !== JSON.stringify(current?.[k]));
  }
  return new RegExp(`\\b(?:${USER_ONLY_KEYS.join('|')})\\b`).test(JSON.stringify(input || {}));
}

const deny = (what) => ({
  id: 'guard-tamper',
  decision: 'deny',
  reason:
    `Apex: ${what}. Agents never change their own guardrails: Apex's guard code (the plugin's hooks, \`~/.apex/hooks/\`, \`.apex/hooks/\`) and the user-only \`enforce\` / \`localKube\` settings in \`.apex/models.json\` are the user's to change. ` +
    'Tell the user what you need and why. To refresh a guard copy after an update, the user re-runs `install_hooks.py`. If the user is developing Apex itself, they can set `APEX_ENFORCE_SKIP=guard-tamper` in their own shell.',
});

export function checkGuardTamperEdit(paths, cwd, input = {}) {
  for (const p of paths) {
    if (isGuardPath(p, cwd)) return deny(`editing ${p} would change Apex's guard code`);
    if (isModelsJson(p, cwd) && changesUserKeys(p, cwd, input)) return deny(`this edit changes \`enforce\` or \`localKube\` in ${p}`);
  }
  return null;
}

export function checkGuardTamperShell(command, cwd) {
  const protectedPath = (t) => isGuardPath(t, cwd) || isModelsJson(t, cwd);
  for (const seg of expandSegments(command)) {
    for (const part of pipelineParts(seg)) {
      const target = redirectTargets(part).find(protectedPath);
      if (target) return deny(`this command writes into ${target}`);
      const p = program(part);
      const w = words(part);
      const args = w.slice(1).filter((x) => !x.startsWith('-')).map((x) => x.replace(/^["']|["']$/g, ''));
      if (WRITERS.has(p) && args.some(protectedPath)) return deny(`\`${p}\` would change ${args.find(protectedPath)}`);
      if (COPIERS.has(p) && args.length > 1 && protectedPath(args[args.length - 1])) return deny(`\`${p}\` would overwrite ${args[args.length - 1]}`);
      const inPlace = (p === 'sed' && w.some((x) => /^-[a-zA-Z]*i/.test(x) || x.startsWith('--in-place'))) || (p === 'perl' && w.some((x) => /^-[a-zA-Z]*i/.test(x)));
      if (inPlace && args.some(protectedPath)) return deny(`\`${p} -i\` would edit ${args.find(protectedPath)}`);
      const inline = SCRIPT_RUNNERS_RE.test(p) && (w.some((x) => /^-(?:c|e|-eval|Command)$/.test(x) || /^-[a-z]*e$/.test(x)) || /<</.test(part));
      if (inline && GUARD_TEXT_RE.test(command) && WRITE_API_RE.test(command)) return deny('this inline script writes into Apex guard files or `.apex/models.json`');
    }
  }
  return null;
}
