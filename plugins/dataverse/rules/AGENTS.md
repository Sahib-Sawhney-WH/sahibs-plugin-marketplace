# Microsoft Dataverse (Web API v9.2) & Power Platform Engineering Rules

Follow these production invariants whenever writing, querying, modeling, packaging, or reviewing Microsoft Dataverse, Dynamics 365, or Power Platform workloads. Load specialized `dataverse-*` skills on demand for templates, scripts, and deep reference patterns.

## 1. Authentication, Entra Scopes & Keyless Identity
- **OAuth Scope**: The Entra ID token scope is **always** `https://<org>.crm.dynamics.com/.default` (root environment URL). **Never** append `/api/data/v9.2/.default` - that fails at runtime with `AADSTS500011`.
- **Keyless First**: Prefer `DefaultAzureCredential` / `ManagedIdentityCredential` in Python and `Microsoft.PowerPlatform.Dataverse.Client.AzAuth` (`ServiceClient`) in .NET, mapped as an **Application User** in Power Platform Admin Center with a least-privilege Security Role. For outbound Azure calls from C# plug-ins, use **Managed Identity Federated Identity Credentials (`pac managed-identity`)** - never store secrets in unsecure plug-in config!
- **Impersonation**: When acting on behalf of a user from a service principal, pass `CallerObjectId: <entra-object-id>` (preferred) or `MSCRMCallerID: <systemuserid>` header rather than sharing user credentials.

## 2. SDK & Web API v9.2 Correctness
- **Python (`PowerPlatform-Dataverse-Client >= 1.0.0` GA)**:
  - Canonical imports: `from PowerPlatform.Dataverse.client import DataverseClient` (sync) and `from PowerPlatform.Dataverse.aio import AsyncDataverseClient` (async).
  - Use explicit v1.x namespaces: `client.records` (`create`, `retrieve`, `update`, `delete`, `list`), `client.query` (`builder`, `sql`), `client.tables` (`create`, `get`, `list`, `add_columns`), `client.files`, `client.batch`, and `client.dataframe`. (Only use flat v0 beta methods when a repo explicitly pins `PowerPlatform-Dataverse-Client<1.0`).
  - Inside `async def` routes (FastAPI/MCP), use `AsyncDataverseClient` (`PowerPlatform-Dataverse-Client[async]`) or `await asyncio.to_thread(...)`.
- **.NET (`Microsoft.PowerPlatform.Dataverse.Client` `1.2.x+`)**:
  - Inject `ServiceClient` / `IOrganizationServiceAsync2` as a singleton (reuse connection & `Clone()` for multi-threaded throughput; never `new ServiceClient` per request). Generate early-bound models with `pac modelbuilder build`.
- **Web API v9.2 Traps**:
  - Address collections via plural **`EntitySetName`** (`/api/data/v9.2/accounts`, `/opportunities`, `/incidents`), never singular logical names.
  - Bind lookups via **navigation property** (`"parentcustomerid_account@odata.bind": "/accounts(<guid>)"`), **never** read-only `"_parentcustomerid_value@odata.bind"` (`0x80048d19`).
  - `POST` and `PATCH` return `204 No Content` (ID in `OData-EntityId` header) unless `Prefer: return=representation` is sent.
  - Send `If-Match: *` on `PATCH` updates so a deleted/missing GUID is never accidentally upserted as a new record; use Alternate Keys (`PATCH /accounts(contoso_extkey='A100')`) for intentional idempotent `Upsert`.

## 3. Query Performance & Service Protection Limits
- **Never `SELECT *`**: Always specify `$select=col1,col2` in OData, explicit columns in SQL/FetchXML, and `new ColumnSet("col1", "col2")` in C# (`new ColumnSet(true)` is an anti-pattern).
- **Service Protection Throttling (5-Minute Sliding Window)**:
  - Limits per user per web server: **6,000 requests**, **20 minutes (1,200s) cumulative execution time**, and **52 concurrent requests**.
  - Always honor HTTP `429 Too Many Requests` (`Retry-After` header) with exponential backoff, size parallel worker threads dynamically from the **`x-ms-dop-hint`** response header (`RecommendedDegreesOfParallelism`), and prefer `CreateMultiple` / `UpdateMultiple` / `UpsertMultiple` (up to 100–1,000 homogeneous records, with `@odata.type` on each target) or `$batch` over chatty single-row loops.
- **Incremental Sync**: Use **Dataverse Change Tracking** (`Prefer: odata.track-changes` + `@odata.deltaLink` token) instead of polling `modifiedon >= ...` timestamps.

## 4. Server-Side C# `IPlugin` & Custom API Rules
- **Stateless Singleton**: Dataverse caches and shares `IPlugin` instances across concurrent threads and users. **Never** store `IOrganizationService`, `IPluginExecutionContext`, or per-request variables in class fields - use `private readonly` fields only for constructor configuration!
- **Pipeline Stages & Loop Guards**: Use `PreValidation` (10) for fast rejections outside SQL transactions, `PreOperation` (20) to mutate `Target` attributes before SQL save (never call `service.Update(target)` in PreOperation!), and `PostOperation` (40) for related-entity cascades or async integration. Always guard self-triggering updates with `context.Depth` / attribute-change checks.
- **2-Minute Sandbox**: Synchronous plug-ins hold SQL locks; enforce `<=15s` timeouts on outbound HTTP or offload external events to **Async PostOperation** / **Azure Service Bus `ServiceEndpoint`**. Throw `InvalidPluginExecutionException` for clean user/API error messages.

## 5. ALM (`pac` CLI), PCF & Model-Driven Client Scripts
- **Solutions & Publishers**: Always develop inside an unmanaged solution with a custom publisher prefix (`contoso_`, **never** `new_`). Unpack into Git with `pac solution unpack --packagetype Both` and deploy **Managed** solutions to QA/UAT/Prod using Deployment Settings JSON (Connection References + Azure Key Vault-backed Environment Variables, never plaintext secret `<defaultvalue>`s).
- **PCF & Client Scripts**: Build modern PCF controls as **Virtual controls** (`control-type="virtual"`) sharing host `React` (`16.14.0`) + `Fluent` (`9.46.2`) platform libraries. In model-driven JavaScript/TypeScript, always pass `executionContext` (`executionContext.getFormContext()`) and use async `Xrm.WebApi` - never removed `Xrm.Page` or synchronous `XMLHttpRequest`.
