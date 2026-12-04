---
name: dataverse-python-apps
description: "Builds production Python applications, FastAPI microservices, pandas DataFrame ETL pipelines, and Change Tracking delta workers using PowerPlatform-Dataverse-Client v1.x (DataverseClient & AsyncDataverseClient)."
---

# Python Applications & Data Pipelines on Microsoft Dataverse

## 1. FastAPI Lifespan Architecture (`AsyncDataverseClient` + Keyless Auth)

> **Event-Loop Rule (`DDV-PY-002`)**: Never call synchronous `DataverseClient` directly inside `async def` FastAPI routes! Share one `AsyncDataverseClient` in FastAPI `lifespan` (or wrap sync calls in `await asyncio.to_thread(...)`).

```python
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from azure.identity.aio import DefaultAzureCredential
from PowerPlatform.Dataverse.aio import AsyncDataverseClient


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with DefaultAzureCredential() as cred:
        async with AsyncDataverseClient(os.environ["DATAVERSE_URL"], cred) as dv:
            app.state.dv = dv
            yield


app = FastAPI(title="Dataverse Accounts API", lifespan=lifespan)


class AccountCreate(BaseModel):
    name: str
    telephone1: str | None = None


@app.get("/accounts")
async def list_accounts(request: Request, top: int = 50):
    dv: AsyncDataverseClient = request.app.state.dv
    return await dv.records.list(
        "account",
        select=["accountid", "name", "telephone1"],
        filter="statecode eq 0",
        top=min(top, 500),
    )


@app.get("/accounts/{account_id}")
async def get_account(account_id: str, request: Request):
    dv: AsyncDataverseClient = request.app.state.dv
    record = await dv.records.retrieve(
        "account",
        account_id,
        select=["accountid", "name", "telephone1"],
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return record


@app.post("/accounts", status_code=201)
async def create_account(payload: AccountCreate, request: Request):
    dv: AsyncDataverseClient = request.app.state.dv
    rec_id = await dv.records.create("account", payload.model_dump(exclude_none=True))
    return {"accountid": rec_id}
```

---

## 2. Pandas `DataFrame` Analytics & Bulk ETL (`client.dataframe`)

`PowerPlatform-Dataverse-Client >= 1.0.0` includes native `client.dataframe` integration:
```python
from azure.identity import DefaultAzureCredential
from PowerPlatform.Dataverse.client import DataverseClient

with DataverseClient(os.environ["DATAVERSE_URL"], DefaultAzureCredential()) as client:
    # Read SQL projection directly into a pandas DataFrame!
    df = client.dataframe.sql(
        "SELECT TOP 1000 accountid, name, revenue, industrycode FROM account WHERE statecode = 0"
    )
    df["revenue_musd"] = df["revenue"].fillna(0) / 1_000_000
```

---

## References
- [references/fastapi-and-etl-patterns.md](./references/fastapi-and-etl-patterns.md) - Idempotent Alternate Key Upsert pipelines, Dapr Workflow + Dataverse activity patterns, and pytest mocking
- [../dataverse-sdk/references/sdk-v0-to-v1-migration-and-troubleshooting.md](../dataverse-sdk/references/sdk-v0-to-v1-migration-and-troubleshooting.md) - `PowerPlatform-Dataverse-Client` `v0.x -> v1.2+` migration matrix, Forbidden APIs, and `429` throttling runbooks
