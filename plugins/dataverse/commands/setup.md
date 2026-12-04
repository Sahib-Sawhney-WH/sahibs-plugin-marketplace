---
description: "Configure Microsoft Dataverse connection settings (DefaultAzureCredential, Managed Identity, Azure CLI, Interactive, Device Code, Client Secret, Certificate, or Remote /api/mcp)"
argument-hint: "[environment_url]"
---

# `/dataverse:setup` - Configure Dataverse Connection & Auth

Configure authentication, persistent MCP dependencies, and environment guardrails for Microsoft Dataverse (load the `dataverse-sdk` skill).

## Workflow
1. **Provision Persistent MCP Virtualenv**:
   - Create the MCP virtualenv inside `"${CLAUDE_PLUGIN_DATA}/.venv"` (falling back to `~/.dataverse-mcp-venv` outside Claude Code) and install `"${CLAUDE_PLUGIN_ROOT}/mcp/requirements.txt"` so plugin updates never wipe installed packages.
2. **Normalize Environment URL & Guardrails**:
   - Parse the root org URL (`https://<org>.crm.dynamics.com` - strip any `/api/data/v9.2` suffix! Must end with an official Dataverse suffix unless `DATAVERSE_ALLOW_CUSTOM_HOST=true`).
   - Select auth strategy: `default` / `managed_identity` / `azure_cli` (**recommended keyless** via `DefaultAzureCredential` / `az login`), `interactive` / `device_code`, or `certificate` / `client_secret` (never commit secrets to Git!).
   - Note that `DATAVERSE_READ_ONLY=true` is the safe default; set `DATAVERSE_READ_ONLY=false` explicitly when write operations are desired, and set `DATAVERSE_ALLOW_REPOINT=true` only if switching away from a pinned `DATAVERSE_URL`.
3. **Verify Live Connectivity**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-dataverse-env.py"` to verify Python SDKs and `pac` / `az` CLIs.
   - Invoke `dataverse_connect` + `dataverse_whoami` MCP tools to confirm `UserId`, `BusinessUnitId`, `OrganizationId`, `read_only_mode`, and Service Protection rate-limit telemetry (`x-ms-dop-hint`). If `0x80072560` occurs, walk the user through registering the Application User in Power Platform Admin Center.
