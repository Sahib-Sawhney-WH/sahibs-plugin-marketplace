# Contributing to the Microsoft Dataverse Plugin (`v2.2.0`)

Thank you for contributing! This guide covers repository structure, authoring rules, and required validation checks.

## Prerequisites

- **Node.js 20+** (for `scripts/validate-plugin.mjs`, `mcp/run-dataverse-mcp.mjs`, and `hooks/post-edit-guardrail.mjs`)
- **Python 3.10+** with `pytest` (`pip install pytest`; optional `pip install -r mcp/requirements.txt` inside `"${CLAUDE_PLUGIN_DATA}/.venv"` or `~/.dataverse-mcp-venv` for live Dataverse MCP usage)

## Authoring Standards

1. **`agentskills.io` Frontmatter & Budget**: Every `skills/<name>/SKILL.md` must declare `name: <name>` and a quoted `description` (<400 chars; total visible budget <4,500 chars across all skills).
2. **Verified Links & Subagents**: Every Markdown relative link (`[...](...)`) and backtick `references/...` path inside `skills/` must exist on disk and stay inside `skills/`. Every `agents/*.md` must include `Skill` in `tools:` (never `Agent` or `Task`), set a valid `effort:`, and use `${CLAUDE_PLUGIN_ROOT}` for script paths.
3. **Version Parity**: Keep `plugin.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, root `.claude-plugin/marketplace.json`, root `.cursor-plugin/marketplace.json`, `README.md`, `COMPATIBILITY.md`, `CONTRIBUTING.md`, `GEMINI.md`, `AGENTS.md`, and root `README.md` synchronized (`scripts/validate-plugin.mjs` enforces parity).

## Required Pre-PR Checks

Run from `plugins/dataverse/`:

```bash
node scripts/validate-plugin.mjs
node mcp/run-dataverse-mcp.mjs --self-test
python mcp/dataverse_server.py --self-test
python skills/dataverse-review-and-validate/scripts/validate_dataverse_code.py --self-test
python skills/dataverse-review-and-validate/scripts/validate_dataverse_xml.py --self-test
python -m pytest tests
```
