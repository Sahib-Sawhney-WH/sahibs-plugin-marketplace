#!/usr/bin/env python3
"""
Multi-Window, Multi-Burn-Rate SLO Alert & Collector Health Generator (v1.0.1)
Generates Kubernetes `PrometheusRule` YAML (fast 14.4x page, sustained 6x page, slow 1x ticket,
plus OpenTelemetry Collector self-health rules) and validates cleanly with `validate_otel_config.py`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict

METRIC_TEMPLATES: Dict[str, Dict[str, str]] = {
    "http": {
        "total": 'sum(rate(http_server_request_duration_seconds_count{{{svc_label}="{svc}"}}[{win}]))',
        "errors": 'sum(rate(http_server_request_duration_seconds_count{{{svc_label}="{svc}",http_response_status_code=~"5.."}}[{win}]))',
    },
    "grpc": {
        "total": 'sum(rate(rpc_server_call_duration_seconds_count{{{svc_label}="{svc}"}}[{win}]))',
        "errors": 'sum(rate(rpc_server_call_duration_seconds_count{{{svc_label}="{svc}",rpc_response_status_code=~"2|4|12|13|14|15|UNKNOWN|DEADLINE_EXCEEDED|UNIMPLEMENTED|INTERNAL|UNAVAILABLE|DATA_LOSS"}}[{win}]))',
    },
    "workflow": {
        "total": 'sum(rate(workflow_run_duration_seconds_count{{{svc_label}="{svc}"}}[{win}]))',
        "errors": 'sum(rate(workflow_run_duration_seconds_count{{{svc_label}="{svc}",error_type!=""}}[{win}]))',
    },
    "genai": {
        "total": 'sum(rate(gen_ai_client_operation_duration_seconds_count{{{svc_label}="{svc}"}}[{win}]))',
        "errors": 'sum(rate(gen_ai_client_operation_duration_seconds_count{{{svc_label}="{svc}",error_type!=""}}[{win}]))',
    },
}


def build_prometheus_rule_yaml(
    service: str,
    slo_percent: float = 99.9,
    metric_type: str = "http",
    namespace: str = "monitoring",
    service_label: str = "job",
) -> str:
    if not (90.0 <= slo_percent < 100.0):
        raise ValueError("slo_percent must be between 90.0 and 99.999")
    if not service_label.isidentifier():
        raise ValueError(f"Invalid Prometheus label identifier: {service_label}")
    budget = round(1.0 - (slo_percent / 100.0), 8)
    tpl = METRIC_TEMPLATES[metric_type]

    def ratio(win: str) -> str:
        err = tpl["errors"].format(svc=service, svc_label=service_label, win=win)
        tot = tpl["total"].format(svc=service, svc_label=service_label, win=win)
        return f"({err} / clamp_min({tot}, 1e-9))"

    fast_thr = round(14.4 * budget, 8)
    sustained_thr = round(6.0 * budget, 8)
    slow_thr = round(1.0 * budget, 8)
    alert_prefix = service.replace("-", "_").title().replace("_", "")

    return f"""apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: {service}-slo-alerts
  namespace: {namespace}
  labels:
    service: {service}
    slo: "{slo_percent}"
spec:
  groups:
    - name: {service}.slo.burnrate
      rules:
        - alert: {alert_prefix}ErrorBudgetFastBurn
          expr: |
            {ratio('1h')} > {fast_thr}
            and
            {ratio('5m')} > {fast_thr}
          for: 2m
          labels:
            severity: critical
            service: {service}
          annotations:
            summary: "{service} is burning {slo_percent}% SLO error budget at >14.4x rate (1h/5m)"
            runbook_url: "https://runbooks.internal/slo/{service}#fast-burn"
        - alert: {alert_prefix}ErrorBudgetSustainedBurn
          expr: |
            {ratio('6h')} > {sustained_thr}
            and
            {ratio('30m')} > {sustained_thr}
          for: 5m
          labels:
            severity: critical
            service: {service}
          annotations:
            summary: "{service} is burning {slo_percent}% SLO error budget at >6x rate (6h/30m)"
            runbook_url: "https://runbooks.internal/slo/{service}#sustained-burn"
        - alert: {alert_prefix}ErrorBudgetSlowBurn
          expr: |
            {ratio('3d')} > {slow_thr}
            and
            {ratio('6h')} > {slow_thr}
          for: 15m
          labels:
            severity: warning
            service: {service}
          annotations:
            summary: "{service} sustained >1x {slo_percent}% SLO error-budget burn over 3d/6h"
            runbook_url: "https://runbooks.internal/slo/{service}#slow-burn"
    - name: otel.collector.health
      rules:
        - alert: OTelCollectorDroppingTelemetry
          expr: |
            sum(rate({{__name__=~"otelcol_processor_refused_spans(_total)?"}}[5m])) > 0
            or
            sum(rate({{__name__=~"otelcol_exporter_(send|enqueue)_failed_spans(_total)?"}}[5m])) > 0
            or
            sum(rate({{__name__=~"otelcol_exporter_(send|enqueue)_failed_log_records(_total)?"}}[5m])) > 0
          for: 5m
          labels:
            severity: critical
          annotations:
            summary: "OpenTelemetry Collector is refusing, failing to enqueue, or failing to export spans/logs"
            runbook_url: "https://runbooks.internal/otel/collector-drops"
"""


def run_self_test() -> int:
    for mtype in METRIC_TEMPLATES:
        rendered = build_prometheus_rule_yaml("checkout-api", slo_percent=99.9, metric_type=mtype)
        assert "kind: PrometheusRule" in rendered
        assert "ErrorBudgetFastBurn" in rendered
        assert "OTelCollectorDroppingTelemetry" in rendered
        assert "0.0144" in rendered
    grpc_yaml = build_prometheus_rule_yaml("payments-grpc", slo_percent=99.9, metric_type="grpc", service_label="service_name")
    assert "rpc_server_call_duration_seconds_count" in grpc_yaml
    assert 'service_name="payments-grpc"' in grpc_yaml
    print("PASS  generate_slo_alerts.py self-test (HTTP, gRPC seconds, Workflow & GenAI multi-window burn-rate alerts verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate multi-window burn-rate SLO PrometheusRule manifests.")
    parser.add_argument("--service", default="app-api", help="Logical service.name (or job value)")
    parser.add_argument("--slo", type=float, default=99.9, help="Target availability SLO percent (e.g. 99.9)")
    parser.add_argument("--metric-type", choices=list(METRIC_TEMPLATES), default="http", help="Telemetry signal type")
    parser.add_argument("--namespace", default="monitoring", help="Kubernetes namespace for PrometheusRule")
    parser.add_argument(
        "--service-label",
        default="job",
        help="Prometheus label identifying the service ('job' by default for OTLP/PRW; pass 'service_name' when resource_to_telemetry_conversion or Mimir promote_resource_attributes is enabled)",
    )
    parser.add_argument("--emit-dir", help="Optional directory to write <service>-slo-alerts.yaml")
    parser.add_argument("--json", action="store_true", help="Output JSON wrapper")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    yaml_text = build_prometheus_rule_yaml(args.service, args.slo, args.metric_type, args.namespace, args.service_label)
    written_path = None
    if args.emit_dir:
        out = Path(args.emit_dir)
        out.mkdir(parents=True, exist_ok=True)
        dest = out / f"{args.service}-slo-alerts.yaml"
        dest.write_text(yaml_text, encoding="utf-8")
        written_path = str(dest)

    if args.json:
        print(json.dumps({"service": args.service, "slo": args.slo, "written": written_path, "yaml": yaml_text}, indent=2))
    else:
        print(yaml_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
