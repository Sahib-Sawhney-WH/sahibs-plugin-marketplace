#!/usr/bin/env python3
"""
Unified Open-Source Dapr Validator (v2.0)
Validates:
  1. All 7 Dapr CRDs (Component, Configuration, Subscription v1alpha1/v2alpha1,
     Resiliency, HTTPEndpoint, MCPServer, WorkflowAccessPolicy)
     verified against github.com/dapr/dapr/pkg/apis Go structs.
  2. Kubernetes Workloads (Deployment, StatefulSet, DaemonSet, Job, CronJob)
     with Dapr sidecar annotations and cross-resource scope matching.
  3. Multi-App Run files (dapr.yaml) for appID/port collisions and missing paths.
  4. Azure Container Apps Dapr component YAML/JSON files.

Supports --mode auto | k8s | local | aca and --self-test.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    print(
        "Error: PyYAML is required to run validate_dapr.py. Install with `pip install pyyaml` or `uv run --with pyyaml`.",
        file=sys.stderr,
    )
    sys.exit(2)


SENSITIVE_NAME_TOKENS = (
    "password",
    "connectionstring",
    "secret",
    "apikey",
    "api_key",
    "token",
    "saslpassword",
    "privatekey",
    "clientsecret",
)
EXACT_SENSITIVE_NAMES = {"key", "authkey", "masterkey", "accountkey", "signingkey"}
NON_SENSITIVE_EXACT_NAMES = {
    "multiplekeyvaluespersecret",
    "token_uri",
    "auth_uri",
    "tokenurl",
    "authurl",
    "authorizationurl",
    "issuerurl",
    "jwksurl",
    "partitionkey",
    "keyprefix",
    "secretstore",
    "tokencalculatestrategy",
    "authheadername",
    "authrequired",
    "secretsprefix",
    "nestedseparator",
}

SCOPED_DAPR_KINDS = {
    "Component",
    "Subscription",
    "Resiliency",
    "HTTPEndpoint",
    "MCPServer",
    "WorkflowAccessPolicy",
}
AUTH_ROOT_KINDS = {"Component", "HTTPEndpoint"}
K8S_WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}
SIDECAR_RESOURCE_ANNOTATIONS = (
    "dapr.io/sidecar-cpu-request",
    "dapr.io/sidecar-memory-request",
    "dapr.io/sidecar-cpu-limit",
    "dapr.io/sidecar-memory-limit",
)
APP_ID_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
TEMPLATE_VAR_RE = re.compile(r"^\{\{[A-Za-z0-9_]+\}\}$")
CEL_UNCAS_NUM_RE = re.compile(r"\bevent\.data\.[A-Za-z0-9_.]+\s*(?:==|!=|>=|<=|>|<)\s*-?\d+(?:\.\d+)?\b")


@dataclass
class Finding:
    code: str
    severity: str  # CRITICAL | WARNING | SUGGESTION | VERIFY
    location: str
    message: str
    why: str
    fix: str


class DaprProjectValidator:
    def __init__(self, mode: str = "auto") -> None:
        self.mode = mode  # auto | k8s | local | aca
        self.findings: List[Finding] = []
        self.actor_state_stores: List[Tuple[str, str]] = []  # (name, location)
        self.pubsub_components: Set[str] = set()
        self.resiliency_inbound_retries: Set[str] = set()
        self.dlq_subscriptions: List[Tuple[str, str, str]] = []  # (sub_name, pubsub_name, loc)
        self.declared_app_ids: Set[str] = set()
        self.scoped_resources: List[Tuple[str, str, List[str], str]] = []  # (kind, name, scopes, loc)

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(Finding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for ext in ("*.yaml", "*.yml", "*.json"):
                    files.extend(sorted(p.rglob(ext)))
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Cannot read target file or folder.", "Pass an existing YAML/JSON file or directory.")

        for filepath in files:
            if any(part in {"node_modules", ".venv", ".git", "__pycache__"} for part in filepath.parts):
                continue
            if filepath.suffix == ".json" and "dapr" not in filepath.name.lower():
                continue
            self._validate_file(filepath)

        self._run_cross_resource_checks()
        return not any(f.severity == "CRITICAL" for f in self.findings)

    def _effective_mode(self, doc: Dict[str, Any], filepath: Path) -> str:
        if self.mode != "auto":
            return self.mode
        if "componentType" in doc and "apiVersion" not in doc:
            return "aca"
        if filepath.name == "dapr.yaml" or "resources" in filepath.parts:
            return "local"
        meta = doc.get("metadata") or {}
        if isinstance(meta, dict) and meta.get("namespace"):
            return "k8s"
        return "local"

    def _validate_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
            if "{ {" in text or "} }" in text:
                self.add(
                    "PARSE-002",
                    "CRITICAL",
                    str(filepath),
                    "Malformed template braces `{ { ... } }` with spaces detected",
                    "YAML parsers treat `{ { X } }` as nested flow mappings rather than string placeholders.",
                    "Use `{{PLACEHOLDER}}` inside quotes (`\"{{PLACEHOLDER}}\"`).",
                )
            docs = [json.loads(text)] if filepath.suffix == ".json" else list(yaml.safe_load_all(text))
        except Exception as exc:  # noqa: BLE001
            self.add("PARSE-001", "CRITICAL", str(filepath), f"Failed to parse {filepath.suffix.upper()}: {exc}", "Invalid syntax blocks deployment.", "Fix YAML/JSON syntax.")
            return

        for idx, doc in enumerate(docs):
            if not isinstance(doc, dict):
                continue
            loc_prefix = f"{filepath}" if len(docs) == 1 else f"{filepath}#doc{idx + 1}"
            eff_mode = self._effective_mode(doc, filepath)

            # 1. Multi-App Run dapr.yaml
            if "apps" in doc and ("version" in doc or filepath.name == "dapr.yaml"):
                self._validate_dapr_yaml(doc, loc_prefix, filepath.parent)
                continue

            # 2. Azure Container Apps Dapr component schema
            if eff_mode == "aca" or ("componentType" in doc and "apiVersion" not in doc):
                if str(doc.get("apiVersion", "")).startswith("dapr.io/"):
                    self.add(
                        "DACA-001",
                        "CRITICAL",
                        f"{loc_prefix}:apiVersion",
                        "Kubernetes Dapr CRD passed in `--mode aca`",
                        "Azure Container Apps `daprComponents` rejects `apiVersion: dapr.io/v1alpha1`.",
                        "Use ACA schema (`componentType`, `version`, `metadata`, `secrets`, `scopes`).",
                    )
                else:
                    self._validate_aca_component(doc, loc_prefix)
                continue

            api_version = str(doc.get("apiVersion", ""))
            kind = str(doc.get("kind", ""))

            # 3. Dapr CRDs
            if api_version.startswith("dapr.io/"):
                self._validate_dapr_crd(doc, api_version, kind, loc_prefix, eff_mode)
            # 4. Kubernetes Workloads
            elif kind in K8S_WORKLOAD_KINDS:
                self._validate_k8s_workload(doc, kind, loc_prefix)

    def _validate_dapr_crd(self, doc: Dict[str, Any], api_version: str, kind: str, loc: str, eff_mode: str) -> None:
        meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
        spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
        name = str(meta.get("name", "<unnamed>"))

        if not meta.get("name"):
            self.add("DCRD-000", "CRITICAL", f"{loc}:metadata.name", f"{kind} is missing `metadata.name`", "Dapr resources require a unique name.", "Set lowercase kebab-case `metadata.name`.")

        # Namespace check in k8s mode
        if eff_mode == "k8s":
            ns = meta.get("namespace")
            if not ns:
                self.add("DCRD-006", "WARNING", f"{loc}:metadata.namespace", f"{kind} `{name}` omits `metadata.namespace`", "Implicit namespace risks deploying into the wrong Kubernetes namespace.", "Set explicit `metadata.namespace` (e.g. `production`).")
            elif ns == "default":
                self.add("DCRD-006", "WARNING", f"{loc}:metadata.namespace", f"{kind} `{name}` uses `default` namespace", "Production Dapr workloads should be isolated in dedicated namespaces.", "Use a dedicated workload namespace.")

        # CRITICAL ROOT-LEVEL SCOPES & AUTH CHECKS (verified against dapr/pkg/apis)
        if kind in SCOPED_DAPR_KINDS:
            if "scopes" in spec:
                self.add(
                    "DCRD-001",
                    "CRITICAL",
                    f"{loc}:spec.scopes",
                    f"`scopes` is nested inside `spec` on {kind} `{name}`",
                    "In Dapr's CRD schema (`common.Scoped`), `scopes` is a TOP-LEVEL field; Kubernetes strips `spec.scopes`, leaving the resource open to every app!",
                    "Un-indent `scopes:` to the root level (sibling of `metadata:` and `spec:`).",
                )
            if isinstance(meta.get("scopes"), list):
                self.add(
                    "DCRD-001",
                    "CRITICAL",
                    f"{loc}:metadata.scopes",
                    f"`scopes` is nested inside `metadata` on {kind} `{name}`",
                    "`scopes` must be a root-level field on Dapr CRDs, not inside `metadata`.",
                    "Move `scopes:` to the root level (sibling of `metadata:` and `spec:`).",
                )
            root_scopes = doc.get("scopes")
            if isinstance(root_scopes, list) and root_scopes:
                self.scoped_resources.append((kind, name, [str(s) for s in root_scopes], f"{loc}:scopes"))
            elif eff_mode == "k8s":
                self.add(
                    "DSEC-005",
                    "WARNING",
                    f"{loc}:scopes",
                    f"{kind} `{name}` defines no root `scopes:`",
                    "Every Dapr-enabled pod in the namespace can access an unscoped resource.",
                    "Add root-level `scopes: [<app-id>]`.",
                )

        if kind in AUTH_ROOT_KINDS and "auth" in spec:
            self.add(
                "DCRD-001",
                "CRITICAL",
                f"{loc}:spec.auth",
                f"`auth` is nested inside `spec` on {kind} `{name}`",
                "On `Component` and `HTTPEndpoint`, `auth: { secretStore: ... }` is a TOP-LEVEL field.",
                "Move `auth:` to the root level (sibling of `metadata:` and `spec:`).",
            )

        if kind == "Configuration" and ("scopes" in doc or "scopes" in spec):
            self.add(
                "DCRD-002",
                "WARNING",
                f"{loc}:scopes",
                f"`Configuration` `{name}` defines `scopes`, which Dapr ignores",
                "`Configuration` CRDs do not support `scopes`; they are bound via `dapr.io/config` pod annotations or `configFilePath`.",
                "Remove `scopes` and reference the Configuration name in `dapr.io/config`.",
            )

        # Dispatch per-kind validation
        if kind == "Component":
            self._validate_component(name, spec, loc, eff_mode)
        elif kind == "Configuration":
            self._validate_configuration(name, spec, loc, eff_mode)
        elif kind == "Subscription":
            self._validate_subscription(name, api_version, spec, loc)
        elif kind == "Resiliency":
            self._validate_resiliency(name, spec, loc)
        elif kind == "HTTPEndpoint":
            self._validate_http_endpoint(name, spec, loc, eff_mode)
        elif kind == "MCPServer":
            self._validate_mcp_server(name, spec, loc, eff_mode)
        elif kind == "WorkflowAccessPolicy":
            self._validate_workflow_access_policy(name, spec, loc)
        else:
            self.add("DCRD-099", "WARNING", f"{loc}:kind", f"Unrecognized Dapr kind `{kind}`", "May be a typo or unsupported CRD.", "Use Component, Configuration, Subscription, Resiliency, HTTPEndpoint, MCPServer, or WorkflowAccessPolicy.")

    def _is_localhost_component(self, metadata_items: List[Dict[str, Any]]) -> bool:
        for item in metadata_items:
            if not isinstance(item, dict):
                continue
            val = str(item.get("value", "")).lower()
            if any(local_tok in val for local_tok in ("localhost", "127.0.0.1", "file:", "sqlite")):
                return True
        return False

    def _check_name_value_pairs(
        self,
        items: Any,
        loc: str,
        eff_mode: str,
        is_local_host: bool,
    ) -> Dict[str, Any]:
        kv: Dict[str, Any] = {}
        if not isinstance(items, list):
            return kv
        for item in items:
            if not isinstance(item, dict):
                continue
            raw_name = str(item.get("name", ""))
            low_name = raw_name.lower()
            val = item.get("value")
            secret_ref = item.get("secretKeyRef")
            env_ref = item.get("envRef")
            kv[low_name] = val

            if env_ref and eff_mode == "k8s":
                self.add(
                    "DCRD-007",
                    "WARNING",
                    f"{loc}:{raw_name}",
                    f"Metadata `{raw_name}` uses `envRef` in Kubernetes mode",
                    "`envRef` on Dapr resources is disabled by default in Kubernetes for security.",
                    "Use `secretKeyRef` + `auth.secretStore` or keyless cloud Workload Identity.",
                )

            is_sensitive = (
                low_name not in NON_SENSITIVE_EXACT_NAMES
                and (low_name in EXACT_SENSITIVE_NAMES or any(tok in low_name for tok in SENSITIVE_NAME_TOKENS))
            )
            if is_sensitive and val not in (None, "") and not secret_ref and not env_ref:
                val_str = str(val).strip()
                if TEMPLATE_VAR_RE.match(val_str):
                    continue
                severity = "SUGGESTION" if (eff_mode == "local" and is_local_host) else "CRITICAL"
                self.add(
                    "DSEC-001",
                    severity,
                    f"{loc}:{raw_name}",
                    f"Inline plaintext value on sensitive field `{raw_name}`",
                    "Plaintext secrets committed to source control leak credentials.",
                    "Use keyless cloud IAM, `secretKeyRef` (Kubernetes), or `envRef` (local `dapr run` only).",
                )
        return kv

    def _validate_component(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str) -> None:
        comp_type = str(spec.get("type", ""))
        if not comp_type or "." not in comp_type:
            self.add("DCRD-010", "CRITICAL", f"{loc}:spec.type", f"Component `{name}` has missing or invalid `spec.type` (`{comp_type}`)", "Dapr requires `<category>.<provider>` (e.g. `state.postgresql`, `pubsub.redis`).", "Set a valid Dapr component type and `version: v1` (or `v2` for PostgreSQL).")

        metadata_items = spec.get("metadata") if isinstance(spec.get("metadata"), list) else []
        is_local = self._is_localhost_component(metadata_items)
        kv = self._check_name_value_pairs(metadata_items, f"{loc}:spec.metadata", eff_mode, is_local)

        if comp_type.startswith("pubsub."):
            self.pubsub_components.add(name)
            if comp_type == "pubsub.redis" and "maxlenapprox" not in kv and "streamttl" not in kv:
                self.add("DPS-CFG-007", "SUGGESTION", f"{loc}:spec.metadata", f"`pubsub.redis` component `{name}` sets neither `maxLenApprox` nor `streamTTL`", "Unbounded Redis streams grow memory indefinitely.", "Add `maxLenApprox` (e.g. `\"50000\"`) or `streamTTL`.")

        if str(kv.get("actorstatestore", "")).lower() == "true":
            self.actor_state_stores.append((name, f"{loc}:spec.metadata.actorStateStore"))
            if name == "agent-memory":
                self.add("DAG-MEM-007", "SUGGESTION", f"{loc}:spec.metadata", "`agent-memory` sets `actorStateStore: \"true\"`", "Conversation memory does not use actors; keep `actorStateStore: \"true\"` on `agent-workflow` only.", "Set `actorStateStore: \"false\"` on `agent-memory`.")

        if name == "agent-registry" and str(kv.get("keyprefix", "")).lower() != "none":
            self.add(
                "DAG-MEM-008",
                "CRITICAL",
                f"{loc}:spec.metadata",
                "`agent-registry` state component omits `keyPrefix: none`",
                "Default `keyPrefix` isolates keys per `appID`, preventing `dapr-agents` coordinators and specialists from discovering each other!",
                "Add `- name: keyPrefix` with `value: none` to `agent-registry`.",
            )

        if eff_mode == "k8s" and not is_local:
            if "redis" in comp_type and str(kv.get("enabletls", "")).lower() != "true":
                self.add("DSEC-003", "WARNING", f"{loc}:spec.metadata", f"Non-local Redis component `{name}` omits `enableTLS: \"true\"`", "Redis traffic beyond localhost travels in cleartext.", "Set `enableTLS: \"true\"`.")

        # HTTP Middleware checks (DMW-001..DMW-003)
        if comp_type.startswith("middleware.http."):
            for url_key in ("authurl", "authorizationurl", "tokenurl", "issuer", "issuerurl", "jwksurl"):
                uval = str(kv.get(url_key) or "")
                if uval.startswith("http://") and "localhost" not in uval and "127.0.0.1" not in uval:
                    self.add(
                        "DMW-001",
                        "CRITICAL",
                        f"{loc}:spec.metadata.{url_key}",
                        f"Middleware `{name}` ({comp_type}) uses insecure HTTP URL `{uval}`",
                        "OAuth2/OIDC tokens and authorization codes sent over plain HTTP can be intercepted.",
                        "Use `https://` for all identity provider URLs.",
                    )
            if comp_type == "middleware.http.opa":
                rego = str(kv.get("rego") or "")
                if rego and not re.search(r"\bdefault\s+allow\s*:?=\s*false\b", rego):
                    self.add(
                        "DMW-002",
                        "CRITICAL",
                        f"{loc}:spec.metadata.rego",
                        f"OPA middleware `{name}` omits `default allow = false`",
                        "Fail-open Rego policies risk allowing unauthorized traffic by default.",
                        "Declare `default allow = false` in `package http`.",
                    )
            if comp_type == "middleware.http.ratelimit":
                rps = kv.get("maxrequestspersecond")
                try:
                    if rps is None or int(str(rps)) <= 0:
                        raise ValueError
                except ValueError:
                    self.add(
                        "DMW-003",
                        "CRITICAL",
                        f"{loc}:spec.metadata.maxRequestsPerSecond",
                        f"Rate-limit middleware `{name}` has missing or non-positive `maxRequestsPerSecond` (`{rps}`)",
                        "Rate limit middleware requires a positive integer request rate.",
                        "Set `maxRequestsPerSecond` to a positive integer string (e.g. `\"100\"`).",
                    )

    def _validate_configuration(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str) -> None:
        if "authentication" in spec:
            self.add(
                "DCRD-003",
                "CRITICAL",
                f"{loc}:spec.authentication",
                f"Hallucinated `spec.authentication` block in Configuration `{name}`",
                "`ConfigurationSpec` in Dapr has no `authentication` field; sidecar API tokens are configured via `DAPR_API_TOKEN` or `dapr.io/api-token-secret`.",
                "Remove `spec.authentication` and use `dapr.io/api-token-secret` on the Deployment.",
            )
        if "metric" in spec and "metrics" not in spec:
            self.add("DCRD-011", "SUGGESTION", f"{loc}:spec.metric", f"Configuration `{name}` uses legacy singular `spec.metric`", "`spec.metrics` is the canonical field name in modern Dapr.", "Rename `spec.metric` to `spec.metrics`.")

        # Note: MTLSSpec.GetEnabled() defaults to TRUE when omitted! Only flag explicit false in k8s.
        mtls = spec.get("mtls")
        if eff_mode == "k8s" and isinstance(mtls, dict) and mtls.get("enabled") is False:
            self.add(
                "DSEC-002",
                "CRITICAL",
                f"{loc}:spec.mtls.enabled",
                f"Configuration `{name}` explicitly disables mTLS (`enabled: false`)",
                "Disables SPIFFE workload certificates and sidecar-to-sidecar encryption across the cluster.",
                "Set `mtls.enabled: true` (or omit `mtls`, which defaults to enabled).",
            )

        tracing = spec.get("tracing")
        if isinstance(tracing, dict) and str(tracing.get("samplingRate", "")) == "0":
            self.add("DAG-OBS-002", "WARNING", f"{loc}:spec.tracing.samplingRate", f"Configuration `{name}` sets `samplingRate: \"0\"`", "All distributed traces are dropped.", "Use `\"1\"` in dev or `\"0.05\"`–`\"0.1\"` in production.")

        wf = spec.get("workflow")
        if isinstance(wf, dict):
            if wf.get("activityDispatchMode") == "pull" and not wf.get("maxConcurrentActivityInvocations"):
                self.add(
                    "DCRD-012",
                    "CRITICAL",
                    f"{loc}:spec.workflow.activityDispatchMode",
                    "`activityDispatchMode: pull` requires `maxConcurrentActivityInvocations`",
                    "Per `ConfigurationSpec.WorkflowSpec`, pull dispatch requires each replica to advertise a non-zero slot count via `maxConcurrentActivityInvocations`.",
                    "Set `maxConcurrentActivityInvocations` (e.g. `50`).",
                )

        # HTTP Pipeline Ordering check (DMW-004)
        for pipe_key in ("httpPipeline", "appHttpPipeline"):
            pipe = spec.get(pipe_key)
            if not isinstance(pipe, dict):
                continue
            handlers = pipe.get("handlers") or []
            types = [str(h.get("type", "")) for h in handlers if isinstance(h, dict)]
            auth_indices = [i for i, t in enumerate(types) if t in {"middleware.http.oauth2", "middleware.http.oauth2clientcredentials", "middleware.http.bearer"}]
            rl_indices = [i for i, t in enumerate(types) if t == "middleware.http.ratelimit"]
            opa_indices = [i for i, t in enumerate(types) if t == "middleware.http.opa"]
            if auth_indices and rl_indices and min(rl_indices) > min(auth_indices):
                self.add(
                    "DMW-004",
                    "WARNING",
                    f"{loc}:spec.{pipe_key}.handlers",
                    f"`{pipe_key}` in Configuration `{name}` places `ratelimit` AFTER authentication",
                    "Unauthenticated floods can exhaust JWKS/OAuth verification before rate limiting runs.",
                    "Place `middleware.http.ratelimit` before `oauth2` / `bearer` handlers.",
                )
            if auth_indices and opa_indices and min(opa_indices) < max(auth_indices):
                self.add(
                    "DMW-004",
                    "WARNING",
                    f"{loc}:spec.{pipe_key}.handlers",
                    f"`{pipe_key}` in Configuration `{name}` places `opa` BEFORE authentication",
                    "Authorization rules run before bearer/OAuth identity validation completes.",
                    "Place `middleware.http.opa` after `oauth2` / `bearer` handlers.",
                )

    def _validate_subscription(self, name: str, api_version: str, spec: Dict[str, Any], loc: str) -> None:
        if api_version == "dapr.io/v1alpha1":
            self.add("DPS-CFG-010", "SUGGESTION", f"{loc}:apiVersion", f"Subscription `{name}` uses deprecated `dapr.io/v1alpha1`", "`v1alpha1` lacks `routes.rules` CEL routing and `bulkSubscribe`.", "Upgrade to `apiVersion: dapr.io/v2alpha1` with `spec.routes.default`.")

        pubsub_name = str(spec.get("pubsubname", ""))
        dlq = spec.get("deadLetterTopic")
        if dlq and pubsub_name:
            self.dlq_subscriptions.append((name, pubsub_name, f"{loc}:spec.deadLetterTopic"))

        sub_meta = spec.get("metadata")
        if isinstance(sub_meta, dict) and "isRawPayload" in sub_meta:
            self.add("DPS-CFG-014", "WARNING", f"{loc}:spec.metadata.isRawPayload", f"Subscription `{name}` uses ignored key `isRawPayload`", "`daprd` reads `rawPayload` only; `isRawPayload` is silently ignored and CloudEvents are still delivered.", "Rename `isRawPayload` to `rawPayload`.")

        routes = spec.get("routes")
        if isinstance(routes, dict):
            for rule in routes.get("rules") or []:
                if isinstance(rule, dict):
                    match_expr = str(rule.get("match", ""))
                    if CEL_UNCAS_NUM_RE.search(match_expr):
                        self.add(
                            "DPS-CFG-015",
                            "WARNING",
                            f"{loc}:spec.routes.rules",
                            f"CEL match `{match_expr}` compares `event.data.*` to a number without `int(...)`",
                            "Numeric fields in CloudEvent JSON require explicit `int(event.data.<field>)` casting in Dapr CEL rules for consistent evaluation.",
                            "Wrap the field in `int(...)`, e.g. `int(event.data.amount) >= 100`.",
                        )

    def _validate_resiliency(self, name: str, spec: Dict[str, Any], loc: str) -> None:
        targets = spec.get("targets") if isinstance(spec.get("targets"), dict) else {}
        comps = targets.get("components") if isinstance(targets.get("components"), dict) else {}
        for comp_name, comp_cfg in comps.items():
            if isinstance(comp_cfg, dict):
                inbound = comp_cfg.get("inbound")
                if isinstance(inbound, dict) and inbound.get("retry"):
                    self.resiliency_inbound_retries.add(str(comp_name))

    def _validate_http_endpoint(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str) -> None:
        base_url = str(spec.get("baseUrl", ""))
        if not (base_url.startswith("http://") or base_url.startswith("https://")):
            self.add("DCRD-013", "CRITICAL", f"{loc}:spec.baseUrl", f"HTTPEndpoint `{name}` has invalid `baseUrl` (`{base_url}`)", "`baseUrl` is required and must start with `http://` or `https://`.", "Set a valid `http://` or `https://` URL.")
        headers = spec.get("headers") if isinstance(spec.get("headers"), list) else []
        self._check_name_value_pairs(headers, f"{loc}:spec.headers", eff_mode, "localhost" in base_url or "127.0.0.1" in base_url)

    def _validate_mcp_server(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str) -> None:
        endpoint = spec.get("endpoint")
        if not isinstance(endpoint, dict):
            self.add("DCRD-004", "CRITICAL", f"{loc}:spec.endpoint", f"MCPServer `{name}` is missing `spec.endpoint`", "An MCPServer must declare `streamableHTTP`, `sse`, or `stdio` under `spec.endpoint`.", "Add `spec.endpoint.streamableHTTP` (or `sse` / `stdio`).")
            return
        transports = [t for t in ("streamableHTTP", "sse", "stdio") if endpoint.get(t) is not None]
        if len(transports) != 1:
            self.add(
                "DCRD-004",
                "CRITICAL",
                f"{loc}:spec.endpoint",
                f"MCPServer `{name}` must configure exactly 1 transport under `spec.endpoint`, found {len(transports)} ({', '.join(transports) or 'none'})",
                "Violates Dapr CRD XValidation `(has(streamableHTTP) + has(sse) + has(stdio)) == 1`.",
                "Configure exactly one of `streamableHTTP`, `sse`, or `stdio` under `spec.endpoint`.",
            )
        for http_t in ("streamableHTTP", "sse"):
            cfg = endpoint.get(http_t)
            if isinstance(cfg, dict):
                url = str(cfg.get("url", ""))
                self._check_name_value_pairs(cfg.get("headers"), f"{loc}:spec.endpoint.{http_t}.headers", eff_mode, "localhost" in url or "127.0.0.1" in url)
        stdio_cfg = endpoint.get("stdio")
        if isinstance(stdio_cfg, dict):
            self._check_name_value_pairs(stdio_cfg.get("env"), f"{loc}:spec.endpoint.stdio.env", eff_mode, True)

    def _validate_workflow_access_policy(self, name: str, spec: Dict[str, Any], loc: str) -> None:
        rules = spec.get("rules") or []
        for idx, rule in enumerate(rules):
            if not isinstance(rule, dict):
                continue
            wfs = rule.get("workflows") or []
            acts = rule.get("activities") or []
            if not wfs and not acts:
                self.add("DCRD-005", "CRITICAL", f"{loc}:spec.rules[{idx}]", f"WorkflowAccessPolicy `{name}` rule #{idx + 1} has neither `workflows` nor `activities`", "Violates CRD XValidation requiring at least one workflow or activity rule.", "Specify `workflows` and/or `activities`.")
            for wf_rule in wfs:
                if isinstance(wf_rule, dict) and wf_rule.get("requires"):
                    ops = wf_rule.get("operations") or []
                    if ops != ["schedule"]:
                        self.add(
                            "DCRD-005",
                            "CRITICAL",
                            f"{loc}:spec.rules[{idx}].workflows",
                            f"WorkflowAccessPolicy `{name}` attaches `requires` to operations `{ops}`",
                            "Violates CRD XValidation: `requires` inspects propagated history and is only valid when `operations` is `[\"schedule\"]`.",
                            "Split non-`schedule` operations (`get`, `terminate`, etc.) into a separate rule without `requires`.",
                        )

    def _validate_k8s_workload(self, doc: Dict[str, Any], kind: str, loc: str) -> None:
        spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
        if kind == "CronJob":
            template = ((spec.get("jobTemplate") or {}).get("spec") or {}).get("template") or {}
        else:
            template = spec.get("template") or {}
        t_meta = template.get("metadata") if isinstance(template.get("metadata"), dict) else {}
        annotations = t_meta.get("annotations") if isinstance(t_meta.get("annotations"), dict) else {}

        if str(annotations.get("dapr.io/enabled", "false")).lower() != "true":
            return

        app_id = str(annotations.get("dapr.io/app-id", "")).strip()
        if not app_id:
            self.add("DK8S-001", "CRITICAL", f"{loc}:annotations", f"Dapr-enabled {kind} is missing `dapr.io/app-id`", "Every Dapr workload needs a stable, explicit `dapr.io/app-id`.", "Add `dapr.io/app-id: \"<service-name>\"`.")
        else:
            self.declared_app_ids.add(app_id)
            if not APP_ID_RE.match(app_id):
                self.add("DK8S-001", "WARNING", f"{loc}:annotations.dapr.io/app-id", f"`dapr.io/app-id` `{app_id}` is not lowercase kebab-case", "Mixed case or underscores cause DNS/service-invocation surprises.", "Use lowercase letters, digits, and hyphens.")

        app_port = annotations.get("dapr.io/app-port")
        if app_port is not None and str(app_port) != "":
            try:
                p = int(str(app_port))
                if not (1 <= p <= 65535):
                    raise ValueError
            except ValueError:
                self.add("DK8S-002", "CRITICAL", f"{loc}:annotations.dapr.io/app-port", f"Invalid `dapr.io/app-port` `{app_port}`", "Port must be an integer in 1..65535.", "Set a valid numeric container port.")
        else:
            self.add("DK8S-002", "SUGGESTION", f"{loc}:annotations", f"Dapr-enabled {kind} `{app_id or '<unnamed>'}` omits `dapr.io/app-port`", "Valid for outbound-only or streaming subscribers, but required if `daprd` delivers HTTP/gRPC callbacks (Service Invocation, Pub/Sub, Jobs, Actors).", "Confirm no inbound Dapr callbacks are used, or add `dapr.io/app-port`.")

        missing_res = [a for a in SIDECAR_RESOURCE_ANNOTATIONS if a not in annotations]
        if missing_res:
            self.add("DK8S-003", "WARNING", f"{loc}:annotations", f"Missing sidecar resource annotations: {', '.join(missing_res)}", "Unbounded sidecars risk OOMKills and fail GKE Autopilot admission.", "Add `dapr.io/sidecar-cpu-request`, `sidecar-memory-request`, `sidecar-cpu-limit`, and `sidecar-memory-limit`.")

        if kind == "Deployment" and "dapr.io/block-shutdown-duration" not in annotations and "dapr.io/graceful-shutdown-seconds" not in annotations:
            self.add("DK8S-004", "SUGGESTION", f"{loc}:annotations", f"Deployment `{app_id or '<unnamed>'}` omits `dapr.io/block-shutdown-duration`", "Rolling restarts can drop in-flight pub/sub or workflow callbacks.", "Add `dapr.io/block-shutdown-duration: \"20s\"` and `dapr.io/graceful-shutdown-seconds: \"10\"`.")

    def _validate_dapr_yaml(self, doc: Dict[str, Any], loc: str, base_dir: Path) -> None:
        apps = doc.get("apps")
        if not isinstance(apps, list) or not apps:
            self.add("PARSE-003", "CRITICAL", f"{loc}:apps", "`dapr.yaml` contains no `apps` entries", "Multi-App Run requires at least one app entry.", "Add an entry under `apps:`.")
            return

        seen: Dict[str, Set[str]] = {k: set() for k in ("appID", "appPort", "daprHTTPPort", "daprGRPCPort", "metricsPort")}
        common = doc.get("common") if isinstance(doc.get("common"), dict) else {}
        if "logLevel" not in common:
            self.add("DAG-OBS-004", "SUGGESTION", f"{loc}:common", "`dapr.yaml` `common:` block omits explicit `logLevel`", "Explicit `logLevel: info` keeps local diagnostics predictable.", "Add `logLevel: info` under `common:`.")

        for idx, app in enumerate(apps):
            if not isinstance(app, dict):
                continue
            app_id = str(app.get("appID", "")).strip()
            if app_id:
                self.declared_app_ids.add(app_id)
            for dim in seen:
                val = app.get(dim)
                if val is None or val == "":
                    continue
                sval = str(val)
                if sval in seen[dim]:
                    self.add("DAG-ORCH-007", "CRITICAL", f"{loc}:apps[{idx}].{dim}", f"Duplicate `{dim}: {sval}` across apps in `dapr.yaml`", "Port or `appID` collisions prevent sidecars from starting.", f"Assign a unique `{dim}` to each app.")
                seen[dim].add(sval)

            res_path = app.get("resourcesPath") or common.get("resourcesPath")
            if isinstance(res_path, str):
                resolved = (base_dir / res_path).resolve()
                if not resolved.exists():
                    self.add("DCRD-014", "WARNING", f"{loc}:resourcesPath", f"`resourcesPath` `{res_path}` does not exist on disk", "`dapr run -f .` will fail or load zero components.", f"Create `{res_path}` or fix the relative path.")

    def _validate_aca_component(self, doc: Dict[str, Any], loc: str) -> None:
        props = doc.get("properties") if isinstance(doc.get("properties"), dict) else doc
        comp_type = str(props.get("componentType", ""))
        if not comp_type or "." not in comp_type:
            self.add("DACA-001", "CRITICAL", f"{loc}:componentType", f"Invalid or missing ACA `componentType` (`{comp_type}`)", "ACA Dapr components require `componentType` (e.g. `pubsub.azure.servicebus.topics`).", "Set `componentType` and `version: v1`.")

        declared_secrets = {str(s.get("name")) for s in (props.get("secrets") or []) if isinstance(s, dict) and s.get("name")}
        for item in props.get("metadata") or []:
            if not isinstance(item, dict):
                continue
            mname = str(item.get("name", ""))
            if "secretKeyRef" in item:
                self.add(
                    "DACA-002",
                    "CRITICAL",
                    f"{loc}:metadata.{mname}",
                    f"ACA component metadata `{mname}` uses Kubernetes `secretKeyRef` instead of ACA `secretRef`",
                    "ACA Dapr components use a top-level `secrets` array and `secretRef: <name>` string.",
                    "Prefer Managed Identity (`azureClientId`), or define `secrets: [{name: ...}]` and `secretRef: <name>`.",
                )
            if "secretRef" in item and str(item["secretRef"]) not in declared_secrets:
                self.add("DACA-002", "CRITICAL", f"{loc}:metadata.{mname}", f"`secretRef: {item['secretRef']}` matches no entry in `secrets:`", "ACA deployment fails when `secretRef` is undeclared.", f"Add `{item['secretRef']}` to the component's `secrets:` list.")

    def _run_cross_resource_checks(self) -> None:
        if len(self.actor_state_stores) > 1:
            names = ", ".join(f"{n} ({l})" for n, l in self.actor_state_stores)
            self.add(
                "DAG-MEM-009",
                "CRITICAL",
                self.actor_state_stores[1][1],
                f"Multiple state components set `actorStateStore: \"true\"`: {names}",
                "Dapr permits at most ONE default actor state store per application; multiple actor stores fail sidecar startup.",
                "Keep `actorStateStore: \"true\"` on a single state store (e.g. `statestore` or `agent-workflow`).",
            )

        for sub_name, pubsub_name, loc in self.dlq_subscriptions:
            if self.pubsub_components and pubsub_name not in self.pubsub_components:
                self.add("DPS-CFG-011", "CRITICAL", loc, f"Subscription `{sub_name}` targets `pubsubname: {pubsub_name}`, which matches no loaded `pubsub.*` Component", "Subscription loads for no broker and delivers zero messages.", f"Align `pubsubname` with one of: {', '.join(sorted(self.pubsub_components))}.")
            if pubsub_name not in self.resiliency_inbound_retries:
                self.add("DPS-CFG-003", "WARNING", loc, f"Subscription `{sub_name}` sets `deadLetterTopic` on `{pubsub_name}` with no inbound `Resiliency` retry policy in scope", "A single transient error will dead-letter messages immediately without retrying.", f"Add a `kind: Resiliency` policy targeting `components.{pubsub_name}.inbound.retry`.")

        if self.declared_app_ids:
            for kind, name, scopes, loc in self.scoped_resources:
                if not any(s in self.declared_app_ids for s in scopes):
                    self.add(
                        "DK8S-005",
                        "CRITICAL",
                        loc,
                        f"{kind} `{name}` `scopes` ({scopes}) match none of the declared workload `appID`s ({sorted(self.declared_app_ids)})",
                        "Resource is scoped exclusively to non-existent app IDs and will not load for any service.",
                        "Update root `scopes:` to match `dapr.io/app-id` / `dapr.yaml` `appID`.",
                    )


def print_report(passed: bool, findings: List[Finding], targets: List[str], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in findings]}, indent=2))
        return

    crit = [f for f in findings if f.severity == "CRITICAL"]
    warn = [f for f in findings if f.severity == "WARNING"]
    sugg = [f for f in findings if f.severity == "SUGGESTION"]
    ver = [f for f in findings if f.severity == "VERIFY"]

    print("# Dapr Manifest Validation Report\n")
    print(f"Target: {', '.join(targets)}")
    print(f"Found: {len(crit)} critical, {len(warn)} warnings, {len(sugg)} suggestions, {len(ver)} to verify\n")

    for title, bucket in (("Critical", crit), ("Warnings", warn), ("Suggestions", sugg), ("Please verify", ver)):
        if not bucket:
            continue
        print(f"## {title}")
        for f in bucket:
            print(f"- [{f.code}] `{f.location}` — {f.message}")
            print(f"  Why: {f.why}")
            print(f"  Fix: {f.fix}")
        print()

    print(f"Status: {'PASSED' if passed else 'BLOCKED'}")


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        # 1. Valid K8s Component + Deployment + Resiliency + Subscription + Configuration + MCPServer
        (tmp_path / "good.yaml").write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: orders
spec:
  type: state.postgresql
  version: v2
  metadata:
    - name: connectionString
      secretKeyRef:
        name: pg-secret
        key: uri
    - name: actorStateStore
      value: "true"
auth:
  secretStore: kubernetes
scopes:
  - orders-api
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: orders
spec:
  type: pubsub.kafka
  version: v1
  metadata:
    - name: brokers
      value: "kafka:9092"
scopes:
  - orders-api
---
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: orders-sub
  namespace: orders
spec:
  pubsubname: pubsub
  topic: orders
  routes:
    rules:
      - match: 'int(event.data.total) > 100'
        path: /vip
    default: /orders
  deadLetterTopic: orders-dlq
scopes:
  - orders-api
---
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: orders-resiliency
  namespace: orders
spec:
  policies:
    retries:
      inboundRetry:
        policy: constant
        duration: 1s
        maxRetries: 3
  targets:
    components:
      pubsub:
        inbound:
          retry: inboundRetry
scopes:
  - orders-api
---
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: tracing-cfg
  namespace: orders
spec:
  tracing:
    samplingRate: "0.1"
  metrics:
    enabled: true
---
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: ops-mcp
  namespace: orders
spec:
  endpoint:
    streamableHTTP:
      url: https://mcp.internal/mcp
scopes:
  - orders-api
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders-api
  namespace: orders
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "orders-api"
        dapr.io/app-port: "8080"
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "128Mi"
        dapr.io/sidecar-cpu-limit: "500m"
        dapr.io/sidecar-memory-limit: "512Mi"
        dapr.io/block-shutdown-duration: "20s"
""",
            encoding="utf-8",
        )
        v_good = DaprProjectValidator(mode="k8s")
        assert v_good.validate_paths([tmp_path / "good.yaml"]), f"Expected good.yaml to pass, got: {v_good.findings}"
        assert len(v_good.findings) == 0, f"Expected 0 findings on good.yaml, got: {v_good.findings}"

        # 2. Broken manifest testing spec.scopes, inline secret, hallucinated auth, MCPServer 2 transports, isRawPayload
        (tmp_path / "bad.yaml").write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: agent-registry
  namespace: orders
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: prod.redis.internal:6379
    - name: redisPassword
      value: supersecret123
  scopes:
    - wrong-app
---
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: bad-cfg
  namespace: orders
spec:
  authentication:
    http:
      signingKey: "123"
  mtls:
    enabled: false
---
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: broken-mcp
  namespace: orders
spec:
  endpoint:
    sse:
      url: http://localhost:8080/sse
    stdio:
      command: node
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: bad-opa
  namespace: orders
spec:
  type: middleware.http.opa
  version: v1
  metadata:
    - name: rego
      value: |
        package http
        default allow = true
scopes:
  - orders-api
""",
            encoding="utf-8",
        )
        v_bad = DaprProjectValidator(mode="k8s")
        passed_bad = v_bad.validate_paths([tmp_path / "bad.yaml"])
        codes = {f.code for f in v_bad.findings}
        assert not passed_bad, "Expected bad.yaml to fail"
        for expected_code in ("DCRD-001", "DSEC-001", "DAG-MEM-008", "DCRD-003", "DSEC-002", "DCRD-004", "DMW-002"):
            assert expected_code in codes, f"Missing expected rule {expected_code}, got {codes}"

    print("PASS  validate_dapr.py self-test (all CRD, K8s, security, and cross-resource assertions succeeded)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Dapr CRDs, K8s workloads, dapr.yaml, and ACA components.")
    parser.add_argument("paths", nargs="*", help="Files or directories to validate")
    parser.add_argument("--mode", choices=["auto", "k8s", "local", "aca"], default="auto", help="Validation profile")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in validator unit test suite")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if not args.paths:
        parser.print_help()
        return 1

    validator = DaprProjectValidator(mode=args.mode)
    passed = validator.validate_paths([Path(p) for p in args.paths])
    print_report(passed, validator.findings, args.paths, as_json=args.json)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
