# Contributing to the Dapr & Dapr Agents Plugin (`v3.4.2`)

Thank you for contributing! This guide covers local setup, repository layout, authoring rules, and validation checks.

## Prerequisites

- **Node.js 20+** (for `validate-plugin.mjs`, `post-edit-guardrail.mjs`, and the `dapr-diagrams` SVG/PNG engine)
- **Python 3.10+** with `pyyaml` and `pytest` (`pip install pyyaml pytest`)
- **Git**

## Local Development Setup

1. Fork and clone the marketplace repository:
   ```bash
   git clone https://github.com/YOUR-USERNAME/sahibs-plugin-marketplace.git
   cd sahibs-plugin-marketplace
   ```
2. Install locally in Claude Code (or via `npx skills add ./plugins/dapr` in other coding agents):
   ```bash
   /plugin marketplace add ./
   /plugin install dapr
   ```

## Plugin Directory Layout (`plugins/dapr/`)

```text
plugins/dapr/
├── .claude-plugin/plugin.json     # Claude Code plugin manifest
├── .cursor-plugin/plugin.json     # Cursor plugin manifest
├── .cursor/rules/                 # Cursor .mdc guardrails
├── .github/copilot-instructions.md# GitHub Copilot instructions
├── plugin.json                    # Antigravity / agent-plugins.org manifest
├── gemini-extension.json          # Gemini CLI extension manifest
├── AGENTS.md / CLAUDE.md / GEMINI.md
├── rules/AGENTS.md                # Core Dapr 1.19+ & dapr-agents 1.x rules (<24 KB)
├── skills/                        # 11 agentskills.io-compliant skills
│   ├── dapr-shared/               # Shared CRD schemas, version pins, component templates & error codes
│   ├── dapr-cli-and-local-dev/
│   ├── dapr-building-blocks/
│   ├── dapr-workflows/
│   ├── dapr-agents/
│   ├── dapr-solution-planner/     # Multi-cloud solution planner + scripts/plan_dapr_solution.py
│   ├── dapr-cloud-and-kubernetes/
│   ├── dapr-migrate/
│   ├── dapr-review-and-validate/  # Includes validate_dapr.py, validate_dapr_code.py & generate_resource.py
│   ├── dapr-mcp/
│   └── dapr-diagrams/             # Apache-2.0 docs.dapr.io SVG/PNG engine
├── commands/                      # 20 /dapr:* slash commands
├── agents/                        # 11 specialized subagents
├── hooks/                         # PostToolUse live YAML & AST code guardrail
├── scripts/                       # validate-plugin.mjs, check_upgrade_readiness.py, cloud auth checks & dependency-analyzer.py
└── tests/                         # Pytest test suite
```

## Authoring Standards

1. **100% Open Source Only**: Strictly target upstream CNCF Dapr (`v1.19+`) and `dapr-agents` (`v1.x`). Never add proprietary BUSL-1.1 `diagrid[...]` / `Diagrid.AI.*` wrappers or upsells.
2. **Self-Contained `skills/` Links**: Relative markdown links inside `skills/` must stay within `skills/` (using `../dapr-shared/...` for shared assets) so `npx skills add` works standalone.
3. **YAML Frontmatter & Description Budget**:
   - Every `skills/<name>/SKILL.md` requires `name: <name>` and a concise `description` (<350 chars; total visible budget <4,500 chars across all skills; avoid unquoted `: `).
   - Every `commands/<cmd>.md` requires `description:` frontmatter.
   - Every `agents/<agent>.md` requires `name:`, `description:`, `tools:` (including `Skill`, without `Agent` or `Task`), `model: inherit`, and `effort:` (`medium` or `high`) frontmatter, plus `${CLAUDE_PLUGIN_ROOT}` for plugin script/reference paths.
4. **Version Parity**: When bumping the plugin version, update `plugin.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, root `.claude-plugin/marketplace.json`, root `.cursor-plugin/marketplace.json`, `README.md`, `COMPATIBILITY.md`, `CONTRIBUTING.md`, `GEMINI.md`, `AGENTS.md`, and root `README.md` together (`validate-plugin.mjs` enforces exact version parity).

## Required Pre-PR Checks

Run all checks from `plugins/dapr/` before opening a pull request:

```bash
node scripts/validate-plugin.mjs
python skills/dapr-review-and-validate/scripts/validate_dapr.py --self-test
python skills/dapr-review-and-validate/scripts/validate_dapr_code.py --self-test
python skills/dapr-solution-planner/scripts/plan_dapr_solution.py --self-test
python scripts/check_upgrade_readiness.py --self-test
python scripts/dependency-analyzer.py --self-test
python -m pytest tests
```

## License

By contributing, you agree that your contributions are licensed under the MIT License.
