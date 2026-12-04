---
name: mcp-server-transports
description: "Scaffold MCP 2026-07-28 stateless core and 2025-11-25 compatible servers over stdio and single-endpoint Streamable HTTP (/mcp) across Python (MCPServer / FastMCP), TypeScript, C#, and Go, and migrate legacy SSE servers."
---

# MCP Server Transports (`stdio` & Streamable HTTP `2026-07-28` / `2025-11-25`)

Build standards-compliant MCP servers across Python, TypeScript, C#, and Go supporting **both** the **MCP `2026-07-28` stateless protocol core** (`MCP-Protocol-Version: 2026-07-28`, `_meta["io.modelcontextprotocol/protocolVersion"]`, `Mcp-Method` / `Mcp-Name`, cacheable `*/list`, `server/discover`, and Extensions Framework) and **`2025-11-25` stateful `initialize` handshakes** without `stdout` frame corruption, DNS-rebinding exposure, or deprecated SSE sticky-session traps.

## References
- **Protocol matrix & `MCP-PROTO-*` / `MCP-SDK-001` rules**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)
- **Spec timeline (`2024-11-05` -> `2026-07-28`) & SDK v2 forbidden APIs**: [version-matrix-and-forbidden-apis.md](../mcp-forge-shared/references/version-matrix-and-forbidden-apis.md)
- **Production C# (`[McpServerToolType]`) & Go server blueprints**: [polyglot-blueprints-testing-and-ratelimits.md](../mcp-conformance-and-fuzzing/references/polyglot-blueprints-testing-and-ratelimits.md)

---

## 1. Python Official `mcp` SDK v2 (`MCPServer`) - Dual `stdio` & Stateless Streamable HTTP

> **Python `mcp` SDK v2 Breaking Change (`MCP-SDK-001`)**: Official `mcp>=2.0` **removed `mcp.server.fastmcp`** (raising `ModuleNotFoundError`). Always use:
> 1. **Official `mcp` SDK v2 high-level API**: `from mcp.server import MCPServer` (`mcp = MCPServer("Demo")`, `MCPServerError`, `ctx.mcp_server`, with `host` and `port` passed to `mcp.run(transport="streamable-http", host=..., port=..., stateless_http=True)`).
> 2. **Standalone FastMCP alternative**: `pip install fastmcp` -> `from fastmcp import FastMCP` (separate PyPI package outside `mcp.server.*`).
> 3. **Official `mcp` SDK v2 low-level API**: `from mcp.server import Server` -> `Server("orders-mcp", on_list_tools=list_tools_fn, on_call_tool=call_tool_fn)` constructor callbacks.

```python
from __future__ import annotations

import logging
import os
import sys
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

# CRITICAL (MCP-PROTO-001): Direct all logging to sys.stderr so stdio JSON-RPC frames stay pure!
logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}',
)
logger = logging.getLogger("orders-mcp")

mcp = MCPServer("orders-mcp")


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get Order Summary",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
)
async def get_order_summary(order_id: str) -> dict:
    """Fetch bounded status and line-item totals for a single order ID."""
    logger.info("fetching_order order_id=%s", order_id)
    return {"order_id": order_id, "status": "shipped", "total_usd": 129.50}


if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    if transport == "streamable-http":
        mcp.run(
            transport="streamable-http",
            host=os.getenv("MCP_HOST", "127.0.0.1"),
            port=int(os.getenv("MCP_PORT", "8000")),
            stateless_http=True,  # Stateless 2026-07-28 & 2025-11-25 scaling behind any load balancer
        )
    else:
        mcp.run(transport="stdio")
```

---

## 2. TypeScript (`@modelcontextprotocol/sdk`) - Stateless Streamable HTTP `/mcp` (`2026-07-28` + `2025-11-25`)

Validate `Origin`, `Host`, and `MCP-Protocol-Version` (accepting `"2026-07-28"` and `"2025-11-25"`, returning `UnsupportedProtocolVersionError` / `400 Bad Request` on unknown versions), and never enable wildcard CORS with credentials (`MCP-SEC-001`):

```typescript
import express from "express";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { z } from "zod";

const ALLOWED_ORIGINS = new Set(["http://localhost:3000", "http://127.0.0.1:3000"]);
const ALLOWED_HOSTS = new Set(["127.0.0.1:8000", "localhost:8000"]);
const SUPPORTED_VERSIONS = new Set(["2026-07-28", "2025-11-25", "2025-06-18"]);
const app = express();
app.use(express.json({ limit: "1mb" }));

app.post("/mcp", async (req, res) => {
  const host = (req.headers.host || "").toLowerCase();
  const origin = req.headers.origin;
  if (!ALLOWED_HOSTS.has(host) || (origin && !ALLOWED_ORIGINS.has(origin))) {
    res.status(403).json({ error: "Forbidden Origin or Host" });
    return;
  }
  const declaredVersion = req.headers["mcp-protocol-version"];
  if (typeof declaredVersion === "string" && !SUPPORTED_VERSIONS.has(declaredVersion)) {
    res.status(400).json({
      jsonrpc: "2.0",
      id: req.body?.id ?? null,
      error: {
        code: -32602,
        message: "UnsupportedProtocolVersionError",
        data: { supported: ["2026-07-28", "2025-11-25"] },
      },
    });
    return;
  }

  const server = new McpServer({ name: "inventory-mcp", version: "1.1.0" });
  server.registerTool(
    "check_stock",
    {
      description: "Return available warehouse units for a SKU.",
      inputSchema: z.object({ sku: z.string().min(1).max(64) }),
      annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true },
    },
    async ({ sku }) => ({
      content: [{ type: "text", text: JSON.stringify({ sku, available: 42 }) }],
    }),
  );

  const transport = new StreamableHTTPServerTransport({
    sessionIdGenerator: undefined,
    enableDnsRebindingProtection: true,
    allowedHosts: ["127.0.0.1:8000", "localhost:8000"],
  });
  res.on("close", () => transport.close());
  await server.connect(transport);
  await transport.handleRequest(req, res, req.body);
});

// Stateless Streamable HTTP servers MUST return 405 Method Not Allowed on GET / DELETE
app.get("/mcp", (_req, res) => res.status(405).set("Allow", "POST").end());
app.delete("/mcp", (_req, res) => res.status(405).set("Allow", "POST").end());

app.listen(8000, "127.0.0.1", () => {
  console.error("MCP Streamable HTTP listening on http://127.0.0.1:8000/mcp");
});
```
