# Microsoft Dataverse Static Audit Rulebook (`DDV-*`, `DSOL-*`, `DPCF-*`)

## 1. Authentication, SDK & OData Rules (`DDV-AUTH-*`, `DDV-PY-*`, `DDV-ODATA-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DDV-AUTH-001` | critical | Entra OAuth scope includes `/api/data/v9.x/.default` | Fails at runtime with `AADSTS500011` (resource principal not found) | Use root org URL scope `https://<org>.crm.dynamics.com/.default` |
| `DDV-AUTH-002` | critical | Hardcoded `client_secret` or `ClientSecret=` literal in source code | Credential leak in Git | Switch to `DefaultAzureCredential` / Managed Identity (`AzAuth`) or Key Vault |
| `DDV-PY-001` | critical | Flat v0 beta methods (`client.query_sql`, `client.list_tables`, `client.get_table_info`) called without a `<1.0` SDK pin | `PowerPlatform-Dataverse-Client >= 1.0.0` GA moved APIs into `client.records`, `client.query`, `client.tables` | Migrate to v1.x namespaces (`dataverse-migrate --dry-run`) or pin `<1.0` |
| `DDV-PY-002` | warning | Synchronous `DataverseClient` called directly inside `async def` route | Blocks FastAPI / asyncio event loop during HTTP & `429` waits | Use `AsyncDataverseClient` (`PowerPlatform-Dataverse-Client[async]`) or `asyncio.to_thread` |
| `DDV-ODATA-001` | critical | Lookup binding uses read-only `"_<field>_value@odata.bind"` | Fails with `0x80048d19` (`Undeclared property`) | Bind via schema-cased Navigation Property (`"parentcustomerid_account@odata.bind"`) |
| `DDV-ODATA-002` | warning | Query omits `$select` or uses `new ColumnSet(true)` / `SELECT *` | Pulls 100+ columns, slows SQL, and exhausts the 20-min Service Protection execution window | Specify explicit columns in `$select` / `ColumnSet(...)` / `SELECT` |
| `DDV-ODATA-003` | warning | Web API path uses singular table name (`/api/data/v9.2/account`, `/opportunity`) | OData endpoints use plural `EntitySetName` (`/accounts`, `/opportunities`) and 404 on singular names | Use plural `EntitySetName` |
| `DDV-ODATA-004` | warning | Row-by-row loop >50 writes with no `CreateMultiple`/`UpdateMultiple`/`$batch` and no `429 Retry-After` handler | Exhausts 6,000-request / 5-min Service Protection quota | Batch 100–500 rows with `CreateMultiple`/`UpsertMultiple` and honor `Retry-After` + `x-ms-dop-hint` |

---

## 2. C# `IPlugin` & Client Script Rules (`DDV-PLG-*`, `DDV-JS-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DDV-PLG-001` | critical | Mutable non-`readonly` instance field on C# `IPlugin` class | `IPlugin` instances are cached singletons shared across concurrent threads & users - leaks data across users! | Keep fields `private readonly` (constructor config only); store per-request state in local variables |
| `DDV-PLG-002` | warning | `IPlugin` calls `service.Update`/`Create`/`Delete` with no `context.Depth` or delta guard, OR calls `service.Update(target)` in Stage 20 `PreOperation` | Causes extra SQL round-trips or infinite recursion (`0x80040251` at `Depth > 8`) | Mutate `Target` in-memory in `PreOperation`; check `context.Depth` & Filtering Attributes in `PostOperation` |
| `DDV-PLG-003` | warning | `IPlugin` creates `new HttpClient()` without explicit short `Timeout` (`<=15s`) | Holds SQL locks inside synchronous transactions up to the 2-minute sandbox kill limit (`0x8004418d`) | Set `Timeout = TimeSpan.FromSeconds(15)` and offload webhooks to Async `PostOperation` or Service Bus |
| `DDV-JS-001` | critical | `Xrm.Page` or synchronous `XMLHttpRequest(..., false)` in model-driven client scripts | `Xrm.Page` is removed and sync XHR freezes the browser UI | Pass `executionContext` (`executionContext.getFormContext()`) and await `Xrm.WebApi` |

---

## 3. Solution ALM & PCF Manifest Rules (`DSOL-*`, `DPCF-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DSOL-001` | critical | Malformed `Solution.xml` or missing `UniqueName`, numeric `Version`, or `CustomizationPrefix` | Fails `pac solution pack` / import | Fix `Solution.xml` metadata |
| `DSOL-002` | warning | `<CustomizationPrefix>new</CustomizationPrefix>` in `Solution.xml` | Default `new_` prefix collides across vendors/environments | Initialize a dedicated Publisher prefix (`contoso`) |
| `DSOL-003` | critical | Plaintext secret committed in `environmentvariabledefinition.xml` `<defaultvalue>` or deployment settings JSON | Leaks credentials across Git and target environments | Use Secret variable (`100000005`) referencing Azure Key Vault path |
| `DSOL-004` | warning | Empty `ConnectionId` in deployment settings `ConnectionReferences` | Cloud flows fail to activate upon Managed Solution import | Supply pre-created Service Principal `ConnectionId` |
| `DPCF-001` | critical | Invalid `ControlManifest.Input.xml` (`namespace`, `constructor`, `version`, or missing `<property>`/`<data-set>`) | Breaks `npm run build` / `pac pcf push` | Fix `<control>` attributes and property bindings |
| `DPCF-002` | warning | `control-type="virtual"` PCF omits `<platform-library name="React" version="16.14.0" />` | Bundles duplicate React runtime or fails virtual host mounting | Declare `React` (`16.14.0`) and `Fluent` (`9.46.2`) `<platform-library>` entries |
