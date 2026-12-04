---
description: "Design or provision Dataverse Standard, Activity, or Elastic tables, columns, Choices, Alternate Keys, and relationships inside an Unmanaged Solution"
argument-hint: "[domain_or_table_name]"
---

# `/dataverse:schema` - Data Model Architect & Table Provisioner

Design enterprise Dataverse schemas (load the `dataverse-schema-design` skill) and optionally create them via MCP.

## Workflow
1. **Verify Solution & Publisher Prefix**: Call `dataverse_list_solutions(unmanaged_only=True)` so new tables/columns use the team's custom publisher prefix (`contoso_`, **never** `new_`) and attach to an Unmanaged Solution (`solution_unique_name`).
2. **Propose Data Model**:
   - Recommend table type (`Standard` UserOwned/OrgOwned, `Activity`, `Elastic` with `partitionid` + `TTL`, or `Virtual`).
   - Specify Primary Name column, typed columns, Global Choices, **Alternate Keys** (for idempotent external sync), `1:N` / `N:N` cascade behaviors (avoiding `POA` bloat), and Security Role / Column-Level Security impact.
3. **Provision Upon Confirmation**: Confirm `DATAVERSE_READ_ONLY=false` and explicit user approval before calling `dataverse_create_table` / `dataverse_create_column`.
