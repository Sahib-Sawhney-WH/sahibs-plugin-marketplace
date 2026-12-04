---
description: "Configure Microsoft Dataverse connection settings (DefaultAzureCredential, Managed Identity, Azure CLI, Interactive, Device Code, Client Secret, Certificate, or Remote /api/mcp)"
argument-hint: "[environment_url]"
---

# `/dataverse:setup` - Configure Dataverse Connection & Auth

Configure authentication and environment settings for Microsoft Dataverse.

## Workflow
1. **Normalize Environment URL**: Ask for (or parse) the root org URL (`https://<org>.crm.dynamics.com` - strip any `/api/data/v9.2` suffix!).
2. **Select Auth Strategy** (`skills/dataverse-sdk/references/auth-patterns.md`):
   - `default` / `managed_identity` / `azure_cli` (**Recommended keyless** via `DefaultAzureCredential` / `az login`)
   - `interactive` / `device_code` (Local developer browser or headless SSH)
   - `certificate` / `client_secret` (Service Principal Application User - never commit secrets to Git!)
   - Optional `DATAVERSE_READ_ONLY=true` toggle when auditing production environments.
3. **Verify Live Connectivity**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-dataverse-env.py"` to check local SDK & `pac` / `az` CLIs.
   - Invoke `dataverse_connect` + `dataverse_whoami` MCP tools to confirm `UserId`, `BusinessUnitId`, `OrganizationId`, and Service Protection rate-limit telemetry (`x-ms-dop-hint`). If `0x80072560` occurs, walk the user through registering the Application User in Power Platform Admin Center.
