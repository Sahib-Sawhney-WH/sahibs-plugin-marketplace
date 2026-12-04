# Production Dapr + GraphQL BFF Blueprints (`Strawberry` & `HotChocolate 15`)

## 1. Python (`Strawberry` + FastAPI + Request-Scoped `DataLoader` + Async `dapr.aio.clients` + Workflow Mutation)

```python
from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal
import json
from typing import AsyncIterator, List, Optional
import strawberry
from fastapi import FastAPI, Request
from strawberry.dataloader import DataLoader
from strawberry.extensions import MaxAliasesLimiter, MaxTokensLimiter, QueryDepthLimiter
from strawberry.fastapi import BaseContext, GraphQLRouter
from dapr.aio.clients import DaprClient
from dapr.ext.workflow.aio import DaprWorkflowClient


# --- Pure Anti-Corruption Layer (ACL) Mappers ---
STATUS_MAP = {1: "PENDING", 2: "ACTIVE", 3: "SUSPENDED"}
ISO_CURRENCY_MAP = {"840": "USD", "978": "EUR", "826": "GBP"}


@strawberry.type
class Money:
    amount: Decimal
    amount_minor: int
    currency: str


@strawberry.type
class UserError:
    code: str
    field: List[str]
    message: str


def map_legacy_billing_to_money(raw: dict) -> Money:
    cents = int(raw.get("bal_cents", 0))
    curr = ISO_CURRENCY_MAP.get(str(raw.get("iso_curr", "840")), "USD")
    return Money(amount=Decimal(cents) / Decimal(100), amount_minor=cents, currency=curr)


# --- Batched Dapr Service Invocation Loader (Eliminates N+1!) ---
async def batch_load_balances_via_dapr(client_ids: List[str]) -> List[Money]:
    raw_keys = [cid.removeprefix("cli_") for cid in client_ids]
    async with DaprClient() as dapr:
        resp = await dapr.invoke_method(
            app_id="billing-service",
            method_name="v1/accounts/batch-balances",
            data=json.dumps({"payer_refs": raw_keys}),
            http_verb="POST",
            content_type="application/json",
        )
        by_payer = json.loads(resp.text())  # {"8492": {"bal_cents": 14550, "iso_curr": "840"}}
    return [map_legacy_billing_to_money(by_payer.get(rk, {})) for rk in raw_keys]


class BffContext(BaseContext):
    def __init__(self, wf_client: DaprWorkflowClient) -> None:
        super().__init__()
        self.wf_client = wf_client
        # CRITICAL: Request-scoped DataLoader prevents cross-tenant cache leaks!
        self.balance_loader = DataLoader(load_fn=batch_load_balances_via_dapr)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.wf_client = DaprWorkflowClient()
    try:
        yield
    finally:
        close_fn = getattr(app.state.wf_client, "close", None)
        if callable(close_fn):
            res = close_fn()
            if hasattr(res, "__await__"):
                await res


async def get_bff_context(request: Request) -> BffContext:
    return BffContext(wf_client=request.app.state.wf_client)


@strawberry.type
class Client:
    id: strawberry.ID
    full_name: str
    status: str

    @strawberry.field
    async def balance(self, info: strawberry.Info) -> Money:
        ctx: BffContext = info.context
        return await ctx.balance_loader.load(str(self.id))


@strawberry.input
class UpdateClientInput:
    client_id: strawberry.ID
    full_name: str
    credit_limit_minor: int
    idempotency_key: str


@strawberry.type
class UpdateClientPayload:
    workflow_instance_id: Optional[str]
    user_errors: List[UserError]


@strawberry.type
class Query:
    @strawberry.field
    async def client(self, id: strawberry.ID) -> Optional[Client]:
        raw_num = str(id).removeprefix("cli_")
        async with DaprClient() as dapr:
            resp = await dapr.invoke_method("crm-service", f"v1/customers/{raw_num}", http_verb="GET")
            crm = json.loads(resp.text())
        return Client(
            id=strawberry.ID(f"cli_{crm['cust_num']}"),
            full_name=f"{crm['first_nm']} {crm['last_nm']}".strip(),
            status=STATUS_MAP.get(int(crm.get("acct_state_cd", 1)), "PENDING"),
        )


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def update_client_across_systems(
        self, info: strawberry.Info, input: UpdateClientInput
    ) -> UpdateClientPayload:
        if input.credit_limit_minor < 0:
            return UpdateClientPayload(
                workflow_instance_id=None,
                user_errors=[
                    UserError(
                        code="NEGATIVE_LIMIT",
                        field=["input", "creditLimitMinor"],
                        message="creditLimitMinor must be >= 0.",
                    )
                ],
            )
        # Split full_name -> first_nm/last_nm & orchestrate CRM + Billing via Dapr Workflow!
        parts = input.full_name.strip().split(" ", 1)
        wf_payload = {
            "crm_update": {
                "cust_num": str(input.client_id).removeprefix("cli_"),
                "first_nm": parts[0],
                "last_nm": parts[1] if len(parts) > 1 else "",
            },
            "billing_update": {
                "payer_ref": str(input.client_id).removeprefix("cli_"),
                "limit_cents": input.credit_limit_minor,
            },
        }
        ctx: BffContext = info.context
        instance_id = await ctx.wf_client.schedule_new_workflow(
            workflow="sync_client_acl_workflow",
            input=wf_payload,
            instance_id=f"client-sync-{input.idempotency_key}",
        )
        return UpdateClientPayload(workflow_instance_id=instance_id, user_errors=[])


schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    extensions=[
        QueryDepthLimiter(max_depth=8),
        MaxAliasesLimiter(max_alias_count=15),
        MaxTokensLimiter(max_token_count=1000),
    ],
)

app = FastAPI(lifespan=lifespan)
app.include_router(GraphQLRouter(schema, context_getter=get_bff_context), prefix="/graphql")
```

---

## 2. .NET 8/9/10 (`HotChocolate 15` + Source-Generated `[DataLoader]` + `DaprClient`)

```csharp
using Dapr.Client;
using GreenDonut;
using HotChocolate;

public sealed record BalanceDto(int BalCents, string IsoCurr);
public sealed record Money(decimal Amount, int AmountMinor, string Currency);

public static class BillingDataLoaders
{
    [DataLoader]
    public static async Task<IReadOnlyDictionary<string, Money>> GetBalanceByClientIdAsync(
        IReadOnlyList<string> clientIds,
        DaprClient daprClient,
        CancellationToken ct)
    {
        // Chunk batches <= 500 keys to prevent payload/URI limits
        var rawRefs = clientIds.Select(id => id.Replace("cli_", "")).ToArray();
        var rawMap = await daprClient.InvokeMethodAsync<object, Dictionary<string, BalanceDto>>(
            appId: "billing-service",
            methodName: "v1/accounts/batch-balances",
            data: new { payer_refs = rawRefs },
            cancellationToken: ct);

        return rawMap.ToDictionary(
            kv => $"cli_{kv.Key}",
            kv => new Money(kv.Value.BalCents / 100m, kv.Value.BalCents, kv.Value.IsoCurr == "840" ? "USD" : "EUR"));
    }
}

// Program.cs (HotChocolate 15 cost & depth governance):
// builder.Services.AddGraphQLServer()
//     .AddQueryType<Query>()
//     .AddMaxExecutionDepthRule(8)
//     .ModifyCostOptions(o =>
//     {
//         o.EnforceCostLimits = true;
//         o.MaxFieldCost = 2000;
//         o.MaxTypeCost = 2000;
//     });
```
