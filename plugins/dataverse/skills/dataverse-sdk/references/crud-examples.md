# Dataverse v1.x CRUD, Lookups, Upsert, Bulk `CreateMultiple` & `$batch`

## 1. Single-Record CRUD (`PowerPlatform-Dataverse-Client >= 1.0.0`)

```python
from PowerPlatform.Dataverse.client import DataverseClient

with DataverseClient(base_url, credential) as client:
    # Create
    account_id = client.records.create(
        "account",
        {"name": "Contoso Ltd", "telephone1": "555-0100"},
    )

    # Retrieve (always pass explicit `select`!)
    acct = client.records.retrieve(
        "account",
        account_id,
        select=["accountid", "name", "telephone1"],
    )

    # Update & Delete
    client.records.update("account", account_id, {"telephone1": "555-0199"})
    client.records.delete("account", account_id)
```

---

## 2. Setting & Clearing Lookups (`@odata.bind` Navigation Property Rule)

> **Critical (`DDV-ODATA-001`)**: Always bind using the **Navigation Property `SchemaName`** (`parentcustomerid_account@odata.bind` or custom `contoso_ProjectId@odata.bind`), **NEVER** the read-only `_<attribute>_value` field!

```python
# Standard polymorphic Customer lookup on Contact -> Account:
contact_id = client.records.create(
    "contact",
    {
        "firstname": "Jane",
        "lastname": "Doe",
        "parentcustomerid_account@odata.bind": f"/accounts({account_id})",
    },
)

# Custom lookup on contoso_task -> contoso_project (note SchemaName casing!):
task_id = client.records.create(
    "contoso_task",
    {
        "contoso_name": "Design schema",
        "contoso_ProjectId@odata.bind": f"/contoso_projects({project_id})",
    },
)

# Clear (disassociate) a single-valued lookup via DELETE $ref:
# DELETE /api/data/v9.2/contacts(<contact_id>)/parentcustomerid_account/$ref
```

---

## 3. Idempotent `Upsert` via Alternate Keys (Zero Duplicate Syncs)

Define an Alternate Key (e.g., `contoso_externalid`) on your table, then `PATCH` by key instead of querying first:
```http
PATCH /api/data/v9.2/accounts(contoso_externalid='ERP-10042') HTTP/1.1
OData-MaxVersion: 4.0
OData-Version: 4.0
Content-Type: application/json

{
  "name": "Contoso Manufacturing",
  "telephone1": "555-0142"
}
```
- Add `If-None-Match: *` to **insert only** (returns `412 Precondition Failed` if key exists).
- Add `If-Match: *` on GUID `PATCH /accounts(<guid>)` to **update only** (returns `404` instead of creating a phantom row if the GUID was deleted).

---

## 4. High-Throughput Bulk Operations (`CreateMultiple` / `UpdateMultiple` / `UpsertMultiple`)

Prefer `CreateMultiple` / `UpdateMultiple` / `UpsertMultiple` (100–500 rows per request) over `ExecuteMultiple` - every item in `Targets` **must** include `"@odata.type": "Microsoft.Dynamics.CRM.<logical_name>"`:

```http
POST /api/data/v9.2/contoso_telemetrylogs/Microsoft.Dynamics.CRM.CreateMultiple HTTP/1.1
Content-Type: application/json

{
  "Targets": [
    {
      "@odata.type": "Microsoft.Dynamics.CRM.contoso_telemetrylog",
      "contoso_name": "Event 1",
      "partitionid": "tenant-a"
    },
    {
      "@odata.type": "Microsoft.Dynamics.CRM.contoso_telemetrylog",
      "contoso_name": "Event 2",
      "partitionid": "tenant-a"
    }
  ]
}
```

---

## 5. Atomic Multi-Table Transactions (`$batch` Changesets)

When creating an `account` + child `contact` + `opportunity` atomically so all roll back if any step fails, wrap them in a `multipart/mixed; boundary=changeset_<uuid>` inside `POST /api/data/v9.2/$batch` (or use `client.batch` in Python / `ExecuteTransactionRequest` in C#). Reference earlier items in the same changeset via `$1` (`"parentcustomerid_account@odata.bind": "$1"`).
