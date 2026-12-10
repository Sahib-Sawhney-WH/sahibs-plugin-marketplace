#!/usr/bin/env node
/**
 * Cross-Agent Master Apex Plugin Validator (`scripts/validate-plugin.mjs`)
 * Verifies:
 *   1. Manifest parity across plugin.json, .claude-plugin/plugin.json, .cursor-plugin/plugin.json, gemini-extension.json
 *   2. Documentation version parity across README.md, COMPATIBILITY.md, CONTRIBUTING.md, GEMINI.md, and root README.md
 *   3. Every skill folder under skills/ has a valid SKILL.md with matching kebab-case `name` and clean YAML `description`
 *   4. Total visible skill description budget (< 4,500 chars)
 *   5. Support skill `apex-shared` hides itself in Claude/Copilot AND Codex (`agents/openai.yaml`)
 *   6. Every `commands/*.md`, `agents/*.md`, and `hooks/hooks.json` (SessionStart, PreToolUse, PostToolUse, Stop) is valid
 *   7. Every Markdown relative link AND backtick `references/...` / `scripts/...` path inside skills/ resolves on disk!
 */

import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const expectedName = basename(root); // "apex"
const skillsRoot = join(root, 'skills');
const marketplaceRoot = resolve(root, '..', '..');
const isMarketplaceSubplugin = existsSync(join(marketplaceRoot, '.claude-plugin', 'marketplace.json'));

let failures = 0;
function check(title, errors) {
  if (errors.length === 0) {
    console.log(`PASS  ${title}`);
    return;
  }
  failures += errors.length;
  console.log(`FAIL  ${title} (${errors.length})`);
  for (const err of errors) console.log(`      - ${err}`);
}

function parseFrontmatter(text) {
  const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  if (!m) return null;
  const map = {};
  let activeListKey = null;
  for (const line of m[1].split(/\r?\n/)) {
    const listMatch = line.match(/^\s*-\s+(.+)$/);
    if (listMatch && activeListKey) {
      let item = listMatch[1].trim();
      if ((item.startsWith('"') && item.endsWith('"')) || (item.startsWith("'") && item.endsWith("'"))) {
        item = item.slice(1, -1);
      }
      map[activeListKey].push(item);
      continue;
    }
    const idx = line.indexOf(':');
    if (idx > 0 && !line.startsWith(' ') && !line.startsWith('-')) {
      const key = line.slice(0, idx).trim();
      let val = line.slice(idx + 1).trim();
      if (!val) {
        map[key] = [];
        activeListKey = key;
      } else {
        activeListKey = null;
        if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
          val = val.slice(1, -1);
        }
        map[key] = val;
      }
    }
  }
  return map;
}

const manifestErrors = [];
const requiredFiles = [
  'plugin.json',
  'gemini-extension.json',
  '.claude-plugin/plugin.json',
  '.cursor-plugin/plugin.json',
  'AGENTS.md',
  'CLAUDE.md',
  'GEMINI.md',
  'rules/AGENTS.md',
  '.cursor/rules/apex-guidelines.mdc',
  '.github/copilot-instructions.md',
];

let canonicalVersion = null;
for (const rel of requiredFiles) {
  const full = join(root, rel);
  if (!existsSync(full)) {
    manifestErrors.push(`Missing required cross-agent file: ${rel}`);
  } else if (rel.endsWith('.json')) {
    try {
      const parsed = JSON.parse(readFileSync(full, 'utf8'));
      if (rel === 'plugin.json') canonicalVersion = parsed.version;
      if ((rel.endsWith('plugin.json') || rel === 'gemini-extension.json') && parsed.name !== expectedName) {
        manifestErrors.push(`${rel}: expected name "${expectedName}", got "${parsed.name}"`);
      }
      if (canonicalVersion && (rel.endsWith('plugin.json') || rel === 'gemini-extension.json') && parsed.version !== canonicalVersion) {
        manifestErrors.push(`${rel}: version "${parsed.version}" != "${canonicalVersion}"`);
      }
    } catch (e) {
      manifestErrors.push(`${rel}: invalid JSON (${e.message})`);
    }
  }
}

if (isMarketplaceSubplugin) {
  for (const mrel of ['.claude-plugin/marketplace.json', '.cursor-plugin/marketplace.json']) {
    const mfull = join(marketplaceRoot, mrel);
    if (existsSync(mfull)) {
      try {
        const mp = JSON.parse(readFileSync(mfull, 'utf8'));
        const entry = (mp.plugins || []).find((p) => p.name === expectedName);
        if (!entry) {
          manifestErrors.push(`../../${mrel}: missing "${expectedName}" plugin entry`);
        } else if (canonicalVersion && entry.version !== canonicalVersion) {
          manifestErrors.push(`../../${mrel}: "${expectedName}" version "${entry.version}" != "${canonicalVersion}"`);
        }
      } catch (e) {
        manifestErrors.push(`../../${mrel}: invalid JSON (${e.message})`);
      }
    }
  }
}

if (canonicalVersion) {
  const pluginDocPaths = [
    join(root, 'README.md'),
    join(root, 'COMPATIBILITY.md'),
    join(root, 'CONTRIBUTING.md'),
    join(root, 'GEMINI.md'),
    join(root, 'AGENTS.md'),
  ];
  const docPaths = [
    ...pluginDocPaths.slice(0, 4),
    ...(isMarketplaceSubplugin ? [join(marketplaceRoot, 'README.md')] : []),
  ];
  for (const dp of docPaths) {
    if (!existsSync(dp)) continue;
    const dtext = readFileSync(dp, 'utf8');
    if (!dtext.includes(`v${canonicalVersion}`)) {
      manifestErrors.push(`${dp}: does not mention current version v${canonicalVersion}`);
    }
  }
  const major = canonicalVersion.split('.')[0];
  const sameMajor = new RegExp(`\\bv${major}\\.\\d+\\.\\d+\\b`, 'g');
  for (const dp of pluginDocPaths) {
    if (!existsSync(dp)) continue;
    const stale = (readFileSync(dp, 'utf8').match(sameMajor) || []).filter((v) => v !== `v${canonicalVersion}`);
    if (stale.length > 0) {
      manifestErrors.push(`${dp}: contains stale version reference "${stale[0]}" (expected v${canonicalVersion})`);
    }
  }
}

const rulesSize = existsSync(join(root, 'rules/AGENTS.md')) ? statSync(join(root, 'rules/AGENTS.md')).size : 0;
if (rulesSize > 24000) {
  manifestErrors.push(`rules/AGENTS.md (${rulesSize} bytes) exceeds Antigravity 24,000-byte cap`);
}
check(`cross-agent manifests & rule files exist and match plugin "${expectedName}"`, manifestErrors);

// 2. Skills frontmatter & budget
const skillFolders = existsSync(skillsRoot)
  ? readdirSync(skillsRoot).filter((f) => statSync(join(skillsRoot, f)).isDirectory())
  : [];
const fmErrors = [];
const budgetErrors = [];
let totalDescChars = 0;

for (const folder of skillFolders) {
  const skillPath = join(skillsRoot, folder, 'SKILL.md');
  if (!existsSync(skillPath)) {
    fmErrors.push(`skills/${folder} is missing SKILL.md`);
    continue;
  }
  const content = readFileSync(skillPath, 'utf8');
  const rawFmMatch = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  const fm = parseFrontmatter(content);
  if (!fm || !rawFmMatch) {
    fmErrors.push(`skills/${folder}/SKILL.md has missing or malformed YAML frontmatter`);
    continue;
  }
  if (fm.name !== folder) {
    fmErrors.push(`skills/${folder}/SKILL.md: name "${fm.name}" != folder "${folder}"`);
  }
  const desc = fm.description || '';
  if (!desc) {
    fmErrors.push(`skills/${folder}/SKILL.md: missing description`);
  } else {
    const descLine = rawFmMatch[1].split(/\r?\n/).find((l) => l.startsWith('description:')) || '';
    const rawVal = descLine.slice('description:'.length).trim();
    if (!rawVal.startsWith('"') && !rawVal.startsWith("'") && desc.includes(': ')) {
      fmErrors.push(`skills/${folder}/SKILL.md: unquoted ": " inside description breaks strict YAML parsers`);
    }
    if (desc.length > 400) {
      budgetErrors.push(`skills/${folder}/SKILL.md: description is ${desc.length} chars (max 400)`);
    }
    if (folder !== 'apex-shared') {
      totalDescChars += desc.length;
    }
  }
  if (folder === 'apex-shared') {
    if (fm['disable-model-invocation'] !== 'true' || fm['user-invocable'] !== 'false') {
      fmErrors.push('skills/apex-shared/SKILL.md must set disable-model-invocation: true and user-invocable: false');
    }
    const openaiYaml = join(skillsRoot, folder, 'agents', 'openai.yaml');
    if (!existsSync(openaiYaml) || !readFileSync(openaiYaml, 'utf8').includes('allow_implicit_invocation: false')) {
      fmErrors.push('skills/apex-shared/agents/openai.yaml must set allow_implicit_invocation: false');
    }
  }
}
if (totalDescChars > 4500) {
  budgetErrors.push(`Total visible skill description length (${totalDescChars}) exceeds 4,500-char budget`);
}
check(`skills frontmatter valid across ${skillFolders.length} skills`, fmErrors);
check(`skill description budget (${totalDescChars} / 4500 chars; Codex cap is 8000)`, budgetErrors);

// 3. Commands, Agents & Hooks
const cmdAgentErrors = [];
const commandsDir = join(root, 'commands');
if (existsSync(commandsDir)) {
  for (const f of readdirSync(commandsDir).filter((x) => x.endsWith('.md'))) {
    const fm = parseFrontmatter(readFileSync(join(commandsDir, f), 'utf8'));
    if (!fm || !fm.description) {
      cmdAgentErrors.push(`commands/${f}: missing YAML frontmatter description`);
    }
  }
}
const VALID_EFFORTS = new Set(['low', 'medium', 'high', 'max']);
const agentsDir = join(root, 'agents');
if (existsSync(agentsDir)) {
  for (const f of readdirSync(agentsDir).filter((x) => x.endsWith('.md'))) {
    const fm = parseFrontmatter(readFileSync(join(agentsDir, f), 'utf8'));
    const expectedAgent = f.replace(/\.md$/, '');
    if (!fm || fm.name !== expectedAgent || !fm.description || !fm.tools) {
      cmdAgentErrors.push(`agents/${f}: must have YAML frontmatter name="${expectedAgent}", description, and tools`);
      continue;
    }
    const toolList = String(fm.tools).split(',').map((t) => t.trim());
    if (toolList.includes('Agent') || toolList.includes('Task')) {
      cmdAgentErrors.push(`agents/${f}: must NOT grant Agent/Task tool (enforces no nested subagents)`);
    }
    if (!toolList.includes('Skill')) {
      cmdAgentErrors.push(`agents/${f}: must grant Skill tool so subagents can load Apex skills on demand`);
    }
    if (!fm.effort || !VALID_EFFORTS.has(fm.effort)) {
      cmdAgentErrors.push(`agents/${f}: must specify valid effort (low|medium|high|max)`);
    }
    if (Array.isArray(fm.skills)) {
      const seenBare = new Set();
      for (const sref of fm.skills) {
        const bareSkill = sref.startsWith(`${expectedName}:`) ? sref.slice(expectedName.length + 1) : sref;
        if (!skillFolders.includes(bareSkill) || bareSkill === 'apex-shared') {
          cmdAgentErrors.push(`agents/${f}: invalid or non-preloadable skill reference "${sref}"`);
        }
        if (seenBare.has(bareSkill)) {
          cmdAgentErrors.push(`agents/${f}: duplicate skill preload "${sref}"`);
        }
        seenBare.add(bareSkill);
      }
    }
  }
}
check('commands/*.md and agents/*.md frontmatter valid', cmdAgentErrors);

const hookErrors = [];
const hooksJson = join(root, 'hooks', 'hooks.json');
if (!existsSync(hooksJson)) {
  hookErrors.push('hooks/hooks.json missing');
} else {
  try {
    const parsedHooks = JSON.parse(readFileSync(hooksJson, 'utf8'));
    for (const event of ['SessionStart', 'PreToolUse', 'PostToolUse', 'Stop']) {
      if (!parsedHooks.hooks || !Array.isArray(parsedHooks.hooks[event])) {
        hookErrors.push(`hooks/hooks.json: expected a ${event} array`);
      }
    }
    for (const script of ['session-bootstrap.mjs', 'pre-tool-guard.mjs', 'post-edit-lean-guard.mjs', 'stop-ledger-audit.mjs', 'core/host.mjs', 'core/checks.mjs', 'core/surgical.mjs', 'core/kube.mjs', 'core/tamper.mjs']) {
      if (!existsSync(join(root, 'hooks', script))) {
        hookErrors.push(`hooks/${script} missing`);
      }
    }
  } catch (e) {
    hookErrors.push(`hooks/hooks.json: invalid JSON (${e.message})`);
  }
}
check('hooks/hooks.json (SessionStart, PreToolUse, PostToolUse, Stop) & hook scripts valid', hookErrors);

// 4. Relative links & phantom `references/*.md` check
function walkMd(dir, out = []) {
  if (!existsSync(dir)) return out;
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) walkMd(full, out);
    else if (entry.endsWith('.md')) out.push(full);
  }
  return out;
}
const skillMdFiles = [];
walkMd(skillsRoot, skillMdFiles);
const linkErrors = [];
const linkRe = /\[[^\]]*\]\(([^)]+)\)/g;
const backtickRefRe = /`(references\/[a-zA-Z0-9._/-]+\.md)`/g;

for (const file of skillMdFiles) {
  const text = readFileSync(file, 'utf8');
  const prose = text.replace(/```[\s\S]*?```/g, '');
  let m;
  while ((m = linkRe.exec(prose)) !== null) {
    const rawTarget = m[1].trim().split('#')[0];
    if (!rawTarget || rawTarget.startsWith('http://') || rawTarget.startsWith('https://') || rawTarget.startsWith('mailto:') || rawTarget.startsWith('<')) {
      continue;
    }
    const resolved = resolve(dirname(file), rawTarget);
    if (!resolved.startsWith(skillsRoot)) {
      linkErrors.push(`${file}: link "${rawTarget}" escapes skills/ directory`);
    } else if (!existsSync(resolved)) {
      linkErrors.push(`${file}: broken link "${rawTarget}" -> ${resolved}`);
    }
  }
  while ((m = backtickRefRe.exec(prose)) !== null) {
    const resolved = resolve(dirname(file), m[1]);
    if (!existsSync(resolved)) {
      linkErrors.push(`${file}: phantom backtick reference "${m[1]}" does not exist on disk`);
    }
  }
}
check(`all relative & reference links resolve inside skills/ (${skillMdFiles.length} markdown files scanned)`, linkErrors);

// 5. Zero em-dash policy across plugin & root marketplace files
const EM_DASH = String.fromCharCode(0x2014);
const TEXT_EXTS = new Set(['.md', '.json', '.py', '.mjs', '.js', '.ts', '.yml', '.yaml', '.mdc']);
function walkTextFiles(dir, out = []) {
  if (!existsSync(dir)) return out;
  for (const entry of readdirSync(dir)) {
    if (entry === '.git' || entry === '__pycache__' || entry === 'node_modules' || entry === '.pytest_cache') continue;
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) walkTextFiles(full, out);
    else if (TEXT_EXTS.has(entry.slice(entry.lastIndexOf('.')).toLowerCase())) out.push(full);
  }
  return out;
}
const styleFiles = [
  ...walkTextFiles(root),
  ...(isMarketplaceSubplugin
    ? [
        join(marketplaceRoot, 'README.md'),
        join(marketplaceRoot, '.claude-plugin', 'marketplace.json'),
        join(marketplaceRoot, '.cursor-plugin', 'marketplace.json'),
      ].filter(existsSync)
    : []),
];
const emDashErrors = [];
for (const sf of styleFiles) {
  if (readFileSync(sf, 'utf8').includes(EM_DASH)) {
    emDashErrors.push(`${sf}: contains forbidden em dash (U+2014)`);
  }
}
check(`zero em dashes across ${styleFiles.length} plugin & marketplace files`, emDashErrors);

const portablePathErrors = [];
const bareScriptRe = /\b(?:python3?|node)\s+(?:skills|scripts)\//;
for (const mdFile of [
  ...skillMdFiles,
  ...(existsSync(commandsDir) ? walkMd(commandsDir) : []),
  ...(existsSync(agentsDir) ? walkMd(agentsDir) : []),
]) {
  if (bareScriptRe.test(readFileSync(mdFile, 'utf8'))) {
    portablePathErrors.push(`${mdFile}: contains non-portable relative script path (use \${CLAUDE_SKILL_DIR} or \${CLAUDE_PLUGIN_ROOT})`);
  }
}
check('portable ${CLAUDE_SKILL_DIR} / ${CLAUDE_PLUGIN_ROOT} script paths across skills, commands & agents', portablePathErrors);

const delegationErrors = [];
const bannedPhraseRe = new RegExp(['inline', 'contract'].join('\\s+'), 'i');
for (const pf of walkTextFiles(root)) {
  if (bannedPhraseRe.test(readFileSync(pf, 'utf8'))) {
    delegationErrors.push(`${pf}: contains retired legacy contract terminology (use "Short Contract")`);
  }
}
for (const relRef of [
  ['apex-execute-and-tdd', 'scripts', 'task_brief.py'],
  ['apex-execute-and-tdd', 'references', 'builder-house-rules.md'],
  ['apex-execute-and-tdd', 'references', 'auditor-house-rules.md'],
]) {
  if (!existsSync(join(skillsRoot, ...relRef))) {
    delegationErrors.push(`skills/${relRef.join('/')} missing`);
  }
}
const execSkillText = readFileSync(join(skillsRoot, 'apex-execute-and-tdd', 'SKILL.md'), 'utf8');
for (const token of ['subagent_type', 'apex:slice-builder', 'apex:spec-auditor', 'task_brief.py', 'builder-house-rules.md', 'auditor-house-rules.md']) {
  if (!execSkillText.includes(token)) {
    delegationErrors.push(`skills/apex-execute-and-tdd/SKILL.md: missing literal delegation token "${token}"`);
  }
}
const specPlanText = readFileSync(join(skillsRoot, 'apex-spec-and-plan', 'SKILL.md'), 'utf8');
const planCmdText = readFileSync(join(commandsDir, 'plan.md'), 'utf8');
if (!specPlanText.includes('loads `apex:execute`') || !planCmdText.includes('loads `apex:execute`')) {
  delegationErrors.push('plan handoff must state Option 1 loads `apex:execute` in SKILL.md and commands/plan.md');
}
check('binary delegation invariants, house rules, task_brief.py & zero legacy contract phrasing', delegationErrors);

process.exit(failures === 0 ? 0 : 1);
