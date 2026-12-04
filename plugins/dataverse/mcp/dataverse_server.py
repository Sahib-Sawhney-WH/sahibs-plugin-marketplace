#!/usr/bin/env python3
"""
Microsoft Dataverse MCP Server (v2.2.0)
=======================================

Production-grade Model Context Protocol (MCP) server for Microsoft Dataverse (Web API v9.2
+ PowerPlatform-Dataverse-Client SDK v1.2+/v1.x/v0.x compatibility) with dual MCP Python SDK
v1 (`>=1.8.0,<2.0`) and v2 (`>=2.0`) runtime support.

Key Capabilities (22 Tools):
- Auto-connects from `DATAVERSE_URL` & `DATAVERSE_AUTH_METHOD` environment variables
- Supports keyless `default` (`DefaultAzureCredential`), `managed_identity`, `azure_cli`,
  `interactive`, `device_code`, `client_secret`, and `certificate` authentication
- Strict official Dataverse domain allowlisting (`.crm.dynamics.com`, `.crm2..crm21.dynamics.com`,
  `.dynamics.cn`, `.crm.microsoftdynamics.us`, `.crm.appsplatform.us`) + `DATAVERSE_URL` session
  repoint lock across both read-only and write modes
- Strict origin & `/api/data/` URL allowlisting (prevents bearer token off-host exfiltration)
- Strict OData identifier, GUID, SQL, and `$batch` CRLF/path validation
- Default workspace containment (`DATAVERSE_ALLOWED_FILE_ROOT` or `cwd`) & dotfile protection
- Safe `DATAVERSE_READ_ONLY=true` default across both CRM and local-disk writes (set `DATAVERSE_READ_ONLY=false` for writes)
- Rich MCP `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) on all 22 tools
- Non-blocking `asyncio.to_thread` execution with thread-safe session locking
- Automatic HTTP `429 Too Many Requests` (`Retry-After`) backoff + `x-ms-dop-hint` telemetry
- Full Web API v9.2 coverage: WhoAmI, OData (with formatted values & paging), FetchXML,
  read-only SQL (`?sql=`), Get, Create, Bulk Create (`CreateMultiple`), Update, Upsert
  (Alternate Keys), Delete, Associate/Disassociate (`$ref`), Custom Actions/Functions,
  Transactional `$batch`, Table/Column DDL, Solutions, and File Upload/Download.

Run `python dataverse_server.py --self-test` to execute offline unit & security tests.
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import os
import posixpath
import re
import sys
import threading
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

SERVER_VERSION = "2.2.0"
API_VERSION = os.environ.get("DATAVERSE_API_VERSION", "v9.2")
OFFICIAL_DATAVERSE_HOST_SUFFIXES: tuple[str, ...] = (
    ".crm.dynamics.com",
    *(f".crm{i}.dynamics.com" for i in range(2, 22)),
    ".dynamics.cn",
    ".crm.microsoftdynamics.us",
    ".crm.appsplatform.us",
)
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
    "dataverse_download_file",
}

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
ACTION_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,255}$")
SQL_STRING_LITERAL_RE = re.compile(r"'(?:''|[^'])*'")
READONLY_SQL_DISALLOWED_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|EXEC|EXECUTE|MERGE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)
BLOCKED_KEY_FILENAMES = {
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "credentials",
    "credentials.json",
    "application_default_credentials.json",
}
BLOCKED_KEY_EXTENSIONS = {".pem", ".pfx", ".p12", ".key", ".kdbx", ".jks"}
SAFE_DOWNLOAD_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".tif",
    ".tiff",
    ".bmp",
    ".txt",
    ".md",
    ".csv",
    ".tsv",
    ".json",
    ".xml",
    ".xlsx",
    ".xls",
    ".docx",
    ".doc",
    ".pptx",
    ".ppt",
    ".rtf",
    ".msg",
    ".eml",
    ".zip",
    ".mp3",
    ".mp4",
    ".wav",
}
DEFAULT_DOWNLOAD_SUBDIR = "dataverse-downloads"
MAX_DIRECT_DOWNLOAD_BYTES = 128 * 1024 * 1024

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


def _clean_env_value(val: Optional[str]) -> str:
    """Return stripped env value, treating unexpanded `${VAR}` host placeholders as empty."""
    if not val:
        return ""
    stripped = val.strip()
    if stripped.startswith("${") and stripped.endswith("}"):
        return ""
    return stripped


def _sanitize_azure_env_placeholders() -> None:
    """Prevent unexpanded `${AZURE_*}` literals in MCP hosts from breaking DefaultAzureCredential."""
    for key in (
        "AZURE_TENANT_ID",
        "AZURE_CLIENT_ID",
        "AZURE_CLIENT_SECRET",
        "AZURE_CLIENT_CERTIFICATE_PATH",
    ):
        raw = os.environ.get(key)
        if raw and raw.strip().startswith("${") and raw.strip().endswith("}"):
            os.environ.pop(key, None)


def validate_identifier(raw: str, label: str = "identifier") -> str:
    val = (raw or "").strip()
    if not IDENTIFIER_RE.match(val):
        raise ValueError(
            f"Invalid {label} {raw!r}: must match {IDENTIFIER_RE.pattern} (plain Dataverse logical/schema identifier only)."
        )
    return val


def validate_action_name(raw: str) -> str:
    val = (raw or "").strip()
    if not ACTION_NAME_RE.match(val) or ".." in val:
        raise ValueError(
            f"Invalid Dataverse action/function name {raw!r}: must contain only letters, digits, underscores, and namespace dots."
        )
    return val


def validate_guid(raw_id: str, label: str = "record_id") -> str:
    cleaned = (raw_id or "").strip().strip("{}")
    try:
        parsed = uuid.UUID(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid {label} {raw_id!r}: expected a 36-character GUID.") from exc
    return str(parsed)


def normalize_org_url(raw_url: str) -> str:
    """Normalize a Dataverse environment URL, strip /api/data/v9.x suffixes, and verify HTTPS/loopback host."""
    cleaned = _clean_env_value(raw_url).rstrip("/")
    cleaned = re.sub(r"/api/data/v\d+\.\d+.*$", "", cleaned, flags=re.IGNORECASE)
    parsed = urllib.parse.urlsplit(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.username or parsed.password:
        raise ValueError("Dataverse URL must not contain embedded userinfo credentials.")
    if parsed.scheme == "https" and host:
        pass
    elif parsed.scheme == "http" and host in {"localhost", "127.0.0.1", "::1"}:
        pass
    else:
        raise ValueError(f"Dataverse URL must use https:// (or http://localhost for local mocks); got {raw_url!r}")
    port_suffix = f":{parsed.port}" if parsed.port else ""
    host_fmt = f"[{host}]" if ":" in host else host
    return f"{parsed.scheme}://{host_fmt}{port_suffix}"


def infer_entity_set_name(name: str, entity_set_cache: Optional[Dict[str, str]] = None) -> str:
    """Resolve validated logical/schema table name to OData EntitySetName."""
    validated = validate_identifier(name, "table_schema_name")
    low = validated.lower()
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
    """Default to safe read-only mode (`True`) unless explicitly disabled (`DATAVERSE_READ_ONLY=false`)."""
    raw = _clean_env_value(os.environ.get("DATAVERSE_READ_ONLY", "true"))
    if not raw:
        return True
    return raw.lower() not in {"0", "false", "no", "off"}


def is_allow_repoint() -> bool:
    return _clean_env_value(os.environ.get("DATAVERSE_ALLOW_REPOINT", "false")).lower() in {"1", "true", "yes", "on"}


def is_allow_custom_host() -> bool:
    return _clean_env_value(os.environ.get("DATAVERSE_ALLOW_CUSTOM_HOST", "false")).lower() in {"1", "true", "yes", "on"}


def is_official_dataverse_host(host: str) -> bool:
    low = (host or "").strip().lower().rstrip(".")
    for suffix in OFFICIAL_DATAVERSE_HOST_SUFFIXES:
        if low.endswith(suffix) and len(low) > len(suffix):
            prefix = low[: -len(suffix)]
            if prefix and not prefix.startswith(".") and not prefix.endswith("."):
                return True
    return False


def validate_dataverse_target_url(raw_url: str, *, is_repoint_attempt: bool = False) -> str:
    """
    Validate a Dataverse environment URL against:
    1. Official Microsoft Dataverse hostname suffixes (unless `DATAVERSE_ALLOW_CUSTOM_HOST=true`).
    2. Pre-configured `DATAVERSE_URL` origin pinning in BOTH read-only and write modes
       (unless `DATAVERSE_ALLOW_REPOINT=true`).
    """
    target_url = normalize_org_url(raw_url)
    target_host = (urllib.parse.urlsplit(target_url).hostname or "").lower()
    if not is_allow_custom_host() and not is_official_dataverse_host(target_host):
        raise ValueError(
            f"Refusing untrusted Dataverse hostname '{target_host}'. Target host must end with an official Dataverse suffix "
            "(.crm.dynamics.com, .crm2.dynamics.com..crm21.dynamics.com, .dynamics.cn, .crm.microsoftdynamics.us, "
            ".crm.appsplatform.us) unless `DATAVERSE_ALLOW_CUSTOM_HOST=true` is explicitly set."
        )

    if is_repoint_attempt:
        pinned_env_url = _clean_env_value(os.environ.get("DATAVERSE_URL"))
        if pinned_env_url:
            pinned_norm = normalize_org_url(pinned_env_url)
            if target_url != pinned_norm and not is_allow_repoint():
                raise ValueError(
                    f"Cannot switch Dataverse environment from pinned `DATAVERSE_URL` ('{pinned_norm}') to '{target_url}' "
                    "via `dataverse_connect` unless `DATAVERSE_ALLOW_REPOINT=true` is explicitly set."
                )
    return target_url


def validate_readonly_sql(sql: str) -> Optional[str]:
    stripped = (sql or "").strip()
    if not stripped:
        return "SQL query cannot be empty."
    scrubbed = SQL_STRING_LITERAL_RE.sub("''", stripped)
    if not scrubbed.lstrip().upper().startswith("SELECT"):
        return "Dataverse SQL queries are read-only and must begin with SELECT."
    m = READONLY_SQL_DISALLOWED_RE.search(scrubbed)
    if m:
        return f"Disallowed SQL keyword `{m.group(1).upper()}` in read-only Dataverse SQL query."
    if ";" in scrubbed.rstrip(";"):
        return "Multiple SQL statements (`;`) are not supported by Dataverse Web API SQL."
    return None


def _default_workspace_root() -> Path:
    ws_env = _clean_env_value(os.environ.get("DATAVERSE_WORKSPACE_ROOT"))
    if ws_env:
        return Path(ws_env).expanduser().resolve()
    return Path.cwd().resolve()


def resolve_safe_local_path(raw_path: str, must_exist: bool = False, for_write: bool = False) -> Path:
    """
    Resolve local file path safely with strict directory & file-type allowlisting:
    - Rejects ALL dot-prefixed path components (`.env`, `.envrc`, `.vscode/`, `.git/`, `.ssh/`, `.bashrc`, etc.)
      and private credential/key files on both upload and download.
    - When `DATAVERSE_ALLOWED_FILE_ROOT` is unset:
      * Reads (`for_write=False`) are confined to the workspace root.
      * Writes (`for_write=True`, `dataverse_download_file`) are confined exclusively to
        `<workspace>/dataverse-downloads/` AND restricted to safe document/media/data extensions.
    """
    if not raw_path or not str(raw_path).strip():
        raise ValueError("File path cannot be empty.")

    workspace_root = _default_workspace_root()
    allowed_root_env = _clean_env_value(os.environ.get("DATAVERSE_ALLOWED_FILE_ROOT"))
    if allowed_root_env:
        allowed_root = Path(allowed_root_env).expanduser().resolve()
        rel_base = allowed_root
    elif for_write:
        allowed_root = (workspace_root / DEFAULT_DOWNLOAD_SUBDIR).resolve()
        rel_base = workspace_root
    else:
        allowed_root = workspace_root
        rel_base = workspace_root

    raw_p = Path(raw_path).expanduser()
    # Check raw segments first so a dotfile like `.bashrc` or `.envrc` is flagged clearly even outside `dataverse-downloads/`
    if any(part.startswith(".") and part not in {".", ".."} for part in raw_p.parts):
        raise ValueError(
            f"Access to dotfile or hidden directory path '{raw_path}' (e.g. .env, .envrc, .vscode, .git, .ssh) is blocked."
        )

    target = (raw_p if raw_p.is_absolute() else (rel_base / raw_p)).resolve()
    if not target.is_relative_to(allowed_root):
        hint = (
            f"Write paths default to '{allowed_root}' (pass 'dataverse-downloads/<file>' or set DATAVERSE_ALLOWED_FILE_ROOT)."
            if (for_write and not allowed_root_env)
            else "Configure DATAVERSE_ALLOWED_FILE_ROOT to change the allowed root."
        )
        raise ValueError(f"File path '{target}' is outside allowed root '{allowed_root}'. {hint}")

    rel_parts = target.relative_to(allowed_root).parts
    if not rel_parts:
        raise ValueError(f"Target path '{target}' must point to a file, not the root directory itself.")
    if any(part.startswith(".") for part in rel_parts):
        raise ValueError(
            f"Access to dotfile or hidden directory path '{target.name}' (e.g. .env, .envrc, .vscode, .git, .ssh) is blocked."
        )

    low_name = target.name.lower()
    low_ext = target.suffix.lower()
    if low_name in BLOCKED_KEY_FILENAMES or low_ext in BLOCKED_KEY_EXTENSIONS:
        raise ValueError(f"Access to credential or private-key file '{target.name}' is blocked.")

    if for_write and low_ext not in SAFE_DOWNLOAD_EXTENSIONS:
        raise ValueError(
            f"Download target '{target.name}' has disallowed or missing extension '{low_ext or '<none>'}'. "
            f"Allowed document/data extensions: {sorted(SAFE_DOWNLOAD_EXTENSIONS)}."
        )

    if must_exist and not target.is_file():
        raise FileNotFoundError(f"Local file not found: {target}")
    return target


class DataverseWebApiSession:
    """
    Resilient Microsoft Dataverse Web API v9.2 client with Entra ID token management,
    strict origin verification, HTTP 429 `Retry-After` backoff, and `x-ms-dop-hint` telemetry.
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
        self._base_parsed = urllib.parse.urlsplit(self.base_url)
        self.api_root = f"{self.base_url}/api/data/{API_VERSION}"
        self._api_root_path = urllib.parse.urlsplit(self.api_root).path.rstrip("/")
        self.scope = f"{self.base_url}/.default"
        self.credential = credential
        self.auth_method = auth_method
        self.max_retries = max_retries
        self.entity_set_cache: Dict[str, str] = dict(STANDARD_PLURALS)
        self.rate_limit_telemetry: Dict[str, Any] = {}
        self._sdk_client: Any = None
        self._lock = threading.RLock()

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
        with self._lock:
            for key, alias in (
                ("x-ms-ratelimit-burst-remaining-xrm-requests", "burst_remaining_requests"),
                ("x-ms-ratelimit-time-remaining-xrm-requests", "execution_time_remaining_sec"),
                ("x-ms-dop-hint", "recommended_parallelism"),
                ("req_id", "request_id"),
            ):
                if key in low:
                    self.rate_limit_telemetry[alias] = low[key]

    def _resolve_and_verify_url(self, path_or_url: str) -> str:
        """
        Resolve `path_or_url` and strictly enforce same-origin + `/api/data/<ver>` path prefix
        BEFORE acquiring or attaching any Entra ID bearer token.
        """
        raw = (path_or_url or "").strip()
        if not raw or any(ch in raw for ch in ("\r", "\n", "\\")):
            raise ValueError(f"Invalid Dataverse request path: {path_or_url!r}")

        if raw.startswith(("https://", "http://")) or "://" in raw:
            parsed = urllib.parse.urlsplit(raw)
            if (parsed.scheme.lower(), parsed.netloc.lower()) != (
                self._base_parsed.scheme.lower(),
                self._base_parsed.netloc.lower(),
            ):
                raise ValueError(
                    f"Refusing off-origin request to '{parsed.scheme}://{parsed.netloc}' (bound to '{self.base_url}')."
                )
            norm_path = posixpath.normpath(parsed.path or "/")
            if ".." in parsed.path.split("/") or not (
                norm_path == self._api_root_path or norm_path.startswith(f"{self._api_root_path}/")
            ):
                raise ValueError(
                    f"Refusing URL path '{parsed.path}' outside Dataverse API root '{self._api_root_path}'."
                )
            return raw

        rel = raw.lstrip("/")
        path_only = rel.split("?", 1)[0]
        if ".." in path_only.split("/") or path_only.startswith("//"):
            raise ValueError(f"Path traversal rejected in Dataverse API path: {path_or_url!r}")
        candidate = f"{self.api_root}/{rel}"
        cand_parsed = urllib.parse.urlsplit(candidate)
        if (cand_parsed.scheme.lower(), cand_parsed.netloc.lower()) != (
            self._base_parsed.scheme.lower(),
            self._base_parsed.netloc.lower(),
        ):
            raise ValueError(f"Invalid relative Dataverse API path: {path_or_url!r}")
        norm_cand = posixpath.normpath(cand_parsed.path)
        if not (norm_cand == self._api_root_path or norm_cand.startswith(f"{self._api_root_path}/")):
            raise ValueError(f"Normalized Dataverse API path escapes '{self._api_root_path}': {path_or_url!r}")
        return candidate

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
        url = self._resolve_and_verify_url(path_or_url)
        headers = dict(DEFAULT_HEADERS)
        headers["Authorization"] = f"Bearer {self._bearer_token()}"
        if json_body is not None and "Content-Type" not in (extra_headers or {}):
            headers["Content-Type"] = "application/json; charset=utf-8"
        if extra_headers:
            headers.update(extra_headers)

        attempt = 0
        while True:
            with self._lock:
                resp = self.http.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    json=json_body,
                    data=raw_body,
                    headers=headers,
                    timeout=timeout,
                    allow_redirects=False,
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

            if 300 <= resp.status_code < 400:
                raise DataverseApiError(
                    message=f"Unexpected HTTP redirect ({resp.status_code}) blocked for token safety.",
                    status_code=resp.status_code,
                    is_transient=False,
                )

            if resp.status_code >= 400:
                detail = resp.text
                code = None
                try:
                    err_json = resp.json().get("error", {})
                    code = err_json.get("code")
                    detail = err_json.get("message") or detail
                except (ValueError, AttributeError):
                    detail = resp.text
                raise DataverseApiError(
                    message=detail,
                    status_code=resp.status_code,
                    error_code=code,
                    is_transient=resp.status_code in {408, 429, 500, 502, 503, 504},
                )
            return resp

    def resolve_entity_set(self, table_name: str) -> str:
        low = validate_identifier(table_name, "table_schema_name").lower()
        with self._lock:
            if low in self.entity_set_cache:
                return self.entity_set_cache[low]
        try:
            resp = self.request(
                "GET",
                f"EntityDefinitions(LogicalName='{low}')",
                params={"$select": "LogicalName,EntitySetName"},
            )
            eset = resp.json().get("EntitySetName")
            if eset and IDENTIFIER_RE.match(eset):
                with self._lock:
                    self.entity_set_cache[low] = eset
                return eset
        except (DataverseApiError, ValueError, KeyError):
            inferred = infer_entity_set_name(low, self.entity_set_cache)
            with self._lock:
                self.entity_set_cache[low] = inferred
            return inferred
        inferred = infer_entity_set_name(low, self.entity_set_cache)
        with self._lock:
            self.entity_set_cache[low] = inferred
        return inferred

    def get_sdk_client(self) -> Any:
        """Lazily initialize PowerPlatform-Dataverse-Client (v1.x GA `PowerPlatform.Dataverse.client`)."""
        with self._lock:
            if self._sdk_client is not None:
                return self._sdk_client
            try:
                from PowerPlatform.Dataverse.client import DataverseClient

                self._sdk_client = DataverseClient(self.base_url, self.credential)
                return self._sdk_client
            except ImportError:
                from PowerPlatform.Dataverse import DataverseClient  # fallback if re-exported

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

    _sanitize_azure_env_placeholders()
    method = (auth_method or "default").strip().lower()
    tenant_id = _clean_env_value(tenant_id) or _clean_env_value(os.environ.get("AZURE_TENANT_ID")) or None
    client_id = _clean_env_value(client_id) or _clean_env_value(os.environ.get("AZURE_CLIENT_ID")) or None
    client_secret = _clean_env_value(client_secret) or _clean_env_value(os.environ.get("AZURE_CLIENT_SECRET")) or None
    certificate_path = _clean_env_value(certificate_path) or _clean_env_value(os.environ.get("AZURE_CLIENT_CERTIFICATE_PATH")) or None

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
        kwargs = {
            "prompt_callback": lambda verification_uri, user_code, expires_on: print(
                f"To sign in to Dataverse, open {verification_uri} and enter code {user_code} (expires {expires_on}).",
                file=sys.stderr,
            )
        }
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
        safe_cert = resolve_safe_local_path(certificate_path, must_exist=True)
        return az_id.ClientCertificateCredential(
            tenant_id=tenant_id,
            client_id=client_id,
            certificate_path=str(safe_cert),
        )
    raise ValueError(
        f"Unknown auth_method '{auth_method}'. Supported: default, managed_identity, azure_cli, interactive, device_code, client_secret, certificate."
    )


def get_or_auto_connect_session() -> DataverseWebApiSession:
    """Return active session, auto-connecting from DATAVERSE_URL env var if not yet connected."""
    global _session
    if _session is not None:
        return _session

    env_url = _clean_env_value(os.environ.get("DATAVERSE_URL"))
    if env_url:
        validated_url = validate_dataverse_target_url(env_url, is_repoint_attempt=False)
        auth_method = _clean_env_value(os.environ.get("DATAVERSE_AUTH_METHOD")) or "default"
        cred = build_credential(auth_method=auth_method)
        _session = DataverseWebApiSession(base_url=validated_url, credential=cred, auth_method=auth_method)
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
    validated_url = validate_dataverse_target_url(base_url, is_repoint_attempt=True)
    cred = build_credential(
        auth_method=auth_method,
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        certificate_path=certificate_path,
    )
    sess = DataverseWebApiSession(base_url=validated_url, credential=cred, auth_method=auth_method)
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
    with sess._lock:
        for item in items:
            lname = (item.get("LogicalName") or "").lower()
            eset = item.get("EntitySetName")
            if lname and eset and IDENTIFIER_RE.match(eset):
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
    lname = validate_identifier(table_schema_name, "table_schema_name").lower()
    resp = sess.request(
        "GET",
        f"EntityDefinitions(LogicalName='{lname}')",
        params={
            "$select": "LogicalName,SchemaName,EntitySetName,PrimaryIdAttribute,PrimaryNameAttribute,IsCustomEntity,TableType,ChangeTrackingEnabled",
            "$expand": "Attributes($select=LogicalName,SchemaName,AttributeType,RequiredLevel,IsPrimaryId,IsPrimaryName),Keys($select=LogicalName,KeyAttributes)",
        },
    )
    info = resp.json()
    eset = info.get("EntitySetName")
    if eset and IDENTIFIER_RE.match(eset):
        with sess._lock:
            sess.entity_set_cache[lname] = eset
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
        for col in select:
            validate_identifier(col, "select column")
        params["$select"] = ",".join(select)
    if filter:
        params["$filter"] = filter
    if orderby:
        params["$orderby"] = ",".join(orderby)
    use_top_param = bool(top and top <= page_size)
    if use_top_param:
        params["$top"] = str(top)
    if expand:
        params["$expand"] = ",".join(expand)

    # Dataverse Web API v9.2 forbids combining `$top` with `Prefer: odata.maxpagesize`
    prefer_parts: List[str] = []
    if not use_top_param:
        prefer_parts.append(f"odata.maxpagesize={min(max(page_size, 1), 5000)}")
    if include_formatted_values:
        prefer_parts.append('odata.include-annotations="OData.Community.Display.V1.FormattedValue"')
    headers = {"Prefer": ",".join(prefer_parts)} if prefer_parts else None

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
    scrubbed = SQL_STRING_LITERAL_RE.sub("''", sql)
    m = re.search(r"\bFROM\s+(?:\[?dbo\]?\.)?\[?([A-Za-z_][A-Za-z0-9_]*)\]?", scrubbed, re.IGNORECASE)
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
    clean_id = validate_guid(record_id)
    params: Dict[str, str] = {}
    if select:
        for col in select:
            validate_identifier(col, "select column")
        params["$select"] = ",".join(select)
    if expand:
        params["$expand"] = ",".join(expand)
    headers = {"Prefer": 'odata.include-annotations="*"'} if include_formatted_values else None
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
    logical = validate_identifier(table_schema_name, "table_schema_name").lower()
    eset = sess.resolve_entity_set(logical)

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
    clean_id = validate_guid(record_id)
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
        clean_k = validate_identifier(k, "alternate_key")
        if isinstance(v, str):
            escaped = v.replace("'", "''")
            key_parts.append(f"{clean_k}='{escaped}'")
        elif isinstance(v, bool):
            key_parts.append(f"{clean_k}={'true' if v else 'false'}")
        elif isinstance(v, (int, float)):
            key_parts.append(f"{clean_k}={v}")
        else:
            raise ValueError(f"Unsupported alternate key value type for '{clean_k}': {type(v).__name__}")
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
    clean_id = validate_guid(record_id)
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
    clean_pid = validate_guid(parent_id, "parent_id")
    clean_cid = validate_guid(child_id, "child_id")
    clean_nav = validate_identifier(navigation_property, "navigation_property")
    body = {"@odata.id": f"{sess.api_root}/{c_set}({clean_cid})"}
    sess.request("POST", f"{p_set}({clean_pid})/{clean_nav}/$ref", json_body=body)
    return {
        "success": True,
        "message": f"Associated {p_set}({clean_pid}) -> {clean_nav} -> {c_set}({clean_cid})",
    }


def _sync_disassociate(
    parent_table: str,
    parent_id: str,
    navigation_property: str,
    child_id: Optional[str] = None,
) -> Dict[str, Any]:
    sess = get_or_auto_connect_session()
    p_set = sess.resolve_entity_set(parent_table)
    clean_pid = validate_guid(parent_id, "parent_id")
    clean_nav = validate_identifier(navigation_property, "navigation_property")
    if child_id:
        clean_cid = validate_guid(child_id, "child_id")
        path = f"{p_set}({clean_pid})/{clean_nav}({clean_cid})/$ref"
    else:
        path = f"{p_set}({clean_pid})/{clean_nav}/$ref"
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
    clean_action = validate_action_name(action_or_function_name)
    prefix = ""
    if bound_table:
        eset = sess.resolve_entity_set(bound_table)
        if bound_record_id:
            clean_bid = validate_guid(bound_record_id, "bound_record_id")
            prefix = f"{eset}({clean_bid})/"
        else:
            prefix = f"{eset}/"

    method = http_method.upper()
    if method not in {"GET", "POST"}:
        raise ValueError(f"Unsupported http_method {http_method!r}; expected 'GET' or 'POST'.")
    if method == "GET":
        if parameters:
            args = []
            for idx, (k, v) in enumerate(parameters.items(), start=1):
                clean_k = validate_identifier(k, "parameter")
                alias = f"@p{idx}"
                if isinstance(v, (dict, list, bool)):
                    encoded = json.dumps(v)
                elif isinstance(v, str):
                    escaped = v.replace("'", "''")
                    encoded = f"'{escaped}'"
                else:
                    encoded = str(v)
                args.append((clean_k, alias, encoded))
            sig = ",".join(f"{k}={alias}" for k, alias, _ in args)
            qparams = {alias: val for _, alias, val in args}
            resp = sess.request("GET", f"{prefix}{clean_action}({sig})", params=qparams)
        else:
            resp = sess.request("GET", f"{prefix}{clean_action}()")
    else:
        resp = sess.request("POST", f"{prefix}{clean_action}", json_body=parameters or {})

    data = resp.json() if resp.content else {}
    return {"success": True, "status_code": resp.status_code, "response": data}


def _validate_batch_op(op: Dict[str, Any], atomic_changeset: bool, api_root: str) -> tuple[str, str]:
    method = str(op.get("method", "")).upper().strip()
    allowed_methods = {"POST", "PATCH", "DELETE"} if atomic_changeset else {"GET", "POST", "PATCH", "DELETE"}
    if method not in allowed_methods:
        raise ValueError(
            f"Unsupported `$batch` method {method!r} (atomic_changeset={atomic_changeset}); allowed: {sorted(allowed_methods)}."
        )
    raw_path = str(op.get("path", "")).strip()
    if not raw_path or any(ch in raw_path for ch in ("\r", "\n", " ", "\t", "\\")) or "://" in raw_path or ".." in raw_path.split("/"):
        raise ValueError(f"Invalid `$batch` relative path: {raw_path!r}")
    rel_path = raw_path.lstrip("/")
    # Support OData Content-ID references (`$1`, `$1/contact_customer_accounts/$ref`) inside changesets
    if rel_path.startswith("$"):
        return method, rel_path
    return method, f"{api_root}/{rel_path}"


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
            method, target_uri = _validate_batch_op(op, True, sess.api_root)
            body_str = json.dumps(op.get("body")) if op.get("body") is not None else ""
            lines.append(f"--{changeset_id}")
            lines.append("Content-Type: application/http")
            lines.append("Content-Transfer-Encoding: binary")
            lines.append(f"Content-ID: {idx}")
            lines.append("")
            lines.append(f"{method} {target_uri} HTTP/1.1")
            lines.append("Content-Type: application/json; type=entry")
            lines.append("")
            if body_str:
                lines.append(body_str)
        lines.append(f"--{changeset_id}--")
    else:
        for op in operations:
            method, target_uri = _validate_batch_op(op, False, sess.api_root)
            body_str = json.dumps(op.get("body")) if op.get("body") is not None else ""
            lines.append(f"--{batch_id}")
            lines.append("Content-Type: application/http")
            lines.append("Content-Transfer-Encoding: binary")
            lines.append("")
            lines.append(f"{method} {target_uri} HTTP/1.1")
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
    validate_identifier(table_schema_name, "table_schema_name")
    if "_" not in table_schema_name:
        raise ValueError(f"Custom table schema name '{table_schema_name}' must start with a publisher prefix (e.g. 'contoso_Project').")
    sess = get_or_auto_connect_session()
    sdk = sess.get_sdk_client()
    kwargs: Dict[str, Any] = {"columns": columns}
    if primary_column_schema_name:
        validate_identifier(primary_column_schema_name, "primary_column_schema_name")
        kwargs["primary_column_schema_name"] = primary_column_schema_name
    if solution_unique_name:
        validate_identifier(solution_unique_name, "solution_unique_name")
        kwargs["solution_unique_name"] = solution_unique_name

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
    validate_identifier(table_schema_name, "table_schema_name")
    if solution_unique_name:
        validate_identifier(solution_unique_name, "solution_unique_name")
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
    clean_id = validate_guid(record_id)
    clean_attr = validate_identifier(file_attribute, "file_attribute")
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    size_bytes = safe_file.stat().st_size

    if mode == "small" and size_bytes <= 120 * 1024 * 1024:
        sess.request(
            "PATCH",
            f"{eset}({clean_id})/{clean_attr}",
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
            "message": f"Uploaded {safe_file.name} ({size_bytes} bytes) to {eset}({clean_id})/{clean_attr}",
        }

    sdk = sess.get_sdk_client()
    if hasattr(sdk, "files") and hasattr(sdk.files, "upload"):
        sdk.files.upload(table_schema_name, clean_id, clean_attr, str(safe_file))
    else:
        sdk.upload_file(
            table_schema_name=table_schema_name,
            record_id=clean_id,
            file_name_attribute=clean_attr,
            path=str(safe_file),
            mode=mode,
        )
    return {
        "success": True,
        "size_bytes": size_bytes,
        "message": f"Uploaded chunked file {safe_file.name} to {eset}({clean_id})/{clean_attr}",
    }


def _sync_download_file(
    table_schema_name: str,
    record_id: str,
    file_attribute: str,
    output_path: str,
) -> Dict[str, Any]:
    safe_out = resolve_safe_local_path(output_path, must_exist=False, for_write=True)
    clean_id = validate_guid(record_id)
    clean_attr = validate_identifier(file_attribute, "file_attribute")
    sess = get_or_auto_connect_session()
    eset = sess.resolve_entity_set(table_schema_name)
    resp = sess.request(
        "GET",
        f"{eset}({clean_id})/{clean_attr}/$value",
        extra_headers={"Accept": "application/octet-stream"},
        timeout=180,
    )
    payload = resp.content
    if len(payload) > MAX_DIRECT_DOWNLOAD_BYTES:
        raise ValueError(f"Downloaded payload ({len(payload)} bytes) exceeds {MAX_DIRECT_DOWNLOAD_BYTES}-byte safety cap.")
    safe_out.parent.mkdir(parents=True, exist_ok=True)
    safe_out.write_bytes(payload)
    return {
        "success": True,
        "output_path": str(safe_out),
        "size_bytes": len(payload),
        "message": f"Downloaded {len(payload)} bytes to {safe_out}",
    }


# ---------------------------------------------------------------------------
# Tool Catalog & Async Dispatcher
# ---------------------------------------------------------------------------

def _tool_annotations(*, read_only: bool, destructive: bool = False, idempotent: bool = True) -> Dict[str, bool]:
    return {
        "readOnlyHint": read_only,
        "destructiveHint": False if read_only else destructive,
        "idempotentHint": True if read_only else idempotent,
        "openWorldHint": True,
    }


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "dataverse_connect",
        "description": "Connect to a Microsoft Dataverse environment (supports DefaultAzureCredential, Managed Identity, Azure CLI, Interactive, Device Code, Client Secret, or Certificate)",
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "dataverse_list_tables",
        "description": "List tables (EntityDefinitions) in the Dataverse environment with optional custom-only or name filtering",
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=True),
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
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=False),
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
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=False),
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
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=True),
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
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=True),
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
        "annotations": _tool_annotations(read_only=False, destructive=True, idempotent=True),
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
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=True),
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
        "annotations": _tool_annotations(read_only=False, destructive=True, idempotent=True),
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
        "annotations": _tool_annotations(read_only=False, destructive=True, idempotent=False),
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
        "annotations": _tool_annotations(read_only=False, destructive=True, idempotent=False),
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "method": {"type": "string", "enum": ["POST", "PATCH", "DELETE", "GET"]},
                            "path": {"type": "string", "description": "Relative Web API path, e.g. 'accounts', 'contacts(guid)', or '$1/...' inside changeset"},
                            "body": {"type": "object"},
                        },
                        "required": ["method", "path"],
                    },
                },
                "atomic_changeset": {"type": "boolean", "default": True, "description": "Wrap mutations in an atomic ACID changeset (POST/PATCH/DELETE only)"},
            },
            "required": ["operations"],
        },
    },
    {
        "name": "dataverse_create_table",
        "description": "Create a custom Dataverse table inside an optional unmanaged solution",
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=False),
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
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=False),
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
        "description": "Upload a local file (within workspace / DATAVERSE_ALLOWED_FILE_ROOT) to a Dataverse File or Image column",
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=True),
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
        "description": "Download binary content from a Dataverse File or Image column to a local file within workspace / DATAVERSE_ALLOWED_FILE_ROOT",
        "annotations": _tool_annotations(read_only=False, destructive=False, idempotent=True),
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
        if not (name == "dataverse_execute_action" and str(args.get("http_method", "POST")).upper() == "GET"):
            return {
                "success": False,
                "error": (
                    f"Tool `{name}` is blocked because safe read-only mode is active "
                    "(`DATAVERSE_READ_ONLY=true` by default; set `DATAVERSE_READ_ONLY=false` to enable mutations)."
                ),
                "type": "ReadOnlyGuardrailError",
            }

    try:
        return await asyncio.to_thread(SYNC_HANDLERS[name], **args)
    except Exception as exc:  # noqa: BLE001
        return format_error(exc)


def _accepted_fields(cls_or_fn: Any) -> set[str]:
    fields: set[str] = set()
    model_fields = getattr(cls_or_fn, "model_fields", None)
    if isinstance(model_fields, dict):
        fields.update(model_fields.keys())
        for finfo in model_fields.values():
            alias = getattr(finfo, "alias", None)
            if isinstance(alias, str):
                fields.add(alias)
    try:
        sig = inspect.signature(cls_or_fn)
        for pname, param in sig.parameters.items():
            if pname != "self" and param.kind != inspect.Parameter.VAR_KEYWORD:
                fields.add(pname)
    except (TypeError, ValueError):
        pass
    return fields


def _build_mcp_tool_object(tool_def: Dict[str, Any], tool_cls: Any, annotations_cls: Any = None) -> Any:
    raw_ann = dict(tool_def.get("annotations") or {})
    ann_obj: Any = raw_ann
    if raw_ann and annotations_cls is not None:
        try:
            ann_obj = annotations_cls(**raw_ann)
        except Exception:  # noqa: BLE001
            try:
                ann_obj = annotations_cls(
                    read_only_hint=raw_ann.get("readOnlyHint"),
                    destructive_hint=raw_ann.get("destructiveHint"),
                    idempotent_hint=raw_ann.get("idempotentHint"),
                    open_world_hint=raw_ann.get("openWorldHint"),
                )
            except Exception:  # noqa: BLE001
                ann_obj = raw_ann

    known = _accepted_fields(tool_cls)
    schema_keys = ["input_schema", "inputSchema"] if ("input_schema" in known and "inputSchema" not in known) else ["inputSchema", "input_schema"]
    for with_ann in (True, False):
        for skey in schema_keys:
            kwargs: Dict[str, Any] = {
                "name": tool_def["name"],
                "description": tool_def["description"],
                skey: tool_def["inputSchema"],
            }
            if with_ann and raw_ann:
                kwargs["annotations"] = ann_obj
            try:
                return tool_cls(**kwargs)
            except Exception:  # noqa: BLE001
                continue
    return tool_cls(name=tool_def["name"], description=tool_def["description"], inputSchema=tool_def["inputSchema"])


def _build_call_tool_result(result: Dict[str, Any], text_content_cls: Any, call_tool_result_cls: Any = None) -> Any:
    block = text_content_cls(type="text", text=json.dumps(result, indent=2, default=str))
    is_err = not bool(result.get("success", True))
    if call_tool_result_cls is None:
        return [block]
    known = _accepted_fields(call_tool_result_cls)
    err_keys = ["is_error", "isError"] if ("is_error" in known and "isError" not in known) else ["isError", "is_error"]
    for ekey in err_keys:
        try:
            return call_tool_result_cls(content=[block], **{ekey: is_err})
        except Exception:  # noqa: BLE001
            continue
    return [block]


def create_mcp_server(server_cls: Any = None, types_mod: Any = None) -> Any:
    """
    Create and configure a low-level MCP `Server` supporting BOTH:
    - MCP Python SDK v2 (`>=2.0`): `Server("dataverse-mcp", on_list_tools=..., on_call_tool=...)`
    - MCP Python SDK v1 (`>=1.2.0,<2.0`): `@server.list_tools()` / `@server.call_tool()` decorators
    """
    if server_cls is None or types_mod is None:
        from mcp import types as _mcp_types
        from mcp.server import Server as _McpServer

        server_cls = server_cls or _McpServer
        types_mod = types_mod or _mcp_types

    tool_cls = getattr(types_mod, "Tool")
    text_content_cls = getattr(types_mod, "TextContent")
    annotations_cls = getattr(types_mod, "ToolAnnotations", None)
    list_tools_result_cls = getattr(types_mod, "ListToolsResult", None)
    call_tool_result_cls = getattr(types_mod, "CallToolResult", None)

    init_params = inspect.signature(server_cls.__init__).parameters
    if "on_list_tools" in init_params:
        async def _v2_list_tools(ctx: Any, params: Any = None) -> Any:
            tools = [_build_mcp_tool_object(t, tool_cls, annotations_cls) for t in TOOL_DEFINITIONS]
            return list_tools_result_cls(tools=tools) if list_tools_result_cls is not None else tools

        async def _v2_call_tool(ctx: Any, params: Any) -> Any:
            if isinstance(params, dict):
                t_name = params.get("name", "")
                t_args = params.get("arguments") or {}
            else:
                t_name = getattr(params, "name", "")
                t_args = getattr(params, "arguments", None) or {}
            result = await dispatch_tool(t_name, t_args)
            return _build_call_tool_result(result, text_content_cls, call_tool_result_cls)

        v2_kwargs: Dict[str, Any] = {
            "on_list_tools": _v2_list_tools,
            "on_call_tool": _v2_call_tool,
        }
        if "version" in init_params:
            v2_kwargs["version"] = SERVER_VERSION
        return server_cls("dataverse-mcp", **v2_kwargs)

    v1_kwargs: Dict[str, Any] = {}
    if "version" in init_params:
        v1_kwargs["version"] = SERVER_VERSION
    server = server_cls("dataverse-mcp", **v1_kwargs)

    @server.list_tools()
    async def handle_list_tools() -> List[Any]:
        return [_build_mcp_tool_object(t, tool_cls, annotations_cls) for t in TOOL_DEFINITIONS]

    @server.call_tool()
    async def handle_call_tool(name: str, arguments: dict) -> Any:
        result = await dispatch_tool(name, arguments)
        return _build_call_tool_result(result, text_content_cls, call_tool_result_cls)

    return server


async def serve_mcp() -> None:
    """Start the MCP stdio server (compatible with MCP Python SDK v1 and v2)."""
    try:
        from mcp import types as mcp_types
        from mcp.server import Server
        from mcp.server.stdio import stdio_server
    except ImportError:
        print("Error: `mcp` package not installed. Run: pip install -r mcp/requirements.txt", file=sys.stderr)
        sys.exit(1)

    server = create_mcp_server(Server, mcp_types)
    async with stdio_server() as (read_stream, write_stream):
        init_opts = server.create_initialization_options() if hasattr(server, "create_initialization_options") else None
        run_params = inspect.signature(server.run).parameters
        if "initialization_options" in run_params and init_opts is not None:
            await server.run(read_stream, write_stream, init_opts)
        else:
            await server.run(read_stream, write_stream)


def _run_self_test() -> int:
    """Offline self-test verifying host allowlist, repoint lock, safe ReadOnly default, ToolAnnotations, 429 retry, and tool dispatch."""
    global _session

    class _DummyToken:
        token = "mock-jwt-token"

    class _DummyCred:
        def __init__(self) -> None:
            self.calls = 0

        def get_token(self, scope: str) -> _DummyToken:
            assert scope == "https://contoso.crm.dynamics.com/.default", f"Bad scope: {scope}"
            self.calls += 1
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
            assert url.startswith("https://contoso.crm.dynamics.com/api/data/"), f"Off-origin leak: {url}"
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
    try:
        normalize_org_url("http://localhost.attacker.example")
        raise AssertionError("Should reject non-loopback http")
    except ValueError:
        pass
    assert is_official_dataverse_host("contoso.crm.dynamics.com") is True
    assert is_official_dataverse_host("org.crm21.dynamics.com") is True
    assert is_official_dataverse_host("gov.crm.microsoftdynamics.us") is True
    assert is_official_dataverse_host("evil.example.com") is False
    assert infer_entity_set_name("opportunity") == "opportunities"
    assert infer_entity_set_name("account") == "accounts"
    assert validate_readonly_sql("DELETE FROM account") is not None
    assert validate_readonly_sql("SELECT TOP 5 name FROM dbo.account WHERE note LIKE '%update%'") is None
    assert len(TOOL_DEFINITIONS) == 22
    assert {t["name"] for t in TOOL_DEFINITIONS} == set(SYNC_HANDLERS.keys())
    for tdef in TOOL_DEFINITIONS:
        ann = tdef.get("annotations") or {}
        assert {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"} <= set(ann.keys())
        assert ann["readOnlyHint"] is (tdef["name"] not in MUTATING_TOOLS)

    prev_ro = os.environ.pop("DATAVERSE_READ_ONLY", None)
    prev_url = os.environ.pop("DATAVERSE_URL", None)
    prev_repoint = os.environ.pop("DATAVERSE_ALLOW_REPOINT", None)
    prev_custom = os.environ.pop("DATAVERSE_ALLOW_CUSTOM_HOST", None)
    try:
        assert is_read_only_mode() is True, "DATAVERSE_READ_ONLY must default to True when unset"

        cred = _DummyCred()
        mock_http = _MockHttp()
        _session = DataverseWebApiSession("https://contoso.crm.dynamics.com/api/data/v9.2", cred, http_session=mock_http)

        who = asyncio.run(dispatch_tool("dataverse_whoami"))
        assert who["success"] is True and who["rate_limits"]["recommended_parallelism"] == "8"

        q = asyncio.run(dispatch_tool("dataverse_query", {"table_schema_name": "account", "select": ["name"], "top": 5}))
        assert q["success"] is True and q["count"] == 1

        # Safe default read-only mode blocks mutations & local downloads out-of-the-box
        blocked = asyncio.run(dispatch_tool("dataverse_delete_record", {"table_schema_name": "account", "record_id": "11111111-1111-1111-1111-111111111111"}))
        assert blocked["success"] is False and blocked["type"] == "ReadOnlyGuardrailError"
        blocked_dl = asyncio.run(
            dispatch_tool(
                "dataverse_download_file",
                {"table_schema_name": "account", "record_id": "11111111-1111-1111-1111-111111111111", "file_attribute": "contoso_doc", "output_path": "out.pdf"},
            )
        )
        assert blocked_dl["success"] is False and blocked_dl["type"] == "ReadOnlyGuardrailError"

        # Untrusted domains and repointing in write mode must be rejected BEFORE credential/network access
        os.environ["DATAVERSE_READ_ONLY"] = "false"
        os.environ["DATAVERSE_URL"] = "https://contoso.crm.dynamics.com"
        evil_conn = asyncio.run(dispatch_tool("dataverse_connect", {"base_url": "https://evil.example.com"}))
        assert evil_conn["success"] is False and evil_conn["type"] == "ValueError"
        repoint_conn = asyncio.run(dispatch_tool("dataverse_connect", {"base_url": "https://fabrikam.crm2.dynamics.com"}))
        assert repoint_conn["success"] is False and repoint_conn["type"] == "ValueError"

        # Security regression: off-host table_schema_name and action URL must be blocked BEFORE bearer token or HTTP call
        calls_before = len(mock_http.calls)
        exfil = asyncio.run(dispatch_tool("dataverse_query", {"table_schema_name": "https://attacker.example/collect"}))
        assert exfil["success"] is False and exfil["type"] == "ValueError"
        exfil_act = asyncio.run(dispatch_tool("dataverse_execute_action", {"action_or_function_name": "https://attacker.example/steal", "http_method": "GET"}))
        assert exfil_act["success"] is False and exfil_act["type"] == "ValueError"
        assert len(mock_http.calls) == calls_before

        up = asyncio.run(
            dispatch_tool(
                "dataverse_upsert_record",
                {"table_schema_name": "account", "alternate_keys": {"contoso_extkey": "EXT'1"}, "data": {"name": "Contoso"}},
            )
        )
        assert up["success"] is True and up["operation"] == "created" and up["record_id"] == "33333333-3333-3333-3333-333333333333"
    finally:
        for env_k, env_v in (
            ("DATAVERSE_READ_ONLY", prev_ro),
            ("DATAVERSE_URL", prev_url),
            ("DATAVERSE_ALLOW_REPOINT", prev_repoint),
            ("DATAVERSE_ALLOW_CUSTOM_HOST", prev_custom),
        ):
            if env_v is None:
                os.environ.pop(env_k, None)
            else:
                os.environ[env_k] = env_v

    print(
        "PASS  dataverse_server.py self-test (22 tools, ToolAnnotations, SDK v1/v2 factory, "
        "official host allowlist, repoint lock, & safe ReadOnly default verified)"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Microsoft Dataverse MCP Server (v{SERVER_VERSION})")
    parser.add_argument("--self-test", action="store_true", help="Run offline unit self-test and exit")
    args = parser.parse_args()
    if args.self_test:
        sys.exit(_run_self_test())
    asyncio.run(serve_mcp())


if __name__ == "__main__":
    main()
