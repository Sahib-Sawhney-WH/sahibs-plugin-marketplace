# Microsoft Dataverse SDK Version Matrix & Platform Limits (2026)

## 1. Recommended SDKs & Tools

| Ecosystem | Package / Tool | Version | Notes |
| :--- | :--- | :--- | :--- |
| **Dataverse Web API** | OData v4 REST endpoint | `v9.2` | Root path `/api/data/v9.2/`; OAuth scope is **root** `https://<org>.crm.dynamics.com/.default`. |
| **Python (`>=3.10`)** | `PowerPlatform-Dataverse-Client` | `v1.2.0` (`>=1.2.0,<2.0.0` GA `1.x` line) | Explicit namespaces (`client.records`, `client.query`, `client.tables`, `client.files`, `client.batch`, `client.dataframe`). Add `[async]` for `AsyncDataverseClient`. |
| **Python Auth** | `azure-identity` | `>=1.19.0` | Prefer `DefaultAzureCredential` / `ManagedIdentityCredential` / `ClientCertificateCredential`. |
| **.NET (`net8.0+` / `net462`)** | `Microsoft.PowerPlatform.Dataverse.Client` | `>=1.2.x` | Thread-safe `ServiceClient` + `IOrganizationServiceAsync2` + `Clone()` pool. |
| **.NET Keyless Auth** | `Microsoft.PowerPlatform.Dataverse.Client.AzAuth` | `>=1.1.35` | Bridges `DefaultAzureCredential` & Managed Identity into `ServiceClient`. |
| **C# Server Plug-ins** | `Microsoft.CrmSdk.CoreAssemblies` + NuGet Plug-in Package | `>=9.0.2.56` (`net462` assembly inside `.nupkg`) | Sandbox runs .NET Framework 4.6.2 runtime; package dependencies via **Dependent Assembly NuGet `.nupkg`** (`pac plugin init`). |
| **Power Platform CLI** | `pac` (`Microsoft.PowerApps.CLI.Tool`) | Latest (`1.38+`) | `pac auth`, `pac solution`, `pac modelbuilder`, `pac plugin`, `pac pcf`, `pac managed-identity`. |
| **PCF Controls** | `pcf-scripts` / `pcf-start` + Host `React` `16.14.0` & `Fluent` `9.46.2` | Virtual Control | Prefer `control-type="virtual"` to share host React & Fluent UI v9 without bundle bloat. |
| **Dataverse MCP** | Managed `/api/mcp` OR local `mcp/dataverse_server.py` | `v2.2.0` (`mcp>=1.8.0,<3.0.0`) | Remote `https://<org>.crm.dynamics.com/api/mcp` for Copilot Studio/governed clients; local 22-tool Python MCP server (MCP SDK v1 & v2 compatible, safe `DATAVERSE_READ_ONLY=true` default) for dev, `$batch`, FetchXML, and custom scripts. |

---

## 2. Service Protection API Limits & Operational Ceilings

| Limit | Threshold | Window / Scope | Mitigation |
| :--- | :--- | :--- | :--- |
| **API Request Count** | **6,000 requests** | 5-minute (300s) sliding window per user, per web server | Use `CreateMultiple` / `UpdateMultiple` / `UpsertMultiple` (100–500 rows/call) or `$batch` instead of row-by-row loops. |
| **Cumulative Execution Time** | **20 minutes (1,200s)** | 5-minute sliding window per user, per web server | Always specify `$select` / `ColumnSet`, index filter columns, and avoid `contains()` leading wildcards. |
| **Concurrent Requests** | **52 concurrent requests** | Per user, per web server | Dynamically size worker concurrency from the **`x-ms-dop-hint`** response header (`RecommendedDegreesOfParallelism`). |
| **Synchronous Plug-in Sandbox** | **2 minutes (120s)** hard timeout | Per plug-in / Custom API execution | Set `<=15s` HTTP timeouts; move external calls to Async `PostOperation` or Azure Service Bus `ServiceEndpoint`. |
| **Plug-in Recursion Depth** | **`context.Depth` max 8** (16 in select async flows) | Per cascading pipeline chain | Check `if (context.Depth > 1) return;` or inspect changed attributes before calling `service.Update`. |
| **`ExecuteMultiple` / `$batch` Size** | **1,000 requests max** (100–250 recommended) | Per batch request; max 2 concurrent `ExecuteMultiple` per org before throttling in older tiers | Prefer homogeneous `CreateMultiple` / `UpdateMultiple` over `ExecuteMultiple` whenever supported! |
| **File / Image Column Upload** | `<128 MB` single PATCH; up to **10 GB** chunked | `InitializeFileBlocksUpload` / `UploadBlock` / `CommitFileBlocksUpload` | Use `client.files` (Python) or chunked block APIs for files `>120 MB`. |
