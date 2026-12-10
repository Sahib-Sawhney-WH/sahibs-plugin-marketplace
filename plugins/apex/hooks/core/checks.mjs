/**
 * Apex enforcement checks (`hooks/core/checks.mjs`)
 * ================================================
 * Host-neutral rules behind the PreToolUse and Stop hooks. Each returns `null` when the call
 * is fine, or `{ id, decision: 'deny' | 'ask', reason }`.
 *
 * Check ids (skip any with `APEX_ENFORCE_SKIP=id,id` or `.apex/models.json` `"enforce": ["!id"]`,
 * or turn all off with `APEX_ENFORCE=off` / `"enforce": "off"`):
 *   git-chain          one plain git command per shell call
 *   hard-gates         push, merge, deploy, publish, destructive git/fs/DB ops need human approval
 *                      (kubectl/oc/helm writes to a loopback cluster or a `localKube` entry are local, core/kube.mjs)
 *   shell-writes       file writes through `python -c`, heredocs, `sed -i` go back to Write/Edit (repo files only)
 *   subagent-git       read-only apex:* roles never mutate git; builders never push or rewrite history
 *   orchestrator-edits main session does not edit files outside .apex/ while a subagent plan is mid-run
 *   surgical-ceiling   main session stops editing inline past 1-2 files / <30 LOC (core/surgical.mjs)
 *   plan-block         CRITICAL plan findings block (post-edit hook)
 *   ledger-stop        commit-then-audit ledger state checked before the turn ends (Stop hook)
 *   guard-tamper       agents never edit Apex's guard code or the user-only `enforce`/`localKube` settings
 *                      (core/tamper.mjs; only `APEX_ENFORCE_SKIP=guard-tamper` / `APEX_ENFORCE=off` turn it off)
 */

import { existsSync, readdirSync, readFileSync, realpathSync, statSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { isAbsolute, join, relative, resolve } from 'node:path';
import { kubeconfigAfter, targetsLocalCluster } from './kube.mjs';

const LEDGER_MAX_AGE_MS = 12 * 60 * 60 * 1000;

function readModels(cwd) {
  const p = join(cwd, '.apex', 'models.json');
  if (!existsSync(p)) return {};
  try {
    const cfg = JSON.parse(readFileSync(p, 'utf8'));
    return cfg && typeof cfg === 'object' ? cfg : {};
  } catch {
    return {};
  }
}

export function loadConfig(cwd) {
  const cfg = readModels(cwd);
  const env = (k) => (process.env[k] || '').trim().toLowerCase();
  const activation = ['on-demand', 'always'].includes(env('APEX_ACTIVATION')) ? env('APEX_ACTIVATION') : cfg.activation === 'on-demand' ? 'on-demand' : 'always';
  const delegation = ['subagent', 'inline'].includes(env('APEX_DELEGATION')) ? env('APEX_DELEGATION') : cfg.delegation === 'inline' ? 'inline' : 'subagent';
  const skip = new Set(env('APEX_ENFORCE_SKIP').split(',').map((s) => s.trim()).filter(Boolean));
  if (Array.isArray(cfg.enforce)) for (const s of cfg.enforce) if (typeof s === 'string' && s.startsWith('!')) skip.add(s.slice(1));
  const off = env('APEX_ENFORCE') === 'off' || cfg.enforce === 'off';
  const envSkip = new Set(env('APEX_ENFORCE_SKIP').split(',').map((s) => s.trim()).filter(Boolean));
  const localKube = Array.isArray(cfg.localKube) ? cfg.localKube.filter((s) => typeof s === 'string') : [];
  return {
    activation,
    delegation,
    localKube,
    enabled: (id) => !off && !skip.has(id),
    /** For checks the repo config must not switch off (an agent can edit .apex/models.json); only the user's environment can. */
    enabledByUser: (id) => env('APEX_ENFORCE') !== 'off' && !envSkip.has(id),
  };
}

/** Split a shell command into top-level segments, ignoring quoted text, comments, and heredoc bodies. */
export function splitTopLevel(cmd) {
  const segments = [];
  let current = '';
  let quote = '';
  const heredocs = [];
  const push = () => {
    if (current.trim()) segments.push(current.trim());
    current = '';
  };
  for (let i = 0; i < cmd.length; i += 1) {
    const ch = cmd[i];
    if (quote) {
      if (quote === '"' && ch === '\\' && i + 1 < cmd.length) {
        current += ch + cmd[i + 1];
        i += 1;
        continue;
      }
      if (ch === quote) quote = '';
      current += ch;
      continue;
    }
    if (ch === '\\' && i + 1 < cmd.length) {
      current += ch + cmd[i + 1];
      i += 1;
      continue;
    }
    if (ch === "'" || ch === '"') {
      quote = ch;
      current += ch;
      continue;
    }
    if (ch === '#' && (i === 0 || /\s/.test(cmd[i - 1]))) {
      while (i + 1 < cmd.length && cmd[i + 1] !== '\n') i += 1;
      continue;
    }
    if (ch === '<' && cmd[i + 1] === '<' && cmd[i + 2] !== '<') {
      const m = cmd.slice(i).match(/^<<(-?)\s*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\2/);
      if (m) {
        heredocs.push({ word: m[3], strip: m[1] === '-' });
        current += m[0];
        i += m[0].length - 1;
        continue;
      }
    }
    if (ch === '\n') {
      if (heredocs.length > 0) {
        let pos = i + 1;
        for (const { word, strip } of heredocs) {
          while (pos < cmd.length) {
            const nl = cmd.indexOf('\n', pos);
            const end = nl === -1 ? cmd.length : nl;
            const line = cmd.slice(pos, end);
            pos = end + 1;
            if ((strip ? line.replace(/^\t+/, '') : line) === word) break;
          }
        }
        heredocs.length = 0;
        current += ' <heredoc>';
        i = pos - 1;
      }
      push();
      continue;
    }
    if ((ch === '&' && cmd[i + 1] === '&') || (ch === '|' && cmd[i + 1] === '|')) {
      push();
      i += 1;
      continue;
    }
    if (ch === ';') {
      push();
      continue;
    }
    if (ch === '&' && cmd[i - 1] !== '>' && cmd[i - 1] !== '<' && cmd[i + 1] !== '>') {
      push();
      continue;
    }
    current += ch;
  }
  push();
  return segments;
}

/** Command prefixes that run the next word as the real program, with their options that take a separate value. */
const WRAPPERS = {
  sudo: /^-[ugpCDhrt]$/,
  command: null,
  builtin: null,
  exec: /^-a$/,
  nohup: null,
  time: null,
  env: /^(?:-u|-C|-S|--unset|--chdir|--split-string)$/,
  nice: /^(?:-n|--adjustment)$/,
  ionice: /^-[cnp]$/,
  stdbuf: null,
  timeout: /^(?:-s|-k|--signal|--kill-after)$/,
  xargs: /^-[ILPnsdEa]$/,
  caffeinate: null,
  unbuffer: null,
};

/** Words of a segment with leading `(`/`{`, trailing `)`/`}`, env assignments, and wrappers (`sudo`, `env`, `time`, `timeout 60`, `nohup`, `xargs`, ...) stripped. */
export function words(segment) {
  const w = segment.replace(/^[({\s]+/, '').replace(/[\s;)}]+$/, '').split(/\s+/).filter(Boolean);
  let k = 0;
  while (k < w.length) {
    if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(w[k])) {
      k += 1;
      continue;
    }
    const name = w[k].split(/[\\/]/).pop();
    if (!Object.prototype.hasOwnProperty.call(WRAPPERS, name)) break;
    const takesValue = WRAPPERS[name];
    k += 1;
    while (k < w.length && w[k].startsWith('-') && w[k] !== '--') {
      k += takesValue && takesValue.test(w[k]) ? 2 : 1;
    }
    if (w[k] === '--') k += 1;
    if (name === 'timeout' && /^\d+(?:\.\d+)?[smhd]?$/.test(w[k] || '')) k += 1;
    if (name === 'nice' && /^-\d+$/.test(w[k - 1] || '')) continue;
  }
  return w.slice(k);
}

export function program(segment) {
  const head = words(segment)[0] || '';
  return head.split(/[\\/]/).pop().replace(/\.exe$/i, '').toLowerCase();
}

const SHELLS = new Set(['bash', 'sh', 'zsh', 'dash', 'ksh']);

/**
 * Top-level segments with nested commands flattened: `bash -c '...'`, `sh -lc "..."` and `eval ...`
 * contribute their inner segments, so a wrapped `git push` is checked like a plain one.
 */
export function expandSegments(command, depth = 0) {
  const out = [];
  for (const seg of splitTopLevel(command)) {
    const p = program(seg);
    let inner = null;
    if (depth < 3 && SHELLS.has(p)) {
      const m = seg.match(/\s-[a-zA-Z]*c\s+(?:"((?:[^"\\]|\\.)*)"|'([^']*)'|(\S+))/);
      if (m) inner = m[1] !== undefined ? m[1].replace(/\\(["\\$`])/g, '$1') : m[2] ?? m[3];
    } else if (depth < 3 && p === 'eval') {
      const rest = seg.replace(/^.*?\beval\s+/, '');
      const q = rest.match(/^(?:"((?:[^"\\]|\\.)*)"|'([^']*)')\s*$/);
      inner = q ? (q[1] !== undefined ? q[1] : q[2]) : rest;
    }
    if (inner && inner.trim()) out.push(...expandSegments(inner, depth + 1));
    else out.push(seg);
  }
  return out;
}

/** `git` subcommand after global options like `-C <dir>` / `-c k=v`. */
function gitSubcommand(segment) {
  const w = words(segment);
  if (program(segment) !== 'git') return '';
  for (let k = 1; k < w.length; k += 1) {
    if (w[k] === '-C' || w[k] === '-c' || w[k] === '--git-dir' || w[k] === '--work-tree') {
      k += 1;
      continue;
    }
    if (w[k].startsWith('-')) continue;
    return w[k];
  }
  return '';
}

/** Blank out the contents of '...' and "..." strings so operators inside them are ignored. */
function maskQuotes(text) {
  let out = '';
  let quote = '';
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (quote === '"' && ch === '\\' && i + 1 < text.length) {
        out += '  ';
        i += 1;
        continue;
      }
      if (ch === quote) {
        quote = '';
        out += ch;
      } else out += ' ';
      continue;
    }
    if (ch === "'" || ch === '"') quote = ch;
    out += ch;
  }
  return out;
}

/** Pipeline stages of one segment (`git log | head`), split outside quotes. */
export function pipelineParts(segment) {
  const masked = maskQuotes(segment);
  const parts = [];
  let start = 0;
  for (let i = 0; i < masked.length; i += 1) {
    if (masked[i] === '|' && masked[i - 1] !== '>' && masked[i + 1] !== '|' && masked[i + 1] !== '&') {
      parts.push(segment.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(segment.slice(start));
  return parts.map((s) => s.trim()).filter(Boolean);
}

const READ_ONLY_GIT = new Set(['status', 'log', 'diff', 'show', 'rev-parse', 'ls-files', 'ls-tree', 'blame', 'describe', 'shortlog', 'cat-file', 'grep', 'merge-base', 'name-rev', 'for-each-ref', 'show-ref', 'whatchanged', 'count-objects', 'check-ignore', 'var', 'help', 'version', 'rev-list', 'cherry', 'diff-tree', 'diff-index', 'diff-files', 'range-diff', 'ls-remote', 'show-branch', 'check-attr', 'check-ref-format', 'verify-commit', 'verify-tag', 'annotate']);

/** A git segment that cannot change the repository, index, refs, or config. */
function isReadOnlyGit(segment) {
  const sub = gitSubcommand(segment);
  const text = ` ${words(segment).join(' ')} `;
  if (READ_ONLY_GIT.has(sub)) return !(sub === 'diff' && /\s--output[=\s]/.test(text));
  if (sub === 'branch') return !/\s(?:-[dDmMcCf]\b|--(?:delete|move|copy|force|set-upstream-to|unset-upstream|edit-description))/.test(text) && /\s(?:--show-current|--list|-[alrv]+|--all|--remotes|--contains|--merged|--no-merged)\b/.test(text);
  if (sub === 'symbolic-ref') return /\ssymbolic-ref\s+(?:(?:-q|--quiet|--short)\s+)*\S+\s*$/.test(text) && !/\s-d\b|--delete\b/.test(text);
  if (sub === 'remote') return /\sremote(?:\s+-v)?\s*$/.test(text) || /\sremote\s+(?:-v\s+)?(?:show|get-url)\b/.test(text);
  if (sub === 'config') return /\s(?:--get(?:-all|-regexp)?|--list|-l)\b/.test(text);
  if (sub === 'stash') return /\sstash\s+(?:list|show)\b/.test(text);
  if (sub === 'tag') return /\stag\s*$/.test(text) || /\stag\s+(?:-l|--list|--contains|--points-at)\b/.test(text);
  if (sub === 'worktree') return /\sworktree\s+list\b/.test(text);
  if (sub === 'reflog') return !/\sreflog\s+(?:expire|delete)\b/.test(text);
  return false;
}

export function checkGitChain(command) {
  const segments = expandSegments(command);
  const gitSegments = segments.filter((s) => program(s) === 'git');
  if (segments.length < 2 || gitSegments.length === 0) return null;
  const changing = gitSegments.filter((s) => !isReadOnlyGit(s));
  if (changing.length === 0) return null;
  const cdSegment = segments.find((s) => program(s) === 'cd');
  const cdDir = cdSegment ? words(cdSegment)[1] || '<dir>' : '';
  const calls = changing.map((s) => (cdDir && !/\s-C\s/.test(` ${s} `) ? s.replace(/^(\s*\S*git)\b/, `$1 -C ${cdDir}`) : s));
  const listed = calls.map((s, n) => `  ${n + 1}. ${s.length > 120 ? `${s.slice(0, 117)}...` : s}`).join('\n');
  const rest = segments.length - changing.length - (cdSegment ? 1 : 0);
  return {
    id: 'git-chain',
    decision: 'deny',
    reason:
      'Apex runs each git command that changes the repo as its own shell call (no `&&`, `||`, `;`, `&`, or multi-line chains). ' +
      `Run ${calls.length === 1 ? 'this one' : `these ${calls.length}`} on ${calls.length === 1 ? 'its' : 'their'} own${cdDir ? ` (\`cd\` is folded into \`git -C ${cdDir}\`; the shell folder may not persist between calls)` : ''}:\n${listed}` +
      (rest > 0 ? `\n${rest === 1 ? 'The other step' : `The other ${rest} steps`} (read-only git like \`status\`, \`log\`, \`diff\`, \`rev-list\`, and non-git commands) may stay chained in one call.` : ''),
  };
}

const LOCAL_KUBE_CONTEXT_RE = /--(?:kube-)?context[=\s]+["']?(?:orbstack|docker-desktop|minikube|kind-[\w.-]+|k3d-[\w.-]+|rancher-desktop|colima)\b/;

function hardGateReason(segment, kube = {}) {
  const p = program(segment);
  const text = ` ${words(segment).join(' ')} `;
  if (p === 'git') {
    const sub = gitSubcommand(segment);
    if (sub === 'push') return /\s(?:--dry-run|-n)\b/.test(text) ? null : 'git push (shared side effect)';
    if (sub === 'reset' && /\s--hard\b/.test(text)) return 'git reset --hard (discards work)';
    if (sub === 'clean' && /\s-[a-zA-Z]*f/.test(text)) return 'git clean -f (deletes untracked files)';
    if (sub === 'branch' && /\s(?:-D|--delete\s+--force|-d\s+-f)\b/.test(text)) return 'git branch -D (deletes a branch)';
    if ((sub === 'checkout' || sub === 'restore') && /\s(?:--\s+)?\.(?:\s|$)/.test(text) && !/\s--staged\b/.test(text)) return `git ${sub} . (discards all working-tree changes)`;
    if (sub === 'filter-branch' || sub === 'filter-repo') return `git ${sub} (rewrites history)`;
    if (sub === 'update-ref' && /\s-d\b/.test(text)) return 'git update-ref -d (deletes a ref)';
    return null;
  }
  if (p === 'gh') {
    if (/\spr\s+merge\b/.test(text)) return 'gh pr merge (shared side effect)';
    if (/\srelease\s+(?:create|delete)\b/.test(text)) return 'gh release (shared side effect)';
    if (/\srepo\s+(?:delete|archive|rename|edit)\b/.test(text)) return 'gh repo change (shared side effect)';
    if (/\sworkflow\s+run\b/.test(text)) return 'gh workflow run (triggers CI/CD)';
    if (/^\s*api\b/.test(text.replace(/^\s*gh\s+/, ' ').replace(/^\s*(?:-R|--repo)\s+\S+/, ''))) {
      const explicit = (text.match(/\s(?:-X|--method)[=\s]+([A-Za-z]+)/) || [])[1];
      const method = explicit ? explicit.toUpperCase() : /\s(?:-f|-F|--field|--raw-field|--input)\b/.test(text) ? 'POST' : 'GET';
      if (method === 'DELETE') return 'gh api DELETE (shared side effect)';
      if (method !== 'GET' && /\/(?:merges?|releases|git\/refs|dispatches|rerun(?:-failed-jobs)?)\b/.test(text)) return `gh api ${method} merge/release/ref/workflow (shared side effect)`;
    }
    return null;
  }
  const local = () => {
    const inline = segment.match(/(?:^|\s)KUBECONFIG=("[^"]*"|'[^']*'|\S+)\s+\S/);
    return LOCAL_KUBE_CONTEXT_RE.test(text) || targetsLocalCluster({ words: words(segment), program: p, inlineKubeconfig: inline ? inline[1].replace(/^["']|["']$/g, '') : null, ...kube });
  };
  if (p === 'kubectl' || p === 'oc') {
    if (/\s--dry-run\b/.test(text) || local()) return null;
    if (/\s(?:apply|create|delete|replace|patch|scale|rollout|drain|cordon|uncordon|edit|set|label|annotate|taint)\b/.test(text)) return `${p} write against a non-local context`;
    return null;
  }
  if (p === 'helm') {
    if (/\s--dry-run\b/.test(text) || local()) return null;
    if (/\s(?:install|upgrade|uninstall|delete|rollback)\b/.test(text)) return 'helm release change against a non-local context';
    return null;
  }
  if (p === 'terraform' || p === 'tofu' || p === 'terragrunt') {
    if (/\s(?:apply|destroy|import|taint)\b/.test(text) || /\sstate\s+(?:rm|mv|push)\b/.test(text)) return `${p} infrastructure change`;
    return null;
  }
  if (p === 'pulumi' && /\s(?:up|destroy|refresh\s+--yes)\b/.test(text)) return 'pulumi infrastructure change';
  if (p === 'az' && (/\sdeployment\b.*\s(?:create|delete)\b/.test(text) || /\sgroup\s+delete\b/.test(text) || /\s(?:webapp|functionapp|containerapp)\b.*\s(?:deploy|up|delete)\b/.test(text))) return 'Azure deployment change';
  if (p === 'aws' && /\s(?:cloudformation\s+(?:deploy|delete-stack)|s3\s+rm\b.*--recursive|ecs\s+update-service|lambda\s+update-function-code)\b/.test(text)) return 'AWS deployment change';
  if (p === 'gcloud' && /\s(?:deploy|delete)\b/.test(text)) return 'gcloud deploy/delete';
  if ((p === 'docker' || p === 'podman') && /\s(?:push|system\s+prune|volume\s+(?:rm|prune))\b/.test(text)) return `${p} push/prune`;
  if ((p === 'npm' || p === 'pnpm' || p === 'yarn' || p === 'bun') && /\s(?:publish|unpublish|deprecate)\b/.test(text)) return `${p} publish`;
  if ((p === 'twine' && /\supload\b/.test(text)) || (p === 'dotnet' && /\snuget\s+push\b/.test(text)) || (p === 'cargo' && /\spublish\b/.test(text))) return 'package publish';
  if (p === 'rm' && /\s-[a-zA-Z]*[rR][a-zA-Z]*\b/.test(text) && /\s(?:\/|~\/?|\$HOME\/?|\.\.?\/?|\*|\.git\/?)(?:\s|$)/.test(text)) return 'recursive delete of a root, home, parent, or .git path';
  if (/\b(?:DROP\s+(?:TABLE|DATABASE|SCHEMA)|TRUNCATE\s+TABLE)\b/i.test(segment) && /^(?:psql|mysql|sqlcmd|sqlite3|mongosh|cqlsh|bq|snow)$/.test(p)) return 'destructive SQL';
  return null;
}

/** One-line preview of a step for the approval prompt. */
const stepPreview = (seg) => {
  const flat = seg.replace(/\s+/g, ' ').trim();
  return flat.length > 160 ? `${flat.slice(0, 157)}...` : flat;
};

export function checkHardGates(command, { cwd, localKube = [] } = {}) {
  const hits = [];
  const gated = [];
  const segments = expandSegments(command);
  let exported = null;
  segments.forEach((seg, i) => {
    const reasons = [];
    for (const part of pipelineParts(seg)) {
      const why = hardGateReason(part, { cwd, localKube, exported });
      if (why) reasons.push(why);
    }
    if (reasons.length > 0) {
      hits.push(...reasons);
      gated.push({ step: i + 1, seg });
    }
    exported = kubeconfigAfter(seg, exported);
  });
  if (hits.length === 0) return null;
  const why = [...new Set(hits)].join('; ');
  const reason =
    segments.length > 1
      ? `Apex Hard Gate on ${gated.length} of ${segments.length} steps: ${why}. Approving runs the whole command; this needs explicit human approval, in every gear including autopilot.\n` +
        gated.map((g) => `  step ${g.step}: \`${stepPreview(g.seg)}\``).join('\n')
      : `Apex Hard Gate: ${why}. This needs explicit human approval, in every gear including autopilot.`;
  return { id: 'hard-gates', decision: 'ask', reason };
}

export const WRITE_API_RE =
  /(?:\bopen\s*\([^)]*,\s*(?:mode\s*=\s*)?\\?["'][wax]b?\+?\\?["']|\.write_(?:text|bytes)\s*\(|\bwrite(?:File|FileSync)\s*\(|\bappendFile(?:Sync)?\s*\(|\bcreateWriteStream\s*\(|\bshutil\.(?:copy\w*|move)\s*\(|\bos\.(?:replace|rename)\s*\(|\bFile\.(?:write|open)\b|\bspurt\b)/;
const GUARDED_EXTS = 'py|pyi|ts|tsx|js|jsx|mjs|cjs|cs|go|rs|java|kt|rb|php|swift|c|cc|cpp|h|hpp|sh|ps1|md|mdx|json|ya?ml|toml|tf|bicep|sql|html|css|scss|vue|svelte|tsv|txt';
const GUARDED_EXT_RE = new RegExp(`\\.(?:${GUARDED_EXTS})$`, 'i');
const PATHLIKE_RE = new RegExp(`(?:[A-Za-z]:|[\\\\/])?(?:[\\w.~\${}%:-]+[\\\\/])*[\\w.-]+\\.(?:${GUARDED_EXTS})(?![\\w.])`, 'gi');

/** True when the text names at least one file and every file it names is scratch (/tmp/, .apex/) or outside the repo. */
function onlyUnguardedTargets(text, cwd) {
  const paths = text.match(PATHLIKE_RE) || [];
  return paths.length > 0 && paths.every((p) => isScratchPath(p) || isOutsideRepo(p, cwd));
}
const REDIRECT_OP_RE = /(?:>>?|\btee\s+(?:-a\s+)?)\s*/g;

const slash = (p) => String(p || '').replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();

/** OS temp roots: POSIX /tmp, macOS /private/tmp and /var/folders ($TMPDIR), Windows %TEMP%, plus this process's tmpdir. */
const TEMP_ROOTS = [
  ...new Set(
    ['/tmp', '/private/tmp', '/var/tmp', '/private/var/tmp', '/var/folders', '/private/var/folders', tmpdir(), process.env.TMPDIR, process.env.TEMP, process.env.TMP]
      .flatMap((d) => {
        if (!d) return [];
        try {
          return [d, realpathSync(d)];
        } catch {
          return [d];
        }
      })
      .map(slash)
      .filter((d) => d.length > 1),
  ),
];
const TEMP_VAR_RE = /^(?:\$\{?(?:TMPDIR|TMP|TEMP)\b|%(?:TEMP|TMP)%|\$env:(?:TEMP|TMP)\b)/i;

function isScratchPath(p) {
  const raw = String(p || '').replace(/^["']|["']$/g, '');
  const n = slash(raw);
  if (n === '/dev/null' || n.startsWith('/dev/') || /(?:^|\/)\.apex\//.test(n) || n.startsWith('.apex/')) return true;
  if (TEMP_VAR_RE.test(raw)) return true;
  if (/(?:^|\/)appdata\/local\/temp\//.test(n) || /^[a-z]:\/windows\/temp\//.test(n)) return true;
  return TEMP_ROOTS.some((root) => n.startsWith(`${root}/`));
}

/** Files outside the working tree (agent memory under ~/.claude, other repos) are not repo files, matching orchestrator-edits. */
function isOutsideRepo(p, cwd) {
  if (!cwd) return false;
  const home = homedir();
  const raw = String(p || '')
    .replace(/^["']|["']$/g, '')
    .replace(/^(?:~|\$\{?HOME\}?|%USERPROFILE%|\$env:USERPROFILE)(?=[\\/]|$)/i, home);
  if (/^[$%]/.test(raw)) return false;
  const rel = relative(cwd, resolve(cwd, raw)).replace(/\\/g, '/');
  return rel === '..' || rel.startsWith('../') || isAbsolute(rel);
}

const SCRIPT_RUNNERS_RE = /^(?:python[0-9.]*|py|node|deno|bun|ruby|perl|php|pwsh|powershell|bash|sh|zsh)$/;
const BUILD_TOOLS_RE = /^(?:make|npm|pnpm|yarn|npx|bunx|uv|uvx|poetry|pipenv|hatch|tox|nox|go|cargo|dotnet|mvn|gradle|gradlew|pytest|jest|vitest|tsc|bazel|just|task)$/;

/** Output of a committed script or a build/test tool is generated data, not a hand-written file. */
function runsScriptOrTool(p, w) {
  if (BUILD_TOOLS_RE.test(p)) return true;
  if (!SCRIPT_RUNNERS_RE.test(p)) return false;
  const rest = w.slice(1);
  if (rest.some((x) => /^-(?:c|e|-eval|Command|p?i)$/.test(x) || /^-[a-z]*e$/.test(x) || x === '-' || x.startsWith('<<'))) return false;
  return rest.some((x) => !x.startsWith('-') && /\.(?:py|mjs|cjs|js|ts|rb|pl|php|ps1|sh)$/i.test(x)) || (rest[0] === '-m' && rest.length > 1);
}

/** Redirect targets outside quotes, read from the original text so `> "$F"` yields `$F`. */
export function redirectTargets(part) {
  const out = [];
  for (const m of maskQuotes(part).matchAll(REDIRECT_OP_RE)) {
    const raw = part.slice(m.index + m[0].length).match(/^(?:"[^"]*"|'[^']*'|[^\s|;&<>()]+)/);
    if (raw) out.push(raw[0].replace(/^["']|["']$/g, ''));
  }
  return out;
}

export function checkShellWrites(command, cwd) {
  const issues = [];
  const hasHeredoc = /<<-?\s*['"]?[A-Za-z_]/.test(command);
  for (const seg of expandSegments(command)) for (const part of pipelineParts(seg)) {
    const p = program(part);
    const w = words(part);
    if (/^(?:python[0-9.]*|py|node|deno|bun|ruby|perl|php|pwsh|powershell)$/.test(p)) {
      const inline = w.some((x) => /^-(?:c|e|-eval|Command|p?i)$/.test(x) || /^-[a-z]*e$/.test(x)) || (hasHeredoc && /<</.test(part));
      if (p === 'perl' && w.some((x) => /^-[a-zA-Z]*i/.test(x))) {
        if (!onlyUnguardedTargets(part, cwd)) issues.push('perl -i in-place edit');
      } else if (inline && WRITE_API_RE.test(command) && !onlyUnguardedTargets(command, cwd)) issues.push(`inline ${p} script that writes files`);
    }
    if (p === 'sed' && w.some((x) => /^-[a-zA-Z]*i/.test(x) || x === '--in-place' || x.startsWith('--in-place=')) && !onlyUnguardedTargets(part, cwd)) issues.push('sed -i in-place edit');
    if (!runsScriptOrTool(p, w)) {
      for (const target of redirectTargets(part)) {
        if (!target || target.startsWith('&') || isScratchPath(target) || isOutsideRepo(target, cwd)) continue;
        if (GUARDED_EXT_RE.test(target)) issues.push(`shell redirect writing ${target}`);
        else if (/^\$\{?[A-Za-z_]/.test(target) && !/\.[A-Za-z0-9]{1,8}$/.test(target)) issues.push(`shell redirect into ${target} (target hidden behind a variable)`);
      }
    }
  }
  if (issues.length === 0) return null;
  return {
    id: 'shell-writes',
    decision: 'deny',
    reason:
      `Apex: ${[...new Set(issues)].join('; ')}. Shell-side writes skip Apex's edit checks. ` +
      'Use the Write/Edit tools for source, plan, and doc files (or a committed script file for generated data). Shell writes are fine when every file they name is in the OS temp folder (/tmp, $TMPDIR, %TEMP%), under .apex/, or outside this repo.',
  };
}

const READ_ONLY_ROLES = new Set(['scout', 'investigator', 'spec-auditor', 'adversarial-judge', 'spec-challenger']);
const WRITER_ROLES = new Set(['slice-builder', 'deslopper']);
const MUTATING_GIT = new Set(['add', 'commit', 'stash', 'checkout', 'switch', 'restore', 'reset', 'rebase', 'merge', 'cherry-pick', 'revert', 'clean', 'push', 'pull', 'tag', 'am', 'apply', 'rm', 'mv', 'worktree', 'branch', 'update-ref', 'filter-branch', 'filter-repo', 'commit-tree', 'notes']);
const WRITER_FORBIDDEN_GIT = new Set(['push', 'pull', 'rebase', 'merge', 'reset', 'stash', 'checkout', 'switch', 'restore', 'clean', 'cherry-pick', 'revert', 'filter-branch', 'filter-repo', 'update-ref', 'tag', 'branch', 'worktree']);

export function apexRole(agentType) {
  const m = String(agentType || '').toLowerCase().match(/(?:^|:)([a-z-]+)$/);
  const role = m ? m[1] : '';
  return READ_ONLY_ROLES.has(role) || WRITER_ROLES.has(role) ? role : '';
}

export function checkSubagentGit(command, agentType) {
  const role = apexRole(agentType);
  if (!role) return null;
  const banned = READ_ONLY_ROLES.has(role) ? MUTATING_GIT : WRITER_FORBIDDEN_GIT;
  for (const seg of expandSegments(command)) for (const part of pipelineParts(seg)) {
    const sub = gitSubcommand(part);
    if (!sub || !banned.has(sub)) continue;
    if (sub === 'branch' && !/\s-(?:d|D|m|M|c|C|f)\b|\s--(?:delete|move|copy|force)\b/.test(` ${part} `) && words(part).length <= 3) continue;
    if (sub === 'worktree' && /\sworktree\s+list\b/.test(` ${part} `)) continue;
    return {
      id: 'subagent-git',
      decision: 'deny',
      reason: READ_ONLY_ROLES.has(role)
        ? `Apex: \`apex:${role}\` is a read-only role and never changes git state (\`git ${sub}\`). Report findings; the orchestrator owns commits.`
        : `Apex: \`apex:${role}\` never runs \`git ${sub}\`. Builders may only \`git add -- <Files Owned>\` and commit when serial; the orchestrator owns pushes, branches, and history.`,
    };
  }
  return null;
}

export function recentLedgers(cwd) {
  const dir = join(cwd, '.apex', 'ledger');
  if (!existsSync(dir)) return [];
  const now = Date.now();
  const out = [];
  let names = [];
  try {
    names = readdirSync(dir).filter((n) => n.endsWith('.md'));
  } catch {
    return [];
  }
  for (const name of names) {
    const path = join(dir, name);
    try {
      if (now - statSync(path).mtimeMs > LEDGER_MAX_AGE_MS) continue;
      out.push({ name, text: readFileSync(path, 'utf8') });
    } catch {
      continue;
    }
  }
  return out;
}

const TASK_LINE_RE = /^\s*[-*]\s*\[([ xX])\]\s+((?:Task|Slice)\s+\d+[a-z]?\b[^:(`\n]{0,48})/i;
const EXEC_MODE_RE = /^\s*(?:[-*]\s+)?(?:\*\*)?Execution Mode(?:\*\*)?\s*:?\s*(?:\*\*)?\s*:?\s*`?([A-Za-z-]+)/im;
const RANGE_RE = /\b[0-9a-f]{7,40}\.\.[0-9a-f]{7,40}\b/i;
const VERDICT_RE = /\bSPEC_(PASS|FAIL)\b/g;
/** Work in progress recorded after the latest verdict: an upper-case marker, or an "audit/fix ... in flight" note. */
const PENDING_MARKER_RE = /\b(?:AUDIT_PENDING|AUDITING|FIX_PENDING|FIXING)\b/g;
const IN_FLIGHT_RE = /\bin flight\b/gi;

/** Indexes of "in flight" notes whose clause (up to 80 chars back, same `;` clause) names an audit or fix. */
function inFlightNotes(line) {
  return [...line.matchAll(IN_FLIGHT_RE)].filter((m) => {
    const clause = line.slice(Math.max(0, m.index - 80), m.index).split(';').pop();
    return /\b(?:(?:re-?)?audit|fix)\b/i.test(clause);
  });
}

/** The ledger's own `Execution Mode:` line wins; `.apex/models.json` delegation is the fallback. */
export function ledgerMode(text, fallback) {
  return ((text.match(EXEC_MODE_RE) || [])[1] || fallback || 'subagent').toLowerCase();
}

/** An unchecked task in a recent subagent-mode ledger means a plan is mid-execution. */
export function activeSubagentPlan(cwd, fallback = 'subagent') {
  for (const { name, text } of recentLedgers(cwd)) {
    if (ledgerMode(text, fallback) !== 'subagent') continue;
    if (text.split(/\r?\n/).some((l) => (l.match(TASK_LINE_RE) || [])[1] === ' ')) return name;
  }
  return '';
}

export function checkOrchestratorEdit(paths, cwd, agentId, delegation) {
  if (agentId || paths.length === 0) return null;
  const ledger = activeSubagentPlan(cwd, delegation);
  if (!ledger) return null;
  const outside = paths.filter((p) => {
    const rel = relative(cwd, isAbsolute(p) ? p : resolve(cwd, p)).replace(/\\/g, '/');
    if (!rel || rel === '..' || rel.startsWith('../') || isAbsolute(rel)) return false;
    return !(rel.startsWith('.apex/') || rel.startsWith('docs/apex/'));
  });
  if (outside.length === 0) return null;
  return {
    id: 'orchestrator-edits',
    decision: 'deny',
    reason:
      `Apex: plan in .apex/ledger/${ledger} is mid-run in subagent mode, so the orchestrator does not edit ${outside.join(', ')}. ` +
      'Dispatch the change to `apex:slice-builder` with a task brief (fix rounds included). Inside this repo the orchestrator only writes .apex/ and docs/apex/; files outside the repo are not covered. ' +
      'If the plan was abandoned or the user switched to inline, set `Execution Mode: inline` in the ledger first.',
  };
}

const PLAN_AUDIT_RE = /^\s*[-*]\s*\[([ xX])\]\s+Plan audit\b/i;

/** A `lean` plan is built inline and audited once: when every task is checked, its `Plan audit` line must end on SPEC_PASS. */
function leanFindings(name, lines) {
  const tasks = lines.filter((l) => TASK_LINE_RE.test(l));
  if (tasks.length === 0 || tasks.some((l) => l.match(TASK_LINE_RE)[1] === ' ')) return [];
  const audit = lines.find((l) => PLAN_AUDIT_RE.test(l));
  const where = `.apex/ledger/${name}`;
  const fix = 'Run `apex:spec-auditor` on the whole plan range and record it as `- [x] Plan audit (<base>..<head>) SPEC_PASS`.';
  if (!audit) return [`[LEDGER-005] ${where}: \`lean\` plan finished with no plan audit. ${fix}`];
  const verdicts = [...audit.matchAll(VERDICT_RE)];
  const lastAt = verdicts.length > 0 ? verdicts[verdicts.length - 1].index : -1;
  if ([...audit.matchAll(PENDING_MARKER_RE), ...inFlightNotes(audit)].some((m) => m.index > lastAt)) return [];
  const last = verdicts.length > 0 ? verdicts[verdicts.length - 1][1].toUpperCase() : undefined;
  if (!last) return [`[LEDGER-005] ${where}: \`lean\` plan audit has no verdict yet. ${fix}`];
  if (last === 'FAIL') return [`[LEDGER-002] ${where} Plan audit: latest verdict is SPEC_FAIL. Fix inline, commit, and re-audit the fix range on the same line.`];
  return [];
}

/** Inline plans run without `apex:spec-auditor`, so only subagent and lean ledgers are checked. */
export function ledgerFindings(cwd, fallback = 'subagent') {
  const findings = [];
  for (const { name, text } of recentLedgers(cwd)) {
    const mode = ledgerMode(text, fallback);
    if (mode === 'lean') {
      findings.push(...leanFindings(name, text.split(/\r?\n/)));
      continue;
    }
    if (mode !== 'subagent') continue;
    const lines = text.split(/\r?\n/);
    if (!lines.some((l) => TASK_LINE_RE.test(l)) && (RANGE_RE.test(text) || /\bSPEC_(?:PASS|FAIL)\b/.test(text))) {
      findings.push(`[LEDGER-004] .apex/ledger/${name}: records commits or verdicts but has no \`- [ ] Task N: ...\` checklist lines, so nothing in it can be checked. Rewrite each task as one checklist line.`);
      continue;
    }
    for (const line of lines) {
      const task = line.match(TASK_LINE_RE);
      if (!task) continue;
      const hasRange = RANGE_RE.test(line);
      const verdicts = [...line.matchAll(VERDICT_RE)];
      const last = verdicts.length > 0 ? verdicts[verdicts.length - 1][1].toUpperCase() : undefined;
      const lastVerdictAt = verdicts.length > 0 ? verdicts[verdicts.length - 1].index : -1;
      const pending = [...line.matchAll(PENDING_MARKER_RE), ...inFlightNotes(line)].some((m) => m.index > lastVerdictAt);
      const where = `.apex/ledger/${name} ${task[2].trim()}`;
      if (hasRange && pending) continue;
      if (hasRange && !last) findings.push(`[LEDGER-001] ${where}: committed but never audited. Run \`apex:spec-auditor\` on its commit range.`);
      else if (hasRange && last === 'FAIL') findings.push(`[LEDGER-002] ${where}: latest verdict is SPEC_FAIL. Send the fix commit back to \`apex:spec-auditor\` and record the new verdict.`);
      else if (!hasRange && last === 'PASS') findings.push(`[LEDGER-003] ${where}: SPEC_PASS with no commit range. Commit the task, record \`<base>..<head>\`, then audit that range.`);
    }
  }
  return findings;
}
