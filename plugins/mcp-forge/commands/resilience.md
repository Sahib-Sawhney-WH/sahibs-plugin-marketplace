---
description: "Add async HTTP connection pooling, per-tenant token-bucket rate limits, READ_ONLY mode, stderr JSON logs, and OpenTelemetry spans to an MCP server"
---

# `/mcp-forge:resilience` - MCP Async Pooling, Rate Limiting & Telemetry

Harden MCP runtime reliability, quota isolation, and observability using `mcp-resilience-and-observability`.

## Execution Checklist
1. **Eliminate Blocking Sync I/O in Async Tools (`MCP-TOOL-002`)**:
   - Replace `requests.*`, `urllib.request.urlopen`, and `time.sleep` inside `async def` tools with shared lifespan `httpx.AsyncClient`, `asyncio.sleep`, or `await asyncio.to_thread(...)`.
2. **Configure Lifespan Connection Pools & Explicit Timeouts**:
   - Scope a pooled `httpx.AsyncClient(limits=..., timeout=httpx.Timeout(connect=3.0, read=15.0, write=10.0, pool=5.0), follow_redirects=False)` to `MCPServer(..., lifespan=app_lifespan)`.
3. **Enforce Per-Tenant Token-Bucket Rate Limits & `MCP_READ_ONLY`**:
   - Add per-tenant token-bucket rate limiting and an `asyncio.Semaphore` concurrency cap keyed by verified caller `sub` / session, raising `MCPServerError` with `retry_after` guidance when exhausted.
   - Honor `MCP_READ_ONLY=true` to reject mutating/destructive tools safely at runtime.
4. **Instrument `stderr` Structured Logs & OpenTelemetry Spans (`MCP-PROTO-001`)**:
   - Emit structured JSON logs strictly on `sys.stderr` / `console.error` / `os.Stderr`.
   - Wrap tool execution in `SpanKind.INTERNAL` spans setting `gen_ai.operation.name = "execute_tool"` and `gen_ai.tool.name`.
5. **Verify Clean Audit**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` to confirm zero `MCP-TOOL-002` or `MCP-PROTO-001` issues.
