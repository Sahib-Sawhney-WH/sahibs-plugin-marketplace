---
name: mcp-resilience-and-observability
description: "Add async connection pooling, per-tool timeouts, READ_ONLY safety switches, protocol-level ToolError / isError handling, stderr structured JSON logging, and OpenTelemetry gen_ai.tool.* spans to MCP servers."
---

# MCP Server Resilience, Async Hygiene & Observability

Keep MCP servers responsive under slow upstream APIs and observable in production without polluting `stdio`.

---

## 1. Shared `httpx.AsyncClient` Lifespan, `READ_ONLY` Gate & `ToolError` (`MCP-TOOL-001/002`)

Never instantiate a new HTTP client per tool call or call synchronous `requests.get(...)` inside `async def` tools. Note that returning a plain Python `dict` from `@mcp.tool` sets `isError=False`; raise `ToolError` (or return `CallToolResult(..., isError=True)`) to signal a protocol-level tool error:

```python
from contextlib import asynccontextmanager
import os
import httpx
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations


@asynccontextmanager
async def app_lifespan(_server: FastMCP):
    limits = httpx.Limits(max_keepalive_connections=20, max_connections=50)
    timeout = httpx.Timeout(connect=3.0, read=15.0, write=10.0, pool=5.0)
    async with httpx.AsyncClient(limits=limits, timeout=timeout) as client:
        yield {"http": client, "read_only": os.getenv("MCP_READ_ONLY", "false").lower() == "true"}


mcp = FastMCP("resilient-mcp", lifespan=app_lifespan)


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=True,
    )
)
async def cancel_order(order_id: str, ctx: Context) -> dict:
    """Cancel an unshipped order when MCP_READ_ONLY is false."""
    state = ctx.request_context.lifespan_context
    if state["read_only"]:
        raise ToolError("READ_ONLY_MODE: Mutations are disabled because MCP_READ_ONLY=true.")
    resp = await state["http"].post(f"https://orders.internal/v1/orders/{order_id}/cancel")
    resp.raise_for_status()
    return resp.json()
```

## 2. OpenTelemetry `gen_ai.tool.*` Instrumentation

Emit `SpanKind.INTERNAL` spans around tool handlers with `gen_ai.operation.name = "execute_tool"` and `gen_ai.tool.name = tool_name`, exporting via OTLP gRPC while keeping any fallback logs strictly on `sys.stderr`.
