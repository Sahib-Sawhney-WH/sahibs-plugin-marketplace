---
description: "Add async HTTP connection pooling, per-tool timeouts, READ_ONLY mode, stderr JSON logs, and OpenTelemetry spans to an MCP server"
---

# `/mcp-forge:resilience` - MCP Async Pooling, Timeouts & Telemetry

Harden MCP runtime reliability using `skills/mcp-resilience-and-observability/SKILL.md` with lifespan-scoped `httpx.AsyncClient` pools, bounded timeouts, `MCP_READ_ONLY=true` mutation gates, and `gen_ai.tool.*` OpenTelemetry spans.
