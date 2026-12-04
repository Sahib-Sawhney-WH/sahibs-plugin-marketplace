# Python SDK `v0.x -> v1.2+` Migration, Forbidden APIs & Production Troubleshooting

## 1. `PowerPlatform-Dataverse-Client` (`v0.x` Beta -> `v1.2.0+` GA) Migration

Microsoft's GA `1.x` line (`PowerPlatform-Dataverse-Client>=1.2.0`) replaced the flat `0.x` beta `DataverseClient` methods with explicit domain namespaces (`records`, `query`, `tables`, `files`, `batch`, `dataframe`) and native `AsyncDataverseClient` (`[async]` extra).

Run the bundled CLI codemod first when upgrading legacy `0.x` repositories:
```bash
pip install "PowerPlatform-Dataverse-Client[async]>=1.2.0,<2.0.0"
dataverse-migrate --dry-run ./src
dataverse-migrate ./src
```

### Import & Method Replacement Matrix

| Retired `0.x` Beta Pattern | `v1.2.0+` GA Replacement | Behavioral Notes |
| :--- | :--- | :--- |
| `from PowerPlatform.Dataverse import DataverseClient` | `from PowerPlatform.Dataverse.client import DataverseClient` | Top-level `PowerPlatform.Dataverse.__all__` is empty (`[]`) in `>=1.0`. |
| *(No native async client in `0.x`)* | `from PowerPlatform.Dataverse.aio import AsyncDataverseClient` | Requires `PowerPlatform-Dataverse-Client[async]>=1.2.0` + `azure.identity.aio`. |
| `client.get("account", record_id, select=[...])` | `client.records.retrieve("account", record_id, select=[...])` | Returns `None` on HTTP `404` instead of raising an exception. |
| `client.get("account", filter="...", top=50)` | `client.records.list("account", filter="...", select=[...], top=50)` | Use `client.records.list_pages(...)` for streaming large result sets. |
| `client.create("account", {...})` | `client.records.create("account", {...})` | Pass a list of dicts (or use `CreateMultiple`) for bulk inserts. |
| `client.update("account", record_id, {...})` | `client.records.update("account", record_id, {...})` | Sends `PATCH` with `If-Match: *` semantics when configured. |
| `client.delete("account", record_id)` | `client.records.delete("account", record_id)` | Idempotent GUID delete. |
| `client.query_sql("SELECT TOP 10 ...")` | `client.query.sql("SELECT TOP 10 ...")` or `client.dataframe.sql(...)` | Read-only `SELECT` subset over Dataverse Web API (`?sql=`). |
| `client.list_tables()` / `client.get_table_info("account")` | `client.tables.list()` / `client.tables.get("account")` | Metadata helpers resolve `EntitySetName`, attributes, and keys. |
| `client.create_table(...)` / `client.create_columns(...)` | `client.tables.create(...)` / `client.tables.add_columns(...)` | Always pass `solution_unique_name` and custom publisher prefix (`contoso_`). |
| `client.delete_columns(...)` | `client.tables.delete_columns(...)` | Fails if managed dependencies reference the column. |
| `client.upload_file(...)` | `client.files.upload(table, record_id, column, path)` | Automatically chunks payloads `>120 MB` via file block APIs. |

---

## 2. Forbidden & Retired Dataverse APIs Across Ecosystems

| Ecosystem | Forbidden / Retired API | Rule Code | Supported Modern Replacement |
| :--- | :--- | :--- | :--- |
| **Entra OAuth** | `https://<org>.crm.dynamics.com/api/data/v9.2/.default` | `DDV-AUTH-001` | Root resource scope `https://<org>.crm.dynamics.com/.default` |
| **Python** | `from PowerPlatform.Dataverse import ...` or flat `0.x` methods on `>=1.0` | `DDV-PY-001` | `PowerPlatform.Dataverse.client.DataverseClient` / `.aio.AsyncDataverseClient` (`>=1.2.0`) |
| **Python Async** | Calling sync `DataverseClient` directly inside `async def` | `DDV-PY-002` | `AsyncDataverseClient` in FastAPI lifespan or `await asyncio.to_thread(...)` |
| **.NET Client** | `CrmServiceClient`, `OrganizationServiceProxy`, `/XRMServices/2011/Organization.svc`, `CrmSvcUtil.exe` | - | `Microsoft.PowerPlatform.Dataverse.Client` (`ServiceClient` + `AzAuth` + `pac modelbuilder`) |
| **OData / Web API** | `OrganizationData.svc` (OData v2), singular `/api/data/v9.2/account`, `"_field_value@odata.bind"` | `DDV-ODATA-001..003` | `/api/data/v9.2/<plural_entityset>` + schema-cased `<navProperty>@odata.bind` |
| **Queries** | `new ColumnSet(true)`, `AllColumns = true`, `SELECT *`, OData without `$select` | `DDV-ODATA-002` | Explicit `$select=col1,col2` and `new ColumnSet("col1", "col2")` |
| **C# `IPlugin`** | Mutable instance fields, `ILMerge`, `service.Update(target)` in Stage 20 `PreOperation` | `DDV-PLG-001..003` | Stateless `readonly` fields, NuGet `.nupkg` (`pac plugin init`), mutate `Target` in memory |
| **Client JS/TS** | `Xrm.Page.*`, synchronous `XMLHttpRequest` (`async = false`), unsupported DOM manipulation | `DDV-JS-001` | `executionContext.getFormContext()` + async `Xrm.WebApi` (`@types/xrm`) |

---

## 3. Production Troubleshooting Runbooks

### A. HTTP `429 Too Many Requests` (`0x80072321` / `0x80072322` / `0x80072326`)
Dataverse enforces three independent **5-minute (`300s`) sliding-window** Service Protection limits **per user, per web server**:
1. **`0x80072322` (Request Count > 6,000)**: Replace chatty single-row loops with `CreateMultiple` / `UpdateMultiple` / `UpsertMultiple` (`100-500` rows/call, including `@odata.type` on every target) or `$batch`.
2. **`0x80072321` (Execution Time > 1,200s)**: Caused by `ColumnSet(true)` / missing `$select`, unindexed `$filter` predicates, leading-wildcard `contains()`, or heavy synchronous plug-ins firing on every row. Project minimal columns and add Dataverse Alternate Keys/indexes.
3. **`0x80072326` (Concurrent Requests > 52)**: Read `x-ms-dop-hint` (`RecommendedDegreesOfParallelism`) from responses and dynamically bound worker semaphores; sleep for the exact `Retry-After` header duration before retrying.

### B. `0x80040265` (`ISV code aborted the operation`) & `0x80040251` (`Depth > 8`)
- **Symptom**: Web API `POST`/`PATCH` returns `400` (`0x80040265`) from `InvalidPluginExecutionException` or `500` (`0x80040251`) infinite recursion.
- **Triage**: Enable Plug-in Trace Logging (*Settings -> Administration -> System Settings -> Customization -> Enable logging to plug-in trace log = Exception*) and query `plugintracelogs`:
  ```text
  GET /api/data/v9.2/plugintracelogs?$select=typename,messagename,primaryentity,mode,depth,executiondurationms,exceptiondetails,messageblock&$orderby=createdon desc&$top=15
  ```
- **Fix**: Narrow `Update` step **Filtering Attributes** so unrelated column saves do not re-trigger the plug-in, and add `if (context.Depth > 1) return;` (or verify target attributes actually changed) before calling `service.Update`.

### C. `PrincipalObjectAccess` (`POA`) Bloat & Slow `SecLib::AccessCheckEx2`
- **Symptom**: Multi-second query latency on `UserOwned` tables, timeouts during Account reparenting/reassignment, and tens of millions of rows in `PrincipalObjectAccess`.
- **Root Cause**: Custom `1:N` relationships left on **Parental** (`Assign: Cascade All`, `Share: Cascade All`, `Reparent: Cascade All`) combined with per-record `GrantAccess` sharing.
- **Fix**: Change custom `1:N` relationships to **Referential** or **Configurable Cascading** (`Reparent = Cascade None`, `Share = Cascade None`), replace ad-hoc record sharing with **Entra ID Security Group Teams** or **Modernized Business Units**, and schedule inherited `POA` cleanup.

### D. Synchronous Plug-in 2-Minute Sandbox Timeout (`0x8004418d`)
- **Symptom**: `The plug-in execution failed because the Sandbox Worker process crashed` or exceeded the `120,000 ms` limit while holding SQL locks.
- **Fix**: Never call slow external APIs synchronously inside `PreOperation`/`PostOperation` without `HttpClient.Timeout <= TimeSpan.FromSeconds(15)`. Move external HTTP webhooks and non-ACID side effects to **Asynchronous `PostOperation` (`Mode = 1`)** or a **Dataverse `ServiceEndpoint`** publishing to Azure Service Bus / Event Grid.
