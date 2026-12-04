#!/usr/bin/env python3
"""
GraphQL Translation, Anti-Corruption Layer & Dapr BFF Planner (v1.1.0)
Maps heterogeneous downstream systems (`rest`, `grpc`, `odata`, `legacy`, `dapr`),
target runtimes (`python-strawberry`, `dotnet-hotchocolate`, `apollo-connectors`, `cosmo-grpc`, `go-gqlgen`, `typescript-pothos`),
Dapr integration, and `i18n` localization into a concrete architecture plan and validated starter `.graphql` SDL.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

VALID_RUNTIMES = (
    "python-strawberry",
    "dotnet-hotchocolate",
    "typescript-pothos",
    "apollo-connectors",
    "cosmo-grpc",
    "go-gqlgen",
)

RUNTIME_SUMMARY: Dict[str, str] = {
    "python-strawberry": "FastAPI + Strawberry GraphQL (lifespan-shared `DaprClient`, `DataLoader(..., max_batch_size=100)` in `GraphQLContext`, `QueryDepthLimiter`, `MaxAliasesLimiter`, `MaxTokensLimiter`).",
    "dotnet-hotchocolate": "ASP.NET Core + HotChocolate 16 / Fusion 16 (`.far` Fusion Archive + `schema-settings.json`) + source-generated GreenDonut `[DataLoader]` (`AddMaxExecutionDepthRule` + `ModifyCostOptions`).",
    "typescript-pothos": "TypeScript Pothos (`@pothos/core` + `dataloader` `maxBatchSize: 100` + `@dapr/dapr` + `ApolloServer` / `GraphQL Yoga` with `depthLimit(8)` and `NODE_ENV`-guarded introspection).",
    "apollo-connectors": "Zero-server declarative Apollo Router (`v2.15.0+`) + Federation `v2.14+` (`federation_version >= 2.14.1`) + Connectors `connect/v0.4` `@source` & `@connect` mapping (`$.\"@odata.nextLink\"` for `@`-prefixed OData keys).",
    "cosmo-grpc": "WunderGraph Cosmo Router at edge translating GraphQL operations directly to `.proto` gRPC microservices.",
    "go-gqlgen": "Go `gqlgen` schema-first BFF + `dataloadgen` (`WithBatchCapacity(100)`) request-scoped batching + `FixedComplexityLimit(1000)`.",
}


@dataclass
class DownstreamMapping:
    domain_name: str
    protocol: str
    read_strategy: str
    acl_translation: str
    write_strategy: str


@dataclass
class TranslationPlan:
    runtime: str
    dapr_enabled: bool
    i18n_enabled: bool
    topology_recommendation: str
    runtime_stack: str
    mappings: List[DownstreamMapping] = field(default_factory=list)
    guardrails: List[str] = field(default_factory=list)


def _parse_sources(raw_sources: Sequence[str]) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for item in raw_sources:
        clean = item.strip()
        if not clean:
            continue
        if ":" in clean:
            name, proto = clean.split(":", 1)
            out.append((name.strip(), proto.strip().lower()))
        else:
            out.append((clean, "rest"))
    return out or [("crm", "rest"), ("billing", "grpc")]


def build_translation_plan(
    sources: Sequence[str],
    runtime: str = "python-strawberry",
    dapr_enabled: bool = True,
    i18n_enabled: bool = False,
) -> TranslationPlan:
    parsed = _parse_sources(sources)
    protos = {p for _, p in parsed}

    if runtime == "apollo-connectors" and (protos - {"rest", "http", "dapr"}):
        topo = "Hybrid Federation v2 Supergraph: use Apollo `@connect` for clean REST sources alongside a code-first ACL subgraph for gRPC/legacy sources."
    elif runtime == "cosmo-grpc":
        topo = "Edge-GraphQL to gRPC Supergraph (WunderGraph Cosmo Router translating GraphQL queries into strongly typed Protobuf RPCs)."
    elif dapr_enabled:
        topo = "Dapr-Backed GraphQL BFF & Semantic Anti-Corruption Layer (Service Invocation + Resiliency for batched reads; Dapr Durable Workflows for two-way multi-system mutations)."
    else:
        topo = "Code-First GraphQL BFF & Anti-Corruption Layer with request-scoped DataLoader batching."

    plan = TranslationPlan(
        runtime=runtime,
        dapr_enabled=dapr_enabled,
        i18n_enabled=i18n_enabled,
        topology_recommendation=topo,
        runtime_stack=RUNTIME_SUMMARY[runtime],
    )

    for sname, proto in parsed:
        if dapr_enabled and proto in {"rest", "http", "dapr"}:
            read_s = f"Request-scoped DataLoader -> Dapr Service Invocation (`POST /v1.0/invoke/{sname}-service/method/v1/batch`) with `kind: Resiliency`"
        elif dapr_enabled and proto == "grpc":
            read_s = f"Request-scoped DataLoader -> Dapr gRPC proxy (`dapr-app-id: {sname}-service`) batch RPC"
        elif dapr_enabled and proto in {"odata", "legacy", "soap", "saas"}:
            read_s = f"Request-scoped DataLoader -> Dapr `kind: HTTPEndpoint` (`{sname}-endpoint`) isolating external credentials"
        else:
            read_s = f"Request-scoped DataLoader -> batched {proto.upper()} client (`max_batch_size=250`)"

        acl_s = (
            "Pure ACL mapper: prefix opaque Relay ID, rename snake_case/legacy columns to camelCase, "
            "normalize integer cents/codes into `Money` & GraphQL `enum`s"
        )
        write_s = (
            "Dapr Durable Workflow activity with compensating Saga rollback + `idempotencyKey`"
            if dapr_enabled
            else "Typed `@oneOf` / Input mapper -> idempotent downstream command (`UserError` payload on domain rejection)"
        )
        plan.mappings.append(DownstreamMapping(sname, proto, read_s, acl_s, write_s))

    plan.guardrails.extend(
        [
            "Instantiate all `DataLoader`s per HTTP request (`context_getter` / `Scoped` DI) - never as global singletons.",
            "Expose `Money { amount: Decimal!, amountMinor: Int!, currency: CurrencyCode! }` instead of `Float`.",
            "Enforce `QueryDepthLimiter(max_depth=8)`, `MaxAliasesLimiter(max_alias_count=15)`, and Relay Cursor Connections.",
        ]
    )
    if i18n_enabled:
        plan.guardrails.append(
            "Localization (`i18n`): bind translations to a SHA-256 `translatableContentDigest` of primary-locale text to flag `outdated: true` automatically, and pass explicit `$locale: Locale!` variables (or emit `Vary: Accept-Language`)."
        )
    return plan


def render_starter_sdl(plan: TranslationPlan) -> str:
    i18n_arg = "(locale: Locale = \"en-US\")" if plan.i18n_enabled else ""
    i18n_types = (
        '\nscalar Locale\n\ntype LocalizedField {\n  value: String!\n  locale: Locale!\n  outdated: Boolean!\n}\n'
        if plan.i18n_enabled
        else ""
    )
    return f"""extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.14", import: ["@key", "@shareable", "@override"])

scalar DateTime
scalar Decimal
scalar CurrencyCode{i18n_types}

enum AccountStatus {{
  PENDING
  ACTIVE
  SUSPENDED
}}

type Money @shareable {{
  amount: Decimal!
  amountMinor: Int!
  currency: CurrencyCode!
}}

type PageInfo @shareable {{
  hasNextPage: Boolean!
  endCursor: String
}}

type UserError @shareable {{
  code: String!
  field: [String!]!
  message: String!
}}

type Order @key(fields: "id") {{
  id: ID!
  placedAt: DateTime!
  total: Money!
}}

type OrderEdge {{
  cursor: String!
  node: Order!
}}

type OrderConnection {{
  edges: [OrderEdge!]!
  pageInfo: PageInfo!
}}

type Client @key(fields: "id") {{
  id: ID!
  fullName{i18n_arg}: String!
  status: AccountStatus!
  balance: Money!
  orders(first: Int = 20, after: String): OrderConnection!
}}

input ClientLookupInput @oneOf {{
  id: ID
  email: String
}}

input UpdateClientInput {{
  clientId: ID!
  fullName: String!
  creditLimitMinor: Int!
  idempotencyKey: ID!
}}

type UpdateClientPayload {{
  client: Client
  workflowInstanceId: String
  userErrors: [UserError!]!
}}

type Query {{
  client(by: ClientLookupInput!): Client
}}

type Mutation {{
  updateClient(input: UpdateClientInput!): UpdateClientPayload!
}}
"""


def emit_starter_artifacts(plan: TranslationPlan, out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sdl_path = out_dir / "schema.graphql"
    sdl_path.write_text(render_starter_sdl(plan), encoding="utf-8")

    plan_md = out_dir / "ARCHITECTURE_PLAN.md"
    lines = [
        "# GraphQL Protocol & Semantic Translation Plan",
        "",
        f"- **Topology**: {plan.topology_recommendation}",
        f"- **Runtime Stack**: {plan.runtime_stack}",
        f"- **Dapr Enabled**: `{plan.dapr_enabled}` | **i18n Enabled**: `{plan.i18n_enabled}`",
        "",
        "## Downstream Protocol & Anti-Corruption Mapping",
        "",
        "| Domain | Protocol | Read Strategy (`DataLoader`) | Semantic ACL | Two-Way Write Strategy |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for m in plan.mappings:
        lines.append(f"| `{m.domain_name}` | `{m.protocol}` | {m.read_strategy} | {m.acl_translation} | {m.write_strategy} |")
    lines.extend(["", "## Mandatory Guardrails", ""])
    for g in plan.guardrails:
        lines.append(f"- {g}")
    plan_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [sdl_path, plan_md]


def run_self_test() -> int:
    import importlib.util
    import tempfile

    val_path = Path(__file__).resolve().parents[2] / "graphql-review-and-validate" / "scripts" / "validate_graphql_bff.py"
    spec = importlib.util.spec_from_file_location("validate_graphql_bff", val_path)
    assert spec and spec.loader
    val_mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_graphql_bff"] = val_mod
    spec.loader.exec_module(val_mod)

    with tempfile.TemporaryDirectory() as tmp:
        for rt in VALID_RUNTIMES:
            plan = build_translation_plan(["crm:rest", "billing:grpc", "erp:odata"], runtime=rt, dapr_enabled=True, i18n_enabled=True)
            out = Path(tmp) / rt
            emit_starter_artifacts(plan, out)
            v = val_mod.GraphqlBridgeValidator()
            assert v.validate_paths([out]), f"Emitted SDL for {rt} failed validation: {v.findings}"
            assert v.findings == [], f"Expected 0 findings on emitted SDL for {rt}, got {v.findings}"

    print("PASS  plan_graphql_translation.py self-test (all 6 runtimes, Dapr ACL, i18n & emitted SDL verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan a GraphQL Protocol + Semantic ACL + Dapr + i18n translation service.")
    parser.add_argument("--sources", default="crm:rest,billing:grpc,erp:legacy", help="Comma-separated <domain>:<protocol> pairs")
    parser.add_argument("--runtime", choices=list(VALID_RUNTIMES), default="python-strawberry")
    parser.add_argument("--dapr", action="store_true", help="Wire Dapr Service Invocation, Resiliency & Durable Workflows")
    parser.add_argument("--i18n", action="store_true", help="Include SHA-256 digest GraphQL Localization (i18n) design")
    parser.add_argument("--emit-dir", help="Optional directory to emit schema.graphql and ARCHITECTURE_PLAN.md")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    plan = build_translation_plan(args.sources.split(","), args.runtime, args.dapr, args.i18n)
    written: List[str] = []
    if args.emit_dir:
        written = [str(p) for p in emit_starter_artifacts(plan, Path(args.emit_dir))]

    if args.json:
        print(json.dumps({"plan": asdict(plan), "emitted": written}, indent=2))
    else:
        print(f"# GraphQL Translation Architecture Plan (`{plan.runtime}`)\n")
        print(f"- **Topology**: {plan.topology_recommendation}")
        print(f"- **Stack**: {plan.runtime_stack}\n")
        for m in plan.mappings:
            print(f"- **`{m.domain_name}` (`{m.protocol}`)**:\n  - Read: {m.read_strategy}\n  - Write: {m.write_strategy}")
        if written:
            print(f"\nEmitted: {', '.join(written)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
