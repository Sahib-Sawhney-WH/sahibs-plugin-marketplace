# TypeScript `Pothos`, Go `gqlgen`, Real-Time Subscriptions, Pre-Signed Uploads & `N+1` Testing

## 1. TypeScript (`@pothos/core` + `dataloader` + `@dapr/dapr` + `ApolloServer`) Blueprint

Share a single `DaprClient` across the Node.js process, instantiate `new DataLoader(..., { maxBatchSize: 100 })` **per HTTP request** inside `context`, enforce `depthLimit(8)`, and gate introspection behind `process.env.NODE_ENV !== "production"`:

```typescript
import { ApolloServer } from "@apollo/server";
import { startStandaloneServer } from "@apollo/server/standalone";
import { DaprClient, HttpMethod } from "@dapr/dapr";
import SchemaBuilder from "@pothos/core";
import DataLoader from "dataloader";
import depthLimit from "graphql-depth-limit";

interface MoneyShape {
  amount: string;
  amountMinor: number;
  currency: string;
}

interface ClientShape {
  id: string;
  fullName: string;
  status: "PENDING" | "ACTIVE" | "SUSPENDED";
}

interface RawBalanceDto {
  bal_cents?: number;
  iso_curr?: string;
}

interface GraphQLContext {
  daprClient: DaprClient;
  balanceLoader: DataLoader<string, MoneyShape>;
  tenantId: string;
}

const STATUS_BY_CODE: Record<number, ClientShape["status"]> = {
  1: "PENDING",
  2: "ACTIVE",
  3: "SUSPENDED",
};
const CURRENCY_BY_ISO: Record<string, string> = { "840": "USD", "978": "EUR", "826": "GBP" };

function mapRawBalance(raw?: RawBalanceDto): MoneyShape {
  const minor = Number(raw?.bal_cents ?? 0);
  const currency = CURRENCY_BY_ISO[String(raw?.iso_curr ?? "840")] ?? "USD";
  return { amount: (minor / 100).toFixed(2), amountMinor: minor, currency };
}

function createBalanceLoader(daprClient: DaprClient, tenantId: string): DataLoader<string, MoneyShape> {
  return new DataLoader<string, MoneyShape>(
    async (clientIds: readonly string[]) => {
      const payerRefs = clientIds.map((cid) => cid.replace(/^cli_/, ""));
      const rawMap = (await daprClient.invoker.invoke(
        "billing-service",
        "v1/accounts/batch-balances",
        HttpMethod.POST,
        { payer_refs: payerRefs, tenant_id: tenantId },
      )) as Record<string, RawBalanceDto>;
      // Preserve exact input key order and length!
      return payerRefs.map((ref) => mapRawBalance(rawMap[ref]));
    },
    { maxBatchSize: 100 },
  );
}

const builder = new SchemaBuilder<{
  Context: GraphQLContext;
  Objects: { Money: MoneyShape; Client: ClientShape };
}>({});

const MoneyRef = builder.objectRef<MoneyShape>("Money").implement({
  fields: (t) => ({
    amount: t.exposeString("amount"),
    amountMinor: t.exposeInt("amountMinor"),
    currency: t.exposeString("currency"),
  }),
});

const ClientRef = builder.objectRef<ClientShape>("Client").implement({
  fields: (t) => ({
    id: t.exposeID("id"),
    fullName: t.exposeString("fullName"),
    status: t.exposeString("status"),
    balance: t.field({
      type: MoneyRef,
      resolve: (parent, _args, ctx) => ctx.balanceLoader.load(parent.id),
    }),
  }),
});

builder.queryType({
  fields: (t) => ({
    client: t.field({
      type: ClientRef,
      nullable: true,
      args: { id: t.arg.id({ required: true }) },
      resolve: async (_root, args, ctx) => {
        const rawNum = String(args.id).replace(/^cli_/, "");
        const crm = (await ctx.daprClient.invoker.invoke(
          "crm-service",
          `v1/customers/${rawNum}`,
          HttpMethod.GET,
        )) as { cust_num: string; first_nm: string; last_nm: string; acct_state_cd?: number };
        return {
          id: `cli_${crm.cust_num}`,
          fullName: `${crm.first_nm} ${crm.last_nm}`.trim(),
          status: STATUS_BY_CODE[crm.acct_state_cd ?? 1] ?? "PENDING",
        };
      },
    }),
  }),
});

export async function bootstrapPothosBff(): Promise<void> {
  // Process-shared DaprClient reused across requests
  const sharedDapr = new DaprClient();
  const server = new ApolloServer<GraphQLContext>({
    schema: builder.toSchema(),
    validationRules: [depthLimit(8)],
    introspection: process.env.NODE_ENV !== "production",
  });

  await startStandaloneServer(server, {
    listen: { port: 4000 },
    context: async ({ req }) => {
      const tenantId = String(req.headers["x-tenant-id"] ?? "default");
      return {
        daprClient: sharedDapr,
        balanceLoader: createBalanceLoader(sharedDapr, tenantId),
        tenantId,
      };
    },
  });
}
```

---

## 2. Go (`gqlgen` + `dataloadgen` + `dapr/go-sdk`) Blueprint

Attach a fresh `Loaders` struct (`dataloadgen.WithBatchCapacity(100)`) to `r.Context()` in per-request HTTP middleware, share one `dapr.Client` across the server lifetime, and register `extension.FixedComplexityLimit(1000)`:

```go
package graph

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"

	"github.com/99designs/gqlgen/graphql"
	"github.com/99designs/gqlgen/graphql/handler"
	"github.com/99designs/gqlgen/graphql/handler/extension"
	dapr "github.com/dapr/go-sdk/client"
	"github.com/vikstrous/dataloadgen"
)

type loadersKey struct{}

type Money struct {
	Amount      string `json:"amount"`
	AmountMinor int    `json:"amountMinor"`
	Currency    string `json:"currency"`
}

type Client struct {
	ID       string `json:"id"`
	FullName string `json:"fullName"`
}

type rawBalanceDto struct {
	BalCents int    `json:"bal_cents"`
	IsoCurr  string `json:"iso_curr"`
}

type Loaders struct {
	BalanceLoader *dataloadgen.Loader[string, *Money]
}

func NewRequestLoaders(daprClient dapr.Client) *Loaders {
	batchFn := func(ctx context.Context, clientIDs []string) ([]*Money, []error) {
		rawRefs := make([]string, len(clientIDs))
		for i, id := range clientIDs {
			rawRefs[i] = strings.TrimPrefix(id, "cli_")
		}
		payload, _ := json.Marshal(map[string]any{"payer_refs": rawRefs})
		out, err := daprClient.InvokeMethodWithContent(
			ctx,
			"billing-service",
			"v1/accounts/batch-balances",
			"POST",
			&dapr.DataContent{ContentType: "application/json", Data: payload},
		)
		if err != nil {
			errs := make([]error, len(clientIDs))
			for i := range errs {
				errs[i] = err
			}
			return nil, errs
		}
		byRef := map[string]rawBalanceDto{}
		_ = json.Unmarshal(out, &byRef)

		// Preserve exact input key order and length!
		results := make([]*Money, len(rawRefs))
		for i, ref := range rawRefs {
			dto := byRef[ref]
			curr := "USD"
			if dto.IsoCurr == "978" {
				curr = "EUR"
			}
			results[i] = &Money{
				Amount:      fmt.Sprintf("%.2f", float64(dto.BalCents)/100.0),
				AmountMinor: dto.BalCents,
				Currency:    curr,
			}
		}
		return results, nil
	}

	return &Loaders{
		BalanceLoader: dataloadgen.NewLoader(batchFn, dataloadgen.WithBatchCapacity(100)),
	}
}

func LoaderMiddleware(daprClient dapr.Client, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		ctx := context.WithValue(r.Context(), loadersKey{}, NewRequestLoaders(daprClient))
		next.ServeHTTP(w, r.WithContext(ctx))
	})
}

func For(ctx context.Context) *Loaders {
	return ctx.Value(loadersKey{}).(*Loaders)
}

type clientResolver struct{}

// Nested entity field resolver delegates strictly to request-scoped dataloadgen.Loader!
func (r *clientResolver) Balance(ctx context.Context, obj *Client) (*Money, error) {
	return For(ctx).BalanceLoader.Load(ctx, obj.ID)
}

func NewHardenedGqlgenServer(es graphql.ExecutableSchema, daprClient dapr.Client) http.Handler {
	srv := handler.NewDefaultServer(es)
	srv.Use(extension.FixedComplexityLimit(1000))
	return LoaderMiddleware(daprClient, srv)
}
```

---

## 3. Real-Time GraphQL Subscriptions Over `graphql-transport-ws` + Dapr Pub/Sub

Never use the unmaintained `subscriptions-transport-ws` protocol. Standardize on **`graphql-transport-ws`** (`graphql-ws`) or **GraphQL over SSE** (`graphql-sse`), bridged to **Dapr Pub/Sub** (`Subscription` `v2alpha1`):

1. **Authenticate at `onConnect` & Re-Validate TTL**: Extract the Bearer JWT from `connectionParams` inside `onConnect`, verify tenant/scopes, and reject unauthenticated WebSocket upgrades before any subscription resolver runs.
2. **Bridge Dapr Pub/Sub CloudEvents Into Tenant-Scoped Channels**:
   - `daprd` subscribes to `order-events` and POSTs CloudEvents to an internal BFF handler (`/internal/dapr/order-events`) or streams via `subscribe_with_handler`.
   - The BFF translates raw backend fields (`ord_num`, `ord_state_cd`) through the **ACL mapper** once, then fans the normalized `OrderStatusChangedEvent` onto an in-memory/Redis async broadcaster keyed by `(tenant_id, client_id)`.
3. **Keep-Alive & Graceful Drain**: Set WebSocket ping/pong keep-alive (`15s`-`30s`) and send `CloseCode 4401` when the token `exp` elapses so long-lived sockets cannot outlive revoked credentials.

```python
from __future__ import annotations

import asyncio
from typing import AsyncGenerator
import strawberry
from strawberry.extensions import MaxAliasesLimiter, MaxTokensLimiter, QueryDepthLimiter
from strawberry.subscriptions import GRAPHQL_TRANSPORT_WS_PROTOCOL


@strawberry.type
class OrderStatusEvent:
    order_id: strawberry.ID
    status: str


@strawberry.type
class Query:
    @strawberry.field
    def health(self) -> str:
        return "ok"


@strawberry.type
class Subscription:
    @strawberry.subscription
    async def order_status_changed(
        self, info: strawberry.Info, client_id: strawberry.ID
    ) -> AsyncGenerator[OrderStatusEvent, None]:
        queue: asyncio.Queue[OrderStatusEvent] = info.context.subscribe_tenant_orders(str(client_id))
        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            info.context.unsubscribe_tenant_orders(str(client_id), queue)


subscription_schema = strawberry.Schema(
    query=Query,
    subscription=Subscription,
    extensions=[
        QueryDepthLimiter(max_depth=8),
        MaxAliasesLimiter(max_alias_count=15),
        MaxTokensLimiter(max_token_count=1000),
    ],
)
# Configure GraphQLRouter(..., subscription_protocols=[GRAPHQL_TRANSPORT_WS_PROTOCOL])
```

---

## 4. Pre-Signed Object-Storage URL Uploads (Never Multipart `Upload` Scalar)

Avoid `graphql-multipart-request-spec` (`scalar Upload`): streaming binary files through `/graphql` bypasses JSON-only CSRF protections, buffers large blobs in Router/BFF memory, and fails across federated gateways. Use **2-step pre-signed object-storage URLs** instead:

```graphql
scalar DateTime

type UserError {
  code: String!
  field: [String!]!
  message: String!
}

input CreateUploadTargetInput {
  fileName: String!
  contentType: String!
  byteSize: Int!
  sha256Base64: String!
}

type UploadTarget {
  uploadId: ID!
  putUrl: String!
  objectKey: String!
  expiresAt: DateTime!
}

type CreateUploadTargetPayload {
  target: UploadTarget
  userErrors: [UserError!]!
}

input FinalizeUploadInput {
  uploadId: ID!
  idempotencyKey: ID!
}

type DocumentAsset {
  id: ID!
  fileName: String!
  contentType: String!
}

type FinalizeUploadPayload {
  document: DocumentAsset
  userErrors: [UserError!]!
}

type Mutation {
  createUploadTarget(input: CreateUploadTargetInput!): CreateUploadTargetPayload!
  finalizeUpload(input: FinalizeUploadInput!): FinalizeUploadPayload!
}
```

1. **`createUploadTarget`**: Validates MIME allowlist (`application/pdf`, `image/webp`), enforces `byteSize <= 25_000_000`, and mints a 5-minute S3 / Azure Blob / GCS `PUT` URL pinned to `Content-Length` and `Content-MD5` / `x-amz-checksum-sha256`.
2. **Direct Client `PUT`**: Browser or mobile app uploads bytes straight to object storage, completely bypassing the GraphQL Router and BFF pods.
3. **`finalizeUpload`**: Verifies object `HEAD` metadata and triggers async virus-scan / indexing via a Dapr Workflow.

---

## 5. Deterministic Subgraph & `DataLoader` `N+1` Query-Count Testing

Unit-test `DataLoader` batching, out-of-order downstream resilience, and cross-request cache isolation in CI so `N+1` regressions fail the build deterministically:

```python
from __future__ import annotations

from collections import Counter
from typing import List
import strawberry
from strawberry.dataloader import DataLoader
from strawberry.extensions import MaxAliasesLimiter, MaxTokensLimiter, QueryDepthLimiter


class FakeDownstreamTransport:
    def __init__(self) -> None:
        self.rpc_counts: Counter[str] = Counter()

    async def batch_get_balances(self, client_ids: List[str]) -> dict[str, int]:
        self.rpc_counts["billing.batch_balances"] += 1
        # Intentionally reverse keys to verify DataLoader preserves exact input key order!
        return {cid: (idx + 1) * 1000 for idx, cid in reversed(list(enumerate(client_ids)))}


class TestGraphQLContext:
    def __init__(self, transport: FakeDownstreamTransport) -> None:
        async def load_balances(keys: List[str]) -> List[int]:
            by_id = await transport.batch_get_balances(keys)
            return [by_id[k] for k in keys]

        self.balance_loader = DataLoader(load_fn=load_balances, max_batch_size=100)


@strawberry.type
class ClientItem:
    id: strawberry.ID

    @strawberry.field
    async def balance_minor(self, info: strawberry.Info) -> int:
        return await info.context.balance_loader.load(str(self.id))


@strawberry.type
class Query:
    @strawberry.field
    def sample_clients(self, limit: int = 25) -> List[ClientItem]:
        return [ClientItem(id=strawberry.ID(f"cli_{i}")) for i in range(limit)]


test_schema = strawberry.Schema(
    query=Query,
    extensions=[
        QueryDepthLimiter(max_depth=8),
        MaxAliasesLimiter(max_alias_count=15),
        MaxTokensLimiter(max_token_count=1000),
    ],
)


async def assert_zero_n_plus_one() -> None:
    transport = FakeDownstreamTransport()
    result = await test_schema.execute(
        "{ sampleClients(limit: 25) { id balanceMinor } }",
        context_value=TestGraphQLContext(transport),
    )
    assert not result.errors
    # 25 parent ClientItem nodes MUST collapse into 1 batch RPC (never 25)!
    assert transport.rpc_counts["billing.batch_balances"] == 1
    nodes = result.data["sampleClients"]
    assert nodes[0] == {"id": "cli_0", "balanceMinor": 1000}
    assert nodes[24] == {"id": "cli_24", "balanceMinor": 25000}
```
