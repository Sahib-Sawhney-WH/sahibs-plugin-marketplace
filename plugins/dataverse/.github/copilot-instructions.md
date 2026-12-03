# GitHub Copilot Instructions - Microsoft Dataverse & Power Platform

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md), and consult the skills under [`skills/`](../skills/) when assisting with Microsoft Dataverse, Dynamics 365, or Power Platform:

- **OAuth & Identity**: Scope is `https://<org>.crm.dynamics.com/.default` (never `/api/data/v9.2/.default`). Prefer `DefaultAzureCredential` / Managed Identity (`AzAuth` / `pac managed-identity`).
- **Python & .NET SDKs**: Use `PowerPlatform.Dataverse` (`DataverseClient` / `AsyncDataverseClient` namespaces `records`, `query`, `tables`, `files`, `batch`, `dataframe`) and `.NET` `ServiceClient` + `pac modelbuilder build`.
- **OData & Queries**: Address plural `EntitySetName`, bind lookups via `<navProperty>@odata.bind` (never `_field_value@odata.bind`), always project explicit `$select` / `ColumnSet` columns, and respect `429 Retry-After` + `x-ms-dop-hint`.
- **C# `IPlugin`, PCF & ALM**: Keep `IPlugin` stateless (`readonly` fields only) with `context.Depth` loop guards; use Virtual PCF (`React` + `Fluent` platform libraries), `executionContext.getFormContext()` + `Xrm.WebApi`, and custom publisher prefixes (never `new_`).
