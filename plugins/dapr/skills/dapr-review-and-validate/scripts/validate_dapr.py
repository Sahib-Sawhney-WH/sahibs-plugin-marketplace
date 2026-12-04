#!/usr/bin/env python3
"""
Unified Open-Source Dapr Validator (v3.3)
Validates:
  1. All 7 Dapr CRDs (Component, Configuration, Subscription v1alpha1/v2alpha1,
     Resiliency, HTTPEndpoint, MCPServer, WorkflowAccessPolicy)
     verified against github.com/dapr/dapr/pkg/apis Go structs & OpenAPI schemas.
  2. Kubernetes Workloads (Deployment, StatefulSet, DaemonSet, Job, CronJob)
     against all 65 canonical `dapr.io/*` pod annotations, type/unit constraints,
     maxBodySize-aware memory sizing, and Helm chart `values.yaml` wiring (`DHELM-001`).
  3. Multi-App Run files (dapr.yaml) for appID/port collisions, invalid dots, and missing paths.
  4. Azure Container Apps Dapr component YAML/JSON files.
  5. HTTP Middleware security & pipeline ordering (DMW-001..DMW-004).

Supports `--mode auto | k8s | local | aca`, `--exclude`, stdin `-` (`helm template ./chart | python validate_dapr.py - --mode k8s`), and `--self-test`.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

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
    "secretsfile",
    "secretsseparator",
    "nestedseparator",
    "secretsprefix",
    "multiplekeyvaluespersecret",
    "secretstore",
    "secretstorename",
    "token_uri",
    "auth_uri",
    "tokenurl",
    "authurl",
    "authorizationurl",
    "issuerurl",
    "jwksurl",
    "authprovider_x509_cert_url",
    "client_x509_cert_url",
    "partitionkey",
    "primarykey",
    "sortkey",
    "hashkey",
    "rangekey",
    "rowkey",
    "keyprefix",
    "keydelimiter",
    "keyname",
    "defaultkeyname",
    "omitkeyname",
    "keywrapalgorithm",
    "publickey",
    "actorstatestore",
    "maxtokens",
    "maxcompletiontokens",
    "tokenlimit",
    "tokencalculatestrategy",
    "authheadername",
    "authrequired",
    "authtype",
}
NON_SENSITIVE_SUFFIXES = (
    "file",
    "path",
    "dir",
    "folder",
    "url",
    "uri",
    "endpoint",
    "prefix",
    "separator",
    "delimiter",
    "strategy",
    "algorithm",
    "timeout",
    "interval",
    "retries",
    "scopes",
    "table",
    "collection",
)

SCOPED_DAPR_KINDS = {
    "Component",
    "Subscription",
    "Resiliency",
    "HTTPEndpoint",
    "MCPServer",
    "WorkflowAccessPolicy",
}
AUTH_ROOT_KINDS = {"Component", "HTTPEndpoint"}
K8S_WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Pod", "ReplicaSet"}
SIDECAR_REQUEST_ANNOTATIONS = (
    "dapr.io/sidecar-cpu-request",
    "dapr.io/sidecar-memory-request",
)
SIDECAR_RESOURCE_ANNOTATIONS = (
    "dapr.io/sidecar-cpu-request",
    "dapr.io/sidecar-cpu-limit",
    "dapr.io/sidecar-memory-request",
    "dapr.io/sidecar-memory-limit",
)
# Exact 65 pod annotations from pkg/injector/annotations/annotations.go (excluding Component-only `dapr.io/component-container`)
CANONICAL_POD_ANNOTATIONS = {
    "dapr.io/enabled",
    "dapr.io/app-id",
    "dapr.io/app-port",
    "dapr.io/app-protocol",
    "dapr.io/app-ssl",
    "dapr.io/config",
    "dapr.io/enable-profiling",
    "dapr.io/log-level",
    "dapr.io/log-as-json",
    "dapr.io/enable-api-logging",
    "dapr.io/api-token-secret",
    "dapr.io/app-token-secret",
    "dapr.io/app-max-concurrency",
    "dapr.io/enable-metrics",
    "dapr.io/metrics-port",
    "dapr.io/enable-debug",
    "dapr.io/debug-port",
    "dapr.io/env",
    "dapr.io/env-from-secret",
    "dapr.io/grpc-port",
    "dapr.io/internal-grpc-port",
    "dapr.io/sidecar-cpu-request",
    "dapr.io/sidecar-cpu-limit",
    "dapr.io/sidecar-memory-request",
    "dapr.io/sidecar-memory-limit",
    "dapr.io/sidecar-listen-addresses",
    "dapr.io/sidecar-liveness-probe-delay-seconds",
    "dapr.io/sidecar-liveness-probe-timeout-seconds",
    "dapr.io/sidecar-liveness-probe-period-seconds",
    "dapr.io/sidecar-liveness-probe-threshold",
    "dapr.io/sidecar-readiness-probe-delay-seconds",
    "dapr.io/sidecar-readiness-probe-timeout-seconds",
    "dapr.io/sidecar-readiness-probe-period-seconds",
    "dapr.io/sidecar-readiness-probe-threshold",
    "dapr.io/sidecar-image",
    "dapr.io/sidecar-seccomp-profile-type",
    "dapr.io/http-max-request-size",
    "dapr.io/max-body-size",
    "dapr.io/http-read-buffer-size",
    "dapr.io/read-buffer-size",
    "dapr.io/graceful-shutdown-seconds",
    "dapr.io/block-shutdown-duration",
    "dapr.io/unix-domain-socket-path",
    "dapr.io/volume-mounts",
    "dapr.io/volume-mounts-rw",
    "dapr.io/disable-builtin-k8s-secret-store",
    "dapr.io/enable-app-health-check",
    "dapr.io/app-health-check-path",
    "dapr.io/app-health-probe-interval",
    "dapr.io/app-health-probe-timeout",
    "dapr.io/app-health-threshold",
    "dapr.io/app-binding-options-timeout",
    "dapr.io/placement-host-address",
    "dapr.io/actors-disseminate-timeout",
    "dapr.io/actors-placement-startup-timeout",
    "dapr.io/scheduler-host-address",
    "dapr.io/pluggable-components",
    "dapr.io/pluggable-components-sockets-folder",
    "dapr.io/inject-pluggable-components",
    "dapr.io/app-channel-address",
    "dapr.io/sentry-request-jwt-audiences",
    "dapr.io/workload-key-algorithm",
    "dapr.io/sidecar-svc-annotations",
    "dapr.io/disable-init-endpoints",
    "dapr.io/enable-native-sidecar",
}
INT_ONLY_POD_ANNOTATIONS = (
    "dapr.io/graceful-shutdown-seconds",
    "dapr.io/app-health-probe-interval",
    "dapr.io/app-health-probe-timeout",
    "dapr.io/app-health-threshold",
    "dapr.io/sidecar-liveness-probe-delay-seconds",
    "dapr.io/sidecar-liveness-probe-timeout-seconds",
    "dapr.io/sidecar-liveness-probe-period-seconds",
    "dapr.io/sidecar-liveness-probe-threshold",
    "dapr.io/sidecar-readiness-probe-delay-seconds",
    "dapr.io/sidecar-readiness-probe-timeout-seconds",
    "dapr.io/sidecar-readiness-probe-period-seconds",
    "dapr.io/sidecar-readiness-probe-threshold",
)
DURATION_POD_ANNOTATIONS = (
    "dapr.io/block-shutdown-duration",
    "dapr.io/actors-disseminate-timeout",
    "dapr.io/actors-placement-startup-timeout",
    "dapr.io/app-binding-options-timeout",
)
BUILTIN_RESILIENCY_RETRIES = {
    "DaprBuiltInServiceRetries",
    "DaprBuiltInActorRetries",
    "DaprBuiltInActorReminderRetries",
    "DaprBuiltInInitializationRetries",
    "DaprBuiltInActorNotFoundRetries",
}
NON_ACTOR_STATE_STORES = {
    "state.gcp.firestore",
    "state.azure.blobstorage",
    "state.aws.s3",
    "state.gcp.bucket",
    "state.memcached",
    "state.cassandra",
    "state.hazelcast",
    "state.aerospike",
}

APP_ID_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
K8S_CPU_QUANTITY_RE = re.compile(r"^(?:\d+(?:\.\d+)?|\.\d+)(?:m|k|M|G|T|P|E|Ki|Mi|Gi|Ti|Pi|Ei)?$")
GO_DURATION_RE = re.compile(r"^(?:\d+(?:\.\d+)?(?:ns|us|µs|ms|s|m|h))+$")
TEMPLATE_VAR_RE = re.compile(r"^\{\{[A-Za-z0-9_.-]+\}\}$")
HELM_DIRECTIVE_RE = re.compile(r"\{\{-?\s*(?:if|with|range|define|include|template|toYaml|\.Values|\.Release|\.Chart)\b")
CEL_UNCAS_NUM_RE = re.compile(r"\bevent\.data\.[A-Za-z0-9_.]+\s*(?:==|!=|>=|<=|>|<)\s*-?\d+(?:\.\d+)?\b")


def _parse_bytes(raw: Any, default_unit_mib: bool = False) -> Optional[int]:
    """Parse Kubernetes / Dapr byte quantities ('64Mi', '1Gi', '512M', or integer MiB) into bytes."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or "{{" in s or "$" in s:
        return None
    units = {
        "Ki": 1024,
        "Mi": 1024**2,
        "Gi": 1024**3,
        "Ti": 1024**4,
        "K": 1000,
        "KB": 1000,
        "M": 1000**2,
        "MB": 1000**2,
        "G": 1000**3,
        "GB": 1000**3,
    }
    for suffix, mult in sorted(units.items(), key=lambda x: -len(x[0])):
        if s.endswith(suffix):
            try:
                return int(float(s[: -len(suffix)].strip()) * mult)
            except ValueError:
                return None
    try:
        num = float(s)
        return int(num * (1024**2 if default_unit_mib else 1))
    except ValueError:
        return None


def _is_valid_k8s_quantity(raw: Any, is_memory: bool) -> bool:
    if raw is None:
        return True
    s = str(raw).strip()
    if not s or "{{" in s or "$" in s:
        return True
    if is_memory:
        return _parse_bytes(s) is not None and not s.startswith("-")
    return bool(K8S_CPU_QUANTITY_RE.match(s))


def _is_sensitive_field(raw_name: str, val: Any) -> bool:
    """True only when metadata key represents secret material rather than paths/URLs/booleans/schema."""
    if isinstance(val, bool) or str(val).strip().lower() in {"true", "false"}:
        return False
    low_name = raw_name.lower().strip()
    if low_name in NON_SENSITIVE_EXACT_NAMES:
        return False
    if low_name.endswith(NON_SENSITIVE_SUFFIXES):
        return False
    return low_name in EXACT_SENSITIVE_NAMES or any(tok in low_name for tok in SENSITIVE_NAME_TOKENS)


@dataclass
class Finding:
    code: str
    severity: str  # CRITICAL | WARNING | SUGGESTION | VERIFY
    location: str
    message: str
    why: str
    fix: str


@dataclass
class _ScopeBucket:
    """Per-environment / per-namespace cross-resource state so unrelated folders never collide."""
    actor_state_stores: List[Tuple[str, str]] = field(default_factory=list)
    pubsub_components: Set[str] = field(default_factory=set)
    resiliency_inbound_retries: Set[str] = field(default_factory=set)
    all_subscriptions: List[Tuple[str, str, str]] = field(default_factory=list)
    dlq_subscriptions: List[Tuple[str, str, str]] = field(default_factory=list)
    declared_app_ids: Set[str] = field(default_factory=set)
    scoped_resources: List[Tuple[str, str, List[str], str]] = field(default_factory=list)
    has_configuration: bool = False
    workflow_history_signing_enabled: bool = False
    wap_requires_locs: List[Tuple[str, str]] = field(default_factory=list)


def _matches_exclude(filepath: Path, excludes: Sequence[str]) -> bool:
    if not excludes:
        return False
    norm = filepath.as_posix()
    parts = set(filepath.parts)
    for pat in excludes:
        clean = pat.strip().replace("\\", "/").strip("/")
        if not clean:
            continue
        if clean in parts or f"/{clean}/" in f"/{norm}/" or norm.endswith(f"/{clean}") or fnmatch.fnmatch(norm, pat):
            return True
    return False


class DaprProjectValidator:
    def __init__(self, mode: str = "auto", excludes: Sequence[str] = ()) -> None:
        self.mode = mode  # auto | k8s | local | aca
        self.excludes = tuple(excludes)
        self.findings: List[Finding] = []
        self._buckets: Dict[str, _ScopeBucket] = {}

    def _bucket(self, scope_key: str) -> _ScopeBucket:
        return self._buckets.setdefault(scope_key, _ScopeBucket())

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(Finding(code, severity, location, message, why, fix))

    def validate_stdin(self, text: str, label: str = "<stdin>") -> bool:
        eff_mode = "k8s" if self.mode == "auto" else self.mode
        self._validate_text(text, Path(label), forced_mode=eff_mode)
        self._run_cross_resource_checks()
        return not any(f.severity == "CRITICAL" for f in self.findings)

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        helm_chart_dirs: Set[Path] = set()
        for p in paths:
            if str(p) == "-":
                self._validate_text(sys.stdin.read(), Path("<stdin>"), forced_mode="k8s" if self.mode == "auto" else self.mode)
                continue
            if p.is_file():
                files.append(p)
                if p.name in {"Chart.yaml", "values.yaml"} and (p.parent / "Chart.yaml").is_file() and (p.parent / "templates").is_dir():
                    helm_chart_dirs.add(p.parent.resolve())
            elif p.is_dir():
                for ext in ("*.yaml", "*.yml", "*.json"):
                    files.extend(sorted(p.rglob(ext)))
                for chart_yaml in sorted(p.rglob("Chart.yaml")):
                    if not any(part in {"node_modules", ".venv", ".git", "__pycache__"} for part in chart_yaml.parts):
                        if not _matches_exclude(chart_yaml, self.excludes) and (chart_yaml.parent / "templates").is_dir():
                            helm_chart_dirs.add(chart_yaml.parent.resolve())
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Cannot read target file or folder.", "Pass an existing YAML/JSON file, directory, or `-` for stdin.")

        for filepath in files:
            if any(part in {"node_modules", ".venv", ".git", "__pycache__"} for part in filepath.parts):
                continue
            if _matches_exclude(filepath, self.excludes):
                continue
            if filepath.suffix == ".json" and "dapr" not in filepath.name.lower():
                continue
            try:
                text = filepath.read_text(encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                self.add("PARSE-001", "CRITICAL", str(filepath), f"Failed to read file: {exc}", "Unreadable manifest.", "Check file encoding/permissions.")
                continue
            self._validate_text(text, filepath)

        for chart_dir in sorted(helm_chart_dirs):
            self._validate_helm_chart_dir(chart_dir)

        self._run_cross_resource_checks()
        return not any(f.severity == "CRITICAL" for f in self.findings)

    def _effective_mode(self, doc: Dict[str, Any], filepath: Path) -> str:
        if self.mode != "auto":
            return self.mode
        if "componentType" in doc and "apiVersion" not in doc:
            return "aca"
        parts_low = {p.lower() for p in filepath.parts}
        if filepath.name == "dapr.yaml" or parts_low & {"resources", "local", "dev"}:
            return "local"
        meta = doc.get("metadata") or {}
        if isinstance(meta, dict) and meta.get("namespace"):
            return "k8s"
        if parts_low & {"k8s", "kubernetes", "manifests", "deploy", "prod", "production"}:
            return "k8s"
        return "local"

    def _scope_key(self, eff_mode: str, doc: Dict[str, Any], filepath: Path) -> str:
        if eff_mode == "k8s":
            meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
            ns = str(meta.get("namespace") or "default")
            return f"k8s:{ns}"
        if str(filepath) == "<stdin>":
            return f"{eff_mode}:<stdin>"
        return f"{eff_mode}:{filepath.parent.resolve()}"

    def _validate_raw_helm_template(self, filepath: Path, text: str) -> None:
        """Inspect unrendered Helm workload templates for missing sidecar resource annotations without YAML parse noise."""
        if "dapr.io/enabled" not in text:
            return
        missing = [a for a in ("dapr.io/sidecar-cpu-request", "dapr.io/sidecar-memory-request") if a not in text]
        if missing:
            self.add(
                "DK8S-003",
                "WARNING",
                str(filepath),
                f"Helm template enables Dapr injection without {', '.join(missing)}",
                "With no CPU/memory request in a Burstable pod, `daprd` receives the worst OOM score and minimum CPU share under node pressure.",
                "Render `dapr.io/sidecar-cpu-request` and `dapr.io/sidecar-memory-request` from measured working set (and `sidecar-memory-limit >= 4x maxBodySize + baseline`), then pipe `helm template <chart> | python validate_dapr.py - --mode k8s`.",
            )

    def _validate_helm_chart_dir(self, chart_dir: Path) -> None:
        """Detect unreferenced Dapr sidecar blocks in `values.yaml` (`DHELM-001`) and check `values.yaml` memory math."""
        values_path = chart_dir / "values.yaml"
        chart_yaml_path = chart_dir / "Chart.yaml"
        templates_dir = chart_dir / "templates"
        if not values_path.is_file() or not templates_dir.is_dir():
            return
        if _matches_exclude(values_path, self.excludes):
            return

        try:
            values_doc = yaml.safe_load(values_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return
        if not isinstance(values_doc, dict):
            return

        # Identify subchart keys from Chart.yaml dependencies and charts/ subdirs so umbrella charts never false-positive
        subchart_keys: Set[str] = set()
        if chart_yaml_path.is_file():
            try:
                chart_meta = yaml.safe_load(chart_yaml_path.read_text(encoding="utf-8"))
                if isinstance(chart_meta, dict):
                    for dep in chart_meta.get("dependencies") or []:
                        if isinstance(dep, dict):
                            for k in ("alias", "name"):
                                if dep.get(k):
                                    subchart_keys.add(str(dep[k]))
            except Exception:  # noqa: BLE001
                pass
        charts_subdir = chart_dir / "charts"
        if charts_subdir.is_dir():
            for child in charts_subdir.iterdir():
                if child.is_dir():
                    subchart_keys.add(child.name)

        tpl_chunks: List[str] = []
        for ext in ("*.yaml", "*.yml", "*.tpl"):
            for tf in sorted(templates_dir.rglob(ext)):
                try:
                    tpl_chunks.append(tf.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
        if not tpl_chunks:
            return
        corpus = "\n".join(tpl_chunks)

        dapr_blocks: List[Tuple[str, Dict[str, Any]]] = []

        def _walk_values(node: Dict[str, Any], prefix: str) -> None:
            for k, v in node.items():
                key_str = str(k)
                if not prefix and key_str in subchart_keys:
                    continue
                path_str = f"{prefix}.{key_str}" if prefix else key_str
                if isinstance(v, dict):
                    if key_str.lower() in {"dapr", "daprsidecar"} or (
                        key_str.lower() == "sidecar"
                        and any(
                            sk.lower() in {"appid", "appport", "maxbodysize", "httpmaxrequestsize", "memorylimit", "cpurequest"}
                            for sk in v
                        )
                    ):
                        dapr_blocks.append((path_str, v))
                    else:
                        _walk_values(v, path_str)

        _walk_values(values_doc, "")

        for block_path, block_dict in dapr_blocks:
            # Skip disabled Dapr blocks (`enabled: false`) unless other keys are examined
            if block_dict.get("enabled") is False:
                continue

            # Check if parent map is passed wholesale (`toYaml .Values.<block>`, `merge`, `range`, or `with .Values.<block>`)
            parent_scoped = bool(
                re.search(
                    rf"(?:with|range|toYaml|toJson|merge|mustMerge|dig|index)\b[^}}]*\.Values\.{re.escape(block_path)}\b"
                    rf"|:= *\s*\.Values\.{re.escape(block_path)}\b",
                    corpus,
                )
            )
            whole_map_serialized = bool(
                re.search(rf"(?:toYaml|toJson|merge|mustMerge)\b[^}}]*\.Values\.{re.escape(block_path)}\b", corpus)
            )

            dead_leaves: List[str] = []
            max_body_candidates: List[int] = []
            mem_limit_val: Optional[Any] = None

            def _collect_leaves(sub_dict: Dict[str, Any], rel_prefix: str) -> None:
                nonlocal mem_limit_val
                for lk, lv in sub_dict.items():
                    lstr = str(lk)
                    rel_path = f"{rel_prefix}.{lstr}" if rel_prefix else lstr
                    full_path = f"{block_path}.{rel_path}"
                    if isinstance(lv, dict):
                        _collect_leaves(lv, rel_path)
                        continue
                    low_lk = lstr.lower()
                    if low_lk in {"maxbodysize", "max_body_size"}:
                        b = _parse_bytes(lv)
                        if b is not None:
                            max_body_candidates.append(b)
                    elif low_lk in {"httpmaxrequestsize", "http_max_request_size"}:
                        b = _parse_bytes(lv, default_unit_mib=True)
                        if b is not None:
                            max_body_candidates.append(b)
                    elif low_lk in {"memorylimit", "sidecarmemorylimit", "memory_limit"} or (
                        rel_prefix.lower().endswith("limits") and low_lk == "memory"
                    ):
                        mem_limit_val = lv

                    if whole_map_serialized:
                        continue
                    direct_ref = f".Values.{full_path}" in corpus
                    scoped_ref = parent_scoped and bool(re.search(rf"\.{re.escape(lstr)}\b", corpus))
                    if not direct_ref and not scoped_ref:
                        dead_leaves.append(full_path)

            _collect_leaves(block_dict, "")

            if dead_leaves:
                sample = ", ".join(f"`.Values.{p}`" for p in dead_leaves[:5])
                more = f" (+{len(dead_leaves) - 5} more)" if len(dead_leaves) > 5 else ""
                self.add(
                    "DHELM-001",
                    "WARNING",
                    f"{values_path}:{block_path}",
                    f"Helm `values.yaml` defines Dapr settings ({sample}{more}) never referenced by any file in `templates/`",
                    "Dead Dapr settings in `values.yaml` create a false sense of security while rendered Pods receive no `dapr.io/*` annotations for those keys.",
                    f"Wire `.Values.{block_path}.*` into `templates/` pod `metadata.annotations` (or remove unused keys from `values.yaml`), and verify with `helm template <chart> | python validate_dapr.py - --mode k8s`.",
                )

            # Validate memory-limit vs max-body-size directly inside values.yaml too!
            if mem_limit_val is not None and max_body_candidates:
                mem_bytes = _parse_bytes(mem_limit_val)
                max_body = max(max_body_candidates)
                baseline = 128 * (1024**2)
                if mem_bytes is not None and mem_bytes < (4 * max_body + baseline):
                    min_rec_mib = max(256, int((4 * max_body + baseline) / (1024**2)))
                    sev = "CRITICAL" if mem_bytes <= (2 * max_body + baseline) else "WARNING"
                    self.add(
                        "DK8S-007",
                        sev,
                        f"{values_path}:{block_path}",
                        f"Helm `values.yaml` Dapr memory limit (`{mem_limit_val}`) is undersized for `{int(max_body / (1024**2))}Mi` max body size",
                        "If wired to `dapr.io/sidecar-memory-limit`, `daprd` will OOMKill when buffering large payloads on top of its baseline working set.",
                        f"Increase the sidecar memory limit in `values.yaml` to `measured working set + >=3x-4x maxBodySize` (at least `{min_rec_mib}Mi`).",
                    )

    def _validate_text(self, text: str, filepath: Path, forced_mode: Optional[str] = None) -> None:
        # Gracefully inspect raw Helm Go templates instead of emitting false YAML syntax errors
        if HELM_DIRECTIVE_RE.search(text):
            self._validate_raw_helm_template(filepath, text)
            return

        try:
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
            self.add("PARSE-001", "CRITICAL", str(filepath), f"Failed to parse {filepath.suffix.upper() or 'YAML'}: {exc}", "Invalid syntax blocks deployment.", "Fix YAML/JSON syntax (or for Helm charts, run `helm template <chart> | python validate_dapr.py - --mode k8s`).")
            return

        for idx, doc in enumerate(docs):
            if not isinstance(doc, dict):
                continue
            loc_prefix = f"{filepath}" if len(docs) == 1 else f"{filepath}#doc{idx + 1}"
            eff_mode = forced_mode or self._effective_mode(doc, filepath)
            skey = self._scope_key(eff_mode, doc, filepath)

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
                self._validate_dapr_crd(doc, api_version, kind, loc_prefix, eff_mode, skey)
            # 4. Kubernetes Workloads
            elif kind in K8S_WORKLOAD_KINDS:
                self._validate_k8s_workload(doc, kind, loc_prefix, skey)

    def _validate_dapr_crd(self, doc: Dict[str, Any], api_version: str, kind: str, loc: str, eff_mode: str, skey: str) -> None:
        bucket = self._bucket(skey)
        meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
        spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
        name = str(meta.get("name", "<unnamed>"))

        if not meta.get("name"):
            self.add("DCRD-000", "CRITICAL", f"{loc}:metadata.name", f"{kind} is missing `metadata.name`", "Dapr resources require a unique name.", "Set lowercase kebab-case `metadata.name`.")

        if eff_mode == "k8s":
            ns = meta.get("namespace")
            if not ns:
                self.add("DCRD-006", "WARNING", f"{loc}:metadata.namespace", f"{kind} `{name}` omits `metadata.namespace`", "Implicit namespace risks deploying into the wrong Kubernetes namespace.", "Set explicit `metadata.namespace` (e.g. `production`).")
            elif ns == "default":
                self.add("DCRD-006", "WARNING", f"{loc}:metadata.namespace", f"{kind} `{name}` uses `default` namespace", "Production Dapr workloads should be isolated in dedicated namespaces.", "Use a dedicated workload namespace.")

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
                bucket.scoped_resources.append((kind, name, [str(s) for s in root_scopes], f"{loc}:scopes"))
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
        if kind == "Subscription" and ("auth" in doc or "auth" in spec):
            self.add(
                "DCRD-004",
                "WARNING",
                f"{loc}:auth",
                f"`Subscription` `{name}` defines unsupported `auth:` field (ignored/stripped by Kubernetes)",
                "Upstream `Subscription` (`dapr/pkg/apis/subscriptions/v2alpha1`) has root `scopes:`, not `auth:`; broker credentials belong on the `pubsub.*` `Component`.",
                "Remove `auth:` from `Subscription` and configure `secretKeyRef` + root `auth.secretStore` on the `pubsub.*` `Component`.",
            )
        if kind == "MCPServer" and "auth" in doc:
            self.add(
                "DCRD-004",
                "WARNING",
                f"{loc}:auth",
                f"`MCPServer` `{name}` defines root-level `auth:` (which Kubernetes strips)",
                "Unlike `Component`/`HTTPEndpoint`, `MCPServer` has no root `auth` field; authentication sits under `spec.endpoint.streamableHTTP.auth` or `spec.endpoint.sse.auth`.",
                "Move `auth:` inside `spec.endpoint.<transport>.auth`.",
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

        if kind == "Component":
            self._validate_component(name, spec, loc, eff_mode, bucket)
        elif kind == "Configuration":
            self._validate_configuration(name, spec, loc, eff_mode, bucket)
        elif kind == "Subscription":
            self._validate_subscription(name, api_version, spec, loc, bucket)
        elif kind == "Resiliency":
            self._validate_resiliency(name, spec, loc, bucket)
        elif kind == "HTTPEndpoint":
            self._validate_http_endpoint(name, spec, loc, eff_mode)
        elif kind == "MCPServer":
            self._validate_mcp_server(name, spec, loc, eff_mode)
        elif kind == "WorkflowAccessPolicy":
            self._validate_workflow_access_policy(name, spec, loc, bucket)
        else:
            self.add("DCRD-099", "WARNING", f"{loc}:kind", f"Unrecognized Dapr kind `{kind}`", "May be a typo or unsupported CRD.", "Use Component, Configuration, Subscription, Resiliency, HTTPEndpoint, MCPServer, or WorkflowAccessPolicy.")

    def _is_localhost_component(self, metadata_items: List[Dict[str, Any]]) -> bool:
        local_tokens = (
            "localhost",
            "127.0.0.1",
            "host.docker.internal",
            "file:",
            "sqlite",
            "redis:6379",
            "postgres:5432",
            "host=postgres",
            "in-memory",
        )
        for item in metadata_items:
            if not isinstance(item, dict):
                continue
            val = str(item.get("value", "")).lower()
            if any(tok in val for tok in local_tokens):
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

            if _is_sensitive_field(raw_name, val) and val not in (None, "") and not secret_ref and not env_ref:
                val_str = str(val).strip()
                if TEMPLATE_VAR_RE.match(val_str):
                    continue
                severity = "SUGGESTION" if (eff_mode == "local" and is_local_host) else "CRITICAL"
                self.add(
                    "DSEC-001",
                    severity,
                    f"{loc}:{raw_name}",
                    f"Inline plaintext value on sensitive field `{raw_name}`"
                    + (" (local dev manifest)" if severity == "SUGGESTION" else ""),
                    "Plaintext secrets committed to source control leak credentials if reused outside local dev.",
                    "Use keyless cloud IAM, `secretKeyRef` (Kubernetes), or `envRef` (local `dapr run` only).",
                )
        return kv

    def _validate_component(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str, bucket: _ScopeBucket) -> None:
        comp_type = str(spec.get("type", ""))
        if not comp_type or "." not in comp_type:
            self.add("DCRD-010", "CRITICAL", f"{loc}:spec.type", f"Component `{name}` has missing or invalid `spec.type` (`{comp_type}`)", "Dapr requires `<category>.<provider>` (e.g. `state.postgresql`, `pubsub.redis`).", "Set a valid Dapr component type and `version: v1` (or `v2` for PostgreSQL).")

        metadata_items = spec.get("metadata") if isinstance(spec.get("metadata"), list) else []
        is_local = self._is_localhost_component(metadata_items)
        kv = self._check_name_value_pairs(metadata_items, f"{loc}:spec.metadata", eff_mode, is_local)

        if comp_type.startswith("pubsub."):
            bucket.pubsub_components.add(name)
            if (
                eff_mode in {"k8s", "aca"}
                and not is_local
                and comp_type == "pubsub.redis"
                and "maxlenapprox" not in kv
                and "streamttl" not in kv
            ):
                self.add("DPS-CFG-007", "SUGGESTION", f"{loc}:spec.metadata", f"`pubsub.redis` component `{name}` sets neither `maxLenApprox` nor `streamTTL`", "Unbounded Redis streams grow memory indefinitely if deployed to an active production environment.", "Add `maxLenApprox` (e.g. `\"50000\"`) or `streamTTL` (or pass `--exclude` if this manifest is not deployed).")

        if str(kv.get("actorstatestore", "")).lower() == "true":
            bucket.actor_state_stores.append((name, f"{loc}:spec.metadata.actorStateStore"))
            if comp_type in NON_ACTOR_STATE_STORES:
                self.add(
                    "DCRD-020",
                    "CRITICAL",
                    f"{loc}:spec.metadata.actorStateStore",
                    f"State store `{name}` (`{comp_type}`) sets `actorStateStore: \"true\"` on a non-transactional backend",
                    f"`{comp_type}` does not implement Dapr's `TransactionalStateStore` interface required by Actors and Durable Workflows; `daprd` refuses to register it as the actor/workflow state store.",
                    "Use a transactional state store (`state.postgresql` v2, `state.redis`, `state.azure.cosmosdb`, `state.aws.dynamodb`, `state.cockroachdb`, or `state.mongodb`) for `actorStateStore: \"true\"`.",
                )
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

    def _validate_configuration(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str, bucket: _ScopeBucket) -> None:
        bucket.has_configuration = True
        for feat in spec.get("features") or []:
            if isinstance(feat, dict) and feat.get("name") == "WorkflowHistorySigning" and feat.get("enabled") is True:
                bucket.workflow_history_signing_enabled = True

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

        mtls = spec.get("mtls")
        if eff_mode == "k8s" and isinstance(mtls, dict):
            if mtls.get("enabled") is False:
                self.add(
                    "DSEC-002",
                    "CRITICAL",
                    f"{loc}:spec.mtls.enabled",
                    f"Configuration `{name}` explicitly disables mTLS (`enabled: false`)",
                    "Disables SPIFFE workload certificates and sidecar-to-sidecar encryption across the cluster.",
                    "Omit `spec.mtls` on app-level `Configuration` CRDs (mTLS is enabled cluster-wide by `daprsystem`).",
                )
            elif name != "daprsystem" and ("controlPlaneTrustDomain" not in mtls or "sentryAddress" not in mtls):
                self.add(
                    "DCRD-015",
                    "CRITICAL",
                    f"{loc}:spec.mtls",
                    f"Kubernetes Configuration `{name}` sets `spec.mtls` without required `controlPlaneTrustDomain` and `sentryAddress`",
                    "In Dapr's `configuration.yaml` CRD OpenAPI schema, `enabled`, `controlPlaneTrustDomain`, and `sentryAddress` are all `required` whenever `spec.mtls` is present (`kubectl apply` rejects partial blocks).",
                    "Omit `spec.mtls` on app-level `Configuration` CRDs (cluster-wide `daprsystem` manages mTLS and defaults `enabled: true`), or specify all three required fields.",
                )

        acl = spec.get("accessControl")
        if isinstance(acl, dict):
            for idx, pol in enumerate(acl.get("policies") or []):
                if not isinstance(pol, dict):
                    continue
                missing_acl = [f for f in ("appId", "trustDomain", "namespace") if not pol.get(f)]
                if missing_acl:
                    self.add(
                        "DCRD-016",
                        "CRITICAL",
                        f"{loc}:spec.accessControl.policies[{idx}]",
                        f"`accessControl.policies[{idx}]` in Configuration `{name}` omits `{', '.join(missing_acl)}`",
                        "`ParseAccessControlSpec` in `daprd` (`pkg/acl/acl.go`) rejects policies missing `appId`, `trustDomain`, or `namespace` (policies do NOT inherit top-level `trustDomain`), crashing sidecar startup!",
                        "Explicitly set `appId`, `trustDomain` (e.g. `\"public\"`), and `namespace` on every policy entry.",
                    )

        api_spec = spec.get("api")
        if isinstance(api_spec, dict):
            for list_key in ("allowed", "denied"):
                for idx, rule in enumerate(api_spec.get(list_key) or []):
                    if isinstance(rule, dict) and str(rule.get("protocol", "")).lower() not in {"http", "grpc"}:
                        self.add(
                            "DCRD-017",
                            "WARNING",
                            f"{loc}:spec.api.{list_key}[{idx}]",
                            f"`spec.api.{list_key}[{idx}]` in Configuration `{name}` omits valid `protocol` (`http` or `grpc`)",
                            "Without `protocol: http` or `protocol: grpc`, `GetRulesByProtocol` matches neither HTTP nor gRPC endpoints.",
                            "Add `protocol: http` or `protocol: grpc` to every API allow/deny entry.",
                        )

        tracing = spec.get("tracing")
        if isinstance(tracing, dict):
            if str(tracing.get("samplingRate", "")) == "0":
                self.add("DAG-OBS-002", "WARNING", f"{loc}:spec.tracing.samplingRate", f"Configuration `{name}` sets `samplingRate: \"0\"`", "All distributed traces are dropped.", "Use `\"1\"` in dev or `\"0.05\"`-`\"0.1\"` in production.")
            otel = tracing.get("otel")
            if isinstance(otel, dict) and isinstance(otel.get("headers"), list):
                ep = str(otel.get("endpointAddress", "")).lower()
                self._check_name_value_pairs(otel.get("headers"), f"{loc}:spec.tracing.otel.headers", eff_mode, "localhost" in ep or "127.0.0.1" in ep)

        wf = spec.get("workflow")
        if isinstance(wf, dict):
            if "activityDispatchMode" in wf:
                has_act_cap = bool(wf.get("maxConcurrentActivityInvocations"))
                self.add(
                    "DCRD-012",
                    "CRITICAL" if (wf.get("activityDispatchMode") == "pull" and not has_act_cap) else "WARNING",
                    f"{loc}:spec.workflow.activityDispatchMode",
                    f"Configuration `{name}` uses obsolete `spec.workflow.activityDispatchMode`",
                    "Upstream `WorkflowSpec` (`pkg/apis/configuration/v1alpha1`) replaced `activityDispatchMode` with app-wide `spec.workflow.dispatchMode` (`hashed` | `pull`) and per-activity `spec.workflow.activityConcurrencyLimits[].dispatchMode`.",
                    "Use `spec.workflow.dispatchMode: pull` (with both `maxConcurrentWorkflowInvocations` and `maxConcurrentActivityInvocations` > 0) or `activityConcurrencyLimits[].dispatchMode: pull` (with `maxConcurrentActivityInvocations` > 0).",
                )
            if wf.get("dispatchMode") == "pull":
                wf_cap = wf.get("maxConcurrentWorkflowInvocations")
                act_cap = wf.get("maxConcurrentActivityInvocations")
                if not (isinstance(wf_cap, int) and wf_cap > 0 and isinstance(act_cap, int) and act_cap > 0):
                    self.add(
                        "DCRD-012",
                        "CRITICAL",
                        f"{loc}:spec.workflow.dispatchMode",
                        f"`spec.workflow.dispatchMode: pull` in Configuration `{name}` requires BOTH `maxConcurrentWorkflowInvocations > 0` and `maxConcurrentActivityInvocations > 0`",
                        "`validateWorkflowSpec()` in `daprd` rejects app-wide `dispatchMode: pull` unless both workflow and activity per-replica concurrency caps are positive integers.",
                        "Set both `maxConcurrentWorkflowInvocations` and `maxConcurrentActivityInvocations` to positive integers.",
                    )
            for idx, item in enumerate(wf.get("activityConcurrencyLimits") or []):
                if isinstance(item, dict) and item.get("dispatchMode") == "pull":
                    act_cap = wf.get("maxConcurrentActivityInvocations")
                    if not (isinstance(act_cap, int) and act_cap > 0):
                        self.add(
                            "DCRD-012",
                            "CRITICAL",
                            f"{loc}:spec.workflow.activityConcurrencyLimits[{idx}]",
                            f"Per-activity `dispatchMode: pull` in Configuration `{name}` requires `maxConcurrentActivityInvocations > 0`",
                            "`validateWorkflowSpec()` requires `maxConcurrentActivityInvocations > 0` whenever any activity uses pull dispatch.",
                            "Set `spec.workflow.maxConcurrentActivityInvocations` to a positive integer.",
                        )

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

    def _validate_subscription(self, name: str, api_version: str, spec: Dict[str, Any], loc: str, bucket: _ScopeBucket) -> None:
        if api_version == "dapr.io/v1alpha1":
            self.add("DPS-CFG-010", "SUGGESTION", f"{loc}:apiVersion", f"Subscription `{name}` uses deprecated `dapr.io/v1alpha1`", "`v1alpha1` lacks `routes.rules` CEL routing and `bulkSubscribe`.", "Upgrade to `apiVersion: dapr.io/v2alpha1` with `spec.routes.default`.")
        elif api_version == "dapr.io/v2alpha1" and "route" in spec and "routes" not in spec:
            self.add(
                "DPS-CFG-010",
                "CRITICAL",
                f"{loc}:spec.route",
                f"Subscription `{name}` (`dapr.io/v2alpha1`) uses legacy `spec.route` instead of `spec.routes.default`",
                "`dapr.io/v2alpha1` replaced singular `spec.route` with `spec.routes: { default: ... }`; Kubernetes strips `spec.route` on `v2alpha1`!",
                "Replace `spec.route: /path` with `spec.routes:\n    default: /path`.",
            )

        pubsub_name = str(spec.get("pubsubname", ""))
        if pubsub_name:
            bucket.all_subscriptions.append((name, pubsub_name, f"{loc}:spec.pubsubname"))
        dlq = spec.get("deadLetterTopic")
        if dlq and pubsub_name:
            bucket.dlq_subscriptions.append((name, pubsub_name, f"{loc}:spec.deadLetterTopic"))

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

    def _validate_resiliency(self, name: str, spec: Dict[str, Any], loc: str, bucket: _ScopeBucket) -> None:
        policies = spec.get("policies") if isinstance(spec.get("policies"), dict) else {}
        defined_timeouts = set((policies.get("timeouts") or {}).keys()) if isinstance(policies.get("timeouts"), dict) else set()
        defined_retries = (
            set((policies.get("retries") or {}).keys()) | BUILTIN_RESILIENCY_RETRIES
            if isinstance(policies.get("retries"), dict)
            else set(BUILTIN_RESILIENCY_RETRIES)
        )
        defined_cbs = set((policies.get("circuitBreakers") or {}).keys()) if isinstance(policies.get("circuitBreakers"), dict) else set()

        def _check_policy_refs(target_dict: Dict[str, Any], t_loc: str, is_component: bool = False) -> None:
            t_val = target_dict.get("timeout")
            r_val = target_dict.get("retry")
            cb_val = target_dict.get("circuitBreaker")
            if t_val and str(t_val) not in defined_timeouts:
                self.add("DCRD-018", "CRITICAL", f"{t_loc}.timeout", f"Resiliency `{name}` references undefined timeout `{t_val}`", "Target references a policy missing from `spec.policies.timeouts`.", f"Define `{t_val}` under `spec.policies.timeouts`.")
            if r_val and str(r_val) not in defined_retries:
                self.add("DCRD-018", "CRITICAL", f"{t_loc}.retry", f"Resiliency `{name}` references undefined retry `{r_val}`", "Target references a policy missing from `spec.policies.retries`.", f"Define `{r_val}` under `spec.policies.retries`.")
            if cb_val and str(cb_val) not in defined_cbs:
                extra = " (causes an unchecked nil-pointer panic in `daprd` `pkg/resiliency`!)" if is_component else ""
                self.add("DCRD-018", "CRITICAL", f"{t_loc}.circuitBreaker", f"Resiliency `{name}` references undefined circuitBreaker `{cb_val}`{extra}", "Target references a policy missing from `spec.policies.circuitBreakers`.", f"Define `{cb_val}` under `spec.policies.circuitBreakers`.")

        targets = spec.get("targets") if isinstance(spec.get("targets"), dict) else {}
        apps = targets.get("apps") if isinstance(targets.get("apps"), dict) else {}
        for app_name, app_cfg in apps.items():
            if isinstance(app_cfg, dict):
                _check_policy_refs(app_cfg, f"{loc}:spec.targets.apps.{app_name}")

        actors = targets.get("actors") if isinstance(targets.get("actors"), dict) else {}
        for actor_type, actor_cfg in actors.items():
            if isinstance(actor_cfg, dict):
                _check_policy_refs(actor_cfg, f"{loc}:spec.targets.actors.{actor_type}")
                if actor_cfg.get("circuitBreaker") and str(actor_cfg.get("circuitBreakerScope", "")) not in {"type", "id", "both"}:
                    self.add(
                        "DCRD-018",
                        "CRITICAL",
                        f"{loc}:spec.targets.actors.{actor_type}.circuitBreakerScope",
                        f"Resiliency `{name}` actor `{actor_type}` sets `circuitBreaker` without valid `circuitBreakerScope` (`type`, `id`, or `both`)",
                        "`DecodeConfiguration` in `daprd` rejects actor circuit breakers missing `circuitBreakerScope` and drops the entire `Resiliency` CRD.",
                        "Set `circuitBreakerScope: type` (or `id` / `both`).",
                    )

        comps = targets.get("components") if isinstance(targets.get("components"), dict) else {}
        for comp_name, comp_cfg in comps.items():
            if not isinstance(comp_cfg, dict):
                continue
            if any(k in comp_cfg for k in ("timeout", "retry", "circuitBreaker")):
                _check_policy_refs(comp_cfg, f"{loc}:spec.targets.components.{comp_name}", is_component=True)
            for dir_key in ("inbound", "outbound"):
                sub_cfg = comp_cfg.get(dir_key)
                if isinstance(sub_cfg, dict):
                    _check_policy_refs(sub_cfg, f"{loc}:spec.targets.components.{comp_name}.{dir_key}", is_component=True)
                    if dir_key == "inbound" and sub_cfg.get("retry"):
                        bucket.resiliency_inbound_retries.add(str(comp_name))

    def _validate_http_endpoint(self, name: str, spec: Dict[str, Any], loc: str, eff_mode: str) -> None:
        base_url = str(spec.get("baseUrl", ""))
        if not (base_url.startswith("http://") or base_url.startswith("https://")):
            self.add("DCRD-013", "CRITICAL", f"{loc}:spec.baseUrl", f"HTTPEndpoint `{name}` has invalid `baseUrl` (`{base_url}`)", "`baseUrl` is required and must start with `http://` or `https://`.", "Set a valid `http://` or `https://` URL.")
        is_local_ep = "localhost" in base_url or "127.0.0.1" in base_url
        headers = spec.get("headers") if isinstance(spec.get("headers"), list) else []
        self._check_name_value_pairs(headers, f"{loc}:spec.headers", eff_mode, is_local_ep)
        client_tls = spec.get("clientTLS")
        if isinstance(client_tls, dict):
            pk = client_tls.get("privateKey")
            if isinstance(pk, dict) and pk.get("value") and not pk.get("secretKeyRef") and not (eff_mode == "local" and is_local_ep):
                self.add(
                    "DSEC-001",
                    "CRITICAL",
                    f"{loc}:spec.clientTLS.privateKey.value",
                    f"Inline plaintext TLS private key on HTTPEndpoint `{name}`",
                    "Private keys committed to manifests expose mTLS credentials.",
                    "Reference `secretKeyRef` + root `auth.secretStore` instead of inline `value`.",
                )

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
        mw = spec.get("middleware")
        if isinstance(mw, dict):
            for idx, hook in enumerate(mw.get("beforeListTools") or []):
                if isinstance(hook, dict) and "mutate" in hook:
                    self.add(
                        "DCRD-004",
                        "CRITICAL",
                        f"{loc}:spec.middleware.beforeListTools[{idx}].mutate",
                        f"MCPServer `{name}` sets unsupported `mutate` on `beforeListTools`",
                        "Per `MCPMiddlewareHook` (`pkg/apis/mcpserver/v1alpha1`), `mutate` is supported on `beforeCallTool`, `afterCallTool`, and `afterListTools`, not `beforeListTools`.",
                        "Remove `mutate` from `beforeListTools` (or move mutation logic to `afterListTools`).",
                    )

    def _validate_workflow_access_policy(self, name: str, spec: Dict[str, Any], loc: str, bucket: _ScopeBucket) -> None:
        if "defaultAction" in spec:
            self.add(
                "DCRD-005",
                "CRITICAL",
                f"{loc}:spec.defaultAction",
                f"WorkflowAccessPolicy `{name}` defines invalid `spec.defaultAction`",
                "Upstream `WorkflowAccessPolicySpec` (`dapr/pkg/apis/workflowaccesspolicy/v1alpha1`) has only `rules`; presence of a policy denies unlisted callers automatically.",
                "Remove `spec.defaultAction`.",
            )
        valid_wf_ops = {"schedule", "get", "terminate", "raise", "pause", "resume", "purge", "*"}
        rules = spec.get("rules") or []
        for idx, rule in enumerate(rules):
            if not isinstance(rule, dict):
                continue
            if "appId" in rule or "appID" in rule or "namespace" in rule:
                self.add(
                    "DCRD-005",
                    "CRITICAL",
                    f"{loc}:spec.rules[{idx}]",
                    f"WorkflowAccessPolicy `{name}` rule #{idx + 1} sets caller fields directly on the rule instead of `callers: [{{ appID: ... }}]`",
                    "Upstream `WorkflowAccessRule` nests caller identities inside `callers: [{ appID: <id>, namespace: <ns>, trustDomain: <td > }]`.",
                    "Move caller identity into `callers:\n        - appID: <caller-app-id>`.",
                )
            for c_idx, caller in enumerate(rule.get("callers") or []):
                if isinstance(caller, dict) and "appId" in caller and "appID" not in caller:
                    self.add(
                        "DCRD-005",
                        "CRITICAL",
                        f"{loc}:spec.rules[{idx}].callers[{c_idx}].appId",
                        f"WorkflowAccessPolicy `{name}` caller uses `appId` instead of `appID`",
                        "The `WorkflowAccessPolicy` OpenAPI schema requires capital `ID` (`appID`), unlike `Configuration.accessControl`.",
                        "Rename `appId` to `appID`.",
                    )
            wfs = rule.get("workflows") or []
            acts = rule.get("activities") or []
            if not wfs and not acts:
                self.add("DCRD-005", "CRITICAL", f"{loc}:spec.rules[{idx}]", f"WorkflowAccessPolicy `{name}` rule #{idx + 1} has neither `workflows` nor `activities`", "Violates CRD XValidation requiring at least one workflow or activity rule.", "Specify `workflows` and/or `activities`.")
            for wf_rule in wfs:
                if not isinstance(wf_rule, dict):
                    continue
                ops = wf_rule.get("operations") or []
                bad_ops = [str(o) for o in ops if str(o) not in valid_wf_ops]
                if bad_ops:
                    self.add(
                        "DCRD-005",
                        "CRITICAL",
                        f"{loc}:spec.rules[{idx}].workflows.operations",
                        f"WorkflowAccessPolicy `{name}` uses unsupported workflow operation(s) `{bad_ops}`",
                        f"Allowed workflow operations are `{sorted(valid_wf_ops)}` (note: use `\"raise\"`, not `\"raiseEvent\"`).",
                        "Replace invalid operation names (e.g. change `\"raiseEvent\"` to `\"raise\"`).",
                    )
                if wf_rule.get("requires"):
                    bucket.wap_requires_locs.append((name, f"{loc}:spec.rules[{idx}].workflows"))
                    if ops != ["schedule"]:
                        self.add(
                            "DCRD-005",
                            "CRITICAL",
                            f"{loc}:spec.rules[{idx}].workflows",
                            f"WorkflowAccessPolicy `{name}` attaches `requires` to operations `{ops}`",
                            "Violates CRD XValidation: `requires` inspects propagated history and is only valid when `operations` is `[\"schedule\"]`.",
                            "Split non-`schedule` operations (`get`, `terminate`, `raise`, etc.) into a separate rule without `requires`.",
                        )
                    for req in wf_rule.get("requires") or []:
                        if isinstance(req, dict):
                            if req.get("eventType") not in {"activity.completed", "workflow.completed"}:
                                self.add(
                                    "DCRD-005",
                                    "CRITICAL",
                                    f"{loc}:spec.rules[{idx}].workflows.requires",
                                    f"WorkflowAccessPolicy `{name}` `requires` entry has missing or invalid `eventType` (`{req.get('eventType')}`)",
                                    "Upstream `WorkflowProvenanceRequirement` requires `eventType: activity.completed` or `workflow.completed` (not `type:`).",
                                    "Set `eventType: activity.completed` (or `workflow.completed`) and `appID: <target-app>`.",
                                )
                            if "appId" in req and "appID" not in req:
                                self.add(
                                    "DCRD-005",
                                    "CRITICAL",
                                    f"{loc}:spec.rules[{idx}].workflows.requires.appId",
                                    f"WorkflowAccessPolicy `{name}` `requires` entry uses `appId` instead of `appID`",
                                    "OpenAPI schema requires capital `appID` on `requires[]` entries.",
                                    "Rename `appId` to `appID`.",
                                )
            for act_rule in acts:
                if isinstance(act_rule, dict):
                    if "operations" in act_rule:
                        self.add(
                            "DCRD-005",
                            "CRITICAL",
                            f"{loc}:spec.rules[{idx}].activities.operations",
                            f"WorkflowAccessPolicy `{name}` sets unsupported `operations` on an `activities[]` entry",
                            "`ActivityAccessTarget` only supports `name` and optional `requires` (no `operations` field).",
                            "Remove `operations` from `activities[]` entries.",
                        )
                    if act_rule.get("requires"):
                        bucket.wap_requires_locs.append((name, f"{loc}:spec.rules[{idx}].activities"))

    def _validate_k8s_workload(self, doc: Dict[str, Any], kind: str, loc: str, skey: str) -> None:
        bucket = self._bucket(skey)
        spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
        if kind == "Pod":
            t_meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
        else:
            ctrl_meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
            ctrl_ann = ctrl_meta.get("annotations") if isinstance(ctrl_meta.get("annotations"), dict) else {}
            if kind == "CronJob":
                template = ((spec.get("jobTemplate") or {}).get("spec") or {}).get("template") or {}
            else:
                template = spec.get("template") or {}
            t_meta = template.get("metadata") if isinstance(template.get("metadata"), dict) else {}
            pod_ann_preview = t_meta.get("annotations") if isinstance(t_meta.get("annotations"), dict) else {}
            if str(ctrl_ann.get("dapr.io/enabled", "false")).lower() == "true" and str(pod_ann_preview.get("dapr.io/enabled", "false")).lower() != "true":
                self.add(
                    "DK8S-010",
                    "CRITICAL",
                    f"{loc}:metadata.annotations.dapr.io/enabled",
                    f"`dapr.io/enabled: \"true\"` placed on {kind} `metadata.annotations` instead of Pod template `spec.template.metadata.annotations`",
                    "`dapr-sidecar-injector` mutates `Pod` objects only; annotations on outer Deployment/StatefulSet/Job metadata are never copied to Pods, so `daprd` is never injected!",
                    "Move all `dapr.io/*` annotations under `spec.template.metadata.annotations` (or `spec.jobTemplate.spec.template.metadata.annotations` on `CronJob`).",
                )
                return
        annotations = t_meta.get("annotations") if isinstance(t_meta.get("annotations"), dict) else {}

        if str(annotations.get("dapr.io/enabled", "false")).lower() != "true":
            return

        # 1. Flag unknown/misplaced `dapr.io/*` pod annotations (`DK8S-010`)
        for ann_key in annotations:
            if ann_key.startswith("dapr.io/") and ann_key not in CANONICAL_POD_ANNOTATIONS:
                hint = (
                    "`dapr.io/component-container` belongs on `kind: Component` metadata, not a Pod."
                    if ann_key == "dapr.io/component-container"
                    else (
                        "No `dapr.io/grpc-max-request-size` annotation exists; use `dapr.io/max-body-size` on the Pod plus SDK gRPC message limits in app code."
                        if ann_key == "dapr.io/grpc-max-request-size"
                        else "Check `pkg/injector/annotations` for the exact `dapr.io/*` annotation name."
                    )
                )
                self.add(
                    "DK8S-010",
                    "WARNING",
                    f"{loc}:annotations.{ann_key}",
                    f"Unrecognized Dapr pod annotation `{ann_key}` (ignored by `dapr-sidecar-injector`)",
                    "`dapr-sidecar-injector` silently ignores unknown `dapr.io/*` pod annotations.",
                    hint,
                )

        # 2. Strict `dapr.io/app-id` validation (`DK8S-001` - max 58 chars RFC 1123)
        app_id = str(annotations.get("dapr.io/app-id", "")).strip()
        if not app_id:
            self.add("DK8S-001", "CRITICAL", f"{loc}:annotations", f"Dapr-enabled {kind} is missing `dapr.io/app-id`", "Every Dapr workload needs a stable, explicit `dapr.io/app-id`.", "Add `dapr.io/app-id: \"<service-name>\"`.")
        else:
            bucket.declared_app_ids.add(app_id)
            if "{{" not in app_id:
                if not APP_ID_RE.match(app_id) or len(app_id) > 58:
                    self.add(
                        "DK8S-001",
                        "CRITICAL",
                        f"{loc}:annotations.dapr.io/app-id",
                        f"Invalid `dapr.io/app-id` `{app_id}` (must be lowercase RFC 1123 label <= 58 chars)",
                        "`dapr-sidecar-injector` (`pkg/validation`) rejects non-RFC1123 IDs or `len(app-id) > 58` (`<app-id>-dapr` Service label must fit within 63 chars).",
                        "Use lowercase letters, digits, and hyphens with length <= 58 characters.",
                    )

        # 3. `app-port` & port collision checks (`DK8S-002`)
        grpc_port_val = 50001
        if annotations.get("dapr.io/grpc-port") not in (None, ""):
            try:
                grpc_port_val = int(str(annotations.get("dapr.io/grpc-port")))
            except ValueError:
                self.add("DK8S-011", "CRITICAL", f"{loc}:annotations.dapr.io/grpc-port", f"Invalid `dapr.io/grpc-port` `{annotations.get('dapr.io/grpc-port')}`", "Must be a valid integer port.", "Use a valid integer port (default `50001`).")

        internal_grpc_val = 50002
        if annotations.get("dapr.io/internal-grpc-port") not in (None, ""):
            try:
                internal_grpc_val = int(str(annotations.get("dapr.io/internal-grpc-port")))
            except ValueError:
                pass
        metrics_port_val = 9090
        if annotations.get("dapr.io/metrics-port") not in (None, ""):
            try:
                metrics_port_val = int(str(annotations.get("dapr.io/metrics-port")))
            except ValueError:
                pass

        app_port = annotations.get("dapr.io/app-port")
        if app_port is not None and str(app_port) != "" and "{{" not in str(app_port):
            try:
                p = int(str(app_port))
                if not (1 <= p <= 65535):
                    raise ValueError
                if p in {3500, grpc_port_val, internal_grpc_val, metrics_port_val}:
                    self.add(
                        "DK8S-002",
                        "CRITICAL",
                        f"{loc}:annotations.dapr.io/app-port",
                        f"`dapr.io/app-port` (`{p}`) collides with `daprd` sidecar port (`3500` HTTP / `{grpc_port_val}` gRPC / `{internal_grpc_val}` internal gRPC / `{metrics_port_val}` metrics)",
                        "`daprd` refuses to start when `app-port` collides with any sidecar listener port.",
                        "Use a distinct application port (e.g. `8080` or `8000`).",
                    )
            except ValueError:
                self.add("DK8S-002", "CRITICAL", f"{loc}:annotations.dapr.io/app-port", f"Invalid `dapr.io/app-port` `{app_port}`", "Port must be an integer in 1..65535.", "Set a valid numeric container port.")
        elif app_port is None or str(app_port) == "":
            self.add("DK8S-002", "SUGGESTION", f"{loc}:annotations", f"Dapr-enabled {kind} `{app_id or '<unnamed>'}` omits `dapr.io/app-port`", "Valid for outbound-only or streaming subscribers, but required if `daprd` delivers HTTP/gRPC callbacks (Service Invocation, Pub/Sub, Jobs, Actors).", "Confirm no inbound Dapr callbacks are used, or add `dapr.io/app-port`.")

        # 4. Type/unit & enum startup traps (`DK8S-011`)
        for int_ann in INT_ONLY_POD_ANNOTATIONS:
            raw_v = annotations.get(int_ann)
            if raw_v not in (None, "") and "{{" not in str(raw_v):
                try:
                    int(str(raw_v).strip())
                except ValueError:
                    self.add(
                        "DK8S-011",
                        "WARNING",
                        f"{loc}:annotations.{int_ann}",
                        f"`{int_ann}: \"{raw_v}\"` includes a non-integer unit suffix and is silently ignored!",
                        "`dapr-sidecar-injector` parses this annotation with `strconv.ParseInt` and drops values like `\"10s\"` or `\"500ms\"`.",
                        f"Set `{int_ann}` to a bare integer string without units.",
                    )

        for dur_ann in DURATION_POD_ANNOTATIONS:
            raw_v = annotations.get(dur_ann)
            if raw_v not in (None, "") and "{{" not in str(raw_v):
                s_v = str(raw_v).strip()
                if s_v != "0" and not GO_DURATION_RE.match(s_v):
                    self.add(
                        "DK8S-011",
                        "CRITICAL",
                        f"{loc}:annotations.{dur_ann}",
                        f"`{dur_ann}: \"{raw_v}\"` is not a valid Go duration string",
                        "`daprd` parses this flag with `time.ParseDuration` and fails startup on bare integers without units.",
                        f"Include an explicit duration unit (`ms`, `s`, `m`), e.g. `\"20s\"`.",
                    )

        if annotations.get("dapr.io/app-health-probe-interval") and annotations.get("dapr.io/app-health-probe-timeout"):
            try:
                iv_s = int(str(annotations["dapr.io/app-health-probe-interval"]).strip())
                to_ms = int(str(annotations["dapr.io/app-health-probe-timeout"]).strip())
                if to_ms > iv_s * 1000:
                    self.add(
                        "DK8S-011",
                        "CRITICAL",
                        f"{loc}:annotations.dapr.io/app-health-probe-timeout",
                        f"`app-health-probe-timeout` (`{to_ms}` ms) exceeds `app-health-probe-interval` (`{iv_s}` s = `{iv_s * 1000}` ms)",
                        "`daprd` (`pkg/runtime/config.go`) refuses to start when probe timeout exceeds probe interval.",
                        "Keep `app-health-probe-timeout` (milliseconds) <= `app-health-probe-interval` (seconds) * 1000.",
                    )
            except ValueError:
                pass

        for res_ann in SIDECAR_RESOURCE_ANNOTATIONS:
            if res_ann in annotations and not _is_valid_k8s_quantity(annotations[res_ann], is_memory="memory" in res_ann):
                self.add(
                    "DK8S-011",
                    "CRITICAL",
                    f"{loc}:annotations.{res_ann}",
                    f"Invalid Kubernetes quantity `{annotations[res_ann]}` on `{res_ann}`",
                    "In `dapr-sidecar-injector` (`getResourceRequirements`), if ANY of the 4 sidecar resource annotations fails `ParseQuantity`, ALL FOUR sidecar resource requests/limits are discarded!",
                    "Use a valid Kubernetes quantity (e.g. `\"100m\"` for CPU, `\"256Mi\"` for memory).",
                )

        if "dapr.io/app-protocol" in annotations:
            proto = str(annotations["dapr.io/app-protocol"]).strip().lower()
            if proto and "{{" not in proto and proto not in {"http", "https", "grpc", "grpcs", "h2c"}:
                self.add("DK8S-011", "CRITICAL", f"{loc}:annotations.dapr.io/app-protocol", f"Invalid `dapr.io/app-protocol` `{proto}`", "`daprd` supports only `http`, `https`, `grpc`, `grpcs`, or `h2c`.", "Set a supported `dapr.io/app-protocol`.")

        if "dapr.io/workload-key-algorithm" in annotations:
            algo = str(annotations["dapr.io/workload-key-algorithm"]).strip().lower()
            if algo and "{{" not in algo and algo not in {"ed25519", "ecdsa"}:
                self.add("DK8S-011", "CRITICAL", f"{loc}:annotations.dapr.io/workload-key-algorithm", f"Invalid `dapr.io/workload-key-algorithm` `{algo}`", "`daprd` crashes unless algorithm is `ed25519` (default) or `ecdsa` (required for AWS IAM Roles Anywhere).", "Use `\"ed25519\"` or `\"ecdsa\"`.")

        if "dapr.io/disable-init-endpoints" in annotations:
            raw_ep = str(annotations["dapr.io/disable-init-endpoints"]).strip()
            if raw_ep and "{{" not in raw_ep:
                bad_eps = [e.strip() for e in raw_ep.split(",") if e.strip() and e.strip() not in {"subscribe", "config"}]
                if bad_eps:
                    self.add("DK8S-011", "CRITICAL", f"{loc}:annotations.dapr.io/disable-init-endpoints", f"Invalid `dapr.io/disable-init-endpoints` value(s): `{', '.join(bad_eps)}`", "`daprd` crashes on any value other than `subscribe` and `config`.", "Only pass `\"subscribe\"`, `\"config\"`, or `\"subscribe,config\"`.")

        # 5. Sidecar resource requests & limits (`DK8S-003`)
        missing_req = [a for a in SIDECAR_REQUEST_ANNOTATIONS if a not in annotations]
        if missing_req:
            self.add(
                "DK8S-003",
                "WARNING",
                f"{loc}:annotations",
                f"Missing sidecar resource request annotations: {', '.join(missing_req)}",
                "With no memory or CPU request in a Burstable pod, `daprd` gets the highest OOM score and minimum CPU share under node pressure (and GKE Autopilot rejects unbounded sidecars). Do NOT copy arbitrary tight memory limits (like `256Mi`) onto large-body workloads without measuring working set first.",
                "Measure real sidecar usage (`kubectl top pod --containers`), set `dapr.io/sidecar-cpu-request` + `sidecar-memory-request` from measured working set, and if setting `sidecar-memory-limit`, size it to `measured working set + >=3x-4x max-body-size` (omit `sidecar-cpu-limit` unless required by cluster policy to avoid CFS gRPC throttling).",
            )
        elif "dapr.io/sidecar-memory-limit" not in annotations:
            self.add(
                "DK8S-003",
                "SUGGESTION",
                f"{loc}:annotations",
                f"Workload `{app_id or '<unnamed>'}` sets sidecar requests without `dapr.io/sidecar-memory-limit`",
                "Requests protect OOM priority; if your cluster enforces memory limits, size `sidecar-memory-limit` from measured working set plus payload buffering headroom.",
                "If adding `dapr.io/sidecar-memory-limit`, set it to `measured working set + >=3x-4x max-body-size` (never a blind `128Mi`/`256Mi` cap).",
            )

        # 6. Deprecated pod annotations (`DK8S-008`)
        deprecated_map = (
            ("dapr.io/http-max-request-size", "Use `dapr.io/max-body-size: \"<N>Mi\"` (covers HTTP, gRPC, Actors, Pluggable Components, and Workflows; also raise SDK gRPC message limits if >4Mi)."),
            ("dapr.io/http-read-buffer-size", "Use `dapr.io/read-buffer-size: \"<N>Ki\"`."),
            ("dapr.io/app-ssl", "Use `dapr.io/app-protocol: \"https\"` or `\"grpcs\"`."),
            ("dapr.io/sentry-request-jwt-audiences", "Remove it; Dapr components now mint JWT SVIDs per audience on demand."),
        )
        for dep_ann, dep_fix in deprecated_map:
            if dep_ann in annotations:
                self.add(
                    "DK8S-008",
                    "SUGGESTION",
                    f"{loc}:annotations.{dep_ann}",
                    f"Deprecated pod annotation `{dep_ann}` used",
                    f"`{dep_ann}` is marked deprecated in upstream `daprd` / `dapr-sidecar-injector`.",
                    dep_fix,
                )

        # 7. Sidecar memory limit vs max-body-size + baseline working set (`DK8S-007`)
        mem_limit_raw = annotations.get("dapr.io/sidecar-memory-limit")
        mem_limit_bytes = _parse_bytes(mem_limit_raw)
        body_candidates = [
            _parse_bytes(annotations.get("dapr.io/max-body-size")),
            _parse_bytes(annotations.get("dapr.io/http-max-request-size"), default_unit_mib=True),
        ]
        max_body_bytes = max((b for b in body_candidates if b is not None), default=None)
        baseline_bytes = 128 * (1024**2)
        if mem_limit_bytes is not None and max_body_bytes is not None:
            min_safe_bytes = (4 * max_body_bytes) + baseline_bytes
            if mem_limit_bytes < min_safe_bytes:
                min_rec_mib = max(256, int(min_safe_bytes / (1024**2)))
                sev = "CRITICAL" if mem_limit_bytes <= (2 * max_body_bytes + baseline_bytes) else "WARNING"
                self.add(
                    "DK8S-007",
                    sev,
                    f"{loc}:annotations.dapr.io/sidecar-memory-limit",
                    f"`dapr.io/sidecar-memory-limit` (`{mem_limit_raw}`) is undersized for `{int(max_body_bytes / (1024**2))}Mi` max body size plus `daprd` working set",
                    "`daprd` holds its Go runtime/actor/workflow working set PLUS inbound/outbound payload buffers and JSON/protobuf marshal copies (so e.g. a `256Mi` limit with `64Mi` payloads OOMKills `daprd` under real load).",
                    f"Measure production working set (`kubectl top pod --containers`) and set `dapr.io/sidecar-memory-limit` to `measured working set + >=3x-4x max-body-size` (at least `{min_rec_mib}Mi`, e.g. `>=512Mi` for `64Mi` bodies).",
                )

        # 8. Graceful shutdown & batch Job native sidecar (`DK8S-004`, `DK8S-012`)
        if kind == "Deployment" and "dapr.io/block-shutdown-duration" not in annotations and "dapr.io/graceful-shutdown-seconds" not in annotations:
            self.add("DK8S-004", "SUGGESTION", f"{loc}:annotations", f"Deployment `{app_id or '<unnamed>'}` omits `dapr.io/block-shutdown-duration`", "Rolling restarts can drop in-flight pub/sub or workflow callbacks.", "Add `dapr.io/block-shutdown-duration: \"20s\"` and `dapr.io/graceful-shutdown-seconds: \"10\"` (note: bare integer for `graceful-shutdown-seconds`, duration string for `block-shutdown-duration`).")
        if kind in {"Job", "CronJob"} and str(annotations.get("dapr.io/enable-native-sidecar", "false")).lower() != "true":
            self.add(
                "DK8S-012",
                "SUGGESTION",
                f"{loc}:annotations",
                f"{kind} `{app_id or '<unnamed>'}` omits `dapr.io/enable-native-sidecar: \"true\"`",
                "Classic sidecar containers keep `Job` pods `Running` indefinitely after batch completion unless the app calls `POST /v1.0/shutdown`.",
                "On Dapr 1.18+ / Kubernetes 1.29+, add `dapr.io/enable-native-sidecar: \"true\"` so `daprd` injects as a KEP-753 native `initContainer` (`restartPolicy: Always`) and terminates automatically.",
            )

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
            if "." in app_id:
                self.add(
                    "DK8S-001",
                    "CRITICAL",
                    f"{loc}:apps[{idx}].appID",
                    f"`dapr.yaml` `appID` `{app_id}` contains `.` (rejected by `ValidateSelfHostedAppID`)",
                    "`daprd` rejects self-hosted `appID` values containing dots.",
                    "Replace `.` with `-` in `appID`.",
                )
            res_path = app.get("resourcesPath") or common.get("resourcesPath")
            if isinstance(res_path, str):
                resolved = (base_dir / res_path).resolve()
                if not resolved.exists():
                    self.add("DCRD-014", "WARNING", f"{loc}:resourcesPath", f"`resourcesPath` `{res_path}` does not exist on disk", "`dapr run -f .` will fail or load zero components.", f"Create `{res_path}` or fix the relative path.")
                elif app_id:
                    self._bucket(f"local:{resolved}").declared_app_ids.add(app_id)

            for dim in seen:
                val = app.get(dim)
                if val is None or val == "":
                    continue
                sval = str(val)
                if sval in seen[dim]:
                    self.add("DAG-ORCH-007", "CRITICAL", f"{loc}:apps[{idx}].{dim}", f"Duplicate `{dim}: {sval}` across apps in `dapr.yaml`", "Port or `appID` collisions prevent sidecars from starting.", f"Assign a unique `{dim}` to each app.")
                seen[dim].add(sval)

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
        for _scope_key, bucket in self._buckets.items():
            if len(bucket.actor_state_stores) > 1:
                names = ", ".join(f"{n} ({l})" for n, l in bucket.actor_state_stores)
                self.add(
                    "DAG-MEM-009",
                    "CRITICAL",
                    bucket.actor_state_stores[1][1],
                    f"Multiple state components in the same scope set `actorStateStore: \"true\"`: {names}",
                    "Dapr permits at most ONE default actor state store per application scope; multiple actor stores fail sidecar startup.",
                    "Keep `actorStateStore: \"true\"` on a single state store per environment/namespace.",
                )

            for sub_name, pubsub_name, loc in bucket.all_subscriptions:
                if bucket.pubsub_components and pubsub_name not in bucket.pubsub_components:
                    self.add("DPS-CFG-011", "CRITICAL", loc, f"Subscription `{sub_name}` targets `pubsubname: {pubsub_name}`, which matches no loaded `pubsub.*` Component in scope", "Subscription loads for no broker and delivers zero messages.", f"Align `pubsubname` with one of: {', '.join(sorted(bucket.pubsub_components))}.")

            for sub_name, pubsub_name, loc in bucket.dlq_subscriptions:
                if pubsub_name not in bucket.resiliency_inbound_retries:
                    self.add("DPS-CFG-003", "WARNING", loc, f"Subscription `{sub_name}` sets `deadLetterTopic` on `{pubsub_name}` with no inbound `Resiliency` retry policy in scope", "A single transient error will dead-letter messages immediately without retrying.", f"Add a `kind: Resiliency` policy targeting `components.{pubsub_name}.inbound.retry`.")

            if bucket.wap_requires_locs and bucket.has_configuration and not bucket.workflow_history_signing_enabled:
                wap_name, wap_loc = bucket.wap_requires_locs[0]
                self.add(
                    "DCRD-019",
                    "WARNING",
                    wap_loc,
                    f"WorkflowAccessPolicy `{wap_name}` uses `requires:` while no `Configuration` in scope enables `WorkflowHistorySigning`",
                    "`WorkflowHistorySigning` is disabled by default (`pkg/acl/workflow/policy.go`); when disabled, `Evaluate()` fails closed and denies 100% of `requires:` rules.",
                    "Enable `features: [{ name: WorkflowHistorySigning, enabled: true }]` in your `Configuration` CRD (requires mTLS).",
                )

            if bucket.declared_app_ids:
                for kind, name, scopes, loc in bucket.scoped_resources:
                    if not any(s in bucket.declared_app_ids for s in scopes):
                        self.add(
                            "DK8S-005",
                            "WARNING",
                            loc,
                            f"{kind} `{name}` `scopes` ({scopes}) match none of the declared workload `appID`s ({sorted(bucket.declared_app_ids)}) in scanned files",
                            "If no workload with that `appID` is deployed into this namespace, the resource will not load for any service.",
                            "Verify the target `appID` is deployed in another repo/manifest, or update root `scopes:` to match `dapr.io/app-id` / `dapr.yaml` `appID`.",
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
            print(f"- [{f.code}] `{f.location}` - {f.message}")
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
  workflow:
    dispatchMode: pull
    maxConcurrentWorkflowInvocations: 20
    maxConcurrentActivityInvocations: 50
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
        dapr.io/max-body-size: "64Mi"
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "256Mi"
        dapr.io/sidecar-cpu-limit: "1000m"
        dapr.io/sidecar-memory-limit: "512Mi"
        dapr.io/block-shutdown-duration: "20s"
        dapr.io/graceful-shutdown-seconds: "10"
""",
            encoding="utf-8",
        )
        v_good = DaprProjectValidator(mode="k8s")
        assert v_good.validate_paths([tmp_path / "good.yaml"]), f"Expected good.yaml to pass, got: {v_good.findings}"
        assert len(v_good.findings) == 0, f"Expected 0 findings on good.yaml, got: {v_good.findings}"

        # 2. Separate local folders with `secretsFile` + `actorStateStore` must NOT false-positive
        dir_a = tmp_path / "local"
        dir_b = tmp_path / "infra_dev"
        dir_a.mkdir()
        dir_b.mkdir()
        (dir_a / "secretstore.yaml").write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: secretstore
spec:
  type: secretstores.local.file
  version: v1
  metadata:
    - name: secretsFile
      value: ./secrets.json
    - name: nestedSeparator
      value: ":"
""",
            encoding="utf-8",
        )
        for idx, folder in enumerate((dir_a, dir_b)):
            (folder / "statestore.yaml").write_text(
                f"""
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore-{idx}
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: localhost:6379
    - name: actorStateStore
      value: "true"
""",
                encoding="utf-8",
            )
        v_multi = DaprProjectValidator(mode="auto")
        assert v_multi.validate_paths([dir_a, dir_b]), f"Expected multi-folder scan to pass, got {v_multi.findings}"
        assert len(v_multi.findings) == 0, f"Expected 0 findings across separate local folders, got {v_multi.findings}"

        # 2b. Helm chart with dead `values.yaml` Dapr block + undersized 256Mi limit vs umbrella subchart exemption
        app_chart = tmp_path / "app-chart"
        (app_chart / "templates").mkdir(parents=True)
        (app_chart / "Chart.yaml").write_text("apiVersion: v2\nname: my-service\nversion: 0.1.0\n", encoding="utf-8")
        (app_chart / "values.yaml").write_text(
            """
dapr:
  enabled: true
  appId: my-service
  maxBodySize: 64Mi
  memoryLimit: 256Mi
""",
            encoding="utf-8",
        )
        (app_chart / "templates" / "deployment.yaml").write_text(
            """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: my-service
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: {{ .Values.dapr.enabled | quote }}
        dapr.io/app-id: {{ .Values.dapr.appId | quote }}
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "256Mi"
""",
            encoding="utf-8",
        )
        v_helm = DaprProjectValidator(mode="k8s")
        v_helm.validate_paths([app_chart])
        helm_codes = {f.code for f in v_helm.findings}
        assert "DHELM-001" in helm_codes and "DK8S-007" in helm_codes, f"Expected DHELM-001 and DK8S-007 on app-chart, got {v_helm.findings}"

        # Umbrella chart with `dapr` dependency in Chart.yaml must NOT false-positive on DHELM-001
        umbrella = tmp_path / "umbrella-chart"
        (umbrella / "templates").mkdir(parents=True)
        (umbrella / "Chart.yaml").write_text(
            "apiVersion: v2\nname: platform\nversion: 0.1.0\ndependencies:\n  - name: dapr\n    version: 1.19.0\n",
            encoding="utf-8",
        )
        (umbrella / "values.yaml").write_text("dapr:\n  global:\n    ha:\n      enabled: true\n", encoding="utf-8")
        (umbrella / "templates" / "notes.yaml").write_text("# empty\n", encoding="utf-8")
        v_umb = DaprProjectValidator(mode="k8s")
        assert v_umb.validate_paths([umbrella]) and len(v_umb.findings) == 0, f"Umbrella chart false positive: {v_umb.findings}"

        # 3. Broken manifest testing CRD OpenAPI/runtime panics, annotation units, and memory sizing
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
    enabled: true
  accessControl:
    trustDomain: "public"
    policies:
      - appId: caller-app
        defaultAction: allow
  workflow:
    dispatchMode: pull
    maxConcurrentActivityInvocations: 20
---
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: bad-res
  namespace: orders
spec:
  policies: {}
  targets:
    components:
      pubsub:
        outbound:
          circuitBreaker: missingCB
scopes:
  - orders-api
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
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: firestore-wf
  namespace: orders
spec:
  type: state.gcp.firestore
  version: v1
  metadata:
    - name: projectId
      value: demo-gcp-proj
    - name: actorStateStore
      value: "true"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tight-mem-app
  namespace: orders
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "orders-api"
        dapr.io/app-port: "8080"
        dapr.io/max-body-size: "64Mi"
        dapr.io/grpc-max-request-size: "64"
        dapr.io/graceful-shutdown-seconds: "10s"
        dapr.io/block-shutdown-duration: "20"
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "128Mi"
        dapr.io/sidecar-cpu-limit: "300m"
        dapr.io/sidecar-memory-limit: "256Mi"
""",
            encoding="utf-8",
        )
        v_bad = DaprProjectValidator(mode="k8s")
        passed_bad = v_bad.validate_paths([tmp_path / "bad.yaml"])
        codes = {f.code for f in v_bad.findings}
        assert not passed_bad, "Expected bad.yaml to fail"
        for expected_code in (
            "DCRD-001",
            "DSEC-001",
            "DAG-MEM-008",
            "DCRD-003",
            "DCRD-012",
            "DCRD-015",
            "DCRD-016",
            "DCRD-018",
            "DCRD-020",
            "DCRD-004",
            "DMW-002",
            "DK8S-007",
            "DK8S-010",
            "DK8S-011",
        ):
            assert expected_code in codes, f"Missing expected rule {expected_code}, got {codes}"

    print("PASS  validate_dapr.py self-test (CRD OpenAPI/runtime checks, 65 pod annotations, Helm values wiring, and memory sizing succeeded)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Dapr CRDs, K8s workloads, Helm charts, dapr.yaml, and ACA components.")
    parser.add_argument("paths", nargs="*", help="Files or directories to validate (or `-` for stdin, e.g. `helm template ./chart | validate_dapr.py -`)")
    parser.add_argument("--mode", choices=["auto", "k8s", "local", "aca"], default="auto", help="Validation profile")
    parser.add_argument("--exclude", action="append", default=[], help="Directory name or glob pattern to exclude (repeatable)")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in validator unit test suite")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if not args.paths:
        parser.print_help()
        return 1

    validator = DaprProjectValidator(mode=args.mode, excludes=args.exclude)
    passed = validator.validate_paths([Path(p) for p in args.paths])
    print_report(passed, validator.findings, args.paths, as_json=args.json)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
