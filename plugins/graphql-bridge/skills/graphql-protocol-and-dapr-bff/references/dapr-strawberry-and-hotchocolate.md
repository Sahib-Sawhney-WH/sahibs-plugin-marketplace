# Production Dapr + GraphQL BFF Blueprints (`Strawberry` & `HotChocolate 16`)

## 1. Python (`Strawberry` + FastAPI Lifespan-Shared `DaprClient` + Request-Scoped `DataLoader` + Workflow Mutation)

Manage a **single process-wide `dapr.aio.clients.DaprClient`** inside FastAPI's `lifespan` context (`app.state.dapr_client`) so gRPC channels to the local `daprd` sidecar are reused across requests, while instantiating **`DataLoader(..., max_batch_size=100)`** fresh inside `GraphQLContext` on **every HTTP request** so cached records never leak across tenants:

```python
from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal
import json
from typing import AsyncIterator, Callable, Coroutine, List, Optional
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


# --- Batched Dapr Service Invocation Loader Factory (Eliminates N+1!) ---
def make_balance_batch_fn(
    dapr_client: DaprClient,
) -> Callable[[List[str]], Coroutine[None, None, List[Money]]]:
    async def batch_load_balances_via_dapr(client_ids: List[str]) -> List[Money]:
        raw_keys = [cid.removeprefix("cli_") for cid in client_ids]
        resp = await dapr_client.invoke_method(
            app_id="billing-service",
            method_name="v1/accounts/batch-balances",
            data=json.dumps({"payer_refs": raw_keys}),
            http_verb="POST",
            content_type="application/json",
        )
        by_payer = json.loads(resp.text())  # {"8492": {"bal_cents": 14550, "iso_curr": "840"}}
        # Return exact input key order and length!
        return [map_legacy_billing_to_money(by_payer.get(rk, {})) for rk in raw_keys]

    return batch_load_balances_via_dapr


class GraphQLContext(BaseContext):
    def __init__(self, dapr_client: DaprClient, wf_client: DaprWorkflowClient) -> None:
        super().__init__()
        self.dapr_client = dapr_client
        self.wf_client = wf_client
        # CRITICAL: Request-scoped DataLoader with max_batch_size=100 prevents cross-tenant cache leaks and oversized batches!
        self.balance_loader = DataLoader(
            load_fn=make_balance_batch_fn(dapr_client),
            max_batch_size=100,
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Share one async DaprClient gRPC channel across the worker lifetime instead of opening per resolver!
    async with DaprClient() as dapr_client:
        app.state.dapr_client = dapr_client
        app.state.wf_client = DaprWorkflowClient()
        try:
            yield
        finally:
            close_fn = getattr(app.state.wf_client, "close", None)
            if callable(close_fn):
                res = close_fn()
                if hasattr(res, "__await__"):
                    await res


async def get_graphql_context(request: Request) -> GraphQLContext:
    return GraphQLContext(
        dapr_client=request.app.state.dapr_client,
        wf_client=request.app.state.wf_client,
    )


@strawberry.type
class Client:
    id: strawberry.ID
    full_name: str
    status: str

    @strawberry.field
    async def balance(self, info: strawberry.Info) -> Money:
        ctx: GraphQLContext = info.context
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
    async def client(self, info: strawberry.Info, id: strawberry.ID) -> Optional[Client]:
        ctx: GraphQLContext = info.context
        raw_num = str(id).removeprefix("cli_")
        resp = await ctx.dapr_client.invoke_method("crm-service", f"v1/customers/{raw_num}", http_verb="GET")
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
        ctx: GraphQLContext = info.context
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
app.include_router(GraphQLRouter(schema, context_getter=get_graphql_context), prefix="/graphql")
```

---

## 2. .NET 8/9/10 (`HotChocolate 16` + `Fusion 16` `.far` Archive + Source-Generated `[DataLoader]` + `DaprClient`)

In **Hot Chocolate 16 (Fusion v2)**, subgraphs use **`schema-settings.json`** (replacing Fusion 15's legacy `subgraph-config.json`) and compose into a **`.far` (Fusion Archive)** gateway package (replacing legacy `.fgp`):

```csharp
using Dapr.Client;
using GreenDonut;
using HotChocolate;
using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.DependencyInjection;

public sealed record BalanceDto(int BalCents, string IsoCurr);
public sealed record Money(decimal Amount, int AmountMinor, string Currency);
public sealed record ClientNode(string Id, string FullName);

public static class BillingDataLoaders
{
    [DataLoader]
    public static async Task<IReadOnlyDictionary<string, Money>> GetBalanceByClientIdAsync(
        IReadOnlyList<string> clientIds,
        DaprClient daprClient,
        CancellationToken ct)
    {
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

public sealed class Query
{
    public ClientNode GetClient(string id) => new(id, "Ada Lovelace");
}

public static class SubgraphAndFusionRegistration
{
    public static void ConfigureSubgraph(WebApplicationBuilder builder)
    {
        builder.Services.AddDaprClient();
        builder.Services.AddGraphQLServer()
            .AddQueryType<Query>()
            .AddMaxExecutionDepthRule(8)
            .ModifyCostOptions(o =>
            {
                o.EnforceCostLimits = true;
                o.MaxFieldCost = 2000;
                o.MaxTypeCost = 2000;
            });
    }

    public static void ConfigureFusion16Gateway(WebApplicationBuilder builder)
    {
        // Hot Chocolate 16 / Fusion 16 loads a .far (Fusion Archive), NOT a legacy v15 .fgp package!
        builder.Services
            .AddFusionGatewayServer()
            .ConfigureFromFile("./gateway.far");
    }
}
```

### Hot Chocolate 16 Subgraph `schema-settings.json` & v15 -> v16 Migration

```json
{
  "name": "billing-acl-subgraph",
  "transports": {
    "http": {
      "url": "http://localhost:3500/v1.0/invoke/billing-acl-subgraph/method/graphql"
    }
  }
}
```

- **Migrating from Fusion 15 (`subgraph-config.json` + `.fgp`)**:
  1. Convert subgraph configs to `schema-settings.json`:
     `dnx ChilliCream.Nitro.CommandLine fusion migrate subgraph-config`
  2. Compose into a `.far` archive (`fusion compose -p ./gateway.far`).
  3. Publish `.fgp` and `.far` side-by-side **only** during rolling Fusion 15 -> Fusion 16 gateway cutovers; delete `.fgp` artifacts once all gateway replicas run Hot Chocolate 16.
