#!/usr/bin/env node
/**
 * Real-Time GraphQL Bridge PostToolUse Guardrail (`hooks/post-edit-guardrail.mjs` v1.1.0)
 */

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const pluginRoot = process.env.CLAUDE_PLUGIN_ROOT || resolve(dirname(fileURLToPath(import.meta.url)), '..');
const gqlValidator = join(pluginRoot, 'skills', 'graphql-review-and-validate', 'scripts', 'validate_graphql_bff.py');

let rawStdin = '';
try {
  rawStdin = readFileSync(0, 'utf8');
} catch {
  process.exit(0);
}
if (!rawStdin.trim()) process.exit(0);

let event;
try {
  event = JSON.parse(rawStdin);
} catch {
  process.exit(0);
}

const toolInput = event?.tool_input || {};
const filePath = toolInput.file_path || toolInput.path || '';
if (!filePath || !existsSync(filePath)) process.exit(0);

try {
  if (statSync(filePath).size > 2 * 1024 * 1024) process.exit(0);
} catch {
  process.exit(0);
}

const ext = extname(filePath).toLowerCase();
if (!['.graphql', '.gql', '.py', '.ts', '.tsx', '.js', '.cs', '.go'].includes(ext)) process.exit(0);

if (!['.graphql', '.gql'].includes(ext)) {
  let content = '';
  try {
    content = readFileSync(filePath, 'utf8');
  } catch {
    process.exit(0);
  }
  const looksLikeGql =
    content.includes('strawberry') ||
    content.includes('DataLoader') ||
    content.includes('dataloader') ||
    content.includes('ApolloServer') ||
    content.includes('@apollo/server') ||
    content.includes('createYoga') ||
    content.includes('graphql-yoga') ||
    content.includes('@pothos/core') ||
    content.includes('SchemaBuilder') ||
    content.includes('ResolveField') ||
    content.includes('FieldResolver') ||
    content.includes('AddGraphQLServer') ||
    content.includes('AddFusionGatewayServer') ||
    content.includes('HotChocolate') ||
    content.includes('GraphQLRouter') ||
    content.includes('gqlgen') ||
    content.includes('dataloadgen') ||
    /\bresolvers\b[\s\S]{0,80}=\s*\{/.test(content);
  if (!looksLikeGql) process.exit(0);
}

const pyCommands = process.platform === 'win32' ? ['python', 'python3'] : ['python3', 'python'];
let report = null;
for (const pyCmd of pyCommands) {
  const res = spawnSync(pyCmd, [gqlValidator, filePath, '--json'], {
    encoding: 'utf8',
    timeout: 4500,
  });
  if (!res.error && res.stdout) {
    try {
      report = JSON.parse(res.stdout);
      break;
    } catch {
      report = null;
    }
  }
}

const findings = (report?.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'WARNING');
if (findings.length === 0) process.exit(0);

const summaryLines = findings.slice(0, 6).map(
  (f) => `- [${f.code}] (${f.severity}) ${f.location}: ${f.message} -> Fix: ${f.fix}`,
);
process.stdout.write(
  JSON.stringify({
    hookSpecificOutput: {
      hookEventName: 'PostToolUse',
      additionalContext: `GraphQL Bridge Guardrail detected ${findings.length} issue(s) in ${basename(filePath)}:\n${summaryLines.join('\n')}`,
    },
  }),
);
