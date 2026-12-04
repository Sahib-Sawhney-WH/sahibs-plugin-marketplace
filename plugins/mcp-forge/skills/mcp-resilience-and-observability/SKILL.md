---
name: mcp-resilience-and-observability
description: "Add async connection pooling, per-tenant token-bucket rate limits, READ_ONLY safety switches, SDK v2 MCPServerError / isError handling, stderr structured JSON logging, and OpenTelemetry gen_ai.tool.* spans."
---

# MCP Server Resilience, Rate Limiting, Async Hygiene & Observability

Keep MCP servers responsive under slow upstream APIs or runaway agent loops and observable in production without polluting `stdio`.

## Reference
- **Per-tenant token-bucket rate limiter & concurrency quotas**: [polyglot-blueprints-testing-and-ratelimits.md](../mcp-conformance-and-fuzzing/references/polyglot-blueprints-testing-and-ratelimits.md)

---

## 1. Shared `httpx.AsyncClient` Lifespan, `READ_ONLY` Gate & `MCPServerError` (`MCP-TOOL-001/002`)

Never instantiate a new HTTP client per tool call or call synchronous `requests.get(...)` inside `async def` tools (`MCP-TOOL-002`). In official Python `mcp` SDK v2 (`from mcp.server import Context, MCPServer, MCPServerError`), raise `MCPServerError` (or return `CallToolResult(..., isError=True)`) to signal a protocol-level tool error (`ctx.mcp_server` accesses the owning server instance on `Context`):

```python
from contextlib import asynccontextmanager
import os
import httpx
from mcp.server import Context, MCPServer, MCPServerError
from mcp.types import ToolAnnotations


@asynccontextmanager
async def app_lifespan(_server: MCPServer):
    limits = httpx.Limits(max_keepalive_connections=20, max_connections=50)
    timeout = httpx.Timeout(connect=3.0, read=15.0, write=10.0, pool=5.0)
    async with httpx.AsyncClient(limits=limits, timeout=timeout, follow_redirects=False) as client:
        yield {"http": client, "read_only": os.getenv("MCP_READ_ONLY", "false").lower() == "true"}


mcp = MCPServer("resilient-mcp", lifespan=app_lifespan)


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=True,
    )
)
async def cancel_order(order_id: str, ctx: Context) -> dict:
    """Cancel an unshipped order when MCP_READ_ONLY is false."""
    _ = ctx.mcp_server
    state = ctx.request_context.lifespan_context
    if state["read_only"]:
        raise MCPServerError("READ_ONLY_MODE: Mutations are disabled because MCP_READ_ONLY=true.")
    resp = await state["http"].post(f"https://orders.internal/v1/orders/{order_id}/cancel")
    resp.raise_for_status()
    return resp.json()
```

## 2. Per-Tenant Rate Limiting & OpenTelemetry `gen_ai.tool.*` Instrumentation

- Apply a per-tenant token bucket + `asyncio.Semaphore` concurrency cap (see [polyglot-blueprints-testing-and-ratelimits.md](../mcp-conformance-and-fuzzing/references/polyglot-blueprints-testing-and-ratelimits.md)) keyed by verified OAuth `sub` or session, using `2026-07-28` `Mcp-Method` / `Mcp-Name` headers at HTTP gateways when available.
- Emit `SpanKind.INTERNAL` spans around tool handlers with `gen_ai.operation.name = "execute_tool"` and `gen_ai.tool.name = tool_name`, exporting via OTLP gRPC while keeping any fallback logs strictly on `sys.stderr`.
