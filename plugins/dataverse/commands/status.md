---
description: "Check Microsoft Dataverse connectivity (WhoAmI), toolchain readiness, Service Protection rate limits, solutions, and tables"
---

# `/dataverse:status` - Environment, Identity & Rate-Limit Status

Inspect local toolchain readiness and live Dataverse environment health.

## Workflow
1. **Local Toolchain Check**: Run `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-dataverse-env.py"` (`PowerPlatform-Dataverse-Client`, `azure-identity`, `mcp`, `pac`, `az`, `dotnet`, `node`).
2. **Live Dataverse Check**:
   - Call `dataverse_whoami` to display Environment URL, Auth Method, `DATAVERSE_READ_ONLY` state, `UserId`, `BusinessUnitId`, `OrganizationId`, remaining 5-minute burst budget (`x-ms-ratelimit-burst-remaining-xrm-requests`), and `x-ms-dop-hint`.
   - Call `dataverse_list_solutions(unmanaged_only=True)` and `dataverse_list_tables(custom_only=True, limit=25)` to summarize active unmanaged solutions, publisher prefixes, and custom tables.
