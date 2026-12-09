/**
 * Local-cluster detection for the kubectl/oc/helm Hard Gate (`hooks/core/kube.mjs`)
 * ================================================================================
 * A cluster write is local when the context it targets points at a loopback API server
 * (127.0.0.0/8, localhost, ::1), which is how Lima, k3d, kind, OrbStack and Docker Desktop
 * expose their clusters, or when `.apex/models.json` `localKube` lists its context name or
 * kubeconfig path. Anything that cannot be resolved (a missing file, a shell variable other
 * than $HOME, an unknown context) is treated as remote so the gate still asks.
 */

import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { delimiter, resolve, sep } from 'node:path';

const unquote = (s) => String(s || '').trim().replace(/^["']|["']$/g, '');

/** Expand ~ and $HOME; return '' when another variable is left, so the caller can treat it as unknown. */
export function expandPath(p, cwd) {
  const home = homedir();
  const raw = unquote(p)
    .replace(/^~(?=[\\/]|$)/, home)
    .replace(/\$\{HOME\}|\$HOME\b/g, home);
  if (!raw || /\$|%[A-Za-z_]+%/.test(raw)) return '';
  return resolve(cwd || process.cwd(), raw);
}

/** Track `export KUBECONFIG=...` / `unset KUBECONFIG` across the segments of one shell command. */
export function kubeconfigAfter(segment, current) {
  const exported = segment.match(/^\s*export\s+KUBECONFIG=("[^"]*"|'[^']*'|\S+)\s*$/);
  if (exported) return unquote(exported[1]);
  if (/^\s*unset\s+(?:-v\s+)?KUBECONFIG\s*$/.test(segment)) return '';
  return current;
}

function flagValue(words, names) {
  for (let i = 0; i < words.length; i += 1) {
    for (const n of names) {
      if (words[i] === n && i + 1 < words.length) return unquote(words[i + 1]);
      if (words[i].startsWith(`${n}=`)) return unquote(words[i].slice(n.length + 1));
    }
  }
  return null;
}

/** Minimal kubeconfig reader: clusters (name -> server), contexts (name -> cluster), current-context. */
function parseKubeconfig(text) {
  const out = { clusters: {}, contexts: {}, current: '' };
  try {
    const j = JSON.parse(text);
    for (const c of j.clusters || []) out.clusters[c.name] = c.cluster?.server || '';
    for (const c of j.contexts || []) out.contexts[c.name] = c.context?.cluster || '';
    out.current = j['current-context'] || '';
    return out;
  } catch {
    // YAML: fall through to the line reader.
  }
  let section = '';
  let item = null;
  let itemIndent = -1;
  const flush = () => {
    if (!item || !item.name) return;
    if (section === 'clusters') out.clusters[item.name] = item.server || '';
    if (section === 'contexts') out.contexts[item.name] = item.cluster || '';
  };
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim() || line.trim().startsWith('#')) continue;
    const top = line.match(/^([A-Za-z-]+):\s*(.*)$/);
    if (top) {
      flush();
      item = null;
      section = top[1];
      itemIndent = -1;
      if (section === 'current-context') out.current = unquote(top[2]);
      continue;
    }
    if (section !== 'clusters' && section !== 'contexts') continue;
    const m = line.match(/^(\s*)(-\s+)?([A-Za-z-]+):\s*(.*)$/);
    if (!m) continue;
    if (m[2] && (itemIndent < 0 || m[1].length <= itemIndent)) {
      flush();
      item = {};
      itemIndent = m[1].length;
    }
    if (!item) continue;
    const value = unquote(m[4]);
    if (value) item[m[3]] = value;
  }
  flush();
  return out;
}

function isLoopbackServer(server) {
  try {
    const host = new URL(server).hostname.replace(/^\[|\]$/g, '').toLowerCase();
    return host === 'localhost' || host === '::1' || /^127(?:\.\d{1,3}){3}$/.test(host);
  } catch {
    return false;
  }
}

/**
 * True when a kubectl/oc/helm call targets a local cluster.
 * `words` are the call's words (env prefixes removed); `inlineKubeconfig` is a `KUBECONFIG=` prefix on
 * the call itself, `exported` the value set earlier in the same command (null when untouched).
 */
export function targetsLocalCluster({ words, program, inlineKubeconfig, exported, cwd, localKube = [] }) {
  const flag = flagValue(words, ['--kubeconfig']);
  const raw = flag ?? inlineKubeconfig ?? exported ?? process.env.KUBECONFIG ?? '';
  const files = (raw ? raw.split(delimiter) : ['~/.kube/config']).filter(Boolean).map((f) => expandPath(f, cwd));
  const context = flagValue(words, program === 'helm' ? ['--kube-context'] : ['--context']);

  const entries = localKube.filter((e) => typeof e === 'string' && e.trim());
  const localPaths = entries.filter((e) => /[\\/]|^~/.test(e)).map((e) => expandPath(e, cwd)).filter(Boolean);
  const localNames = new Set(entries.filter((e) => !/[\\/]|^~/.test(e)));
  if (localPaths.length > 0 && files.every((f) => f && localPaths.some((p) => f === p || f.startsWith(`${p.replace(/[\\/]+$/, '')}${sep}`)))) return true;
  if (context && localNames.has(context)) return true;

  if (files.some((f) => !f)) return false;
  const merged = { clusters: {}, contexts: {}, current: '' };
  for (const f of files) {
    if (!existsSync(f)) continue;
    let cfg;
    try {
      cfg = parseKubeconfig(readFileSync(f, 'utf8'));
    } catch {
      return false;
    }
    for (const [k, v] of Object.entries(cfg.clusters)) if (!(k in merged.clusters)) merged.clusters[k] = v;
    for (const [k, v] of Object.entries(cfg.contexts)) if (!(k in merged.contexts)) merged.contexts[k] = v;
    if (!merged.current) merged.current = cfg.current;
  }
  const ctx = context || merged.current;
  if (ctx && localNames.has(ctx)) return true;
  const server = flagValue(words, ['--server', '-s']) || merged.clusters[flagValue(words, ['--cluster']) || merged.contexts[ctx]];
  return Boolean(server) && isLoopbackServer(server);
}
