#!/usr/bin/env python3
"""
Microsoft Dataverse MCP Server (v2.0.0)
=======================================

Production-grade Model Context Protocol (MCP) server for Microsoft Dataverse (Web API v9.2
+ PowerPlatform-Dataverse-Client SDK v1.x/v0.x compatibility).

Key Capabilities (22 Tools):
- Auto-connects from `DATAVERSE_URL` & `DATAVERSE_AUTH_METHOD` environment variables
- Supports keyless `default` (`DefaultAzureCredential`), `managed_identity`, `azure_cli`,
  `interactive`, `device_code`, `client_secret`, and `certificate` authentication
- Enforces `DATAVERSE_READ_ONLY=true` guardrail when auditing production environments
- Non-blocking `asyncio.to_thread` execution so slow queries never freeze stdio MCP transport
- Automatic HTTP `429 Too Many Requests` (`Retry-After`) backoff + `x-ms-dop-hint` telemetry
- Full Web API v9.2 coverage: WhoAmI, OData (with formatted values & paging), FetchXML,
  read-only SQL (`?sql=`), Get, Create, Bulk Create (`CreateMultiple`), Update, Upsert
  (Alternate Keys), Delete, Associate/Disassociate (`$ref`), Custom Actions/Functions,
  Transactional `$batch`, Table/Column DDL, Solutions, Global Choices, and File Upload/Download.

Run `python dataverse_server.py --self-test` to execute offline unit tests.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

API_VERSION = os.environ.get("DATAVERSE_API_VERSION", "v9.2")
DEFAULT_HEADERS = {
    "Accept": "application/json",
    "OData-MaxVersion": "4.0",
    "OData-Version": "4.0",
}

MUTATING_TOOLS = {
    "dataverse_create_record",
    "dataverse_create_records",
    "dataverse_update_record",
    "dataverse_upsert_record",
    "dataverse_delete_record",
    "dataverse_associate",
    "dataverse_disassociate",
    "dataverse_execute_action",
    "dataverse_batch",
    "dataverse_create_table",
    "dataverse_create_column",
    "dataverse_upload_file",
}

READONLY_SQL_DISALLOWED_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|EXEC|EXECUTE|MERGE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)

STANDARD_PLURALS: Dict[str, str] = {
    "account": "accounts",
    "activitypointer": "activitypointers",
    "annotation": "annotations",
    "appointment": "appointments",
    "businessunit": "businessunits",
    "campaign": "campaigns",
    "competitor": "competitors",
    "connection": "connections",
    "contact": "contacts",
    "currency": "transactioncurrencies",
    "email": "emails",
    "entitlement": "entitlements",
    "environmentvariabledefinition": "environmentvariabledefinitions",
    "environmentvariablevalue": "environmentvariablevalues",
    "fax": "faxes",
    "feedback": "feedback",
    "goal": "goals",
    "incident": "incidents",
    "invoice": "invoices",
    "knowledgearticle": "knowledgearticles",
    "lead": "leads",
    "letter": "letters",
    "list": "lists",
    "mailbox": "mailboxes",
    "opportunity": "opportunities",
    "organization": "organizations",
    "phonecall": "phonecalls",
    "position": "positions",
    "pricelevel": "pricelevels",
    "product": "products",
    "publisher": "publishers",
    "queue": "queues",
    "queueitem": "queueitems",
    "quote": "quotes",
    "role": "roles",
    "salesorder": "salesorders",
    "savedquery": "savedqueries",
    "solution": "solutions",
    "subject": "subjects",
    "systemuser": "systemusers",
    "task": "tasks",
    "team": "teams",
    "territory": "territories",
    "transactioncurrency": "transactioncurrencies",
    "uom": "uoms",
    "workflow": "workflows",
}


def normalize_org_url(raw_url: str) -> str:
    """Normalize a Dataverse environment URL and strip accidental /api/data/v9.x suffixes."""
    cleaned = raw_url.strip().rstrip("/")
    cleaned = re.sub(r"/api/data/v\d+\.\d+.*$", "", cleaned, flags=re.IGNORECASE)
    if not cleaned.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise ValueError(f"Dataverse URL must use https:// (got: {raw_url!r})")
    return cleaned


def infer_entity_set_name(name: str, entity_set_cache: Optional[Dict[str, str]] = None) -> str:
    """Resolve logical/schema table name to OData EntitySetName."""
    low = name.strip().lower()
    if entity_set_cache and low in entity_set_cache:
        return entity_set_cache[low]
    if low in STANDARD_PLURALS:
        return STANDARD_PLURALS[low]
    if low.endswith("s") and low[:-1] in STANDARD_PLURALS:
        return low
    if low.endswith(("s", "x", "z", "ch", "sh")):
        return f"{low}es" if not low.endswith("s") else low
    if low.endswith("y") and len(low) > 1 and low[-2] not in "aeiou":
        return f"{low[:-1]}ies"
    return f"{low}s"


def is_read_only_mode() -> bool:
    return os.environ.get("DATAVERSE_READ_ONLY", "false").strip().lower() in {"1", "true", "yes", "on"}


def validate_readonly_sql(sql: str) -> Optional[str]:
    stripped = sql.strip()
    if not stripped:
        return "SQL query cannot be empty."
    if not stripped.upper().startswith("SELECT"):
        return "Dataverse SQL queries are read-only and must begin with SELECT."
    m = READONLY_SQL_DISALLOWED_RE.search(stripped)
    if m:
        return f"Disallowed SQL keyword `{m.group(1).upper()}` in read-only Dataverse SQL query."
    if ";" in stripped.rstrip(";"):
        return "Multiple SQL statements (`;`) are not supported by Dataverse Web API SQL."
    return None


def resolve_safe_local_path(raw_path: str, must_exist: bool = False) -> Path:
    """Resolve file path safely, enforcing optional DATAVERSE_ALLOWED_FILE_ROOT containment."""
    target = Path(raw_path).expanduser().resolve()
    allowed_root_env = os.environ.get("DATAVERSE_ALLOWED_FILE_ROOT", "").strip()
    if allowed_root_env:
        allowed_root = Path(allowed_root_env).expanduser().resolve()
        if not target.is_relative_to(allowed_root):
            raise ValueError(f"File path '{target}' is outside DATAVERSE_ALLOWED_FILE_ROOT ('{allowed_root}').")
    if must_exist and not target.is_file():
        raise FileNotFoundError(f"Local file not found: {target}")
    return target


class DataverseWebApiSession:
    """
    Resilient Microsoft Dataverse Web API v9.2 client with Entra ID token management,
    HTTP 429 `Retry-After` backoff, `x-ms-dop-hint` telemetry, and optional SDK delegation.
    """

    def __init__(
        self,
        base_url: str,
        credential: Any,
        auth_method: str = "default",
        http_session: Any = None,
        max_retries: int = 4,
    ) -> None:
        self.base_url = normalize_org_url(base_url)
        self.api_root = f"{self.base_url}/api/data/{API_VERSION}"
        self.scope = f"{self.base_url}/.default"
        self.credential = credential
        self.auth_method = auth_method
        self.max_retries = max_retries
        self.entity_set_cache: Dict[str, str] = dict(STANDARD_PLURALS)
        self.rate_limit_telemetry: Dict[str, Any] = {}
        self._sdk_client: Any = None

        if http_session is not None:
            self.http = http_session
        else:
            import requests

            self.http = requests.Session()

    def _bearer_token(self) -> str:
        token = self.credential.get_token(self.scope)
        return token.token

    def _record_telemetry(self, headers: Dict[str, Any]) -> None:
        low = {k.lower(): v for k, v in (headers or {}).items()}
        for key, alias in (
            ("x-ms-ratelimit-burst-remaining-xrm-requests", "burst_remaining_requests"),
            ("x-ms-ratelimit-time-remaining-xrm-requests", "execution_time_remaining_sec"),
            ("x-ms-dop-hint", "recommended_parallelism"),
            ("req_id", "request_id"),
        ):
            if key in low:
                self.rate_limit_telemetry[alias] = low[key]

    def request(
        self,
        method: str,
        path_or_url: str,
        *,
        params: Optional[Dict[str, str]] = None,
        json_body: Any = None,
        raw_body: Optional[bytes] = None,
        extra_headers: Optional[Dict[str, str]] = None,
        timeout: int = 60,
    ) -> Any:
        url = path_or_url if path_or_url.startswith("https://") or path_or_url.startswith("http://") else f"{self.api_root}/{path_or_url.lstrip('/')}"
        headers = dict(DEFAULT_HEADERS)
        headers["Authorization"] = f"Bearer {self._bearer_token()}"
        if json_body is not None and "Content-Type" not in (extra_headers or {}):
            headers["Content-Type"] = "application/json; charset=utf-8"
        if extra_headers:
            headers.update(extra_headers)

        attempt = 0
        while True:
            resp = self.http.request(
                method=method.upper(),
                url=url,
                params=params,
                json=json_body,
                data=raw_body,
                headers=headers,
                timeout=timeout,
            )
            self._record_telemetry(getattr(resp, "headers", {}) or {})

            if resp.status_code in {429, 502, 503, 504} and attempt < self.max_retries:
                retry_hdr = (resp.headers or {}).get("Retry-After") or (resp.headers or {}).get("retry-after")
                try:
                    wait_sec = min(float(retry_hdr), 60.0) if retry_hdr else float(2 ** (attempt + 1))
                except ValueError:
                    wait_sec = float(2 ** (attempt + 1))
                time.sleep(wait_sec)
                attempt += 1
                continue

            if resp.status_code >= 400:
                detail = resp.text
                code = None
                try:
                    err_json = resp.json().get("error", {})
                    code = err_json.get("code")
                    detail = err_json.get("message") or detail
                except Exception:  # noqa: BLE001
                    pass
                raise DataverseApiError(
                    message=detail,
                    status_code=resp.status_code,
                    error_code=code,
                    is_transient=resp.status_code in {408, 429, 500, 502, 503, 504},
                )
            return resp

    def resolve_entity_set(self, table_name: str) -> str:
        low = table_name.strip().lower()
        if low in self.entity_set_cache:
            return self.entity_set_cache[low]
        try:
            resp = self.request(
                "GET",
                f"EntityDefinitions(LogicalName='{low}')",
                params={"$select": "LogicalName,EntitySetName"},
            )
            eset = resp.json().get("EntitySetName")
            if eset:
                self.entity_set_cache[low] = eset
                return eset
        except Exception:  # noqa: BLE001
            pass
        inferred = infer_entity_set_name(low, self.entity_set_cache)
        self.entity_set_cache[low] = inferred
        return inferred

    def get_sdk_client(self) -> Any:
        """Lazily initialize PowerPlatform-Dataverse-Client (supports v1.x GA and v0.x beta)."""
        if self._sdk_client is not None:
            return self._sdk_client
        try:
            from PowerPlatform.Dataverse import DataverseClient  # v1.x GA

            self._sdk_client = DataverseClient(self.base_url, self.credential)
            return self._sdk_client
        except ImportError:
            from PowerPlatform.Dataverse.client import DataverseClient  # v0.x fallback

            self._sdk_client = DataverseClient(self.base_url, self.credential)
            return self._sdk_client


class DataverseApiError(Exception):
    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        is_transient: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.is_transient = is_transient


# Global active session
_session: Optional[DataverseWebApiSession] = None


def build_credential(
    auth_method: str = "default",
    tenant_id: Optional[str] = None,
    client_id: Optional[str] = None,
    client_secret: Optional[str] = None,
    certificate_path: Optional[str] = None,
) -> Any:
    """Build an azure.identity TokenCredential supporting all enterprise & local flows."""
    import azure.identity as az_id

    method = (auth_method or "default").strip().lower()
    tenant_id = tenant_id or os.environ.get("AZURE_TENANT_ID") or None
    client_id = client_id or os.environ.get("AZURE_CLIENT_ID") or None
    client_secret = client_secret or os.environ.get("AZURE_CLIENT_SECRET") or None
    certificate_path = certificate_path or os.environ.get("AZURE_CLIENT_CERTIFICATE_PATH") or None

    if method in {"default", "auto"}:
        kwargs: Dict[str, Any] = {}
        if client_id and not client_secret:
            kwargs["managed_identity_client_id"] = client_id
        return az_id.DefaultAzureCredential(**kwargs)
    if method in {"managed_identity", "msi"}:
        return az_id.ManagedIdentityCredential(client_id=client_id) if client_id else az_id.ManagedIdentityCredential()
    if method in {"azure_cli", "cli"}:
        return az_id.AzureCliCredential(tenant_id=tenant_id) if tenant_id else az_id.AzureCliCredential()
    if method == "interactive":
        kwargs = {}
        if tenant_id:
            kwargs["tenant_id"] = tenant_id
        if client_id:
            kwargs["client_id"] = client_id
        return az_id.InteractiveBrowserCredential(**kwargs)
    if method == "device_code":
        kwargs = {}
        if tenant_id:
            kwargs["tenant_id"] = tenant_id
        if client_id:
            kwargs["client_id"] = client_id
        return az_id.DeviceCodeCredential(**kwargs)
    if method == "client_secret":
        if not all([tenant_id, client_id, client_secret]):
            raise ValueError("client_secret auth requires tenant_id, client_id, and client_secret (or AZURE_TENANT_ID/AZURE_CLIENT_ID/AZURE_CLIENT_SECRET).")
        return az_id.ClientSecretCredential(tenant_id=tenant_id, client_id=client_id, client_secret=client_secret)
    if method == "certificate":
        if not all([tenant_id, client_id, certificate_path]):
            raise ValueError("certificate auth requires tenant_id, client_id, and certificate_path.")
        return az_id.ClientCertificateCredential(
            tenant_id=tenant_id,
            client_id=client_id,
            certificate_path=certificate_path,
        )
    raise ValueError(
        f"Unknown auth_method '{auth_method}'. Supported: default, managed_identity, azure_cli, interactive, device_code, client_secret, certificate."
    )


def get_or_auto_connect_session() -> DataverseWebApiSession:
    """Return active session, auto-connecting from DATAVERSE_URL env var if not yet connected."""
    global _session
    if _session is not None:
        return _session

    env_url = os.environ.get("DATAVERSE_URL", "").strip()
    if env_url:
        auth_method = os.environ.get("DATAVERSE_AUTH_METHOD", "default").strip() or "default"
        cred = build_credential(auth_method=auth_method)
        _session = DataverseWebApiSession(base_url=env_url, credential=cred, auth_method=auth_method)
        return _session

    raise RuntimeError(
        "Not connected to Dataverse. Call `dataverse_connect` or set `DATAVERSE_URL` in your environment / `.mcp.json`."
    )


def format_error(exc: Exception) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "success": False,
        "error": str(exc),
        "type": type(exc).__name__,
    }
    if isinstance(exc, DataverseApiError):
        payload["status_code"] = exc.status_code
        payload["error_code"] = exc.error_code
        payload["is_transient"] = exc.is_transient
    elif hasattr(exc, "status_code"):
        payload["status_code"] = getattr(exc, "status_code", None)
        payload["error_code"] = getattr(exc, "code", None)
        payload["is_transient"] = getattr(exc, "is_transient", False)
    return payload


def _extract_record_id_from_headers(headers: Dict[str, Any]) -> Optional[str]:
    low = {k.lower(): v for k, v in (headers or {}).items()}
    entity_id_url = low.get("odata-entityid") or low.get("location") or ""
    m = re.search(r"\(([0-9a-fA-F-]{36})\)", entity_id_url)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# Synchronous Worker Implementations (dispatched via asyncio.to_thread)
# ---------------------------------------------------------------------------

def _sync_connect(
    base_url: str,
    auth_method: str = "default",
    tenant_id: Optional[str] = None,
    client_id: Optional[str] = None,
    client_secret: Optional[str] = None,
    certificate_path: Optional[str] = None,
) -> Dict[str, Any]:
    global _session
    cred = build_credential(
        auth_method=auth_method,
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        certificate_path=certificate_path,
    )
    sess = DataverseWebApiSession(base_url=base_url, credential=cred, auth_method=auth_method)
    whoami = sess.request("GET", "WhoAmI()").json()
    _session = sess
    return {
        "success": True,
        "message": f"Connected to {sess.base_url}",
        "base_url": sess.base_url,
        "auth_method": auth_method,
        "read_only_mode": is_read_only_mode(),
        "user_id": whoami.get("UserId"),
        "business_unit_id": whoami.get("BusinessUnitId"),
        "organization_id": whoami.get("OrganizationId"),
        "rate_limits": sess.rate_limit_telemetry,
    }


def _sync_whoami() -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    data = sess.request("GET", "WhoAmI()").json()
    return {
        "success": True,
        "base_url": sess.base_url,
        "auth_method": sess.auth_method,
        "read_only_mode": is_read_only_mode(),
        "user_id": data.get("UserId"),
        "business_unit_id": data.get("BusinessUnitId"),
        "organization_id": data.get("OrganizationId"),
        "rate_limits": sess.rate_limit_telemetry,
    }


def _sync_list_tables(custom_only: bool = False, filter_name: Optional[str] = None, limit: int = 200) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    params: Dict[str, str] = {
        "$select": "LogicalName,SchemaName,EntitySetName,PrimaryIdAttribute,PrimaryNameAttribute,IsCustomEntity,TableType",
    }
    if custom_only:
        params["$filter"] = "IsCustomEntity eq true"
    resp = sess.request("GET", "EntityDefinitions", params=params)
    items = resp.json().get("value", [])
    for item in items:
        lname = (item.get("LogicalName") or "").lower()
        eset = item.get("EntitySetName")
        if lname and eset:
            sess.entity_set_cache[lname] = eset

    if filter_name:
        needle = filter_name.lower()
        items = [
            t for t in items
            if needle in (t.get("LogicalName") or "").lower() or needle in (t.get("SchemaName") or "").lower()
        ]

    items.sort(key=lambda x: (x.get("LogicalName") or ""))
    return {
        "success": True,
        "count": len(items),
        "tables": items[:limit],
        "truncated": len(items) > limit,
    }


def _sync_get_table_info(table_schema_name: str) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    lname = table_schema_name.strip().lower()
    resp = sess.request(
        "GET",
        f"EntityDefinitions(LogicalName='{lname}')",
        params={
            "$select": "LogicalName,SchemaName,EntitySetName,PrimaryIdAttribute,PrimaryNameAttribute,IsCustomEntity,TableType,ChangeTrackingEnabled",
            "$expand": "Attributes($select=LogicalName,SchemaName,AttributeType,RequiredLevel,IsPrimaryId,IsPrimaryName),Keys($select=LogicalName,KeyAttributes)",
        },
    )
    info = resp.json()
    if info.get("EntitySetName"):
        sess.entity_set_cache[lname] = info["EntitySetName"]
    return {"success": True, "table_info": info}


def _sync_query(
    table_schema_name: str,
    select: Optional[List[str]] = None,
    filter: Optional[str] = None,
    orderby: Optional[List[str]] = None,
    top: Optional[int] = None,
    expand: Optional[List[str]] = None,
    include_formatted_values: bool = False,
    page_size: int = 250,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    params: Dict[str, str] = {}
    if select:
        params["$select"] = ",".join(select)
    if filter:
        params["$filter"] = filter
    if orderby:
        params["$orderby"] = ",".join(orderby)
    if top and top <= page_size:
        params["$top"] = str(top)
    if expand:
        params["$expand"] = ",".join(expand)

    prefer_parts = [f"odata.maxpagesize={min(max(page_size, 1), 5000)}"]
    if include_formatted_values:
        prefer_parts.append('odata.include-annotations="OData.Community.Display.V1.FormattedValue"')
    headers = {"Prefer": ",".join(prefer_parts)}

    cap = top or 1000
    records: List[Dict[str, Any]] = []
    next_url: Optional[str] = eset
    first_page = True
    while next_url and len(records) < cap:
        resp = sess.request("GET", next_url, params=params if first_page else None, extra_headers=headers)
        first_page = False
        body = resp.json()
        records.extend(body.get("value", []))
        next_url = body.get("@odata.nextLink")

    return {
        "success": True,
        "entity_set": eset,
        "count": min(len(records), cap),
        "records": records[:cap],
        "has_more": bool(next_url),
        "rate_limits": sess.rate_limit_telemetry,
    }


def _sync_query_sql(sql: str) -> Dict[str, Any]:
    err = validate_readonly_sql(sql)
    if err:
        return {"success": False, "error": err, "type": "ValidationError"}
    sess = get_or_auto_connect_session()
    # Extract FROM <table> to route `?sql=` to the table's EntitySet endpoint
    m = re.search(r"\bFROM\s+\[?([a-zA-Z0-9_]+)\]?", sql, re.IGNORECASE)
    if not m:
        return {"success": False, "error": "SQL query must include a `FROM <table>` clause.", "type": "ValidationError"}
    eset = sess.resolve_entity_set(m.group(1))
    resp = sess.request("GET", eset, params={"sql": sql})
    rows = resp.json().get("value", [])
    return {"success": True, "count": len(rows), "results": rows}


def _sync_query_fetchxml(table_schema_name: str, fetch_xml: str, include_formatted_values: bool = True) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    headers: Dict[str, str] = {}
    if include_formatted_values:
        headers["Prefer"] = 'odata.include-annotations="*"'
    resp = sess.request("GET", eset, params={"fetchXml": fetch_xml.strip()}, extra_headers=headers)
    body = resp.json()
    rows = body.get("value", [])
    return {
        "success": True,
        "count": len(rows),
        "records": rows,
        "paging_cookie": body.get("@Microsoft.Dynamics.CRM.fetchxmlpagingcookie"),
        "more_records": body.get("@Microsoft.Dynamics.CRM.morerecords", False),
    }


def _sync_get_record(
    table_schema_name: str,
    record_id: str,
    select: Optional[List[str]] = None,
    expand: Optional[List[str]] = None,
    include_formatted_values: bool = True,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    params: Dict[str, str] = {}
    if select:
        params["$select"] = ",".join(select)
    if expand:
        params["$expand"] = ",".join(expand)
    headers = {"Prefer": 'odata.include-annotations="*"'} if include_formatted_values else None
    clean_id = record_id.strip("{}")
    resp = sess.request("GET", f"{eset}({clean_id})", params=params or None, extra_headers=headers)
    return {"success": True, "record": resp.json()}


def _sync_create_record(table_schema_name: str, data: Dict[str, Any], return_record: bool = False) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    headers = {"Prefer": "return=representation"} if return_record else None
    resp = sess.request("POST", eset, json_body=data, extra_headers=headers)
    if return_record and resp.content:
        created = resp.json()
        return {"success": True, "record": created, "record_id": _extract_record_id_from_headers(resp.headers)}
    rec_id = _extract_record_id_from_headers(resp.headers)
    return {"success": True, "record_id": rec_id, "message": f"Created record in {eset}"}


def _sync_create_records(table_schema_name: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not records:
        return {"success": True, "record_ids": [], "count": 0}
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    logical = table_schema_name.strip().lower()

    # Try high-throughput CreateMultiple action first; gracefully fall back to sequential if unsupported on table
    targets = []
    for rec in records:
        item = dict(rec)
        item.setdefault("@odata.type", f"Microsoft.Dynamics.CRM.{logical}")
        targets.append(item)
    try:
        resp = sess.request("POST", f"{eset}/Microsoft.Dynamics.CRM.CreateMultiple", json_body={"Targets": targets})
        ids = list(resp.json().get("Ids", []))
        return {
            "success": True,
            "method": "CreateMultiple",
            "record_ids": ids,
            "count": len(ids),
            "rate_limits": sess.rate_limit_telemetry,
        }
    except DataverseApiError as exc:
        if exc.status_code not in {400, 404, 501}:
            raise

    ids = []
    for rec in records:
        r = sess.request("POST", eset, json_body=rec)
        ids.append(_extract_record_id_from_headers(r.headers))
    return {"success": True, "method": "sequential_fallback", "record_ids": ids, "count": len(ids)}


def _sync_update_record(
    table_schema_name: str,
    record_id: str,
    data: Dict[str, Any],
    prevent_create: bool = True,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    clean_id = record_id.strip("{}")
    headers = {"If-Match": "*"} if prevent_create else None
    sess.request("PATCH", f"{eset}({clean_id})", json_body=data, extra_headers=headers)
    return {"success": True, "message": f"Updated {eset}({clean_id})"}


def _sync_upsert_record(
    table_schema_name: str,
    alternate_keys: Dict[str, Any],
    data: Dict[str, Any],
    insert_only: bool = False,
) -> Dict[str, Any]:
    if not alternate_keys:
        raise ValueError("alternate_keys must contain at least one key-value pair for Upsert.")
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    key_parts = []
    for k, v in alternate_keys.items():
        if isinstance(v, str):
            escaped = v.replace("'", "''")
            key_parts.append(f"{k}='{escaped}'")
        else:
            key_parts.append(f"{k}={v}")
    key_expr = ",".join(key_parts)
    headers = {"If-None-Match": "*"} if insert_only else None
    resp = sess.request("PATCH", f"{eset}({key_expr})", json_body=data, extra_headers=headers)
    created = resp.status_code == 201
    return {
        "success": True,
        "operation": "created" if created else "updated",
        "record_id": _extract_record_id_from_headers(resp.headers),
        "target": f"{eset}({key_expr})",
    }


def _sync_delete_record(table_schema_name: str, record_id: str) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    clean_id = record_id.strip("{}")
    sess.request("DELETE", f"{eset}({clean_id})")
    return {"success": True, "message": f"Deleted {eset}({clean_id})"}


def _sync_associate(
    parent_table: str,
    parent_id: str,
    navigation_property: str,
    child_table: str,
    child_id: str,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    p_set = sess.resolve_entity_set(parent_table)
    c_set = sess.resolve_entity_set(child_table)
    body = {"@odata.id": f"{sess.api_root}/{c_set}({child_id.strip('{}')})"}
    sess.request("POST", f"{p_set}({parent_id.strip('{}')})/{navigation_property}/$ref", json_body=body)
    return {
        "success": True,
        "message": f"Associated {p_set}({parent_id}) -> {navigation_property} -> {c_set}({child_id})",
    }


def _sync_disassociate(
    parent_table: str,
    parent_id: str,
    navigation_property: str,
    child_id: Optional[str] = None,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    p_set = sess.resolve_entity_set(parent_table)
    if child_id:
        path = f"{p_set}({parent_id.strip('{}')})/{navigation_property}({child_id.strip('{}')})/$ref"
    else:
        path = f"{p_set}({parent_id.strip('{}')})/{navigation_property}/$ref"
    sess.request("DELETE", path)
    return {"success": True, "message": f"Disassociated {path}"}


def _sync_execute_action(
    action_or_function_name: str,
    parameters: Optional[Dict[str, Any]] = None,
    http_method: str = "POST",
    bound_table: Optional[str] = None,
    bound_record_id: Optional[str] = None,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    prefix = ""
    if bound_table:
        eset = sess.resolve_entity_set(bound_table)
        prefix = f"{eset}({bound_record_id.strip('{}')})/" if bound_record_id else f"{eset}/"

    method = http_method.upper()
    if method == "GET":
        if parameters:
            args = []
            for idx, (k, v) in enumerate(parameters.items(), start=1):
                alias = f"@p{idx}"
                args.append((k, alias, json.dumps(v) if isinstance(v, (dict, list, bool)) else f"'{v}'" if isinstance(v, str) else str(v)))
            sig = ",".join(f"{k}={alias}" for k, alias, _ in args)
            qparams = {alias: val for _, alias, val in args}
            resp = sess.request("GET", f"{prefix}{action_or_function_name}({sig})", params=qparams)
        else:
            resp = sess.request("GET", f"{prefix}{action_or_function_name}()")
    else:
        resp = sess.request("POST", f"{prefix}{action_or_function_name}", json_body=parameters or {})

    data = resp.json() if resp.content else {}
    return {"success": True, "status_code": resp.status_code, "response": data}


def _sync_batch(operations: List[Dict[str, Any]], atomic_changeset: bool = True) -> Dict[str, Any]:
    """Execute an OData v4 `$batch` request (with optional atomic transactional changeset)."""
    if not operations:
        return {"success": True, "status_code": 200, "raw_response": ""}
    sess = get_or_auto_connect_session()
    batch_id = f"batch_{uuid.uuid4()}"
    lines: List[str] = []

    if atomic_changeset:
        changeset_id = f"changeset_{uuid.uuid4()}"
        lines.append(f"--{batch_id}")
        lines.append(f"Content-Type: multipart/mixed; boundary={changeset_id}")
        lines.append("")
        for idx, op in enumerate(operations, start=1):
            method = op["method"].upper()
            rel_path = op["path"].lstrip("/")
            body_str = json.dumps(op.get("body")) if op.get("body") is not None else ""
            lines.append(f"--{changeset_id}")
            lines.append("Content-Type: application/http")
            lines.append("Content-Transfer-Encoding: binary")
            lines.append(f"Content-ID: {idx}")
            lines.append("")
            lines.append(f"{method} {sess.api_root}/{rel_path} HTTP/1.1")
            lines.append("Content-Type: application/json; type=entry")
            lines.append("")
            if body_str:
                lines.append(body_str)
        lines.append(f"--{changeset_id}--")
    else:
        for op in operations:
            method = op["method"].upper()
            rel_path = op["path"].lstrip("/")
            body_str = json.dumps(op.get("body")) if op.get("body") is not None else ""
            lines.append(f"--{batch_id}")
            lines.append("Content-Type: application/http")
            lines.append("Content-Transfer-Encoding: binary")
            lines.append("")
            lines.append(f"{method} {sess.api_root}/{rel_path} HTTP/1.1")
            lines.append("Accept: application/json")
            if body_str:
                lines.append("Content-Type: application/json")
            lines.append("")
            if body_str:
                lines.append(body_str)

    lines.append(f"--{batch_id}--")
    lines.append("")
    payload = "\r\n".join(lines).encode("utf-8")

    resp = sess.request(
        "POST",
        "$batch",
        raw_body=payload,
        extra_headers={"Content-Type": f"multipart/mixed; boundary={batch_id}"},
        timeout=120,
    )
    return {
        "success": True,
        "status_code": resp.status_code,
        "atomic_changeset": atomic_changeset,
        "operation_count": len(operations),
        "raw_response": resp.text[:4000],
    }


def _sync_list_solutions(unmanaged_only: bool = True) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    params: Dict[str, str] = {
        "$select": "uniquename,friendlyname,version,ismanaged,modifiedon",
        "$expand": "publisherid($select=uniquename,customizationprefix)",
        "$orderby": "modifiedon desc",
    }
    if unmanaged_only:
        params["$filter"] = "ismanaged eq false and isvisible eq true"
    else:
        params["$filter"] = "isvisible eq true"
    resp = sess.request("GET", "solutions", params=params)
    items = resp.json().get("value", [])
    return {"success": True, "count": len(items), "solutions": items}


def _sync_create_table(
    table_schema_name: str,
    columns: Dict[str, Any],
    primary_column_schema_name: Optional[str] = None,
    solution_unique_name: Optional[str] = None,
) -> Dict[str, Any]:
    if "_" not in table_schema_name:
        raise ValueError(f"Custom table schema name '{table_schema_name}' must start with a publisher prefix (e.g. 'contoso_Project').")
    sess = get_or_auto_connect_session()
    sdk = sess.get_sdk_client()
    kwargs: Dict[str, Any] = {"columns": columns}
    if primary_column_schema_name:
        kwargs["primary_column_schema_name"] = primary_column_schema_name
    if solution_unique_name:
        kwargs["solution_unique_name"] = solution_unique_name

    # Support both v1.x GA (`sdk.tables.create`) and v0.x (`sdk.create_table`)
    if hasattr(sdk, "tables") and hasattr(sdk.tables, "create"):
        info = sdk.tables.create(table_schema_name, **kwargs)
    else:
        info = sdk.create_table(table_schema_name, **kwargs)
    return {"success": True, "table_info": info, "message": f"Created table {table_schema_name}"}


def _sync_create_column(
    table_schema_name: str,
    columns: Dict[str, Any],
    solution_unique_name: Optional[str] = None,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    sdk = sess.get_sdk_client()
    if hasattr(sdk, "tables") and hasattr(sdk.tables, "add_columns"):
        kwargs = {"solution_unique_name": solution_unique_name} if solution_unique_name else {}
        created = sdk.tables.add_columns(table_schema_name, columns, **kwargs)
    elif hasattr(sdk, "tables") and hasattr(sdk.tables, "create_columns"):
        created = sdk.tables.create_columns(table_schema_name, columns)
    else:
        created = sdk.create_columns(table_schema_name, columns)
    return {
        "success": True,
        "columns_created": created,
        "message": f"Added {len(columns)} column(s) to {table_schema_name}",
    }


def _sync_upload_file(
    table_schema_name: str,
    record_id: str,
    file_attribute: str,
    file_path: str,
    mode: str = "small",
) -> Dict[str, Any]:
    safe_file = resolve_safe_local_path(file_path, must_exist=True)
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    clean_id = record_id.strip("{}")
    size_bytes = safe_file.stat().st_size

    if mode == "small" and size_bytes <= 120 * 1024 * 1024:
        sess.request(
            "PATCH",
            f"{eset}({clean_id})/{file_attribute}",
            raw_body=safe_file.read_bytes(),
            extra_headers={
                "Content-Type": "application/octet-stream",
                "x-ms-file-name": urllib.parse.quote(safe_file.name),
            },
            timeout=180,
        )
        return {
            "success": True,
            "size_bytes": size_bytes,
            "message": f"Uploaded {safe_file.name} ({size_bytes} bytes) to {eset}({clean_id})/{file_attribute}",
        }

    # Delegate large >120MB chunked uploads to PowerPlatform-Dataverse-Client
    sdk = sess.get_sdk_client()
    if hasattr(sdk, "files") and hasattr(sdk.files, "upload"):
        sdk.files.upload(table_schema_name, clean_id, file_attribute, str(safe_file))
    else:
        sdk.upload_file(
            table_schema_name=table_schema_name,
            record_id=clean_id,
            file_name_attribute=file_attribute,
            path=str(safe_file),
            mode=mode,
        )
    return {
        "success": True,
        "size_bytes": size_bytes,
        "message": f"Uploaded chunked file {safe_file.name} to {eset}({clean_id})/{file_attribute}",
    }


def _sync_download_file(
    table_schema_name: str,
    record_id: str,
    file_attribute: str,
    output_path: str,
) -> Dict[str, Any]:
    safe_out = resolve_safe_local_path(output_path, must_exist=False)
    safe_out.parent.mkdir(parents=True, exist_ok=True)
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    clean_id = record_id.strip("{}")
    resp = sess.request(
        "GET",
        f"{eset}({clean_id})/{file_attribute}/$value",
        extra_headers={"Accept": "application/octet-stream"},
        timeout=180,
    )
    safe_out.write_bytes(resp.content)
    return {
        "success": True,
        "output_path": str(safe_out),
        "size_bytes": len(resp.content),
        "message": f"Downloaded {len(resp.content)} bytes to {safe_out}",
    }


# ---------------------------------------------------------------------------
# Tool Catalog & Async Dispatcher
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "dataverse_connect",
        "description": "Connect to a Microsoft Dataverse environment (supports DefaultAzureCredential, Managed Identity, Azure CLI, Interactive, Device Code, Client Secret, or Certificate)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_url": {"type": "string", "description": "Dataverse org URL (e.g. https://contoso.crm.dynamics.com)"},
                "auth_method": {
                    "type": "string",
                    "enum": ["default", "managed_identity", "azure_cli", "interactive", "device_code", "client_secret", "certificate"],
                    "default": "default",
                    "description": "Entra ID authentication method",
                },
                "tenant_id": {"type": "string", "description": "Entra Tenant ID (optional for default/cli/msi)"},
                "client_id": {"type": "string", "description": "Entra App / Managed Identity Client ID"},
                "client_secret": {"type": "string", "description": "Client secret (only for client_secret auth)"},
                "certificate_path": {"type": "string", "description": "PEM/PFX certificate path (only for certificate auth)"},
            },
            "required": ["base_url"],
        },
    },
    {
        "name": "dataverse_whoami",
        "description": "Execute WhoAmI() to verify Dataverse connectivity, UserId, BusinessUnitId, OrganizationId, and current Service Protection rate-limit budget",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "dataverse_list_tables",
        "description": "List tables (EntityDefinitions) in the Dataverse environment with optional custom-only or name filtering",
        "inputSchema": {
            "type": "object",
            "properties": {
                "custom_only": {"type": "boolean", "default": False, "description": "Only return custom publisher tables"},
                "filter_name": {"type": "string", "description": "Case-insensitive substring filter on LogicalName/SchemaName"},
                "limit": {"type": "integer", "default": 200, "description": "Max tables to return"},
            },
        },
    },
    {
        "name": "dataverse_get_table_info",
        "description": "Retrieve full EntityDefinition metadata including columns (Attributes), RequiredLevel, EntitySetName, and Alternate Keys",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string", "description": "Table logical/schema name (e.g. 'account', 'contoso_project')"},
            },
            "required": ["table_schema_name"],
        },
    },
    {
        "name": "dataverse_list_solutions",
        "description": "List Dataverse solutions with publisher customization prefixes and managed/unmanaged status",
        "inputSchema": {
            "type": "object",
            "properties": {
                "unmanaged_only": {"type": "boolean", "default": True, "description": "Only return unmanaged development solutions"},
            },
        },
    },
    {
        "name": "dataverse_query",
        "description": "Query Dataverse records via OData v4 ($select, $filter, $orderby, $top, $expand, @odata.nextLink paging, and formatted Choice/Lookup labels)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string", "description": "Table logical/schema name"},
                "select": {"type": "array", "items": {"type": "string"}, "description": "Columns to return (always specify to avoid SELECT *)"},
                "filter": {"type": "string", "description": "OData $filter expression (e.g. \"statecode eq 0 and revenue gt 100000\")"},
                "orderby": {"type": "array", "items": {"type": "string"}, "description": "Sort clauses (e.g. ['createdon desc'])"},
                "top": {"type": "integer", "description": "Maximum total rows to return"},
                "expand": {"type": "array", "items": {"type": "string"}, "description": "Navigation properties to expand"},
                "include_formatted_values": {"type": "boolean", "default": False, "description": "Include Display.V1.FormattedValue annotations"},
                "page_size": {"type": "integer", "default": 250, "description": "odata.maxpagesize (1-5000)"},
            },
            "required": ["table_schema_name"],
        },
    },
    {
        "name": "dataverse_query_sql",
        "description": "Execute a read-only SELECT T-SQL query against Dataverse Web API (?sql=)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "Read-only SELECT query (e.g. 'SELECT TOP 10 name, revenue FROM account WHERE statecode = 0')"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "dataverse_query_fetchxml",
        "description": "Execute a FetchXML query (supports multi-table outer joins, linked-entity filters, and aggregations)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string", "description": "Primary entity name in <entity name='...'>"},
                "fetch_xml": {"type": "string", "description": "Complete <fetch>...</fetch> XML string"},
                "include_formatted_values": {"type": "boolean", "default": True},
            },
            "required": ["table_schema_name", "fetch_xml"],
        },
    },
    {
        "name": "dataverse_get_record",
        "description": "Retrieve a single Dataverse record by GUID with optional $select, $expand, and formatted values",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "record_id": {"type": "string", "description": "Record GUID"},
                "select": {"type": "array", "items": {"type": "string"}},
                "expand": {"type": "array", "items": {"type": "string"}},
                "include_formatted_values": {"type": "boolean", "default": True},
            },
            "required": ["table_schema_name", "record_id"],
        },
    },
    {
        "name": "dataverse_create_record",
        "description": "Create a single record in a Dataverse table (use <navProperty>@odata.bind for lookups)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "data": {"type": "object", "description": "Column logical names and values"},
                "return_record": {"type": "boolean", "default": False, "description": "Send Prefer: return=representation"},
            },
            "required": ["table_schema_name", "data"],
        },
    },
    {
        "name": "dataverse_create_records",
        "description": "Bulk-create multiple records using Dataverse CreateMultiple (with automatic fallback)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["table_schema_name", "records"],
        },
    },
    {
        "name": "dataverse_update_record",
        "description": "Update an existing Dataverse record by GUID (sends If-Match: * by default to prevent accidental creation)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "record_id": {"type": "string"},
                "data": {"type": "object"},
                "prevent_create": {"type": "boolean", "default": True},
            },
            "required": ["table_schema_name", "record_id", "data"],
        },
    },
    {
        "name": "dataverse_upsert_record",
        "description": "Idempotently insert or update a Dataverse record using Alternate Keys",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "alternate_keys": {"type": "object", "description": "Alternate key column/value map (e.g. {'contoso_externalid': 'EXT-100'})"},
                "data": {"type": "object", "description": "Fields to set"},
                "insert_only": {"type": "boolean", "default": False, "description": "Send If-None-Match: * to fail if record already exists"},
            },
            "required": ["table_schema_name", "alternate_keys", "data"],
        },
    },
    {
        "name": "dataverse_delete_record",
        "description": "Delete a Dataverse record by GUID",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "record_id": {"type": "string"},
            },
            "required": ["table_schema_name", "record_id"],
        },
    },
    {
        "name": "dataverse_associate",
        "description": "Associate two Dataverse records across a 1:N or N:N navigation property ($ref)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_table": {"type": "string"},
                "parent_id": {"type": "string"},
                "navigation_property": {"type": "string", "description": "Collection-valued or single-valued navigation property name"},
                "child_table": {"type": "string"},
                "child_id": {"type": "string"},
            },
            "required": ["parent_table", "parent_id", "navigation_property", "child_table", "child_id"],
        },
    },
    {
        "name": "dataverse_disassociate",
        "description": "Remove a 1:N or N:N relationship link between Dataverse records ($ref)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_table": {"type": "string"},
                "parent_id": {"type": "string"},
                "navigation_property": {"type": "string"},
                "child_id": {"type": "string", "description": "Required for collection-valued navigation properties; omit for single-valued"},
            },
            "required": ["parent_table", "parent_id", "navigation_property"],
        },
    },
    {
        "name": "dataverse_execute_action",
        "description": "Execute a bound or unbound Dataverse Custom API, Action, or Function",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action_or_function_name": {"type": "string", "description": "e.g. 'Microsoft.Dynamics.CRM.contoso_ApproveOrder' or 'RetrieveVersion'"},
                "parameters": {"type": "object", "description": "Action/function input parameters"},
                "http_method": {"type": "string", "enum": ["POST", "GET"], "default": "POST"},
                "bound_table": {"type": "string", "description": "Optional table name for bound actions"},
                "bound_record_id": {"type": "string", "description": "Optional record GUID for entity-bound actions"},
            },
            "required": ["action_or_function_name"],
        },
    },
    {
        "name": "dataverse_batch",
        "description": "Execute multiple Web API operations in a single OData $batch request (with optional all-or-nothing transactional changeset)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "method": {"type": "string", "enum": ["POST", "PATCH", "DELETE", "GET"]},
                            "path": {"type": "string", "description": "Relative Web API path, e.g. 'accounts' or 'contacts(guid)'"},
                            "body": {"type": "object"},
                        },
                        "required": ["method", "path"],
                    },
                },
                "atomic_changeset": {"type": "boolean", "default": True, "description": "Wrap mutations in an atomic ACID changeset"},
            },
            "required": ["operations"],
        },
    },
    {
        "name": "dataverse_create_table",
        "description": "Create a custom Dataverse table inside an optional unmanaged solution",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string", "description": "Must include publisher prefix (e.g. 'contoso_Project')"},
                "columns": {"type": "object", "description": "Column map {schema_name: type}"},
                "primary_column_schema_name": {"type": "string"},
                "solution_unique_name": {"type": "string", "description": "Unmanaged solution UniqueName (strongly recommended)"},
            },
            "required": ["table_schema_name", "columns"],
        },
    },
    {
        "name": "dataverse_create_column",
        "description": "Add custom columns to an existing Dataverse table",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "columns": {"type": "object"},
                "solution_unique_name": {"type": "string"},
            },
            "required": ["table_schema_name", "columns"],
        },
    },
    {
        "name": "dataverse_upload_file",
        "description": "Upload a local file to a Dataverse File or Image column (<120MB direct stream or chunked large upload)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "record_id": {"type": "string"},
                "file_attribute": {"type": "string"},
                "file_path": {"type": "string"},
                "mode": {"type": "string", "enum": ["small", "chunk"], "default": "small"},
            },
            "required": ["table_schema_name", "record_id", "file_attribute", "file_path"],
        },
    },
    {
        "name": "dataverse_download_file",
        "description": "Download binary content from a Dataverse File or Image column to a local file",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_schema_name": {"type": "string"},
                "record_id": {"type": "string"},
                "file_attribute": {"type": "string"},
                "output_path": {"type": "string"},
            },
            "required": ["table_schema_name", "record_id", "file_attribute", "output_path"],
        },
    },
]

SYNC_HANDLERS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "dataverse_connect": _sync_connect,
    "dataverse_whoami": _sync_whoami,
    "dataverse_list_tables": _sync_list_tables,
    "dataverse_get_table_info": _sync_get_table_info,
    "dataverse_list_solutions": _sync_list_solutions,
    "dataverse_query": _sync_query,
    "dataverse_query_sql": _sync_query_sql,
    "dataverse_query_fetchxml": _sync_query_fetchxml,
    "dataverse_get_record": _sync_get_record,
    "dataverse_create_record": _sync_create_record,
    "dataverse_create_records": _sync_create_records,
    "dataverse_update_record": _sync_update_record,
    "dataverse_upsert_record": _sync_upsert_record,
    "dataverse_delete_record": _sync_delete_record,
    "dataverse_associate": _sync_associate,
    "dataverse_disassociate": _sync_disassociate,
    "dataverse_execute_action": _sync_execute_action,
    "dataverse_batch": _sync_batch,
    "dataverse_create_table": _sync_create_table,
    "dataverse_create_column": _sync_create_column,
    "dataverse_upload_file": _sync_upload_file,
    "dataverse_download_file": _sync_download_file,
}


async def dispatch_tool(name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Execute an MCP tool asynchronously off the event loop with read-only & error guardrails."""
    args = arguments or {}
    if name not in SYNC_HANDLERS:
        return {"success": False, "error": f"Unknown tool: {name}"}

    if name in MUTATING_TOOLS and is_read_only_mode():
        # Allow GET functions in dataverse_execute_action even in read-only mode
        if not (name == "dataverse_execute_action" and str(args.get("http_method", "POST")).upper() == "GET"):
            return {
                "success": False,
                "error": f"Tool `{name}` is blocked because `DATAVERSE_READ_ONLY=true` is enabled.",
                "type": "ReadOnlyGuardrailError",
            }

    try:
        return await asyncio.to_thread(SYNC_HANDLERS[name], **args)
    except Exception as exc:  # noqa: BLE001
        return format_error(exc)


async def serve_mcp() -> None:
    """Start the MCP stdio server."""
    try:
        from mcp.server import Server
        from mcp.server.stdio import stdio_server
        from mcp.types import TextContent, Tool
    except ImportError:
        print("Error: `mcp` package not installed. Run: pip install -r mcp/requirements.txt", file=sys.stderr)
        sys.exit(1)

    server = Server("dataverse")

    @server.list_tools()
    async def handle_list_tools() -> List[Tool]:
        return [
            Tool(name=t["name"], description=t["description"], inputSchema=t["inputSchema"])
            for t in TOOL_DEFINITIONS
        ]

    @server.call_tool()
    async def handle_call_tool(name: str, arguments: dict) -> List[TextContent]:
        result = await dispatch_tool(name, arguments)
        return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]

    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def _run_self_test() -> int:
    """Offline self-test verifying URL normalization, EntitySet pluralization, SQL guardrails, 429 retry, and tool dispatch."""
    global _session

    class _DummyToken:
        token = "mock-jwt-token"

    class _DummyCred:
        def get_token(self, scope: str) -> _DummyToken:
            assert scope == "https://contoso.crm.dynamics.com/.default", f"Bad scope: {scope}"
            return _DummyToken()

    class _MockResp:
        def __init__(self, status_code: int, body: Any = None, headers: Optional[Dict[str, str]] = None, text: str = "") -> None:
            self.status_code = status_code
            self._body = body
            self.headers = headers or {}
            self.text = text or (json.dumps(body) if body is not None else "")
            self.content = self.text.encode("utf-8") if self.text else b""

        def json(self) -> Any:
            return self._body

    class _MockHttp:
        def __init__(self) -> None:
            self.calls: List[tuple[str, str]] = []
            self.throttled_once = False

        def request(self, method: str, url: str, **kwargs: Any) -> _MockResp:
            self.calls.append((method, url))
            if "WhoAmI()" in url:
                if not self.throttled_once:
                    self.throttled_once = True
                    return _MockResp(429, {"error": {"message": "Rate limit"}}, headers={"Retry-After": "0"})
                return _MockResp(
                    200,
                    {"UserId": "11111111-1111-1111-1111-111111111111", "OrganizationId": "22222222-2222-2222-2222-222222222222"},
                    headers={"x-ms-dop-hint": "8", "x-ms-ratelimit-burst-remaining-xrm-requests": "5999"},
                )
            if url.endswith("/accounts") and method == "GET":
                return _MockResp(200, {"value": [{"accountid": "aaa", "name": "Contoso"}]})
            if "accounts(contoso_extkey='EXT''1')" in url and method == "PATCH":
                return _MockResp(201, None, headers={"OData-EntityId": "https://contoso.crm.dynamics.com/api/data/v9.2/accounts(33333333-3333-3333-3333-333333333333)"})
            if url.endswith("/$batch") and method == "POST":
                return _MockResp(200, text="--batchresponse--")
            return _MockResp(204)

    assert normalize_org_url("https://contoso.crm.dynamics.com/api/data/v9.2/") == "https://contoso.crm.dynamics.com"
    assert infer_entity_set_name("opportunity") == "opportunities"
    assert infer_entity_set_name("account") == "accounts"
    assert validate_readonly_sql("DELETE FROM account") is not None
    assert validate_readonly_sql("SELECT TOP 5 name FROM account") is None
    assert len(TOOL_DEFINITIONS) == 22
    assert {t["name"] for t in TOOL_DEFINITIONS} == set(SYNC_HANDLERS.keys())

    mock_http = _MockHttp()
    _session = DataverseWebApiSession("https://contoso.crm.dynamics.com/api/data/v9.2", _DummyCred(), http_session=mock_http)

    who = asyncio.run(dispatch_tool("dataverse_whoami"))
    assert who["success"] is True and who["rate_limits"]["recommended_parallelism"] == "8"

    q = asyncio.run(dispatch_tool("dataverse_query", {"table_schema_name": "account", "select": ["name"], "top": 5}))
    assert q["success"] is True and q["count"] == 1

    up = asyncio.run(
        dispatch_tool(
            "dataverse_upsert_record",
            {"table_schema_name": "account", "alternate_keys": {"contoso_extkey": "EXT'1"}, "data": {"name": "Contoso"}},
        )
    )
    assert up["success"] is True and up["operation"] == "created" and up["record_id"] == "33333333-3333-3333-3333-333333333333"

    os.environ["DATAVERSE_READ_ONLY"] = "true"
    try:
        blocked = asyncio.run(dispatch_tool("dataverse_delete_record", {"table_schema_name": "account", "record_id": "11111111-1111-1111-1111-111111111111"}))
        assert blocked["success"] is False and blocked["type"] == "ReadOnlyGuardrailError"
    finally:
        os.environ.pop("DATAVERSE_READ_ONLY", None)

    print("PASS  dataverse_server.py self-test (22 tools, Entra scope, 429 Retry-After, Upsert, SQL & ReadOnly guardrails succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Microsoft Dataverse MCP Server (v2.0.0)")
    parser.add_argument("--self-test", action="store_true", help="Run offline unit self-test and exit")
    args = parser.parse_args()
    if args.self_test:
        sys.exit(_run_self_test())
    asyncio.run(serve_mcp())


if __name__ == "__main__":
    main()
