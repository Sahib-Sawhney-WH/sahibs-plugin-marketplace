---
description: "Migrate a legacy 2024-11-05 SSE (/sse + /messages) MCP server to stateless 2025-06-18+ Streamable HTTP (/mcp)"
---

# `/mcp-forge:migrate-sse` - Migrate Legacy SSE to Streamable HTTP

Upgrade deprecated `SseServerTransport` / dual `/sse` + `/messages` endpoints to single-endpoint Streamable HTTP (`/mcp`) using `skills/mcp-server-transports/SKILL.md`, enabling stateless horizontal scaling behind standard load balancers.
