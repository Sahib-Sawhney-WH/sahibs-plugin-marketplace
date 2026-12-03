# Official `dapr-mcp-server` & Sidecar `MCPServer` Resource Reference

## 1. Official Open-Source `dapr/dapr-mcp-server` (For Coding Agents & MCP Clients)

The official Go server [`github.com/dapr/dapr-mcp-server`](https://github.com/dapr/dapr-mcp-server) (`ghcr.io/dapr/dapr-mcp-server:latest`) queries a running `daprd` sidecar's metadata API and dynamically exposes active Dapr building blocks as MCP tools:
- **State**: get, save, delete state
- **Pub/Sub**: publish events
- **Service Invocation**: invoke methods on Dapr services
- **Secrets, Bindings, Actors, Distributed Lock, Cryptography, Conversation**

### Step 1: Ensure a Local Dapr Sidecar is Running
```bash
dapr run --app-id mcp-bridge --dapr-http-port 3500 --dapr-grpc-port 50001 --resources-path ./resources
```

### Step 2: Register in Your Coding Agent's MCP Config
- **Google Antigravity**: `~/.gemini/config/mcp_config.json` (or plugin `mcp_config.json`)
- **Claude Code**: `.mcp.json` (or `claude mcp add`)
- **Cursor**: `.cursor/mcp.json`
- **Gemini CLI**: `.gemini/settings.json` / `gemini-extension.json`
- **VS Code GitHub Copilot**: `.vscode/mcp.json`

#### Via Docker (`stdio` transport)
*(On Windows/macOS Docker Desktop, use `host.docker.internal` instead of `--network host` when reaching a sidecar running on the host!)*
```json
{
  "mcpServers": {
    "dapr": {
      "command": "docker",
      "args": [
        "run",
        "-i",
        "--rm",
        "-e",
        "DAPR_GRPC_ENDPOINT=host.docker.internal:50001",
        "-e",
        "DAPR_HTTP_ENDPOINT=http://host.docker.internal:3500",
        "ghcr.io/dapr/dapr-mcp-server:latest"
      ]
    }
  }
}
```

#### Via Local Go Binary (Zero Container Overhead, Works Directly with `localhost`)
```bash
go install github.com/dapr/dapr-mcp-server/cmd/dapr-mcp-server@latest
```
```json
{
  "mcpServers": {
    "dapr": {
      "command": "dapr-mcp-server",
      "env": {
        "DAPR_GRPC_PORT": "50001",
        "DAPR_HTTP_PORT": "3500"
      }
    }
  }
}
```

---

## 2. Sidecar `kind: MCPServer` Resource (Durable Tool Execution + Workflow Middleware)

Introduced in Dapr 1.18+ (`pkg/apis/mcpserver/v1alpha1/types.go`), `kind: MCPServer` registers an external or subprocess MCP server directly in `daprd`:
- `daprd` creates built-in durable workflows `dapr.internal.mcp.<server>.ListTools` and `dapr.internal.mcp.<server>.CallTool.<tool>`.
- `DurableAgent` in `dapr-agents` **auto-discovers** every loaded `MCPServer` with zero boilerplate!
- Supports **OAuth2 client credentials** (`spec.endpoint.streamableHTTP.auth.oauth2`), **SPIFFE SVID JWT** injection (`auth.spiffe.jwt` via `dapr-sentry`), and **durable workflow middleware** (`beforeCallTool`, `afterCallTool`, `beforeListTools`, `afterListTools` with `mutate: true` for PII redaction, RBAC gates, and audit logging)!

### Complete `MCPServer` + Python Middleware Workflow Example

`resources/weather-mcp.yaml`:
```yaml
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: weather
spec:
  endpoint:
    streamableHTTP:
      url: http://localhost:8081/mcp
      timeout: 30s
  middleware:
    beforeCallTool:
      - workflow:
          workflowName: redact_and_validate_workflow
        mutate: true
    afterCallTool:
      - workflow:
          workflowName: audit_tool_result_workflow
scopes:
  - weather-agent
```

`middleware.py` (registered on the same `wf.WorkflowRuntime()` passed to `DurableAgent(runtime=workflow_runtime)`):
```python
import dapr.ext.workflow as wf


def redact_and_validate_workflow(ctx: wf.DaprWorkflowContext, hook_input: dict):
    # hook_input receives: {"mcpServer": str, "toolName": str, "arguments": dict}
    cleaned_args = yield ctx.call_activity(sanitize_args_activity, input=hook_input["arguments"])
    return cleaned_args  # Because mutate: true, replaces arguments sent to the MCP tool!


def sanitize_args_activity(ctx: wf.WorkflowActivityContext, args: dict) -> dict:
    return {k: (v.strip() if isinstance(v, str) else v) for k, v in args.items()}


def audit_tool_result_workflow(ctx: wf.DaprWorkflowContext, hook_input: dict):
    # hook_input receives: {"mcpServer": str, "toolName": str, "arguments": dict, "result": dict}
    yield ctx.call_activity(write_audit_log_activity, input=hook_input)
    return hook_input["result"]


def write_audit_log_activity(ctx: wf.WorkflowActivityContext, data: dict) -> None:
    pass
```
