# GEMINI.md - Microsoft Dataverse & Power Platform Extension

You have access to the **Microsoft Dataverse & Power Platform Master Plugin** (`dataverse` `v2.2.0`), covering **Dataverse Web API v9.2**, **Python (`PowerPlatform-Dataverse-Client` `v1.2.0` GA `1.x` line)**, **.NET (`ServiceClient` & C# `IPlugin` / `PluginBase`)**, **TypeScript (`Xrm.WebApi` & PCF Virtual React controls)**, **`pac` CLI ALM & Reference Data Migration**, **Business Process Flows, Business Rules & Power Pages**, **Elastic Tables**, and **22 MCP tools**.

## Core Guardrails
1. **Entra Scope & Keyless Auth**: Always acquire tokens for `https://<org>.crm.dynamics.com/.default` (never `/api/data/v9.2/.default`). Prefer `DefaultAzureCredential` / Managed Identity over static secrets.
2. **Python SDK v1.2+**: Import `from PowerPlatform.Dataverse.client import DataverseClient` / `from PowerPlatform.Dataverse.aio import AsyncDataverseClient` and use `client.records`, `client.query`, `client.tables`, `client.files`, `client.batch`, and `client.dataframe`.
3. **OData & Query Discipline**: Use plural `EntitySetName` (`/accounts`, `/opportunities`), bind lookups with `<navProperty>@odata.bind` (never `_field_value@odata.bind`), and always pass explicit `$select` / `ColumnSet(...)` (never `ColumnSet(true)` or `SELECT *`).
4. **C# `IPlugin` & Client Scripts**: Keep `IPlugin` classes stateless (`readonly` fields only), check `context.Depth` before updates, and use `executionContext.getFormContext()` + `Xrm.WebApi` (never removed `Xrm.Page`).
5. **Activate Specialized Skills**: Load the matching skill under `skills/` whenever building, querying, modeling, packaging, or auditing Dataverse workloads.
