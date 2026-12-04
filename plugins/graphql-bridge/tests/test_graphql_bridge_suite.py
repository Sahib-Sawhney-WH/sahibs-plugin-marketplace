"""
End-to-End Pytest Suite for `plugins/graphql-bridge` (`v1.0.0`)
"""

from __future__ import annotations

import importlib.util
import json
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

    def test_clean_request_scoped_dapr_bff_passes_zero_findings(self, temp_dir):
        good_py = temp_dir / "clean_bff.py"
        good_py.write_text(
            """
import strawberry
from strawberry.dataloader import DataLoader
from strawberry.extensions import QueryDepthLimiter, MaxAliasesLimiter, MaxTokensLimiter
from dapr.aio.clients import DaprClient

async def batch_balances(keys: list[str]) -> list[int]:
    async with DaprClient() as d:
        await d.invoke_method("billing", "batch")
    return [0 for _ in keys]

class Ctx:
    def __init__(self):
        self.loader = DataLoader(load_fn=batch_balances)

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
