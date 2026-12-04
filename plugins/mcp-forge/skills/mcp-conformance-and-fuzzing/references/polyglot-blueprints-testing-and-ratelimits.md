# Polyglot C# & Go MCP Blueprints, Rate Limiting, Unit Testing & Tool-Selection Evals

## 1. C# MCP Server Blueprint (`ModelContextProtocol` `[McpServerToolType]`)

Use the official `ModelContextProtocol` (for `stdio`) and `ModelContextProtocol.AspNetCore` (for Streamable HTTP `/mcp` with OAuth 2.1 `RequireAuthorization`) NuGet packages on `.NET 8/9/10`. Always route all `ILogger` output to `stderr` (`LogToStandardErrorThreshold = LogLevel.Trace`) so `stdio` JSON-RPC frames are never corrupted (`MCP-PROTO-001`):

```csharp
using System.ComponentModel;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Protocol;
using ModelContextProtocol.Server;

var builder = Host.CreateApplicationBuilder(args);

// CRITICAL (MCP-PROTO-001): Route every log level to stderr, never Console.Out!
builder.Logging.ClearProviders();
builder.Logging.AddConsole(opts => opts.LogToStandardErrorThreshold = LogLevel.Trace);

builder.Services.AddHttpClient("OrdersApi", client =>
{
    client.BaseAddress = new Uri(Environment.GetEnvironmentVariable("ORDERS_API_URL") ?? "https://orders.internal");
    client.Timeout = TimeSpan.FromSeconds(10);
});

builder.Services
    .AddMcpServer(options =>
    {
        options.ServerInfo = new Implementation { Name = "orders-dotnet-mcp", Version = "1.1.0" };
    })
    .WithStdioServerTransport()
    .WithTools<OrderTools>();

await builder.Build().RunAsync();

[McpServerToolType]
public sealed class OrderTools(IHttpClientFactory httpClientFactory, ILogger<OrderTools> logger)
{
    [McpServerTool(Name = "get_order_summary", ReadOnly = true, Destructive = false, Idempotent = true, OpenWorld = false)]
    [Description("Fetch bounded status, currency, and line-item count for a single order ID.")]
    public async Task<string> GetOrderSummaryAsync(
        [Description("Canonical order identifier (for example ORD-1042).")] string orderId,
        CancellationToken cancellationToken)
    {
        if (string.IsNullOrWhiteSpace(orderId) || orderId.Length > 64)
        {
            throw new McpException("INVALID_ORDER_ID: Provide a non-empty orderId up to 64 characters.");
        }
        logger.LogInformation("Fetching order {OrderId}", orderId);
        var client = httpClientFactory.CreateClient("OrdersApi");
        using var response = await client.GetAsync($"/v1/orders/{Uri.EscapeDataString(orderId)}", cancellationToken);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadAsStringAsync(cancellationToken);
    }

    [McpServerTool(Name = "cancel_order", ReadOnly = false, Destructive = true, Idempotent = true, OpenWorld = false)]
    [Description("Cancel an unshipped order when MCP_READ_ONLY is false.")]
    public async Task<string> CancelOrderAsync(
        [Description("Order ID to cancel.")] string orderId,
        CancellationToken cancellationToken)
    {
        if (string.Equals(Environment.GetEnvironmentVariable("MCP_READ_ONLY"), "true", StringComparison.OrdinalIgnoreCase))
        {
            throw new McpException("READ_ONLY_MODE: Order cancellation is disabled because MCP_READ_ONLY=true.");
        }
        var client = httpClientFactory.CreateClient("OrdersApi");
        using var response = await client.PostAsync($"/v1/orders/{Uri.EscapeDataString(orderId)}/cancel", content: null, cancellationToken);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadAsStringAsync(cancellationToken);
    }
}
```

> **ASP.NET Core Streamable HTTP Deployment**: Replace `Host.CreateApplicationBuilder` with `WebApplication.CreateBuilder`, register `.AddMcpServer().WithHttpTransport().WithTools<OrderTools>()`, enforce JWT Bearer `TokenValidationParameters.ValidAudience = "https://mcp.example.com/mcp"` (`RFC 8707`), and expose `app.MapMcp("/mcp").RequireAuthorization("McpResourceServer")`.

---

## 2. Go MCP Server Blueprint (`github.com/modelcontextprotocol/go-sdk/mcp`)

Route `log/slog` exclusively to `os.Stderr` (`MCP-PROTO-001`), declare `ToolAnnotations`, bound `context.WithTimeout`, and support both `stdio` and loopback-guarded Streamable HTTP (`/mcp`):

```go
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type LookupOrderArgs struct {
	OrderID string `json:"order_id" jsonschema:"Canonical order identifier such as ORD-1042"`
}

func main() {
	// CRITICAL (MCP-PROTO-001): Structured JSON logs strictly on os.Stderr!
	logger := slog.New(slog.NewJSONHandler(os.Stderr, &slog.HandlerOptions{Level: slog.LevelInfo}))

	server := mcp.NewServer(&mcp.Implementation{
		Name:    "orders-go-mcp",
		Version: "1.1.0",
	}, nil)

	readOnly := true
	destructive := false
	mcp.AddTool(server, &mcp.Tool{
		Name:        "lookup_order",
		Description: "Fetch bounded order status and total for a single order ID.",
		Annotations: &mcp.ToolAnnotations{
			ReadOnlyHint:    readOnly,
			DestructiveHint: &destructive,
			IdempotentHint:  true,
		},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, args LookupOrderArgs) (*mcp.CallToolResult, any, error) {
		ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
		defer cancel()
		_ = ctx
		cleanID := strings.TrimSpace(args.OrderID)
		if cleanID == "" || len(cleanID) > 64 {
			return &mcp.CallToolResult{
				IsError: true,
				Content: []mcp.Content{&mcp.TextContent{Text: "INVALID_ORDER_ID: pass a non-empty order_id <= 64 chars."}},
			}, nil, nil
		}
		logger.Info("lookup_order", "order_id", cleanID)
		payload, _ := json.Marshal(map[string]any{"order_id": cleanID, "status": "shipped", "total_usd": 84.00})
		return &mcp.CallToolResult{
			Content: []mcp.Content{&mcp.TextContent{Text: string(payload)}},
		}, nil, nil
	})

	if os.Getenv("MCP_TRANSPORT") == "streamable-http" {
		handler := mcp.NewStreamableHTTPHandler(func(_ *http.Request) *mcp.Server { return server }, &mcp.StreamableHTTPOptions{
			Stateless: true,
		})
		mux := http.NewServeMux()
		mux.HandleFunc("/mcp", func(w http.ResponseWriter, r *http.Request) {
			if origin := r.Header.Get("Origin"); origin != "" && origin != "http://127.0.0.1:3000" && origin != "http://localhost:3000" {
				http.Error(w, "Forbidden Origin", http.StatusForbidden)
				return
			}
			handler.ServeHTTP(w, r)
		})
		addr := "127.0.0.1:8000"
		logger.Info("starting streamable-http mcp server", "addr", fmt.Sprintf("http://%s/mcp", addr))
		if err := http.ListenAndServe(addr, mux); err != nil {
			logger.Error("http server failed", "err", err)
			os.Exit(1)
		}
		return
	}

	if err := server.Run(context.Background(), &mcp.StdioTransport{}); err != nil {
		logger.Error("stdio server exited", "err", err)
		os.Exit(1)
	}
}
```

---

## 3. Per-Tenant Token-Bucket Rate Limiting & Concurrency Quotas

Runaway agent loops can invoke expensive tools hundreds of times per minute. Enforce **both** a per-tenant token bucket (burst + sustained refill) and a bounded `asyncio.Semaphore` in-flight concurrency cap. On `2026-07-28` Streamable HTTP, gateways can also enforce budgets directly on `Mcp-Method` + `Mcp-Name` headers before parsing payloads.

```python
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from mcp.server import MCPServerError


@dataclass
class _Bucket:
    tokens: float
    last_refill: float
    in_flight: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(4))


class TenantRateLimiter:
    def __init__(self, rate_per_sec: float = 2.0, burst: float = 10.0, max_concurrent: int = 4) -> None:
        self._rate = rate_per_sec
        self._burst = burst
        self._max_concurrent = max_concurrent
        self._buckets: dict[str, _Bucket] = {}

    def acquire_slot(self, tenant_id: str) -> asyncio.Semaphore:
        now = time.monotonic()
        bucket = self._buckets.get(tenant_id)
        if bucket is None:
            bucket = _Bucket(tokens=self._burst, last_refill=now, in_flight=asyncio.Semaphore(self._max_concurrent))
            self._buckets[tenant_id] = bucket
        elapsed = max(0.0, now - bucket.last_refill)
        bucket.tokens = min(self._burst, bucket.tokens + elapsed * self._rate)
        bucket.last_refill = now
        if bucket.tokens < 1.0:
            retry_after = round((1.0 - bucket.tokens) / self._rate, 2)
            raise MCPServerError(
                f"RATE_LIMITED: Tenant '{tenant_id}' exceeded quota. Wait {retry_after}s before retrying."
            )
        bucket.tokens -= 1.0
        return bucket.in_flight
```

---

## 4. Deterministic In-Memory Server Unit Testing & Tool-Selection Evals

### In-Memory Transport Testing (`<50 ms`, Zero Flaky Subprocesses)
- **Python (`mcp` SDK v2)**: Pair `anyio.create_memory_object_stream` (or `mcp.shared.memory.create_connected_server_and_client_session(mcp._mcp_server)`) with `ClientSession` to assert `list_tools()`, `call_tool()`, `isError` recovery messages, and `MCP_READ_ONLY=true` mutation blocks in milliseconds inside `pytest`.
- **TypeScript (`@modelcontextprotocol/sdk`)**: Connect `Client` and `McpServer` over `InMemoryTransport.createLinkedPair()` inside `vitest` / `node:test`:
  ```typescript
  import { Client } from "@modelcontextprotocol/sdk/client/index.js";
  import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";

  const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
  await Promise.all([server.connect(serverTransport), client.connect(clientTransport)]);
  const { tools } = await client.listTools();
  ```

### Tool-Selection & Confusion-Matrix Evals
Before shipping a server with `>8` tools, build a deterministic routing evaluation dataset of 25-50 user prompts covering:
1. **Direct positive cases**: Verify the target tool is chosen on turn 1 with valid schema arguments (`>= 95%` precision target).
2. **Near-neighbor disambiguation**: Pair easily confused tools (e.g., `search_orders` vs `get_order_summary`) and rewrite overlapping descriptions whenever confusion exceeds `5%`.
3. **Destructive guard cases**: Confirm prompts that imply mutations select tools marked `destructiveHint=True` (never smuggling writes through `readOnlyHint=True` tools).
4. **Error-recovery turns**: Inject synthetic `isError: true` responses (e.g., `INVALID_DATE_RANGE`) and assert the model self-corrects arguments on turn 2 without hallucinating tool names.
