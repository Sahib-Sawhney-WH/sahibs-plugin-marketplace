"""
End-to-End Pytest Suite for `plugins/graphql-bridge` (`v1.1.0`)
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VAL_PATH = PLUGIN_ROOT / "skills" / "graphql-review-and-validate" / "scripts" / "validate_graphql_bff.py"
PLAN_PATH = PLUGIN_ROOT / "skills" / "graphql-translation-planner" / "scripts" / "plan_graphql_translation.py"
HOOK_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"

LANG_TO_EXT = {
    "graphql": ".graphql",
    "gql": ".gql",
    "python": ".py",
    "py": ".py",
    "typescript": ".ts",
    "ts": ".ts",
    "tsx": ".tsx",
    "javascript": ".js",
    "js": ".js",
    "csharp": ".cs",
    "cs": ".cs",
    "go": ".go",
}
FENCED_BLOCK_RE = re.compile(r"```([A-Za-z0-9_+-]+)\r?\n([\s\S]*?)```")


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


val_mod = _load_mod("validate_graphql_bff", VAL_PATH)
plan_mod = _load_mod("plan_graphql_translation", PLAN_PATH)


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestGraphqlBridgePlannerAndValidator:
    @pytest.mark.parametrize("runtime", plan_mod.VALID_RUNTIMES)
    def test_planner_emits_clean_sdl_across_all_runtimes(self, temp_dir, runtime):
        plan = plan_mod.build_translation_plan(
            sources=["crm:rest", "billing:grpc", "erp:odata"],
            runtime=runtime,
            dapr_enabled=True,
            i18n_enabled=True,
        )
        out = temp_dir / runtime
        written = plan_mod.emit_starter_artifacts(plan, out)
        assert len(written) == 2

        v = val_mod.GraphqlBridgeValidator()
        assert v.validate_paths([out])
        assert v.findings == []

    def test_every_markdown_code_block_in_plugin_passes_validator_zero_findings(self, temp_dir):
        checked_blocks = 0
        for md_file in sorted(PLUGIN_ROOT.rglob("*.md")):
            text = md_file.read_text(encoding="utf-8")
            for idx, match in enumerate(FENCED_BLOCK_RE.finditer(text)):
                lang = match.group(1).strip().lower()
                ext = LANG_TO_EXT.get(lang)
                if not ext:
                    continue
                snippet = match.group(2)
                rel_slug = "_".join(md_file.relative_to(PLUGIN_ROOT).parts).replace(".", "_")
                snippet_path = temp_dir / f"{rel_slug}_block{idx}{ext}"
                snippet_path.write_text(snippet, encoding="utf-8")

                v = val_mod.GraphqlBridgeValidator()
                passed = v.validate_paths([snippet_path])
                assert passed and v.findings == [], (
                    f"Code block #{idx} ({lang}) in {md_file.relative_to(PLUGIN_ROOT)} "
                    f"triggered findings: {v.findings}"
                )
                checked_blocks += 1

        assert checked_blocks >= 8

    def test_catches_sdl_float_money_leaky_acl_unbounded_list_and_bad_key(self, temp_dir):
        bad_sdl = temp_dir / "bad.graphql"
        bad_sdl.write_text(
            """
type Client @key(fields: "missingId") {
  cust_num: ID!
  acct_state_cd: Int!
  balance: Float!
  orders: [Order!]!
}
type Order { id: ID! }
""",
            encoding="utf-8",
        )
        v = val_mod.GraphqlBridgeValidator()
        assert not v.validate_paths([bad_sdl])
        codes = {f.code for f in v.findings}
        assert {"GQL-SCHEMA-001", "GQL-SCHEMA-002", "GQL-ACL-001", "GQL-FED-001"} <= codes

    def test_catches_n_plus_one_singleton_dataloader_missing_depth_and_i18n_cache_leak(self, temp_dir):
        bad_py = temp_dir / "bff.py"
        bad_py.write_text(
            """
import strawberry
from strawberry.dataloader import DataLoader
from dapr.aio.clients import DaprClient

shared_loader = DataLoader(load_fn=lambda k: k)

@strawberry.type
class Client:
    id: strawberry.ID
    @strawberry.field
    async def orders(self, request) -> list[str]:
        lang = request.headers.get("Accept-Language")
        hdr = "Cache-Control: public, max-age=300"
        async with DaprClient() as d:
            await d.invoke_method("orders-svc", f"orders/{self.id}")
        return [lang, hdr]

@strawberry.type
class Query:
    @strawberry.field
    def ok(self) -> str:
        return "ok"

schema = strawberry.Schema(query=Query)
""",
            encoding="utf-8",
        )
        v = val_mod.GraphqlBridgeValidator()
        assert not v.validate_paths([bad_py])
        codes = {f.code for f in v.findings}
        assert {"GQL-NPLUS1-001", "GQL-CACHE-001", "GQL-SEC-001", "GQL-I18N-001"} <= codes

    def test_clean_lifespan_dapr_bff_passes_zero_findings(self, temp_dir):
        good_py = temp_dir / "clean_bff.py"
        good_py.write_text(
            """
import strawberry
from strawberry.dataloader import DataLoader
from strawberry.extensions import QueryDepthLimiter, MaxAliasesLimiter, MaxTokensLimiter
from dapr.aio.clients import DaprClient

def make_batch_fn(dapr_client: DaprClient):
    async def batch_balances(keys: list[str]) -> list[int]:
        await dapr_client.invoke_method("billing", "batch")
        return [0 for _ in keys]
    return batch_balances

class GraphQLContext:
    def __init__(self, dapr_client: DaprClient):
        self.dapr_client = dapr_client
        self.loader = DataLoader(load_fn=make_batch_fn(dapr_client), max_batch_size=100)

@strawberry.type
class Client:
    id: strawberry.ID
    @strawberry.field
    async def balance_minor(self, info: strawberry.Info) -> int:
        return await info.context.loader.load(str(self.id))

@strawberry.type
class Query:
    @strawberry.field
    def ping(self) -> str:
        return "pong"

schema = strawberry.Schema(
    query=Query,
    extensions=[QueryDepthLimiter(max_depth=8), MaxAliasesLimiter(max_alias_count=15), MaxTokensLimiter(max_token_count=1000)],
)
""",
            encoding="utf-8",
        )
        v = val_mod.GraphqlBridgeValidator()
        assert v.validate_paths([good_py])
        assert v.findings == []

    def test_typescript_apollo_yoga_pothos_nplus1_and_security_rules(self, temp_dir):
        # 1. Apollo resolvers map: catches fetch, axios, and daprClient.invoker.invoke in Client.*, ignores Query.*, catches missing depthLimit & unguarded introspection: true
        bad_apollo = temp_dir / "bad_apollo.ts"
        bad_apollo.write_text(
            """
import { ApolloServer } from "@apollo/server";
import axios from "axios";
import DataLoader from "dataloader";

const sharedLoader = new DataLoader(async (ids: readonly string[]) => ids);

export const resolvers = {
  Query: {
    client: async (_parent: unknown, { id }: { id: string }) => {
      return fetch(`http://crm/v1/customers/${id}`);
    },
  },
  Client: {
    balance: async (parent: { id: string }) => {
      const r = await fetch(`http://billing/v1/balances/${parent.id}`);
      return r.json();
    },
    invoices: (parent: { id: string }) => axios.get(`http://billing/v1/invoices/${parent.id}`),
    async creditLimit(parent: { id: string }, _args: unknown, { daprClient }: any) {
      return daprClient.invoker.invoke("billing-service", `limits/${parent.id}`);
    },
  },
};

export const server = new ApolloServer<Record<string, unknown>>({
  resolvers,
  introspection: true,
});
""",
            encoding="utf-8",
        )
        v_apollo = val_mod.GraphqlBridgeValidator()
        assert not v_apollo.validate_paths([bad_apollo])
        nplus1_apollo = [f for f in v_apollo.findings if f.code == "GQL-NPLUS1-001"]
        sec_apollo = [f for f in v_apollo.findings if f.code == "GQL-SEC-001"]
        cache_apollo = [f for f in v_apollo.findings if f.code == "GQL-CACHE-001"]
        assert len(nplus1_apollo) == 3
        assert len(sec_apollo) == 2
        assert len(cache_apollo) == 1

        # 2. Pothos + GraphQL Yoga: catches per-row invoker.invoke in objectRef.implement & missing maxDepth in createYoga
        bad_pothos_yoga = temp_dir / "bad_pothos_yoga.ts"
        bad_pothos_yoga.write_text(
            """
import SchemaBuilder from "@pothos/core";
import { createYoga } from "graphql-yoga";

const builder = new SchemaBuilder<{ Context: { daprClient: any } }>({});
const ClientRef = builder.objectRef<{ id: string }>("Client").implement({
  fields: (t) => ({
    id: t.exposeID("id"),
    balance: t.string({
      resolve: async (parent, _args, ctx) =>
        ctx.daprClient.invoker.invoke("billing", `bal/${parent.id}`),
    }),
  }),
});
export const yoga = createYoga({ schema: builder.toSchema(), introspection: true });
""",
            encoding="utf-8",
        )
        v_pothos = val_mod.GraphqlBridgeValidator()
        assert not v_pothos.validate_paths([bad_pothos_yoga])
        assert {f.code for f in v_pothos.findings} == {"GQL-NPLUS1-001", "GQL-SEC-001"}
        assert sum(1 for f in v_pothos.findings if f.code == "GQL-SEC-001") == 2

        # 3. Clean Pothos + Yoga with DataLoader, useDepthLimit({ maxDepth: 8 }), NODE_ENV guard, and commented-out anti-patterns -> 0 findings!
        clean_pothos_yoga = temp_dir / "clean_pothos_yoga.ts"
        clean_pothos_yoga.write_text(
            """
import SchemaBuilder from "@pothos/core";
import DataLoader from "dataloader";
import { createYoga } from "graphql-yoga";
import { useDepthLimit } from "@envelop/depth-limit";

// const notAGlobal = new DataLoader(async (k) => k);
// introspection: true
function makeLoader(daprClient: any) {
  return new DataLoader<string, string>(
    async (keys) => daprClient.invoker.invoke("billing", "batch", "POST", { keys }),
    { maxBatchSize: 100 },
  );
}

const builder = new SchemaBuilder<{ Context: { loader: DataLoader<string, string>; daprClient: any } }>({});
const ClientRef = builder.objectRef<{ id: string }>("Client").implement({
  fields: (t) => ({
    id: t.exposeID("id"),
    balance: t.string({
      // fetch("http://commented-out")
      resolve: (parent, _args, ctx) => ctx.loader.load(parent.id),
    }),
  }),
});
builder.queryType({
  fields: (t) => ({
    health: t.string({ resolve: (_r, _a, ctx) => ctx.daprClient.invoker.invoke("crm", "health") }),
  }),
});

export const yoga = createYoga({
  schema: builder.toSchema(),
  plugins: [useDepthLimit({ maxDepth: 8 })],
  maskedErrors: process.env.NODE_ENV === "production",
});
""",
            encoding="utf-8",
        )
        v_clean_ts = val_mod.GraphqlBridgeValidator()
        assert v_clean_ts.validate_paths([clean_pothos_yoga])
        assert v_clean_ts.findings == []

    def test_apollo_connectors_braces_oneof_spec_and_go_gqlgen_resolvers(self, temp_dir):
        # 1. Apollo Connectors v0.4 + federation/v2.14 + `$."@odata.nextLink"` passes clean
        conn_sdl = temp_dir / "connectors.graphql"
        conn_sdl.write_text(
            '''
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.14", import: ["@key"])
  @link(url: "https://specs.apollo.dev/connect/v0.4", import: ["@source", "@connect"])

type Client
  @key(fields: "id", resolvable: false)
  @connect(
    source: "crm"
    http: { GET: "/customers/{$this.id}" }
    selection: """
    id: cust_num
    fullName: first_nm
    nextLink: $."@odata.nextLink"
    """
  ) {
  id: ID!
  fullName: String!
  nextLink: String
}
''',
            encoding="utf-8",
        )
        v_clean = val_mod.GraphqlBridgeValidator()
        assert v_clean.validate_paths([conn_sdl]) and v_clean.findings == []

        # 1b. connect/v0.4 paired with federation/v2.12 or bare `"@odata.nextLink"` emits GQL-FED-002 warning
        stale_conn = temp_dir / "stale_connectors.graphql"
        stale_conn.write_text(
            '''
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.12", import: ["@key"])
  @link(url: "https://specs.apollo.dev/connect/v0.4", import: ["@source", "@connect"])

type Page {
  nextLink: String @connect(source: "crm", http: { GET: "/p" }, selection: """nextLink: "@odata.nextLink" """)
}
''',
            encoding="utf-8",
        )
        v_warn = val_mod.GraphqlBridgeValidator()
        v_warn.validate_paths([stale_conn])
        assert [f.code for f in v_warn.findings].count("GQL-FED-002") == 2

        # 2. Invalid @oneOf input & Go gqlgen N+1 / missing complexity / singleton loader caught
        bad_oneof = temp_dir / "bad_oneof.graphql"
        bad_oneof.write_text("input Lookup @oneOf {\n  id: ID!\n  email: String\n}\n", encoding="utf-8")
        bad_go = temp_dir / "resolver.go"
        bad_go.write_text(
            """package graph
import "github.com/vikstrous/dataloadgen"
var sharedLoader = dataloadgen.NewLoader(nil)
func buildServer() { srv := handler.NewDefaultServer(nil); _ = srv }
func (r *clientResolver) Balance(ctx context.Context, obj *Client) (*Money, error) {
    resp, err := http.Get("http://billing/bal")
    return nil, err
}
""",
            encoding="utf-8",
        )
        v_bad = val_mod.GraphqlBridgeValidator()
        assert not v_bad.validate_paths([bad_oneof, bad_go])
        codes = {f.code for f in v_bad.findings}
        assert {"GQL-SCHEMA-003", "GQL-CACHE-001", "GQL-SEC-001", "GQL-NPLUS1-001"} <= codes

    def test_v110_reference_depth_agents_commands_and_hotchocolate16_guidance(self):
        version_ref = (
            PLUGIN_ROOT
            / "skills"
            / "graphql-bridge-shared"
            / "references"
            / "version-matrix-and-forbidden-patterns.md"
        )
        polyglot_ref = (
            PLUGIN_ROOT
            / "skills"
            / "graphql-protocol-and-dapr-bff"
            / "references"
            / "pothos-gqlgen-subscriptions-and-testing.md"
        )
        dotnet_py_ref = (
            PLUGIN_ROOT
            / "skills"
            / "graphql-protocol-and-dapr-bff"
            / "references"
            / "dapr-strawberry-and-hotchocolate.md"
        )
        assert version_ref.is_file() and polyglot_ref.is_file() and dotnet_py_ref.is_file()

        v_text = version_ref.read_text(encoding="utf-8")
        assert ".far" in v_text and "schema-settings.json" in v_text and "v2.15" in v_text and "v2.16" in v_text

        dp_text = dotnet_py_ref.read_text(encoding="utf-8")
        assert "app.state.dapr_client" in dp_text and "max_batch_size=100" in dp_text
        assert "gateway.far" in dp_text and "schema-settings.json" in dp_text

        pg_text = polyglot_ref.read_text(encoding="utf-8")
        assert "@pothos/core" in pg_text and "dataloadgen" in pg_text and "graphql-transport-ws" in pg_text

        agent_files = sorted((PLUGIN_ROOT / "agents").glob("*.md"))
        assert len(agent_files) == 5
        for af in agent_files:
            lines = af.read_text(encoding="utf-8").splitlines()
            assert 25 <= len(lines) <= 35, f"{af.name} has {len(lines)} lines (expected 25-35)"
            raw = "\n".join(lines)
            assert "Skill" in raw and "effort:" in raw and "${CLAUDE_PLUGIN_ROOT}" in raw

        cmd_files = sorted((PLUGIN_ROOT / "commands").glob("*.md"))
        assert len(cmd_files) == 10
        for cf in cmd_files:
            lines = cf.read_text(encoding="utf-8").splitlines()
            assert 20 <= len(lines) <= 25, f"{cf.name} has {len(lines)} lines (expected 20-25)"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook test")
class TestGraphqlBridgeHook:
    def test_hook_flags_float_money_and_leaky_snake_case_on_sdl_edit(self, temp_dir):
        sdl = temp_dir / "client.graphql"
        sdl.write_text("type Client {\n  cust_num: ID!\n  balance: Float!\n}\n", encoding="utf-8")
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(sdl)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        assert "GQL-SCHEMA-001" in ctx and "GQL-ACL-001" in ctx

    def test_hook_flags_typescript_yoga_pothos_nplus1_and_missing_maxdepth(self, temp_dir):
        ts_file = temp_dir / "yoga_pothos.ts"
        ts_file.write_text(
            """
import SchemaBuilder from "@pothos/core";
import { createYoga } from "graphql-yoga";

const builder = new SchemaBuilder<{}>({});
const ClientRef = builder.objectRef<{ id: string }>("Client").implement({
  fields: (t) => ({
    balance: t.string({ resolve: async (p) => (await fetch(`http://billing/${p.id}`)).text() }),
  }),
});
export const yoga = createYoga({ schema: builder.toSchema(), introspection: true });
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(ts_file)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        assert "GQL-NPLUS1-001" in ctx and "GQL-SEC-001" in ctx
