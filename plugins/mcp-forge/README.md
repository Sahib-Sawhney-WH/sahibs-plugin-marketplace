# MCP Forge - Production MCP Server, Security & Conformance Plugin (`v1.1.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Production Model Context Protocol (`MCP 2026-07-28` Stateless Core & `2025-11-25` Streamable HTTP / `stdio`), Python SDK v2 (`MCPServer`), OAuth 2.1 Security, Token-Budget Optimization & Live Conformance Probing** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Pairs **8 deep engineering skills** (including `2024-11-05` -> `2026-07-28` version matrices and C#/Go/TS/Python blueprints) with a **live `stdio` + Streamable HTTP (`--url`) conformance & token-budget probe (`probe_mcp_server.py`)** and **real-time `PostToolUse` security guardrails (`validate_mcp_server.py`)** that catch `stdout` frame corruption, retired `mcp.server.fastmcp` SDK v1 imports (`MCP-SDK-001`), deprecated SSE endpoints, `0.0.0.0` / wildcard-CORS exposure, variable-mediated confused-deputy token passthrough, command/code/path injection, blocking async I/O, and `.mcp.json` credential leaks.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install mcp-forge@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/mcp-forge
```

---

## What's Inside (`v1.1.0`)

- **8 Modular Skills**: `mcp-server-transports`, `mcp-tool-design-and-token-budgets`, `mcp-auth-and-security`, `mcp-skills-prompts-and-resources`, `mcp-resilience-and-observability`, `mcp-conformance-and-fuzzing`, `mcp-review-and-validate`, and `mcp-forge-shared` (with `version-matrix-and-forbidden-apis.md` and `polyglot-blueprints-testing-and-ratelimits.md`).
- **10 Actionable Slash Commands**: `/mcp-forge:init`, `/mcp-forge:tool`, `/mcp-forge:auth`, `/mcp-forge:probe`, `/mcp-forge:audit`, `/mcp-forge:skills`, `/mcp-forge:budget`, `/mcp-forge:migrate-sse`, `/mcp-forge:package`, `/mcp-forge:resilience`.
- **5 Specialized Subagents**: `mcp-protocol-architect`, `mcp-security-auditor`, `mcp-token-economist`, `mcp-conformance-runner`, `mcp-skills-packager`.
- **Verification**:
  ```bash
  node scripts/validate-plugin.mjs
  python skills/mcp-review-and-validate/scripts/validate_mcp_server.py --self-test
  python skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py --self-test
  python -m pytest tests
  ```
