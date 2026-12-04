---
name: mcp-skills-prompts-and-resources
description: "Package Agent Skills (agentskills.io) alongside MCP servers using prompts/list slash workflows, progressive-disclosure skill:// resources, .mcp.json, and MCP Registry server.json manifests."
---

# Packaging Agent Skills, Prompts & Resources Over MCP

Tools alone tell an agent *what* endpoints exist, while **Agent Skills (`SKILL.md`), MCP Prompts, and MCP Resources** teach the agent *how and in what sequence* to combine those tools safely without bloating `tools/list`. Under MCP `2026-07-28`, `tools/list`, `resources/list`, and `prompts/list` are also deterministically cacheable across stateless HTTP edges, and interactive UI/background capabilities use the formal **Extensions Framework** (MCP Apps & Tasks).

---

## 1. Three-Layer Hybrid Architecture (Skills + Prompts + Tools)

| Layer | Mechanism | Token Cost | Best Used For |
| :--- | :--- | :--- | :--- |
| **Tools (`tools/list`)** | `@mcp.tool()` | Paid on **every turn** | 5-15 high-leverage actions with strict Pydantic/Zod input schemas |
| **Resources (`resources/read`)** | `@mcp.resource("skill://{topic}")` | **Zero** until read on demand | Domain query syntax, schema catalogs, runbooks, and `SKILL.md` playbooks |
| **Prompts (`prompts/list`)** | `@mcp.prompt()` | **Zero** until user invokes `/mcp:<server>:<prompt>` | Guided multi-step workflows (e.g., `incident-triage`, `schema-migration`) |

## 2. Serving Progressive-Disclosure Skills Directly From an MCP Server (`mcp` SDK v2)

Expose your bundled `skills/*/SKILL.md` files as `skill://{name}` MCP resources using official `mcp` SDK v2 `from mcp.server import MCPServer` (or standalone `from fastmcp import FastMCP`) so **any** MCP client can pull domain workflows on demand:

```python
from pathlib import Path
from mcp.server import MCPServer

mcp = MCPServer("platform-mcp")
SKILLS_DIR = Path(__file__).resolve().parent / "skills"


@mcp.resource("skill://catalog")
def list_bundled_skills() -> str:
    """Index of domain playbooks available via skill://{name}."""
    entries = sorted(p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md"))
    return "\n".join(f"- skill://{name}" for name in entries)


@mcp.resource("skill://{skill_name}")
def read_bundled_skill(skill_name: str) -> str:
    """Read a specific domain playbook on demand."""
    clean = "".join(ch for ch in skill_name if ch.isalnum() or ch == "-")
    target = (SKILLS_DIR / clean / "SKILL.md").resolve()
    if not target.is_relative_to(SKILLS_DIR.resolve()) or not target.is_file():
        raise ValueError(f"Unknown skill: {skill_name}")
    return target.read_text(encoding="utf-8")
```

## 3. Secret-Free `.mcp.json` & Official MCP Registry `server.json`

Always use `${ENV_VAR}` placeholders in `.mcp.json` (`MCP-CFG-001`):

```json
{
  "mcpServers": {
    "orders": {
      "command": "uvx",
      "args": ["orders-mcp-server"],
      "env": {
        "ORDERS_API_URL": "${ORDERS_API_URL}",
        "ORDERS_READ_ONLY": "true"
      }
    }
  }
}
```

Publishable **Official MCP Registry `server.json`** (`isSecret: true`, never commit default secret values):

```json
{
  "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
  "name": "io.github.example/orders-mcp",
  "description": "Order fulfillment and read-only audit MCP server.",
  "version": "1.1.0",
  "packages": [
    {
      "registryType": "pypi",
      "identifier": "orders-mcp-server",
      "version": "1.1.0",
      "transport": { "type": "stdio" },
      "environmentVariables": [
        { "name": "ORDERS_API_URL", "description": "Orders API base URL", "isRequired": true, "isSecret": false },
        { "name": "ORDERS_API_TOKEN", "description": "Orders bearer token", "isRequired": true, "isSecret": true }
      ]
    }
  ]
}
```
