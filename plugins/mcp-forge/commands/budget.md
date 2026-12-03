---
description: "Audit and shrink bloated MCP tool schemas (<4,000 total tokens) using meta-tool discovery and skill:// resources"
---

# `/mcp-forge:budget` - Optimize MCP Context-Window Token Budget

Measure per-tool token overhead via `probe_mcp_server.py`, consolidate overlapping tools, trim verbose parameter descriptions, and offload reference catalogs into `resources/read` (`skill://` / `docs://`).
