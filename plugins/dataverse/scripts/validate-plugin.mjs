#!/usr/bin/env node
/**
 * Cross-Agent Master Dataverse Plugin Validator (v2.2.0)
 * Verifies:
 *   1. Manifest parity across plugin.json, .claude-plugin/plugin.json, .cursor-plugin/plugin.json, gemini-extension.json, .mcp.json
 *   2. Documentation version parity (zero stale v0.1.0 / v1.x strings across READMEs, COMPATIBILITY.md, CONTRIBUTING.md, GEMINI.md, AGENTS.md)
 *   3. Every skill folder under skills/ has a valid SKILL.md with matching kebab-case `name` and clean YAML `description`
 *   4. Total visible skill description budget (< 4,500 chars)
 *   5. Support skill `dataverse-shared` hides itself in Claude/Copilot AND Codex (`agents/openai.yaml`)
 *   6. Every `commands/*.md`, `agents/*.md` (requiring `Skill`, valid `effort:`, and no `Agent`/`Task`), and `hooks/hooks.json` is valid
 *   7. Every Markdown relative link (`[...](...)`) AND backtick `references/...` mention inside skills/ resolves on disk!
 */

import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const expectedName = basename(root); // "dataverse"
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
  for (const line of m[1].split(/\r?\n/)) {
    const idx = line.indexOf(':');
    if (idx > 0 && !line.startsWith(' ') && !line.startsWith('-')) {
      const key = line.slice(0, idx).trim();
      let val = line.slice(idx + 1).trim();
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
        val = val.slice(1, -1);
      }
      map[key] = val;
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
  '.mcp.json',
  'AGENTS.md',
  'CLAUDE.md',
  'GEMINI.md',
  'rules/AGENTS.md',
  '.cursor/rules/dataverse-guidelines.mdc',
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
  const docPaths = [
    join(root, 'README.md'),
    join(root, 'COMPATIBILITY.md'),
    join(root, 'CONTRIBUTING.md'),
    join(root, 'GEMINI.md'),
    join(root, 'AGENTS.md'),
    ...(isMarketplaceSubplugin ? [join(marketplaceRoot, 'README.md')] : []),
  ];
  for (const dp of docPaths) {
    if (!existsSync(dp)) continue;
    const dtext = readFileSync(dp, 'utf8');
    if (!dtext.includes(`v${canonicalVersion}`)) {
      manifestErrors.push(`${dp}: does not mention current version v${canonicalVersion}`);
    }
    if (dtext.includes('v0.1.0') && canonicalVersion !== '0.1.0') {
      manifestErrors.push(`${dp}: contains stale version string "v0.1.0"`);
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
    if (folder !== 'dataverse-shared') {
      totalDescChars += desc.length;
    }
  }
  if (folder === 'dataverse-shared') {
    if (fm['disable-model-invocation'] !== 'true' || fm['user-invocable'] !== 'false') {
      fmErrors.push('skills/dataverse-shared/SKILL.md must set disable-model-invocation: true and user-invocable: false');
    }
    const openaiYaml = join(skillsRoot, folder, 'agents', 'openai.yaml');
    if (!existsSync(openaiYaml) || !readFileSync(openaiYaml, 'utf8').includes('allow_implicit_invocation: false')) {
      fmErrors.push('skills/dataverse-shared/agents/openai.yaml must set allow_implicit_invocation: false');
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
const VALID_EFFORTS = new Set(['low', 'medium', 'high', 'max']);
const brokenRelativeSkillPathRe = /(?<![/$A-Za-z0-9_-])skills\/[a-z0-9-]+\//;

const commandsDir = join(root, 'commands');
if (existsSync(commandsDir)) {
  for (const f of readdirSync(commandsDir).filter((x) => x.endsWith('.md'))) {
    const rawCmd = readFileSync(join(commandsDir, f), 'utf8');
    const fm = parseFrontmatter(rawCmd);
    if (!fm || !fm.description) {
      cmdAgentErrors.push(`commands/${f}: missing YAML frontmatter description`);
    }
    if (brokenRelativeSkillPathRe.test(rawCmd)) {
      cmdAgentErrors.push(`commands/${f}: contains non-portable relative "skills/<name>/..." path (load skill by name or prefix with \${CLAUDE_PLUGIN_ROOT})`);
    }
  }
}
const agentsDir = join(root, 'agents');
if (existsSync(agentsDir)) {
  for (const f of readdirSync(agentsDir).filter((x) => x.endsWith('.md'))) {
    const rawAgent = readFileSync(join(agentsDir, f), 'utf8');
    const fm = parseFrontmatter(rawAgent);
    const expectedAgent = f.replace(/\.md$/, '');
    if (!fm || fm.name !== expectedAgent || !fm.description || !fm.tools) {
      cmdAgentErrors.push(`agents/${f}: must have YAML frontmatter name="${expectedAgent}", description, and tools`);
      continue;
    }
    const toolsList = fm.tools.split(',').map((t) => t.trim()).filter(Boolean);
    if (!toolsList.includes('Skill')) {
      cmdAgentErrors.push(`agents/${f}: tools frontmatter must include "Skill"`);
    }
    if (toolsList.includes('Agent') || toolsList.includes('Task')) {
      cmdAgentErrors.push(`agents/${f}: subagent tools must not include "Agent" or "Task"`);
    }
    if (!fm.effort || !VALID_EFFORTS.has(fm.effort)) {
      cmdAgentErrors.push(`agents/${f}: missing or invalid effort "${fm.effort || ''}" (expected low|medium|high|max)`);
    }
    if (brokenRelativeSkillPathRe.test(rawAgent)) {
      cmdAgentErrors.push(`agents/${f}: contains broken relative "skills/<name>/..." path (load via Skill tool or \${CLAUDE_PLUGIN_ROOT})`);
    }
  }
}
check('commands/*.md and agents/*.md frontmatter, Skill tool, effort & paths valid', cmdAgentErrors);

const hookErrors = [];
const hooksJson = join(root, 'hooks', 'hooks.json');
if (!existsSync(hooksJson)) {
  hookErrors.push('hooks/hooks.json missing');
} else {
  try {
    const parsedHooks = JSON.parse(readFileSync(hooksJson, 'utf8'));
    if (!parsedHooks.hooks || !Array.isArray(parsedHooks.hooks.PostToolUse)) {
      hookErrors.push('hooks/hooks.json: expected PostToolUse array');
    }
    if (!existsSync(join(root, 'hooks', 'post-edit-guardrail.mjs'))) {
      hookErrors.push('hooks/post-edit-guardrail.mjs missing');
    }
  } catch (e) {
    hookErrors.push(`hooks/hooks.json: invalid JSON (${e.message})`);
  }
}
check('hooks/hooks.json & post-edit-guardrail.mjs valid', hookErrors);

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

const skillMdFiles = walkMd(skillsRoot);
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
const styleFiles = walkTextFiles(root);
const emDashErrors = [];
for (const sf of styleFiles) {
  if (readFileSync(sf, 'utf8').includes(EM_DASH)) {
    emDashErrors.push(`${sf}: contains forbidden em dash (U+2014)`);
  }
}
check(`zero em dashes across ${styleFiles.length} plugin files`, emDashErrors);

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

process.exit(failures === 0 ? 0 : 1);
