# FastAPI, Durable ETL & Testing Patterns for Python + Dataverse

## 1. Idempotent Batch ETL Pipeline (Alternate Keys + `UpsertMultiple`)

When syncing external ERP/CRM records into Dataverse:
1. Define an Alternate Key (`contoso_externalid`) on the target table.
2. Chunk incoming records into batches of **100–250 rows**.
3. Include `"@odata.type": "Microsoft.Dynamics.CRM.<logical_name>"` alongside the Alternate Key attribute (`"contoso_externalid": "<val>"`) directly on each target entity object in `UpsertMultiple` so retries are **100% idempotent**!
4. Read `x-ms-dop-hint` from response headers to bound `asyncio.Semaphore(dop)` concurrency without triggering `429` throttling.

---

## 2. Pairing Dataverse with Durable Workflows (Dapr / Azure Functions)

When orchestrating multi-step business workflows (e.g., D365 Case intake -> AI extraction -> ERP order creation -> Dataverse update):
- Keep all `DataverseClient` / Web API calls inside **idempotent workflow Activities** (never inside deterministic workflow orchestrators).
- Pass deterministic Alternate Keys (`f"{workflow_instance_id}:{step_name}"`) so activity retries never create duplicate Dataverse rows!

---

## 3. Unit Testing Without a Live Dataverse Environment (`pytest`)

Inject the Dataverse repository/protocol interface or mock `AsyncDataverseClient.records` with `unittest.mock.AsyncMock` so unit tests run in `<50ms` in CI without live Entra credentials.
