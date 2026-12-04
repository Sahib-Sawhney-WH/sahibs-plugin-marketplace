#!/usr/bin/env python3
"""
OpenTelemetry Collector, Operator CRD & PrometheusRule Config Validator (v1.1.0)
Validates:
  - OCOL-001: Undeclared receiver/processor/exporter/extension in `service.*`, removed `logging` exporter (`otelcol >= 0.111.0`), or invalid `azuremonitor` `aad_auth` / unwired `auth.authenticator`
  - OCOL-002: Missing `memory_limiter` or `memory_limiter` not placed FIRST in pipeline processors
  - OCOL-003: Missing `batch` processor (on non-connector/non-debug pipelines) or `batch` placed BEFORE `tail_sampling`
  - OCOL-004: Inline plaintext API key/token/connection string in Collector `exporters.*` instead of `${env:VAR}` / `${file:...}`
  - OCOL-005: Orphaned receiver/processor/exporter or half-wired `connector` not connected on both exporter and receiver sides
  - OCOL-006: Remote OTLP/HTTP exporter missing `retry_on_failure` or `sending_queue`
  - OSRE-001: `PrometheusRule` alert missing `for:`, `labels.severity`, or `annotations.summary`
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Set

import yaml

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
SENSITIVE_HEADER_KEYS = {"authorization", "api-key", "x-api-key", "dd-api-key", "x-honeycomb-team", "api_key"}
CONFMAP_SECRET_RE = re.compile(r"\$\{(?:(?:env|file|yaml|http|https):[^\s}]+|[A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass
class ConfigFinding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


class OTelConfigValidator:
    def __init__(self) -> None:
        self.findings: List[ConfigFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(ConfigFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in {".yaml", ".yml"}:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass an existing YAML path.")

        for f in files:
            self._validate_yaml_file(f)
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_yaml_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
            docs = list(yaml.safe_load_all(text))
        except Exception as exc:  # noqa: BLE001
            self.add("PARSE-001", "CRITICAL", str(filepath), f"YAML parse error: {exc}", "Invalid YAML.", "Fix YAML syntax.")
            return

        for idx, doc in enumerate(docs, start=1):
            if not isinstance(doc, dict):
                continue
            loc = f"{filepath}#doc{idx}"
            kind = str(doc.get("kind", ""))

            if kind == "OpenTelemetryCollector":
                raw_cfg = (doc.get("spec") or {}).get("config")
                if isinstance(raw_cfg, str):
                    try:
                        parsed_cfg = yaml.safe_load(raw_cfg)
                    except Exception as exc:  # noqa: BLE001
                        self.add("PARSE-001", "CRITICAL", f"{loc}:spec.config", f"Invalid embedded Collector YAML: {exc}", "Operator cannot render config.", "Fix `spec.config` YAML.")
                        continue
                    if isinstance(parsed_cfg, dict):
                        self._validate_collector_dict(parsed_cfg, f"{loc}:spec.config")
                elif isinstance(raw_cfg, dict):
                    self._validate_collector_dict(raw_cfg, f"{loc}:spec.config")
            elif kind == "ConfigMap" and isinstance(doc.get("data"), dict):
                for key_name, val in doc["data"].items():
                    if isinstance(val, str) and "receivers:" in val and "service:" in val:
                        try:
                            parsed_cm = yaml.safe_load(val)
                        except Exception as exc:  # noqa: BLE001
                            self.add("PARSE-001", "CRITICAL", f"{loc}:data.{key_name}", f"Invalid Collector YAML in ConfigMap: {exc}", "Collector pod cannot parse config.", "Fix embedded YAML syntax.")
                            continue
                        if isinstance(parsed_cm, dict):
                            self._validate_collector_dict(parsed_cm, f"{loc}:data.{key_name}")
            elif kind == "PrometheusRule":
                self._validate_prometheus_rule(doc, loc)
            elif "receivers" in doc and "service" in doc and isinstance(doc.get("service"), dict):
                self._validate_collector_dict(doc, loc)

    def _validate_collector_dict(self, cfg: Dict[str, Any], loc: str) -> None:
        receivers = cfg.get("receivers") if isinstance(cfg.get("receivers"), dict) else {}
        processors = cfg.get("processors") if isinstance(cfg.get("processors"), dict) else {}
        exporters = cfg.get("exporters") if isinstance(cfg.get("exporters"), dict) else {}
        connectors = cfg.get("connectors") if isinstance(cfg.get("connectors"), dict) else {}
        extensions = cfg.get("extensions") if isinstance(cfg.get("extensions"), dict) else {}
        svc_extensions = [
            x for x in ((cfg.get("service") or {}).get("extensions") or []) if isinstance(x, str)
        ]

        for ext_name in svc_extensions:
            if ext_name not in extensions:
                self.add(
                    "OCOL-001",
                    "CRITICAL",
                    f"{loc}:service.extensions",
                    f"`service.extensions` references undeclared extension `{ext_name}`",
                    "Collector refuses to start when an enabled service extension is missing from top-level `extensions:`.",
                    f"Declare `{ext_name}:` under top-level `extensions:`.",
                )

        connector_names = set(connectors.keys())
        valid_recv = set(receivers.keys()) | connector_names
        valid_proc = set(processors.keys())
        valid_exp = set(exporters.keys()) | connector_names

        used_recv: Set[str] = set()
        used_proc: Set[str] = set()
        used_exp: Set[str] = set()

        for ename in exporters:
            if ename == "logging" or str(ename).startswith("logging/"):
                self.add(
                    "OCOL-001",
                    "CRITICAL",
                    f"{loc}:exporters.{ename}",
                    f"Removed `logging` exporter `{ename}` declared (`otelcol >= 0.111.0`)",
                    "The legacy `logging` exporter was removed in OpenTelemetry Collector v0.111.0+ and crashes startup.",
                    "Replace `logging` with the `debug` exporter.",
                )

        pipelines = ((cfg.get("service") or {}).get("pipelines")) or {}
        if not isinstance(pipelines, dict) or not pipelines:
            self.add("OCOL-001", "CRITICAL", f"{loc}:service.pipelines", "Collector config defines no `service.pipelines`", "Collector starts with zero active telemetry pipelines.", "Define at least one pipeline under `service.pipelines`.")
            return

        for pname, pdef in pipelines.items():
            if not isinstance(pdef, dict):
                continue
            ploc = f"{loc}:service.pipelines.{pname}"
            p_recv = [x for x in (pdef.get("receivers") or []) if isinstance(x, str)]
            p_proc = [x for x in (pdef.get("processors") or []) if isinstance(x, str)]
            p_exp = [x for x in (pdef.get("exporters") or []) if isinstance(x, str)]

            for r in p_recv:
                used_recv.add(r)
                if r not in valid_recv:
                    self.add("OCOL-001", "CRITICAL", ploc, f"Pipeline `{pname}` references undeclared receiver `{r}`", "Collector refuses to start when a pipeline component is missing.", f"Declare `{r}:` under top-level `receivers:`.")
            for pr in p_proc:
                used_proc.add(pr)
                if pr not in valid_proc:
                    self.add("OCOL-001", "CRITICAL", ploc, f"Pipeline `{pname}` references undeclared processor `{pr}`", "Collector refuses to start when a processor is missing.", f"Declare `{pr}:` under top-level `processors:`.")
            for ex in p_exp:
                used_exp.add(ex)
                if ex not in valid_exp:
                    self.add("OCOL-001", "CRITICAL", ploc, f"Pipeline `{pname}` references undeclared exporter `{ex}`", "Collector refuses to start when an exporter is missing.", f"Declare `{ex}:` under top-level `exporters:`.")

            # Processor ordering checks (OCOL-002 & OCOL-003)
            mem_indices = [i for i, x in enumerate(p_proc) if x == "memory_limiter" or x.startswith("memory_limiter/")]
            if not mem_indices:
                self.add("OCOL-002", "WARNING", ploc, f"Pipeline `{pname}` omits `memory_limiter` processor", "Sudden telemetry bursts can OOM-kill the Collector pod.", "Add `memory_limiter` as the first processor in the pipeline.")
            elif mem_indices[0] != 0:
                self.add("OCOL-002", "WARNING", ploc, f"Pipeline `{pname}` places `{p_proc[0]}` before `memory_limiter`", "`memory_limiter` must run first to shed load before downstream processors allocate memory.", "Move `memory_limiter` to index 0 of `processors:`.")

            batch_indices = [i for i, x in enumerate(p_proc) if x == "batch" or x.startswith("batch/")]
            tail_indices = [i for i, x in enumerate(p_proc) if x == "tail_sampling" or x.startswith("tail_sampling/")]
            only_connector_or_debug_exporters = bool(p_exp) and all(
                e in connector_names or e in {"debug", "nop"} or e.startswith(("debug/", "nop/"))
                for e in p_exp
            )
            is_profiles_pipeline = str(pname) == "profiles" or str(pname).startswith("profiles/")
            if not batch_indices and not only_connector_or_debug_exporters and not is_profiles_pipeline:
                self.add("OCOL-003", "WARNING", ploc, f"Pipeline `{pname}` omits `batch` processor", "Unbatched per-span/log network RPCs degrade throughput and overwhelm backends.", "Append `batch` as the final processor in the pipeline.")
            elif batch_indices and tail_indices and batch_indices[0] < tail_indices[-1]:
                self.add("OCOL-003", "WARNING", ploc, f"Pipeline `{pname}` runs `batch` before `tail_sampling`", "Batching before `tail_sampling` splits trace spans across batches and corrupts trace-level sampling.", "Place `tail_sampling` BEFORE `batch`.")

        # Exporter secret & resilience checks (OCOL-004 & OCOL-006)
        for ename, edef in exporters.items():
            if ename in {"debug", "logging", "nop"} or str(ename).startswith(("debug/", "logging/", "nop/")):
                continue
            if not isinstance(edef, dict):
                continue
            eloc = f"{loc}:exporters.{ename}"
            ename_str = str(ename)
            if ename_str == "azuremonitor" or ename_str.startswith("azuremonitor/"):
                if "aad_auth" in edef:
                    self.add(
                        "OCOL-001",
                        "CRITICAL",
                        f"{eloc}.aad_auth",
                        f"Invalid `aad_auth` key on `{ename}`; `azuremonitorexporter` requires `auth.authenticator: azureauth`",
                        "The Collector `azuremonitor` exporter does not accept an inline `aad_auth` block and fails validation.",
                        "Declare `azureauth:` under `extensions:`, set `auth: { authenticator: azureauth }` on `azuremonitor`, and add `azureauth` to `service.extensions`.",
                    )
                conn_str = str(edef.get("connection_string", "")).strip()
                if conn_str and "instrumentationkey=" in conn_str.lower() and not CONFMAP_SECRET_RE.search(conn_str):
                    self.add(
                        "OCOL-004",
                        "CRITICAL",
                        f"{eloc}.connection_string",
                        f"Plaintext Application Insights connection string in `{ename}`",
                        "Hardcoded instrumentation keys/connection strings in ConfigMaps expose telemetry ingestion to tampering.",
                        "Use `${env:APPLICATIONINSIGHTS_CONNECTION_STRING}`.",
                    )

            auth_cfg = edef.get("auth")
            if isinstance(auth_cfg, dict) and auth_cfg.get("authenticator"):
                auth_ext = str(auth_cfg["authenticator"]).strip()
                if auth_ext not in extensions:
                    self.add(
                        "OCOL-001",
                        "CRITICAL",
                        f"{eloc}.auth.authenticator",
                        f"Exporter `{ename}` references undeclared authenticator extension `{auth_ext}`",
                        "Collector fails startup when `auth.authenticator` points to an undeclared extension.",
                        f"Declare `{auth_ext}:` under top-level `extensions:` and enable it in `service.extensions: [{auth_ext}]`.",
                    )
                elif auth_ext not in svc_extensions:
                    self.add(
                        "OCOL-001",
                        "CRITICAL",
                        f"{eloc}.auth.authenticator",
                        f"Authenticator extension `{auth_ext}` used by `{ename}` is missing from `service.extensions`",
                        "Collector extensions are inert and fail authenticator lookup unless enabled in `service.extensions`.",
                        f"Add `{auth_ext}` to `service.extensions: [{auth_ext}]`.",
                    )

            headers = edef.get("headers")
            if isinstance(headers, dict):
                for hk, hv in headers.items():
                    if str(hk).lower() in SENSITIVE_HEADER_KEYS and hv is not None:
                        hv_str = str(hv).strip()
                        if hv_str and not CONFMAP_SECRET_RE.search(hv_str):
                            self.add(
                                "OCOL-004",
                                "CRITICAL",
                                f"{eloc}.headers.{hk}",
                                f"Plaintext credential in Collector exporter `{ename}` header `{hk}`",
                                "Hardcoded secrets in Collector ConfigMaps leak to anyone with cluster read access or Git access.",
                                f"Reference an environment or file provider (`${{env:OTEL_EXPORTER_TOKEN}}` or `${{file:/var/run/secrets/token}}`) in `{hk}`.",
                            )

            endpoints = [
                str(edef.get(k, ""))
                for k in ("endpoint", "traces_endpoint", "metrics_endpoint", "logs_endpoint")
                if edef.get(k)
            ]
            combined_ep = " ".join(endpoints)
            is_local_or_cluster_hop = bool(endpoints) and all(
                any(tok in ep for tok in ("localhost", "127.0.0.1", ".svc"))
                for ep in endpoints
            )
            if str(ename).startswith("otlp") and not is_local_or_cluster_hop and (combined_ep or "endpoint" not in edef):
                if "retry_on_failure" not in edef or "sending_queue" not in edef:
                    self.add(
                        "OCOL-006",
                        "WARNING",
                        eloc,
                        f"Remote OTLP exporter `{ename}` omits `retry_on_failure` or `sending_queue`",
                        "Transient backend 503s or network blips will permanently drop telemetry batches.",
                        "Configure both `retry_on_failure` and `sending_queue` on remote OTLP exporters.",
                    )

        # Orphaned component & half-wired connector checks (OCOL-005)
        for section_name, declared, used in (
            ("receivers", set(receivers.keys()), used_recv),
            ("processors", set(processors.keys()), used_proc),
            ("exporters", set(exporters.keys()), used_exp),
        ):
            for unused in sorted(declared - used):
                self.add(
                    "OCOL-005",
                    "WARNING",
                    f"{loc}:{section_name}.{unused}",
                    f"Declared `{unused}` in `{section_name}` is not wired into any `service.pipelines`",
                    "Dead Collector components mislead operators into thinking redaction, sampling, or export is active.",
                    f"Add `{unused}` to `service.pipelines.*` or remove the unused declaration.",
                )

        for cname in sorted(connector_names):
            in_exp = cname in used_exp
            in_recv = cname in used_recv
            if not (in_exp and in_recv):
                self.add(
                    "OCOL-005",
                    "CRITICAL",
                    f"{loc}:connectors.{cname}",
                    f"Connector `{cname}` must be wired as BOTH an exporter in a source pipeline and a receiver in a target pipeline",
                    "OpenTelemetry Collector fails at startup when a connector is orphaned or half-wired.",
                    f"Reference `{cname}` in `exporters:` of a source pipeline and `receivers:` of a target pipeline.",
                )

    def _validate_prometheus_rule(self, doc: Dict[str, Any], loc: str) -> None:
        groups = ((doc.get("spec") or {}).get("groups")) or []
        for g in groups:
            if not isinstance(g, dict):
                continue
            gname = g.get("name", "unnamed")
            for r in g.get("rules") or []:
                if not isinstance(r, dict) or "alert" not in r:
                    continue
                aname = r["alert"]
                aloc = f"{loc}:alert.{aname}"
                labels = r.get("labels") if isinstance(r.get("labels"), dict) else {}
                ann = r.get("annotations") if isinstance(r.get("annotations"), dict) else {}
                missing: List[str] = []
                if "for" not in r:
                    missing.append("for")
                if "severity" not in labels:
                    missing.append("labels.severity")
                if "summary" not in ann and "description" not in ann:
                    missing.append("annotations.summary")
                if missing:
                    self.add(
                        "OSRE-001",
                        "WARNING",
                        f"{aloc} ({gname})",
                        f"Prometheus alert `{aname}` omits `{', '.join(missing)}`",
                        "Alerts without `for:` flap on single-scrape blips, and alerts without `severity`/`summary` stall incident triage.",
                        f"Add `{', '.join(missing)}` to `{aname}`.",
                    )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good_cfg = root / "good-collector.yaml"
        good_cfg.write_text(
            """
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
processors:
  memory_limiter:
    check_interval: 1s
    limit_percentage: 75
  tail_sampling:
    decision_wait: 5s
    policies: []
  batch:
    timeout: 5s
connectors:
  spanmetrics: {}
exporters:
  otlp/prod:
    endpoint: https://otel.example.com:4317
    headers:
      Authorization: "Bearer ${file:/var/run/secrets/otel-token}"
    retry_on_failure:
      enabled: true
    sending_queue:
      enabled: true
service:
  pipelines:
    traces/fanout:
      receivers: [otlp]
      processors: [memory_limiter]
      exporters: [spanmetrics]
    traces/sampled:
      receivers: [otlp]
      processors: [memory_limiter, tail_sampling, batch]
      exporters: [otlp/prod]
    metrics:
      receivers: [spanmetrics]
      processors: [memory_limiter, batch]
      exporters: [otlp/prod]
""",
            encoding="utf-8",
        )
        v_good = OTelConfigValidator()
        assert v_good.validate_paths([good_cfg]) and v_good.findings == [], f"Unexpected findings: {v_good.findings}"

        azure_good = root / "azure-collector.yaml"
        azure_good.write_text(
            """
extensions:
  azureauth:
    workload_identity: {}
receivers:
  otlp: {}
processors:
  memory_limiter: {}
  batch: {}
exporters:
  azuremonitor:
    connection_string: ${env:APPLICATIONINSIGHTS_CONNECTION_STRING}
    auth:
      authenticator: azureauth
service:
  extensions: [azureauth]
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
""",
            encoding="utf-8",
        )
        v_az_good = OTelConfigValidator()
        assert v_az_good.validate_paths([azure_good]) and v_az_good.findings == [], f"Unexpected azure findings: {v_az_good.findings}"

        azure_bad = root / "azure-bad.yaml"
        azure_bad.write_text(
            """
receivers:
  otlp: {}
processors:
  memory_limiter: {}
  batch: {}
exporters:
  azuremonitor:
    connection_string: ${env:APPLICATIONINSIGHTS_CONNECTION_STRING}
    aad_auth:
      type: workload_identity
service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
""",
            encoding="utf-8",
        )
        v_az_bad = OTelConfigValidator()
        assert not v_az_bad.validate_paths([azure_bad])
        assert any(f.code == "OCOL-001" and "aad_auth" in f.message for f in v_az_bad.findings)

        bad_cfg = root / "bad-collector-and-rules.yaml"
        bad_cfg.write_text(
            """
receivers:
  otlp: {}
  orphan_recv: {}
processors:
  batch: {}
  tail_sampling: {}
connectors:
  half_wired: {}
exporters:
  logging: {}
  otlp/prod:
    endpoint: https://otel.example.com:4317
    headers:
      Authorization: "Bearer sk-hardcoded-secret-12345"
service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch, tail_sampling]
      exporters: [otlp/prod, half_wired, missing_exp]
---
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: bad-alerts
spec:
  groups:
    - name: api
      rules:
        - alert: HighErrors
          expr: rate(http_errors_total[5m]) > 0.1
""",
            encoding="utf-8",
        )
        v_bad = OTelConfigValidator()
        assert not v_bad.validate_paths([bad_cfg])
        codes = {f.code for f in v_bad.findings}
        for expected in ("OCOL-001", "OCOL-002", "OCOL-003", "OCOL-004", "OCOL-005", "OCOL-006", "OSRE-001"):
            assert expected in codes, f"Missing {expected} in {codes}"

    print("PASS  validate_otel_config.py self-test (OCOL-001..006, connectors & OSRE-001 verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate OpenTelemetry Collector configs, Operator CRDs & PrometheusRules.")
    parser.add_argument("paths", nargs="*", help="YAML files or directories to validate")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = OTelConfigValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# OpenTelemetry Collector & Alert Config Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
