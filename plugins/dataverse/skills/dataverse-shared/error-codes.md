# Microsoft Dataverse & Entra Error Code Reference

Quick lookup for common Dataverse Web API, `OrganizationServiceFault`, and Entra ID error codes.

| Error Code / HTTP | Name / Symptom | Root Cause | Exact Fix |
| :--- | :--- | :--- | :--- |
| `AADSTS500011` (`400`) | Resource principal `.../api/data/v9.2` not found | OAuth scope included `/api/data/v9.2/.default` | Request token for root `https://<org>.crm.dynamics.com/.default` |
| `AADSTS7000215` (`401`) | Invalid client secret provided | Passed Secret **ID** instead of Secret **Value**, or secret expired | Use Secret **Value** or switch to keyless Managed Identity / Certificate |
| `0x80072560` (`403`) | User is not a member of the organization | Entra Service Principal has a valid token, but no **Application User** exists in Dataverse | Create Application User in Power Platform Admin Center -> Environments -> Settings -> Application users and assign a Security Role |
| `0x80040220` (`403`) | `SecLib::AccessCheckEx2 failed` (Missing `prvRead...` / `prvCreate...` / `prvAppendTo...`) | User/App User lacks privilege (often missing **`Append`** + **`AppendTo`** when setting a Lookup!) | Grant `Append` on child table AND `AppendTo` on parent referenced table in the Security Role |
| `0x80048d19` (`400`) | Undeclared property `_<field>_value` | Payload used `"_parentaccountid_value@odata.bind"` instead of navigation property | Use schema-cased navigation property (e.g. `"parentcustomerid_account@odata.bind": "/accounts(<guid>)"` or `"contoso_ProjectId@odata.bind"`) |
| `0x80040217` (`404`) | Entity with Id does not exist (or 404 on singular URL) | Record deleted, wrong environment, OR URL used singular `/account` instead of `/accounts` | Verify plural `EntitySetName` via `EntityDefinitions` and check GUID |
| `0x80060888` (`400`) | Resource not found for the segment | Typo in EntitySetName, Custom API name, or navigation property case | Query `EntityDefinitions(LogicalName='...')?$select=EntitySetName` and check navigation property `SchemaName` (case-sensitive in `@odata.bind`!) |
| `0x80040237` (`409` / `412`) | Duplicate record / Alternate Key violation (or `If-None-Match: *` collision) | Duplicate key or optimistic concurrency `ETag` mismatch (`@odata.etag`) | Use Alternate Key `PATCH` (`Upsert`) without `If-None-Match`, or re-read latest `@odata.etag` |
| `0x80072321` / `0x80072322` / `0x80072326` (`429`) | Combined execution time / request count / concurrency exceeded | Crossed 6,000 reqs, 1,200s execution time, or 52 concurrent reqs in 5-min window | Sleep for `Retry-After` seconds, add `$select`, batch via `CreateMultiple`/`UpdateMultiple`, and cap threads to `x-ms-dop-hint` |
| `0x80040265` (`400`) | `ISV code aborted the operation` | Synchronous C# `IPlugin` threw `InvalidPluginExecutionException` | Read plug-in error message and check `PluginTraceLog` (`plugintracelogs`) |
| `0x8004418d` (`500`) | Sandbox worker exceeded 2-minute timeout | Synchronous plug-in stalled on slow SQL query or external HTTP call | Add explicit `$select`/indexes, set `HttpClient.Timeout <= 15s`, or move integration to Async PostOperation / Service Bus |
| `0x80040251` (`500`) | Infinite loop detected (`Depth > 8`) | Plug-in or workflow updated the same entity repeatedly without a depth/delta guard | Add `if (context.Depth > 1) return;` or filter **Filtering Attributes** on the plug-in step registration |
