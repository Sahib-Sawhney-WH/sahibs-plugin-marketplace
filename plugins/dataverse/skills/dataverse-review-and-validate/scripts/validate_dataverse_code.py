#!/usr/bin/env python3
"""
Dataverse Application, Plug-in & Client Script Static Validator (v2.1.0)
========================================================================

Scans Python, C# (`IPlugin` & `ServiceClient`), TypeScript/JavaScript (`Xrm.WebApi` & PCF),
and dependency manifests (`pyproject.toml`, `requirements*.txt`, `.csproj`, `package.json`)
for real-world Microsoft Dataverse & Dynamics 365 bugs:

- DDV-AUTH-001 (CRITICAL): Entra OAuth scope includes `/api/data/v9.x/.default` (`AADSTS500011`)
- DDV-AUTH-002 (CRITICAL): Hardcoded `client_secret` / `clientSecret` or `ClientSecret=` connection string literal
- DDV-PY-001   (CRITICAL): Broken top-level `from PowerPlatform.Dataverse import ...` (`__all__ = []`) or retired v0 beta flat calls (`client.query_sql`, `client.list_tables`, `client.get`) on `>=1.0`
- DDV-PY-002   (WARNING):  Synchronous `DataverseClient` called inside `async def` without `AsyncDataverseClient` or `asyncio.to_thread`
- DDV-ODATA-001(CRITICAL): Lookup `@odata.bind` uses read-only `_<field>_value@odata.bind` instead of navigation property
- DDV-ODATA-002(WARNING):  Unbounded column retrieval (`ColumnSet(true)` / `AllColumns = true` / `SELECT * FROM`)
- DDV-ODATA-003(WARNING):  Raw `/api/data/v9.x/<singular>` URL using singular standard table name instead of plural EntitySetName
- DDV-PLG-001  (CRITICAL): C# `IPlugin` class declares mutable instance fields or auto-properties (cached singleton thread-safety & cross-user leak!)
- DDV-PLG-002  (WARNING):  C# `IPlugin.Execute` invokes `Update`/`Create`/`Delete` without `context.Depth` loop guard
- DDV-PLG-003  (WARNING):  C# `IPlugin` instantiates `new HttpClient()` without explicit `Timeout` (2-min sandbox stall)
- DDV-JS-001   (CRITICAL): Removed/deprecated `Xrm.Page` or synchronous `XMLHttpRequest` in model-driven client scripts

Run `python validate_dataverse_code.py --self-test` to verify all rules offline.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Set

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    ".venv",
    "venv",
    "bin",
    "obj",
    "dist",
    "build",
    "out",
}

CODE_EXTENSIONS = {".py", ".cs", ".ts", ".tsx", ".js", ".jsx", ".toml", ".txt", ".csproj"}

BAD_SCOPE_RE = re.compile(r"https?://[^\s\"']+/api/data/v\d+\.\d+[^\s\"']*/\.default", re.IGNORECASE)
HARDCODED_SECRET_RE = re.compile(
    r"""(?ix)
    (?:
        ["']?(?:client_secret|clientSecret)["']?\s*[:=]\s*["'](?!\$\{|<|your-|env|placeholder|test|dummy|mock)[^\s"']{12,}["']
        |
        ClientSecret\s*=\s*(?!\$\{|<|your-|placeholder|test|dummy|mock)[^;\s"']{12,}\s*;
    )
    """
)
BAD_ODATA_BIND_RE = re.compile(r"""["']_[a-z0-9_]+_value@odata\.bind["']""", re.IGNORECASE)
SINGULAR_WEBAPI_RE = re.compile(
    r"""/api/data/v9\.\d+/(account|contact|lead|opportunity|incident|systemuser|businessunit|solution|quote|salesorder|invoice|task|email|phonecall|appointment|queue|team)(?=[(?/"'\s]|$)""",
    re.IGNORECASE,
)
SELECT_STAR_SQL_RE = re.compile(r"\bSELECT\s+(?:TOP\s+\d+\s+)?\*\s+FROM\s+[a-zA-Z0-9_.\[\]]+", re.IGNORECASE)
CS_COLUMNSET_TRUE_RE = re.compile(r"\bnew\s+ColumnSet\s*\(\s*true\s*\)|\bAllColumns\s*=\s*true\b")
CS_IPLUGIN_CLASS_RE = re.compile(r"\bclass\s+([A-Za-z0-9_]+)\s*:\s*[^{]*\b(?:IPlugin|PluginBase)\b")
CS_MUTABLE_MEMBER_RE = re.compile(
    r"^\s*(?:(?:private|protected|public|internal)\s+)?(?:static\s+)?(?!const\b|readonly\b|static\s+readonly\b|class\b|interface\b|enum\b|struct\b|void\b|async\b|override\b|virtual\b)[A-Za-z0-9_<>,.?\[\]]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|;|\{\s*get\s*;\s*(?:private\s+|protected\s+|internal\s+)?set\s*;)"
)
JS_XRM_PAGE_RE = re.compile(r"\bXrm\.Page\b")
JS_SYNC_XHR_RE = re.compile(r"\.open\s*\(\s*['\"][A-Z]+['\"]\s*,[^,]+,\s*false\s*\)")

V0_BETA_METHODS = {
    "get": "client.records.retrieve(...) or client.records.list(...)",
    "create": "client.records.create(...)",
    "update": "client.records.update(...)",
    "delete": "client.records.delete(...)",
    "upload_file": "client.files.upload(...)",
    "query_sql": "client.query.sql(...)",
    "list_tables": "client.tables.list()",
    "get_table_info": "client.tables.get(...)",
    "create_table": "client.tables.create(...)",
    "create_columns": "client.tables.add_columns(...)",
    "delete_columns": "client.tables.delete_columns(...)",
}


@dataclass
class Finding:
    code: str
    severity: str
    location: str
    message: str
    why: str
    fix: str


def _strip_line_comment(raw: str, is_py: bool = False) -> str:
    if is_py:
        return raw.split("#", 1)[0]
    return re.sub(r"(?<!:)//.*", "", raw)


class DataverseCodeValidator:
    def __init__(self) -> None:
        self.findings: List[Finding] = []
        self._pinned_py_sdk_v0: dict[Path, bool] = {}

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(Finding(code, severity, location, message, why, fix))

    def _is_legacy_v0_sdk_pinned(self, start_path: Path) -> bool:
        """Detect if repo intentionally pins PowerPlatform-Dataverse-Client < 1.0 (e.g. 0.1.0b1)."""
        folder = start_path if start_path.is_dir() else start_path.parent
        resolved = folder.resolve()
        if resolved in self._pinned_py_sdk_v0:
            return self._pinned_py_sdk_v0[resolved]

        cur = resolved
        for _ in range(5):
            for dep_name in ("pyproject.toml", "requirements.txt", "requirements-dev.txt"):
                cand = cur / dep_name
                if cand.is_file():
                    try:
                        txt = cand.read_text(encoding="utf-8")
                    except Exception:  # noqa: BLE001
                        continue
                    m = re.search(r"PowerPlatform-Dataverse-Client\s*(?:==|~=|<=|<)\s*0\.", txt, re.IGNORECASE)
                    if m:
                        self._pinned_py_sdk_v0[resolved] = True
                        return True
            if cur.parent == cur:
                break
            cur = cur.parent

        self._pinned_py_sdk_v0[resolved] = False
        return False

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in CODE_EXTENSIONS:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Target file/directory missing.", "Pass a valid path.")

        for f in files:
            self._validate_file(f)

        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        if filepath.name in {"validate_dataverse_code.py", "validate_dataverse_xml.py"}:
            return
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        suffix = filepath.suffix.lower()
        name_low = filepath.name.lower()

        if name_low == "pyproject.toml" or (name_low.startswith("requirements") and suffix == ".txt"):
            self._check_python_deps(filepath, text)
            return

        self._check_common_patterns(filepath, text, is_py=(suffix == ".py"))

        if suffix == ".py":
            self._check_python_ast(filepath, text)
        elif suffix == ".cs":
            self._check_csharp(filepath, text)
        elif suffix in {".ts", ".tsx", ".js", ".jsx"}:
            self._check_js_ts(filepath, text)

    def _check_python_deps(self, filepath: Path, text: str) -> None:
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.search(r"PowerPlatform-Dataverse-Client\s*>=\s*0\.", stripped, re.IGNORECASE):
                self.add(
                    "DDV-PY-001",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "Unbounded lower pin `PowerPlatform-Dataverse-Client>=0.x` resolves to breaking v1.0+ GA on fresh installs",
                    "Microsoft's v1.0 GA SDK replaced flat beta methods (`client.get`, `client.create`) with namespaces (`client.records`, `client.tables`, `client.query`).",
                    "Pin `PowerPlatform-Dataverse-Client>=1.0.0` and use namespaced APIs (or pin `<1.0.0` if intentionally maintaining legacy beta code).",
                )

    def _check_common_patterns(self, filepath: Path, text: str, is_py: bool = False) -> None:
        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            line = _strip_line_comment(raw_line, is_py=is_py)
            if not line.strip():
                continue
            if BAD_SCOPE_RE.search(line):
                self.add(
                    "DDV-AUTH-001",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Entra ID OAuth scope includes `/api/data/v9.x/.default` instead of the root Dataverse org URL",
                    "Fails at runtime with `AADSTS500011: The resource principal named .../api/data/v9.2 was not found in the tenant`.",
                    "Use `https://<org>.crm.dynamics.com/.default` as the token scope while keeping `/api/data/v9.2` only on HTTP data requests.",
                )
            if HARDCODED_SECRET_RE.search(line):
                self.add(
                    "DDV-AUTH-002",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Hardcoded Entra `client_secret` / `ClientSecret` detected in source code",
                    "Exposes production Dataverse service principal credentials in version control.",
                    "Prefer keyless `DefaultAzureCredential` / Managed Identity (`AzAuth`), or load secrets from environment variables / Azure Key Vault.",
                )
            if BAD_ODATA_BIND_RE.search(line):
                self.add(
                    "DDV-ODATA-001",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Lookup `@odata.bind` uses read-only `_<attribute>_value` property instead of navigation property name",
                    "`_<field>_value` is a read-only OData computed property; binding to it fails with `0x80048d19` (`Undeclared property`).",
                    "Use the schema-cased navigation property (e.g. `\"parentcustomerid_account@odata.bind\": \"/accounts(<guid>)\"` or `\"contoso_ProjectId@odata.bind\"`).",
                )
            m_sing = SINGULAR_WEBAPI_RE.search(line)
            if m_sing:
                sing = m_sing.group(1).lower()
                self.add(
                    "DDV-ODATA-003",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    f"Web API path uses singular table name `/api/data/v9.x/{sing}` instead of plural EntitySetName",
                    "Dataverse OData endpoints address `EntitySetName` (plural, e.g. `/accounts`, `/opportunities`, `/incidents`), returning `404 Not Found` on singular names.",
                    f"Replace `/{sing}` with the plural EntitySetName (e.g. `/accounts`, `/contacts`, `/opportunities`, `/incidents`).",
                )
            if SELECT_STAR_SQL_RE.search(line):
                self.add(
                    "DDV-ODATA-002",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "Dataverse SQL query uses `SELECT *` instead of explicit column projection",
                    "Retrieving all 100+ columns per Dataverse entity bloats payloads, triggers extra calculated/lookup joins, and burns the 20-minute Service Protection execution time budget.",
                    "Specify explicit columns in `SELECT col1, col2 FROM ...`.",
                )

    def _check_python_ast(self, filepath: Path, text: str) -> None:
        if "Dataverse" not in text and "dataverse" not in text and "@odata.bind" not in text:
            return
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse Python file.", "Fix syntax error.")
            return

        legacy_v0_allowed = self._is_legacy_v0_sdk_pinned(filepath)
        sync_client_vars: Set[str] = set()
        dv_client_vars: Set[str] = set()

        # Ignore imports wrapped inside `try ... except ImportError:` compatibility shims
        try_import_ids: Set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                catches_import_err = any(
                    h.type is None or (isinstance(h.type, ast.Name) and h.type.id in {"ImportError", "ModuleNotFoundError", "Exception"})
                    for h in node.handlers
                )
                if catches_import_err:
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.ImportFrom):
                            try_import_ids.add(id(sub))

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "PowerPlatform.Dataverse" and id(node) not in try_import_ids:
                imported_names = {alias.name for alias in node.names}
                bad_top = imported_names & {"DataverseClient", "AsyncDataverseClient"}
                if bad_top:
                    self.add(
                        "DDV-PY-001",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        f"Invalid top-level import `from PowerPlatform.Dataverse import {', '.join(sorted(bad_top))}`",
                        "`PowerPlatform.Dataverse.__init__` sets `__all__ = []` in v1.0 GA; importing client classes from the package root raises `ImportError`.",
                        "Use `from PowerPlatform.Dataverse.client import DataverseClient` (sync) or `from PowerPlatform.Dataverse.aio import AsyncDataverseClient` (async).",
                    )

            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                func_name = node.value.func.id if isinstance(node.value.func, ast.Name) else (node.value.func.attr if isinstance(node.value.func, ast.Attribute) else "")
                if func_name in {"DataverseClient", "AsyncDataverseClient"}:
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            dv_client_vars.add(tgt.id)
                            if func_name == "DataverseClient":
                                sync_client_vars.add(tgt.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                ann_src = ast.unparse(node.annotation) if hasattr(ast, "unparse") else ""
                val_fn = ""
                if isinstance(node.value, ast.Call):
                    val_fn = node.value.func.id if isinstance(node.value.func, ast.Name) else (node.value.func.attr if isinstance(node.value.func, ast.Attribute) else "")
                if "AsyncDataverseClient" in ann_src or val_fn == "AsyncDataverseClient":
                    dv_client_vars.add(node.target.id)
                elif "DataverseClient" in ann_src or val_fn == "DataverseClient":
                    dv_client_vars.add(node.target.id)
                    sync_client_vars.add(node.target.id)
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if isinstance(item.context_expr, ast.Call) and isinstance(item.optional_vars, ast.Name):
                        fn = item.context_expr.func
                        fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                        if fname in {"DataverseClient", "AsyncDataverseClient"}:
                            dv_client_vars.add(item.optional_vars.id)
                            if fname == "DataverseClient":
                                sync_client_vars.add(item.optional_vars.id)

        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and not legacy_v0_allowed:
                attr = node.func.attr
                if attr in V0_BETA_METHODS:
                    target_obj = node.func.value
                    obj_name = ""
                    if isinstance(target_obj, ast.Name):
                        obj_name = target_obj.id
                    elif isinstance(target_obj, ast.Attribute) and isinstance(target_obj.value, ast.Name) and target_obj.value.id == "self":
                        obj_name = target_obj.attr
                    low_obj = obj_name.lower()
                    if obj_name in dv_client_vars or any(tok in low_obj for tok in ("dv", "dataverse")):
                        self.add(
                            "DDV-PY-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"Retired v0 beta SDK method `{obj_name}.{attr}(...)` called on Dataverse v1.x SDK",
                            f"`{attr}` was replaced by namespaced APIs in `PowerPlatform-Dataverse-Client >= 1.0.0` GA and raises `AttributeError`.",
                            f"Use `{V0_BETA_METHODS[attr]}` (or pin `PowerPlatform-Dataverse-Client<1.0` if intentionally targeting v0 beta).",
                        )

        # Check async def functions calling synchronous DataverseClient directly on event loop
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef):
                offthread_call_ids: Set[int] = set()
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call):
                        fn_src = ast.unparse(sub.func) if hasattr(ast, "unparse") else ""
                        if fn_src.endswith(("to_thread", "run_in_executor")):
                            for inner in ast.walk(sub):
                                offthread_call_ids.add(id(inner))
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and id(sub) not in offthread_call_ids:
                        root_obj = sub.func.value
                        while isinstance(root_obj, ast.Attribute):
                            root_obj = root_obj.value
                        if isinstance(root_obj, ast.Name) and root_obj.id in sync_client_vars:
                            self.add(
                                "DDV-PY-002",
                                "WARNING",
                                f"{filepath}:{sub.lineno}",
                                f"Synchronous `DataverseClient` (`{root_obj.id}`) called inside `async def {node.name}` without `asyncio.to_thread`",
                                "Blocks the FastAPI / asyncio event loop during Dataverse network round-trips and 429 retries.",
                                "Use `AsyncDataverseClient` (`from PowerPlatform.Dataverse.aio import AsyncDataverseClient`) or wrap sync calls in `await asyncio.to_thread(...)`.",
                            )
                            break

    def _check_csharp(self, filepath: Path, text: str) -> None:
        lines = text.splitlines()
        cleaned_lines = [_strip_line_comment(l, is_py=False) for l in lines]
        for lineno, line in enumerate(cleaned_lines, start=1):
            if CS_COLUMNSET_TRUE_RE.search(line):
                self.add(
                    "DDV-ODATA-002",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "Unbounded `ColumnSet(true)` / `AllColumns = true` retrieves every column on the Dataverse entity",
                    "Severely degrades SQL query execution, increases memory pressure in the 2-minute plug-in sandbox, and can trigger unintended plug-in Pre/Post image overhead.",
                    "Pass explicit column logical names: `new ColumnSet(\"name\", \"statecode\")`.",
                )

        plugin_matches = list(CS_IPLUGIN_CLASS_RE.finditer("\n".join(cleaned_lines)))
        if not plugin_matches:
            return

        # Scan every IPlugin/PluginBase class body cleanly, supporting both K&R and Allman brace styles inside block namespaces
        idx = 0
        while idx < len(cleaned_lines):
            line = cleaned_lines[idx]
            m_cls = CS_IPLUGIN_CLASS_RE.search(line)
            if not m_cls:
                idx += 1
                continue
            cls_name = m_cls.group(1)
            cls_opened = False
            cls_depth = 0
            cls_lines: List[str] = []
            j = idx
            while j < len(cleaned_lines):
                cur = cleaned_lines[j]
                lineno = j + 1
                opens = cur.count("{")
                closes = cur.count("}")
                if cls_opened and cls_depth == 1:
                    # Exclude lines containing readonly (regardless of `static readonly` vs `readonly static` order) or method signatures
                    if not re.search(r"\b(?:readonly|const)\b", cur):
                        m_member = CS_MUTABLE_MEMBER_RE.match(cur)
                        if m_member and "(" not in cur.split("=")[0].split("{")[0]:
                            fname = m_member.group(1)
                            self.add(
                                "DDV-PLG-001",
                                "CRITICAL",
                                f"{filepath}:{lineno}",
                                f"C# `IPlugin` `{cls_name}` declares mutable instance member `{fname}`",
                                "Dataverse caches and reuses a single `IPlugin` instance across concurrent threads and different users - mutable fields/properties cause race conditions and cross-user data leaks!",
                                "Make plug-in fields `private readonly` (set only in constructor for unsecure/secure config) and pass per-invocation state via local variables inside `Execute(IServiceProvider)`.",
                            )
                if opens > 0:
                    cls_opened = True
                cls_depth += opens - closes
                cls_lines.append(cur)
                j += 1
                if cls_opened and cls_depth <= 0:
                    break

            cls_body = "\n".join(cls_lines)
            if re.search(r"\b[A-Za-z0-9_]*[Ss]ervice\.(?:Update|Create|Delete)\s*\(", cls_body) and not re.search(r"\.\s*Depth\b", cls_body):
                self.add(
                    "DDV-PLG-002",
                    "WARNING",
                    f"{filepath}:{idx + 1}",
                    f"C# `IPlugin` `{cls_name}` performs Dataverse writes (`Create`/`Update`/`Delete`) without checking `context.Depth`",
                    "Self-triggering `Update`/`Create` calls inside PostOperation plug-ins can cause recursive loops until killed at Depth > 8.",
                    "Guard recursive updates with `if (context.Depth > 1) return;` (or verify modified attributes via PreImage/Target delta).",
                )

            if "new HttpClient(" in cls_body and ".Timeout" not in cls_body and "Timeout =" not in cls_body:
                self.add(
                    "DDV-PLG-003",
                    "WARNING",
                    f"{filepath}:{idx + 1}",
                    f"C# `IPlugin` `{cls_name}` creates `HttpClient` without explicit short `Timeout`",
                    "Default `HttpClient.Timeout` is 100s, which holds open Dataverse SQL database locks inside synchronous plug-ins up to the 2-minute sandbox kill limit.",
                    "Set `httpClient.Timeout = TimeSpan.FromSeconds(15);` and prefer asynchronous PostOperation steps or Azure Service Bus ServiceEndpoints for external webhooks.",
                )
            idx = max(j, idx + 1)

    def _check_js_ts(self, filepath: Path, text: str) -> None:
        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            line = _strip_line_comment(raw_line, is_py=False)
            if JS_XRM_PAGE_RE.search(line):
                self.add(
                    "DDV-JS-001",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Removed legacy `Xrm.Page` API used in model-driven client script",
                    "`Xrm.Page` is removed in modern Unified Interface model-driven apps and breaks form handlers.",
                    "Check 'Pass execution context as first parameter' on the form handler and use `const formContext = executionContext.getFormContext();`.",
                )
            if JS_SYNC_XHR_RE.search(line):
                self.add(
                    "DDV-JS-001",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Synchronous `XMLHttpRequest(..., false)` used in client script",
                    "Freezes the browser UI thread and is blocked/deprecated in modern browsers and Power Apps Checker (`web-avoid-synchronous-xhr`).",
                    "Use `await Xrm.WebApi.retrieveMultipleRecords(...)` or async `fetch(...)`.",
                )


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. Clean Python v1.x (`PowerPlatform.Dataverse.aio` & `PowerPlatform.Dataverse.client`) + Clean block-namespaced C# IPlugin -> 0 findings
        clean_dir = root / "clean"
        clean_dir.mkdir()
        (clean_dir / "pyproject.toml").write_text(
            '[project]\nname = "app"\ndependencies = ["PowerPlatform-Dataverse-Client>=1.0.0"]\n',
            encoding="utf-8",
        )
        (clean_dir / "service.py").write_text(
            """
from azure.identity.aio import DefaultAzureCredential
from PowerPlatform.Dataverse.aio import AsyncDataverseClient
from PowerPlatform.Dataverse.client import DataverseClient

async def get_accounts():
    cred = DefaultAzureCredential()
    async with AsyncDataverseClient("https://contoso.crm.dynamics.com", cred) as client:
        return await client.records.retrieve("account", "11111111-1111-1111-1111-111111111111", select=["name"])
""",
            encoding="utf-8",
        )
        (clean_dir / "AccountPlugin.cs").write_text(
            """
using System;
using Microsoft.Xrm.Sdk;
using Microsoft.Xrm.Sdk.Query;

namespace Contoso.Plugins
{
    public class AccountPlugin : IPlugin
    {
        private readonly static string Prefix = "contoso";
        private readonly string _unsecureConfig;
        public AccountPlugin(string unsecure) { _unsecureConfig = unsecure; }

        public void Execute(IServiceProvider serviceProvider)
        {
            var context = (IPluginExecutionContext)serviceProvider.GetService(typeof(IPluginExecutionContext));
            if (context.Depth > 1) return;
            var factory = (IOrganizationServiceFactory)serviceProvider.GetService(typeof(IOrganizationServiceFactory));
            var service = factory.CreateOrganizationService(context.UserId);
            var acct = service.Retrieve("account", context.PrimaryEntityId, new ColumnSet("name"));
            service.Update(acct);
        }
    }
}
""",
            encoding="utf-8",
        )
        v_clean = DataverseCodeValidator()
        assert v_clean.validate_paths([clean_dir]), f"Expected clean dir to pass, got: {v_clean.findings}"
        assert len(v_clean.findings) == 0, f"Expected 0 findings on clean dir, got: {v_clean.findings}"

        # 2. Intentionally pinned v0 beta repo -> 0 DDV-PY-001 false positives
        v0_dir = root / "legacy_v0"
        v0_dir.mkdir()
        (v0_dir / "requirements.txt").write_text("PowerPlatform-Dataverse-Client==0.1.0b1\n", encoding="utf-8")
        (v0_dir / "old.py").write_text(
            "from PowerPlatform.Dataverse.client import DataverseClient\ndef run(dv_client):\n    return dv_client.list_tables()\n",
            encoding="utf-8",
        )
        v_v0 = DataverseCodeValidator()
        assert v_v0.validate_paths([v0_dir])
        assert "DDV-PY-001" not in {f.code for f in v_v0.findings}

        # 3. Broken code exercising all major rules (including block-scoped C# namespace + Allman braces!)
        bad_dir = root / "broken"
        bad_dir.mkdir()
        (bad_dir / "bad_app.py").write_text(
            """
from PowerPlatform.Dataverse import AsyncDataverseClient
from PowerPlatform.Dataverse.client import DataverseClient
scope = "https://contoso.crm.dynamics.com/api/data/v9.2/.default"
secret_cfg = dict(client_secret="superSecretValue123456")
payload = {"_parentaccountid_value@odata.bind": "/api/data/v9.2/account(11111111-1111-1111-1111-111111111111)"}

async def broken_route():
    with DataverseClient("https://contoso.crm.dynamics.com", None) as client:
        rows = client.query_sql("SELECT * FROM account")
        return rows
""",
            encoding="utf-8",
        )
        (bad_dir / "BadPlugin.cs").write_text(
            """
using System.Net.Http;
using Microsoft.Xrm.Sdk;
using Microsoft.Xrm.Sdk.Query;

namespace Contoso.Plugins
{
    public class BadPlugin : IPlugin
    {
        private IOrganizationService _cachedService;
        public void Execute(IServiceProvider sp)
        {
            var http = new HttpClient();
            var q = new ColumnSet(true);
            _cachedService.Update(new Entity("account"));
        }
    }
}
""",
            encoding="utf-8",
        )
        (bad_dir / "form.js").write_text(
            """
function onLoad() {
    var name = Xrm.Page.getAttribute("name").getValue();
}
""",
            encoding="utf-8",
        )
        v_bad = DataverseCodeValidator()
        assert not v_bad.validate_paths([bad_dir])
        bad_codes = {f.code for f in v_bad.findings}
        for expected in (
            "DDV-AUTH-001",
            "DDV-AUTH-002",
            "DDV-ODATA-001",
            "DDV-ODATA-002",
            "DDV-ODATA-003",
            "DDV-PY-001",
            "DDV-PY-002",
            "DDV-PLG-001",
            "DDV-PLG-002",
            "DDV-PLG-003",
            "DDV-JS-001",
        ):
            assert expected in bad_codes, f"Missing expected finding {expected} in {bad_codes}"

    print("PASS  validate_dataverse_code.py self-test (Entra scope, SDK v1/v0, OData, C# block-namespace IPlugin, and Xrm.WebApi checks verified)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Dataverse Python, C# IPlugin, OData & JS/TS code")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-test")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    if not args.paths:
        parser.error("Provide at least one file/directory or --self-test")

    validator = DataverseCodeValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        crit = [f for f in validator.findings if f.severity == "CRITICAL"]
        warn = [f for f in validator.findings if f.severity == "WARNING"]
        print(f"# Dataverse Code Validation Report\n\nFound: {len(crit)} critical, {len(warn)} warnings\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}` - {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
