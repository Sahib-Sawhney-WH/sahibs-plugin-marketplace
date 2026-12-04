---
name: mcp-server-transports
description: "Scaffold MCP 2025-11-25 (and 2025-06-18 compatible) servers over stdio and single-endpoint Streamable HTTP (/mcp) across Python (FastMCP), TypeScript, C#, and Go, and migrate legacy SSE servers."
---

# MCP Server Transports (`stdio` & Streamable HTTP `2025-11-25`)

Build standards-compliant MCP servers across Python, TypeScript, C#, and Go without `stdout` frame corruption, DNS-rebinding exposure, or deprecated SSE sticky-session traps.

## Reference
- **Protocol matrix & `MCP-PROTO-*` rules**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)

---

## 1. Python `FastMCP` (`mcp>=1.9.0`) - Dual `stdio` & Stateless Streamable HTTP

> **SDK Signature Rule**: In `mcp` v1.x (`from mcp.server.fastmcp import FastMCP`), `host` and `port` MUST be passed to the `FastMCP(..., host="127.0.0.1", port=8000, stateless_http=True)` constructor, NOT `mcp.run(...)` (`mcp.run()` only accepts `transport` and `mount_path`). In `mcp` v2.0+ (`from mcp.server.mcpserver import MCPServer`), `host` and `port` are passed to `mcp.run(transport="streamable-http", host="127.0.0.1", port=8000)`.

```python
from __future__ import annotations

import logging
import os
import sys
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

# CRITICAL: Always direct logging to sys.stderr so stdio JSON-RPC frames stay pure!
logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}',
)
logger = logging.getLogger("orders-mcp")

mcp = FastMCP(
    "orders-mcp",
    host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("MCP_PORT", "8000")),
    stateless_http=True,  # Enables horizontal scaling behind any load balancer!
)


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
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
```

---

## 2. TypeScript (`@modelcontextprotocol/sdk`) - Stateless Streamable HTTP `/mcp`

```typescript
import express from "express";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { z } from "zod";

const ALLOWED_ORIGINS = new Set(["http://localhost:3000", "http://127.0.0.1:3000"]);
const ALLOWED_HOSTS = new Set(["127.0.0.1:8000", "localhost:8000"]);
const app = express();
app.use(express.json({ limit: "1mb" }));

app.post("/mcp", async (req, res) => {
  const host = (req.headers.host || "").toLowerCase();
  const origin = req.headers.origin;
  if (!ALLOWED_HOSTS.has(host) || (origin && !ALLOWED_ORIGINS.has(origin))) {
    res.status(403).json({ error: "Forbidden Origin or Host" });
    return;
  }
  const server = new McpServer({ name: "inventory-mcp", version: "1.0.1" });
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
