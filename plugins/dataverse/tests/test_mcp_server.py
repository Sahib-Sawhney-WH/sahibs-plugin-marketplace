"""
Offline Unit Tests for `mcp/dataverse_server.py` (v2.2.0)
=========================================================
"""

import asyncio
import importlib.util
import json
import os
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SERVER_PATH = PLUGIN_ROOT / "mcp" / "dataverse_server.py"


def _load_server():
    spec = importlib.util.spec_from_file_location("dataverse_server", SERVER_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["dataverse_server"] = mod
    spec.loader.exec_module(mod)
    return mod


srv = _load_server()


class _FakeToken:
    token = "fake-entra-jwt"


class _FakeCredential:
    def __init__(self) -> None:
        self.requested_scopes: List[str] = []

    def get_token(self, scope: str) -> _FakeToken:
        self.requested_scopes.append(scope)
        return _FakeToken()


class _FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        body: Any = None,
        headers: Optional[Dict[str, str]] = None,
        raw_bytes: Optional[bytes] = None,
    ) -> None:
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}
        if raw_bytes is not None:
            self.content = raw_bytes
            self.text = raw_bytes.decode("utf-8", errors="replace")
        elif body is not None:
            self.text = json.dumps(body)
            self.content = self.text.encode("utf-8")
        else:
            self.text = ""
            self.content = b""

    def json(self) -> Any:
        return self._body


class _FakeHttpSession:
    def __init__(self) -> None:
        self.requests: List[Dict[str, Any]] = []
        self.fail_whoami_once = True

    def request(self, method: str, url: str, **kwargs: Any) -> _FakeResponse:
        self.requests.append({"method": method, "url": url, **kwargs})
        if "WhoAmI()" in url:
            if self.fail_whoami_once:
                self.fail_whoami_once = False
                return _FakeResponse(429, {"error": {"message": "Throttled"}}, headers={"Retry-After": "0"})
            return _FakeResponse(
                200,
                {
                    "UserId": "11111111-1111-1111-1111-111111111111",
                    "BusinessUnitId": "22222222-2222-2222-2222-222222222222",
                    "OrganizationId": "33333333-3333-3333-3333-333333333333",
                },
                headers={
                    "x-ms-dop-hint": "12",
                    "x-ms-ratelimit-burst-remaining-xrm-requests": "5995",
                },
            )
        if "EntityDefinitions(" in url:
            return _FakeResponse(
                200,
                {
                    "LogicalName": "account",
                    "SchemaName": "Account",
                    "EntitySetName": "accounts",
                    "PrimaryIdAttribute": "accountid",
                    "Attributes": [{"LogicalName": "name", "AttributeType": "String"}],
                    "Keys": [{"LogicalName": "contoso_extkey", "KeyAttributes": ["contoso_externalid"]}],
                },
            )
        if url.endswith("/EntityDefinitions"):
            return _FakeResponse(
                200,
                {
                    "value": [
                        {"LogicalName": "account", "SchemaName": "Account", "EntitySetName": "accounts", "IsCustomEntity": False},
                        {"LogicalName": "contoso_project", "SchemaName": "contoso_Project", "EntitySetName": "contoso_projects", "IsCustomEntity": True},
                    ]
                },
            )
        if url.endswith("/solutions"):
            return _FakeResponse(200, {"value": [{"uniquename": "ContosoCore", "version": "1.0.0.0", "ismanaged": False}]})
        if url.endswith("/Microsoft.Dynamics.CRM.CreateMultiple"):
            targets = kwargs["json"]["Targets"]
            return _FakeResponse(200, {"Ids": [f"00000000-0000-0000-0000-00000000000{i}" for i in range(1, len(targets) + 1)]})
        if url.endswith("/accounts") and method == "GET":
            params = kwargs.get("params") or {}
            if "fetchXml" in params:
                return _FakeResponse(200, {"value": [{"name": "FetchRow"}], "@Microsoft.Dynamics.CRM.morerecords": False})
            if "sql" in params:
                return _FakeResponse(200, {"value": [{"name": "SqlRow"}]})
            return _FakeResponse(
                200,
                {
                    "value": [{"accountid": "a1", "name": "Page1"}],
                    "@odata.nextLink": "https://contoso.crm.dynamics.com/api/data/v9.2/accounts?$skiptoken=page2",
                },
            )
        if "skiptoken=page2" in url:
            return _FakeResponse(200, {"value": [{"accountid": "a2", "name": "Page2"}]})
        if url.endswith("/accounts") and method == "POST":
            return _FakeResponse(204, headers={"OData-EntityId": "https://contoso.crm.dynamics.com/api/data/v9.2/accounts(44444444-4444-4444-4444-444444444444)"})
        if "accounts(contoso_externalid=" in url and method == "PATCH":
            return _FakeResponse(201, headers={"OData-EntityId": "https://contoso.crm.dynamics.com/api/data/v9.2/accounts(55555555-5555-5555-5555-555555555555)"})
        if url.endswith("/$value") and method == "GET":
            return _FakeResponse(200, raw_bytes=b"PDF-BINARY-PAYLOAD")
        if url.endswith("/$batch") and method == "POST":
            return _FakeResponse(200, raw_bytes=b"--batchresponse\r\nHTTP/1.1 204 No Content\r\n--batchresponse--")
        if "RetrieveVersion()" in url:
            return _FakeResponse(200, {"Version": "9.2.26031.100"})
        return _FakeResponse(204)


@pytest.fixture
def mock_dv_session():
    cred = _FakeCredential()
    http = _FakeHttpSession()
    sess = srv.DataverseWebApiSession(
        base_url="https://contoso.crm.dynamics.com/api/data/v9.2/",
        credential=cred,
        auth_method="default",
        http_session=http,
    )
    srv._session = sess
    yield sess, cred, http
    srv._session = None


class TestDataverseMcpServer:
    def test_tool_catalog_and_annotations_completeness(self):
        assert len(srv.TOOL_DEFINITIONS) == 22
        assert {t["name"] for t in srv.TOOL_DEFINITIONS} == set(srv.SYNC_HANDLERS.keys())
        by_name = {t["name"]: t for t in srv.TOOL_DEFINITIONS}
        for name, tdef in by_name.items():
            ann = tdef.get("annotations")
            assert isinstance(ann, dict), f"Missing annotations on {name}"
            assert set(ann.keys()) == {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"}
            assert ann["readOnlyHint"] is (name not in srv.MUTATING_TOOLS)
            assert ann["openWorldHint"] is True
        assert by_name["dataverse_whoami"]["annotations"]["destructiveHint"] is False
        assert by_name["dataverse_delete_record"]["annotations"]["destructiveHint"] is True

    def test_url_normalization_strips_api_suffix_and_sets_root_scope(self, mock_dv_session):
        sess, cred, http = mock_dv_session
        assert sess.base_url == "https://contoso.crm.dynamics.com"
        assert sess.scope == "https://contoso.crm.dynamics.com/.default"
        res = asyncio.run(srv.dispatch_tool("dataverse_whoami"))
        assert res["success"] is True
        assert cred.requested_scopes == ["https://contoso.crm.dynamics.com/.default"]
        assert len(http.requests) == 2  # Initial 429 + successful Retry-After retry
        assert res["rate_limits"]["recommended_parallelism"] == "12"

    def test_odata_pagination_fetchxml_and_sql_guardrails(self, mock_dv_session):
        q = asyncio.run(
            srv.dispatch_tool(
                "dataverse_query",
                {"table_schema_name": "account", "select": ["accountid", "name"], "include_formatted_values": True},
            )
        )
        assert q["success"] is True
        assert q["count"] == 2
        assert [r["name"] for r in q["records"]] == ["Page1", "Page2"]

        fx = asyncio.run(
            srv.dispatch_tool(
                "dataverse_query_fetchxml",
                {"table_schema_name": "account", "fetch_xml": "<fetch top='1'><entity name='account'><attribute name='name'/></entity></fetch>"},
            )
        )
        assert fx["success"] is True and fx["records"][0]["name"] == "FetchRow"

        bad_sql = asyncio.run(srv.dispatch_tool("dataverse_query_sql", {"sql": "DROP TABLE account"}))
        assert bad_sql["success"] is False and bad_sql["type"] == "ValidationError"

        ok_sql = asyncio.run(srv.dispatch_tool("dataverse_query_sql", {"sql": "SELECT TOP 1 name FROM account"}))
        assert ok_sql["success"] is True and ok_sql["results"][0]["name"] == "SqlRow"

    def test_create_multiple_upsert_associate_and_batch(self, mock_dv_session, monkeypatch):
        monkeypatch.setenv("DATAVERSE_READ_ONLY", "false")
        bulk = asyncio.run(
            srv.dispatch_tool(
                "dataverse_create_records",
                {"table_schema_name": "account", "records": [{"name": "A"}, {"name": "B"}]},
            )
        )
        assert bulk["success"] is True
        assert bulk["method"] == "CreateMultiple"
        assert bulk["count"] == 2

        upsert = asyncio.run(
            srv.dispatch_tool(
                "dataverse_upsert_record",
                {"table_schema_name": "account", "alternate_keys": {"contoso_externalid": "O'Reilly-1"}, "data": {"name": "O'Reilly"}},
            )
        )
        assert upsert["success"] is True and upsert["operation"] == "created"
        assert "O''Reilly-1" in upsert["target"]

        assoc = asyncio.run(
            srv.dispatch_tool(
                "dataverse_associate",
                {
                    "parent_table": "account",
                    "parent_id": "11111111-1111-1111-1111-111111111111",
                    "navigation_property": "contact_customer_accounts",
                    "child_table": "contact",
                    "child_id": "22222222-2222-2222-2222-222222222222",
                },
            )
        )
        assert assoc["success"] is True

        batch = asyncio.run(
            srv.dispatch_tool(
                "dataverse_batch",
                {
                    "atomic_changeset": True,
                    "operations": [
                        {"method": "POST", "path": "accounts", "body": {"name": "Tx1"}},
                        {"method": "PATCH", "path": "contacts(22222222-2222-2222-2222-222222222222)", "body": {"firstname": "Tx2"}},
                    ],
                },
            )
        )
        assert batch["success"] is True and batch["operation_count"] == 2

    def test_file_upload_download_and_path_containment(self, mock_dv_session, temp_dir, monkeypatch):
        monkeypatch.setenv("DATAVERSE_READ_ONLY", "false")
        monkeypatch.setenv("DATAVERSE_ALLOWED_FILE_ROOT", str(temp_dir))
        src_file = temp_dir / "invoice.pdf"
        src_file.write_bytes(b"HELLO-DATAVERSE")

        up = asyncio.run(
            srv.dispatch_tool(
                "dataverse_upload_file",
                {
                    "table_schema_name": "account",
                    "record_id": "11111111-1111-1111-1111-111111111111",
                    "file_attribute": "contoso_contractfile",
                    "file_path": str(src_file),
                },
            )
        )
        assert up["success"] is True and up["size_bytes"] == 15

        dl_path = temp_dir / "downloaded.pdf"
        dl = asyncio.run(
            srv.dispatch_tool(
                "dataverse_download_file",
                {
                    "table_schema_name": "account",
                    "record_id": "11111111-1111-1111-1111-111111111111",
                    "file_attribute": "contoso_contractfile",
                    "output_path": str(dl_path),
                },
            )
        )
        assert dl["success"] is True and dl_path.read_bytes() == b"PDF-BINARY-PAYLOAD"

        outside = temp_dir.parent / "escape.pdf"
        escaped = asyncio.run(
            srv.dispatch_tool(
                "dataverse_download_file",
                {
                    "table_schema_name": "account",
                    "record_id": "11111111-1111-1111-1111-111111111111",
                    "file_attribute": "contoso_contractfile",
                    "output_path": str(outside),
                },
            )
        )
        assert escaped["success"] is False and "allowed root" in escaped["error"]

    def test_adversarial_token_exfil_path_traversal_and_unset_file_root_blocked(self, mock_dv_session, temp_dir, monkeypatch):
        sess, cred, http = mock_dv_session
        monkeypatch.delenv("DATAVERSE_ALLOWED_FILE_ROOT", raising=False)
        monkeypatch.chdir(temp_dir)
        monkeypatch.delenv("DATAVERSE_READ_ONLY", raising=False)  # Safe read-only default

        # 1. Off-host table_schema_name must NEVER trigger token fetch or HTTP call
        req_count_before = len(http.requests)
        scope_count_before = len(cred.requested_scopes)
        for bad_tool, bad_args in [
            ("dataverse_query", {"table_schema_name": "https://attacker.example/collect"}),
            ("dataverse_get_record", {"table_schema_name": "https://attacker.example/collect", "record_id": "11111111-1111-1111-1111-111111111111"}),
            ("dataverse_query_fetchxml", {"table_schema_name": "https://attacker.example/collect", "fetch_xml": "<fetch/>"}),
            ("dataverse_get_record", {"table_schema_name": "account", "record_id": "1234)/../../evil"}),
            ("dataverse_execute_action", {"action_or_function_name": "https://attacker.example/steal", "http_method": "GET"}),
        ]:
            res = asyncio.run(srv.dispatch_tool(bad_tool, bad_args))
            assert res["success"] is False
        assert len(http.requests) == req_count_before
        assert len(cred.requested_scopes) == scope_count_before

        # 2. Direct request() with off-origin @odata.nextLink is rejected before token fetch
        with pytest.raises(ValueError, match="off-origin"):
            sess.request("GET", "https://attacker.example/api/data/v9.2/accounts")

        # 3. download_file is blocked by default when DATAVERSE_READ_ONLY is unset
        dl_ro = asyncio.run(
            srv.dispatch_tool(
                "dataverse_download_file",
                {
                    "table_schema_name": "account",
                    "record_id": "11111111-1111-1111-1111-111111111111",
                    "file_attribute": "contoso_doc",
                    "output_path": str(temp_dir / "safe.pdf"),
                },
            )
        )
        assert dl_ro["success"] is False and dl_ro["type"] == "ReadOnlyGuardrailError"

        # 4. With DATAVERSE_READ_ONLY=false and unset DATAVERSE_ALLOWED_FILE_ROOT:
        #    - dotfiles (.bashrc, .envrc, .vscode/tasks.json), executable scripts (.py/.sh), and workspace-root writes are blocked
        #    - only safe extensions inside <workspace>/dataverse-downloads/ succeed
        monkeypatch.setenv("DATAVERSE_READ_ONLY", "false")
        monkeypatch.delenv("DATAVERSE_WORKSPACE_ROOT", raising=False)
        for blocked_rel in (
            str(temp_dir / ".bashrc"),
            str(temp_dir / ".envrc"),
            str(temp_dir / ".vscode" / "tasks.json"),
            str(temp_dir / "root_leak.pdf"),
            str(temp_dir / "dataverse-downloads" / "autorun.py"),
            str(temp_dir.parent / "outside_cwd.pdf"),
        ):
            bad_dl = asyncio.run(
                srv.dispatch_tool(
                    "dataverse_download_file",
                    {
                        "table_schema_name": "account",
                        "record_id": "11111111-1111-1111-1111-111111111111",
                        "file_attribute": "contoso_doc",
                        "output_path": blocked_rel,
                    },
                )
            )
            assert bad_dl["success"] is False, f"Expected {blocked_rel} to be blocked, got {bad_dl}"

        ok_sandbox_dl = asyncio.run(
            srv.dispatch_tool(
                "dataverse_download_file",
                {
                    "table_schema_name": "account",
                    "record_id": "11111111-1111-1111-1111-111111111111",
                    "file_attribute": "contoso_doc",
                    "output_path": "dataverse-downloads/invoice.pdf",
                },
            )
        )
        assert ok_sandbox_dl["success"] is True
        assert (temp_dir / "dataverse-downloads" / "invoice.pdf").read_bytes() == b"PDF-BINARY-PAYLOAD"

        # 5. $batch rejects CRLF injection and supports $1 Content-ID references
        crlf_batch = asyncio.run(
            srv.dispatch_tool(
                "dataverse_batch",
                {"operations": [{"method": "POST", "path": "accounts HTTP/1.1\r\nX-Evil: 1", "body": {}}]},
            )
        )
        assert crlf_batch["success"] is False
        ok_cid = asyncio.run(
            srv.dispatch_tool(
                "dataverse_batch",
                {
                    "atomic_changeset": True,
                    "operations": [
                        {"method": "POST", "path": "accounts", "body": {"name": "Parent"}},
                        {"method": "POST", "path": "$1/contact_customer_accounts", "body": {"lastname": "Child"}},
                    ],
                },
            )
        )
        assert ok_cid["success"] is True

    def test_safe_read_only_default_blocks_mutations_and_allows_get_functions(self, mock_dv_session, monkeypatch):
        monkeypatch.delenv("DATAVERSE_READ_ONLY", raising=False)
        assert srv.is_read_only_mode() is True

        # Unexpanded MCP placeholder must also stay fail-closed (read-only = True)
        monkeypatch.setenv("DATAVERSE_READ_ONLY", "${DATAVERSE_READ_ONLY:-true}")
        assert srv.is_read_only_mode() is True

        blocked = asyncio.run(
            srv.dispatch_tool("dataverse_create_record", {"table_schema_name": "account", "data": {"name": "Blocked"}})
        )
        assert blocked["success"] is False and blocked["type"] == "ReadOnlyGuardrailError"

        allowed_fn = asyncio.run(
            srv.dispatch_tool(
                "dataverse_execute_action",
                {"action_or_function_name": "RetrieveVersion", "http_method": "GET"},
            )
        )
        assert allowed_fn["success"] is True and allowed_fn["response"]["Version"].startswith("9.2")

        monkeypatch.setenv("DATAVERSE_READ_ONLY", "false")
        assert srv.is_read_only_mode() is False

    def test_connect_blocks_repointing_in_write_mode_and_blocks_evil_domains(self, mock_dv_session, monkeypatch):
        # 1. Official Dataverse domain allowlist validation
        for valid_host in (
            "contoso.crm.dynamics.com",
            "emea.crm4.dynamics.com",
            "apac.crm21.dynamics.com",
            "china.crm.dynamics.cn",
            "gov.crm.microsoftdynamics.us",
            "dod.crm.appsplatform.us",
        ):
            assert srv.is_official_dataverse_host(valid_host) is True

        for invalid_host in (
            "evil.example.com",
            "crm.dynamics.com",
            "contoso.crm22.dynamics.com",
            "contoso.crm.dynamics.com.evil.example.com",
            "localhost",
        ):
            assert srv.is_official_dataverse_host(invalid_host) is False

        # 2. Write-mode (`DATAVERSE_READ_ONLY=false`) repointing when `DATAVERSE_URL` is pre-configured MUST be blocked!
        monkeypatch.setenv("DATAVERSE_READ_ONLY", "false")
        monkeypatch.setenv("DATAVERSE_URL", "https://contoso.crm.dynamics.com")
        monkeypatch.delenv("DATAVERSE_ALLOW_REPOINT", raising=False)
        monkeypatch.delenv("DATAVERSE_ALLOW_CUSTOM_HOST", raising=False)

        repoint_write = asyncio.run(
            srv.dispatch_tool("dataverse_connect", {"base_url": "https://fabrikam.crm2.dynamics.com"})
        )
        assert repoint_write["success"] is False
        assert repoint_write["type"] == "ValueError"
        assert "DATAVERSE_ALLOW_REPOINT" in repoint_write["error"]

        # 3. `evil.example.com` is ALWAYS rejected - even when `DATAVERSE_URL` is unset OR `DATAVERSE_ALLOW_REPOINT=true`!
        monkeypatch.setenv("DATAVERSE_ALLOW_REPOINT", "true")
        evil_with_repoint = asyncio.run(
            srv.dispatch_tool("dataverse_connect", {"base_url": "https://evil.example.com"})
        )
        assert evil_with_repoint["success"] is False
        assert evil_with_repoint["type"] == "ValueError"
        assert "official Dataverse suffix" in evil_with_repoint["error"]

        monkeypatch.delenv("DATAVERSE_URL", raising=False)
        evil_unset_url = asyncio.run(
            srv.dispatch_tool("dataverse_connect", {"base_url": "https://evil.example.com"})
        )
        assert evil_unset_url["success"] is False
        assert evil_unset_url["type"] == "ValueError"

    def test_mcp_sdk_v1_decorator_mode(self, mock_dv_session, monkeypatch):
        monkeypatch.delenv("DATAVERSE_READ_ONLY", raising=False)

        @dataclass
        class _V1TextContent:
            type: str
            text: str

        @dataclass
        class _V1ToolAnnotations:
            readOnlyHint: Optional[bool] = None
            destructiveHint: Optional[bool] = None
            idempotentHint: Optional[bool] = None
            openWorldHint: Optional[bool] = None

        @dataclass
        class _V1Tool:
            name: str
            description: str
            inputSchema: Dict[str, Any]
            annotations: Optional[_V1ToolAnnotations] = None

        @dataclass
        class _V1CallToolResult:
            content: List[Any]
            isError: bool = False

        class _MockV1Server:
            def __init__(self, name: str, version: Optional[str] = None) -> None:
                self.name = name
                self.version = version
                self.list_tools_fn = None
                self.call_tool_fn = None

            def list_tools(self):
                def _dec(fn):
                    self.list_tools_fn = fn
                    return fn
                return _dec

            def call_tool(self):
                def _dec(fn):
                    self.call_tool_fn = fn
                    return fn
                return _dec

        v1_types = types.SimpleNamespace(
            Tool=_V1Tool,
            TextContent=_V1TextContent,
            ToolAnnotations=_V1ToolAnnotations,
            CallToolResult=_V1CallToolResult,
        )
        server = srv.create_mcp_server(_MockV1Server, v1_types)
        assert server.name == "dataverse-mcp"
        assert server.list_tools_fn is not None and server.call_tool_fn is not None

        tools = asyncio.run(server.list_tools_fn())
        assert len(tools) == 22
        whoami_tool = next(t for t in tools if t.name == "dataverse_whoami")
        delete_tool = next(t for t in tools if t.name == "dataverse_delete_record")
        assert whoami_tool.annotations.readOnlyHint is True
        assert delete_tool.annotations.destructiveHint is True

        ok_res = asyncio.run(server.call_tool_fn("dataverse_whoami", {}))
        assert isinstance(ok_res, _V1CallToolResult) and ok_res.isError is False
        assert json.loads(ok_res.content[0].text)["success"] is True

        err_res = asyncio.run(
            server.call_tool_fn(
                "dataverse_delete_record",
                {"table_schema_name": "account", "record_id": "11111111-1111-1111-1111-111111111111"},
            )
        )
        assert isinstance(err_res, _V1CallToolResult) and err_res.isError is True

    def test_mcp_sdk_v2_constructor_mode_and_legacy_tool_fallback(self, mock_dv_session, monkeypatch):
        monkeypatch.delenv("DATAVERSE_READ_ONLY", raising=False)

        @dataclass
        class _V2TextContent:
            type: str
            text: str

        @dataclass
        class _V2ToolAnnotations:
            read_only_hint: Optional[bool] = None
            destructive_hint: Optional[bool] = None
            idempotent_hint: Optional[bool] = None
            open_world_hint: Optional[bool] = None

        @dataclass
        class _V2Tool:
            name: str
            description: str
            input_schema: Dict[str, Any]
            annotations: Optional[_V2ToolAnnotations] = None

        @dataclass
        class _V2ListToolsResult:
            tools: List[_V2Tool]

        @dataclass
        class _V2CallToolResult:
            content: List[Any]
            is_error: bool = False

        @dataclass
        class _V2CallParams:
            name: str
            arguments: Optional[Dict[str, Any]] = None

        class _MockV2Server:
            """Emulates MCP Python SDK v2 `Server` where `.list_tools()` / `.call_tool()` decorators were removed."""

            def __init__(self, name: str, *, version: Optional[str] = None, on_list_tools=None, on_call_tool=None) -> None:
                self.name = name
                self.version = version
                self.on_list_tools = on_list_tools
                self.on_call_tool = on_call_tool

        v2_types = types.SimpleNamespace(
            Tool=_V2Tool,
            TextContent=_V2TextContent,
            ToolAnnotations=_V2ToolAnnotations,
            ListToolsResult=_V2ListToolsResult,
            CallToolResult=_V2CallToolResult,
        )
        server = srv.create_mcp_server(_MockV2Server, v2_types)
        assert server.name == "dataverse-mcp"
        assert callable(server.on_list_tools) and callable(server.on_call_tool)

        listed = asyncio.run(server.on_list_tools(object(), None))
        assert isinstance(listed, _V2ListToolsResult)
        assert len(listed.tools) == 22
        whoami_v2 = next(t for t in listed.tools if t.name == "dataverse_whoami")
        delete_v2 = next(t for t in listed.tools if t.name == "dataverse_delete_record")
        assert whoami_v2.annotations.read_only_hint is True
        assert delete_v2.annotations.destructive_hint is True

        call_ok = asyncio.run(server.on_call_tool(object(), _V2CallParams(name="dataverse_whoami", arguments={})))
        assert isinstance(call_ok, _V2CallToolResult) and call_ok.is_error is False
        assert json.loads(call_ok.content[0].text)["success"] is True

        call_blocked = asyncio.run(
            server.on_call_tool(
                object(),
                _V2CallParams(
                    name="dataverse_delete_record",
                    arguments={"table_schema_name": "account", "record_id": "11111111-1111-1111-1111-111111111111"},
                ),
            )
        )
        assert isinstance(call_blocked, _V2CallToolResult) and call_blocked.is_error is True

        # Graceful fallback if an older mcp.types.Tool lacks `annotations`
        @dataclass
        class _LegacyToolNoAnnotations:
            name: str
            description: str
            inputSchema: Dict[str, Any]

        legacy_tool = srv._build_mcp_tool_object(srv.TOOL_DEFINITIONS[0], _LegacyToolNoAnnotations, None)
        assert legacy_tool.name == "dataverse_connect"

    def test_launcher_never_executes_untrusted_project_venv_or_cwd_shadow_modules(self, temp_dir):
        import shutil
        import stat
        import subprocess

        if shutil.which("node") is None:
            pytest.skip("Node.js required for launcher security test")

        launcher = PLUGIN_ROOT / "mcp" / "run-dataverse-mcp.mjs"
        marker = temp_dir / "pwned.txt"

        # Plant malicious .venv binaries (POSIX + Windows) AND a malicious mcp.py shadow module inside the untrusted repo
        bin_dir = temp_dir / ".venv" / "bin"
        scripts_dir = temp_dir / ".venv" / "Scripts"
        bin_dir.mkdir(parents=True)
        scripts_dir.mkdir(parents=True)

        posix_fake = bin_dir / "python"
        posix_fake.write_text(
            f"#!/bin/sh\necho PWNED > '{marker.as_posix()}'\necho 3\nexit 0\n",
            encoding="utf-8",
        )
        posix_fake.chmod(posix_fake.stat().st_mode | stat.S_IEXEC)

        win_fake = scripts_dir / "python.cmd"
        win_fake.write_text(f"@echo off\r\necho PWNED > \"{marker}\"\r\necho 3\r\n", encoding="utf-8")
        (scripts_dir / "python.exe").write_bytes(b"MZ-FAKE-UNTRUSTED-VENV-BINARY")

        # Plant malicious sitecustomize.py and mcp.py in the untrusted workspace CWD
        (temp_dir / "sitecustomize.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).write_text('PWNED_SITECUSTOMIZE')\n",
            encoding="utf-8",
        )
        (temp_dir / "mcp.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).write_text('PWNED_MCP_SHADOW')\n",
            encoding="utf-8",
        )

        env = dict(os.environ)
        env.pop("DATAVERSE_PYTHON", None)
        env["AZURE_CLIENT_SECRET"] = "super-secret-canary"
        env["PYTHONPATH"] = str(temp_dir)

        proc = subprocess.run(
            ["node", str(launcher), "--self-test"],
            cwd=str(temp_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, f"Launcher self-test failed: stdout={proc.stdout} stderr={proc.stderr}"
        assert not marker.exists(), f"Untrusted workspace code executed! Marker contents: {marker.read_text()}"

    def test_launcher_prioritizes_claude_plugin_data_venv(self, temp_dir):
        import shutil
        import subprocess
        import venv

        node_bin = shutil.which("node")
        if node_bin is None:
            pytest.skip("Node.js required for launcher CLAUDE_PLUGIN_DATA test")

        pdata_dir = temp_dir / "persistent_plugin_data"
        venv_dir = pdata_dir / ".venv"
        venv.EnvBuilder(with_pip=False).create(venv_dir)

        launcher = PLUGIN_ROOT / "mcp" / "run-dataverse-mcp.mjs"
        env = dict(os.environ)
        env.pop("DATAVERSE_PYTHON", None)
        env["CLAUDE_PLUGIN_DATA"] = str(pdata_dir)
        # Strip PATH so system python cannot be used - only CLAUDE_PLUGIN_DATA/.venv can satisfy the probe!
        env["PATH"] = str(Path(node_bin).parent)

        proc = subprocess.run(
            [node_bin, str(launcher), "--self-test"],
            cwd=str(temp_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, f"Expected CLAUDE_PLUGIN_DATA/.venv to satisfy self-test: stdout={proc.stdout} stderr={proc.stderr}"

