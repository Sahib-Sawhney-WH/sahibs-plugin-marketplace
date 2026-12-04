# Official `dapr-mcp-server` (28 Tools) & Sidecar `MCPServer` Resource Reference

## 1. Official Open-Source `dapr/dapr-mcp-server` (For Coding Agents & Remote MCP Hosts)

The official Go server [`github.com/dapr/dapr-mcp-server`](https://github.com/dapr/dapr-mcp-server) (`ghcr.io/dapr/dapr-mcp-server:latest`) connects to `daprd` over **gRPC** (`DAPR_GRPC_PORT` / `DAPR_GRPC_ENDPOINT` + optional `DAPR_API_TOKEN`) and exposes **28 MCP tools**:

- **13 Always-On Core Tools**:
  - **Metadata (`ReadOnly`)**: `get_components` (lists loaded components + capabilities and dynamically refreshes conditional tools via `tools/list_changed` when components hot-reload).
  - **Workflows (10 tools; `list_workflows` requires Dapr `>=1.18.2`)**: `list_workflows` (`ReadOnly`), `get_workflow_status` (`ReadOnly`), `get_workflow_history` (`ReadOnly`), `start_workflow`, `rerun_workflow` (reruns from a scheduling `eventID`), `pause_workflow`, `resume_workflow`, `terminate_workflow`, `raise_workflow_event`, `purge_workflow`.
  - **Service Invocation & Actors**: `invoke_service`, `invoke_actor_method`.
- **15 Component-Activated Tools** (registered automatically when matching components exist):
  - `state.*`: `get_state`, `get_bulk_state`, `save_state`, `delete_state`, `execute_transaction`
  - `pubsub.*`: `publish_event`, `publish_event_with_metadata`
  - `bindings.*`: `invoke_output_binding`
  - `secretstores.*`: `get_secret`, `get_bulk_secrets`
  - `conversation.*`: `converse_with_llm` (`ConverseAlpha2`)
  - `crypto.*`: `encrypt_data`, `decrypt_data`
  - `lock.*`: `acquire_lock`, `release_lock`

### Step 1: Ensure a Local Dapr Sidecar is Running
```bash
dapr run --app-id mcp-bridge --dapr-grpc-port 50001 --resources-path ./resources
```

### Step 2: Register in Your Coding Agent's MCP Config

#### Via Docker (`stdio` transport - Note required `--no-healthcheck` & trailing `--http=`)
*(Upstream `Dockerfile` sets `CMD ["--http", "0.0.0.0:8080"]`; omitting `"--http="` starts HTTP mode instead of `stdio` and hangs MCP handshake. On Windows/macOS Docker Desktop, use `DAPR_GRPC_ENDPOINT=host.docker.internal:50001`.)*
```json
{
  "mcpServers": {
    "dapr": {
      "command": "docker",
      "args": [
        "run",
        "-i",
        "--rm",
        "--no-healthcheck",
        "-e",
        "DAPR_GRPC_ENDPOINT=host.docker.internal:50001",
        "ghcr.io/dapr/dapr-mcp-server:latest",
        "--http="
      ]
    }
  }
}
```

#### Via Local Go Binary (`stdio` by default)
```bash
go install github.com/dapr/dapr-mcp-server/cmd/dapr-mcp-server@latest
```
```json
{
  "mcpServers": {
    "dapr": {
      "command": "dapr-mcp-server",
      "env": {
        "DAPR_GRPC_PORT": "50001"
      }
    }
  }
}
```

#### Remote / Kubernetes Deployment (`--http :8080` Streamable HTTP + Auth)
- Exposes MCP Streamable HTTP at `/` plus unauthenticated `/livez`, `/readyz` (503 if `daprd` unreachable), and `/startupz` probes (`--health-check` CLI flag probes `/livez`).
- Configure authentication via `AUTH_MODE` (`oidc`, `spiffe`, `dapr-sentry`, or `hybrid`; `disabled` when unset) and `DAPR_MCP_CORS_ORIGIN`. **Never** set removed `AUTH_ENABLED` or `AUTH_SKIP_PATHS` env vars (startup exits with an error).

---

## 2. Sidecar `kind: MCPServer` Resource (Durable Tool Execution + Workflow Middleware)

Introduced in Dapr 1.18+ (`pkg/apis/mcpserver/v1alpha1/types.go`, expanded in 1.19+), `kind: MCPServer` registers an external or subprocess MCP server directly in `daprd`:
- `daprd` creates built-in durable workflows `dapr.internal.mcp.<server>.ListTools` and `dapr.internal.mcp.<server>.CallTool.<tool>`.
- `DurableAgent` in `dapr-agents>=1.0.4` **auto-discovers** every loaded `MCPServer` (and `from dapr.ext.workflow import DaprMCPClient` or Dapr `1.19+` async `from dapr.ext.workflow.aio import DaprMCPClient` calls them directly in Python).
- Supports **OAuth2 client credentials** (`spec.endpoint.streamableHTTP.auth.oauth2`), **SPIFFE SVID JWT** injection (`auth.spiffe.jwt` via `dapr-sentry`), and **durable workflow middleware** (`beforeCallTool`, `afterCallTool`, `beforeListTools`, `afterListTools` with `mutate: true` for PII redaction, RBAC gates, and audit logging).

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
    return cleaned_args  # Because mutate: true, replaces arguments sent to the MCP tool


def sanitize_args_activity(ctx: wf.WorkflowActivityContext, args: dict) -> dict:
    return {k: (v.strip() if isinstance(v, str) else v) for k, v in args.items()}


def audit_tool_result_workflow(ctx: wf.DaprWorkflowContext, hook_input: dict):
    # hook_input receives: {"mcpServer": str, "toolName": str, "arguments": dict, "result": dict}
    yield ctx.call_activity(write_audit_log_activity, input=hook_input)
    return hook_input["result"]


def write_audit_log_activity(ctx: wf.WorkflowActivityContext, data: dict) -> None:
    return None
```
