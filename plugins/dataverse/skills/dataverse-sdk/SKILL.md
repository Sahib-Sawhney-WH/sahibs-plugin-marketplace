---
name: dataverse-sdk
description: "Guides Microsoft Dataverse SDK development in Python (PowerPlatform-Dataverse-Client v1.x sync/async namespaces & DataFrames) and .NET (ServiceClient, AzAuth Managed Identity & pac modelbuilder), including Service Protection 429 retry and x-ms-dop-hint concurrency."
---

# Microsoft Dataverse Official SDKs (Python v1.2+ & .NET `ServiceClient`)

Production guide for Microsoft's official Python (`PowerPlatform-Dataverse-Client >= 1.2.0` GA `1.x` line) and .NET (`Microsoft.PowerPlatform.Dataverse.Client >= 1.2.x`) SDKs.

## 1. Python SDK (`PowerPlatform-Dataverse-Client >= 1.2.0` GA)

> **Version Check First**: In the GA `1.x` line (`v1.0.0` - `v1.2.0+`), Microsoft replaced the flat `0.x` beta methods (`client.get`, `client.create`, `client.list_tables`, `client.query_sql`) with **explicit namespaces** (`client.records`, `client.query`, `client.tables`, `client.files`, `client.batch`, `client.dataframe`) and added native **`AsyncDataverseClient`**. If maintaining an existing repo, check `pyproject.toml` / `requirements.txt` first (`dataverse-migrate --dry-run` upgrades `0.x` code).

### Install
```bash
# Sync client (GA 1.x line, v1.2.0+)
pip install "PowerPlatform-Dataverse-Client>=1.2.0,<2.0.0" "azure-identity>=1.19.0"

# Async client (for FastAPI, MCP servers, async workers)
pip install "PowerPlatform-Dataverse-Client[async]>=1.2.0,<2.0.0" "azure-identity>=1.19.0" aiohttp
```

### Sync & Async Quick Start (Keyless `DefaultAzureCredential`)
```python
from azure.identity import DefaultAzureCredential
from PowerPlatform.Dataverse.client import DataverseClient

credential = DefaultAzureCredential()

with DataverseClient("https://contoso.crm.dynamics.com", credential) as client:
    # 1. Create & Retrieve (returns None on 404 instead of raising)
    acct_id = client.records.create("account", {"name": "Contoso Ltd", "telephone1": "555-0100"})
    acct = client.records.retrieve("account", acct_id, select=["name", "telephone1"])

    # 2. Update & Delete
    client.records.update("account", acct_id, {"telephone1": "555-0199"})
    client.records.delete("account", acct_id)
```

### Async FastAPI / Microservice Pattern (`AsyncDataverseClient`)
```python
from azure.identity.aio import DefaultAzureCredential
from PowerPlatform.Dataverse.aio import AsyncDataverseClient

async def fetch_active_accounts() -> list[dict]:
    async with DefaultAzureCredential() as cred:
        async with AsyncDataverseClient("https://contoso.crm.dynamics.com", cred) as client:
            return await client.records.list(
                "account",
                select=["accountid", "name", "revenue"],
                filter="statecode eq 0",
                top=100,
            )
```

### Python v1.x Namespace Cheat Sheet
- `client.records`: `create`, `retrieve`, `update`, `delete`, `list`, `list_pages`, plus bulk `CreateMultiple` / `UpdateMultiple` / `UpsertMultiple`
- `client.query`: Fluent `QueryBuilder` (`col("revenue") > 100_000`) and read-only SQL execution (use Web API `?fetchXml=` or MCP `dataverse_query_fetchxml` for FetchXML)
- `client.tables`: `list`, `get`, `create`, `add_columns`, `delete_columns`, and `1:N` / `N:N` relationships
- `client.files`: Upload/download to Dataverse File & Image columns with automatic `>120 MB` block chunking
- `client.batch`: Group multiple requests and atomic transactional changesets into a single `$batch` HTTP call
- `client.dataframe`: Read/write Dataverse tables and SQL queries directly as `pandas.DataFrame` objects

---

## 2. .NET Enterprise SDK (`Microsoft.PowerPlatform.Dataverse.Client`)

```bash
dotnet add package Microsoft.PowerPlatform.Dataverse.Client
dotnet add package Microsoft.PowerPlatform.Dataverse.Client.AzAuth
```

### Keyless Managed Identity + Thread-Safe `Clone()` Throughput
```csharp
using Azure.Identity;
using Microsoft.PowerPlatform.Dataverse.Client;
using Microsoft.Xrm.Sdk;
using Microsoft.Xrm.Sdk.Query;

// Singleton ServiceClient registered in DI (uses AzAuth + DefaultAzureCredential!)
var credential = new DefaultAzureCredential();
var envUri = new Uri("https://contoso.crm.dynamics.com");

using var serviceClient = new ServiceClient(
    envUri,
    tokenProviderFunction: async _ =>
        (await credential.GetTokenAsync(
            new Azure.Core.TokenRequestContext(new[] { $"{envUri.GetLeftPart(UriPartial.Authority)}/.default" })
        )).Token,
    useUniqueInstance: true
);

// Scale parallel batches using server-provided RecommendedDegreesOfParallelism (x-ms-dop-hint)!
int dop = Math.Max(1, serviceClient.RecommendedDegreesOfParallelism);
await Parallel.ForEachAsync(batches, new ParallelOptions { MaxDegreeOfParallelism = dop }, async (batch, ct) =>
{
    using var clone = serviceClient.Clone(); // Lightweight pooled clone sharing auth/metadata!
    await clone.ExecuteAsync(batch, ct);
});
```

Generate strongly-typed early-bound C# entity & message classes via Power Platform CLI:
```bash
pac modelbuilder build --outdirectory ./Models --namespace Contoso.Dataverse.Models --serviceContextName OrgContext
```

---

## References
- [references/auth-patterns.md](./references/auth-patterns.md) - Keyless Managed Identity, Application Users, Client Certificates, `CallerObjectId` impersonation
- [references/crud-examples.md](./references/crud-examples.md) - v1.2+ CRUD, `@odata.bind` lookups, Alternate Key `Upsert`, `CreateMultiple`, `$batch` transactions
- [references/error-handling.md](./references/error-handling.md) - `HttpError`, `429 Retry-After` backoff, `x-ms-dop-hint`, and Service Protection limits
- [references/sdk-v0-to-v1-migration-and-troubleshooting.md](./references/sdk-v0-to-v1-migration-and-troubleshooting.md) - Retired `0.x` -> `1.2+` replacement matrix, Forbidden APIs table, and `429` / `0x80040265` / `PrincipalObjectAccess` / 2-minute plug-in timeout runbooks
- [../dataverse-shared/versions-and-limits.md](../dataverse-shared/versions-and-limits.md) & [../dataverse-shared/error-codes.md](../dataverse-shared/error-codes.md)
