---
description: "Package an MCP server for distribution via uvx, npx, distroless Docker, .mcp.json, and MCP Registry server.json"
---

# `/mcp-forge:package` - Package & Publish MCP Server

Generate secret-free `.mcp.json` (`${ENV_VAR}` placeholders), official MCP Registry `server.json`, and `uvx`/`npx`/non-root Docker packaging using `skills/mcp-skills-prompts-and-resources/SKILL.md`, then validate with `validate_mcp_server.py`.
