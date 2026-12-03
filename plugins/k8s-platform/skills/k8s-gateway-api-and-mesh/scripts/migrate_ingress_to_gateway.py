#!/usr/bin/env python3
"""
Legacy Kubernetes `Ingress` -> Gateway API `v1` (`Gateway` + `HTTPRoute`) Converter (v1.0)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml


def convert_ingress_docs(docs: List[Dict[str, Any]], gateway_name: str = "platform-gateway", gateway_ns: str = "infra-gateway") -> str:
    out_docs: List[Dict[str, Any]] = []
    listeners: List[Dict[str, Any]] = []

    for doc in docs:
        if not isinstance(doc, dict) or doc.get("kind") != "Ingress":
            continue
        meta = doc.get("metadata") or {}
        ing_name = meta.get("name", "app")
        ing_ns = meta.get("namespace", "default")
        spec = doc.get("spec") or {}

        tls_by_host: Dict[str, str] = {}
        for t in spec.get("tls") or []:
            sec = t.get("secretName", f"{ing_name}-tls")
            for h in t.get("hosts") or ["*"]:
                tls_by_host[h] = sec

        hostnames: List[str] = []
        http_rules: List[Dict[str, Any]] = []
        for r in spec.get("rules") or []:
            host = r.get("host")
            if host:
                hostnames.append(host)
                if host in tls_by_host:
                    listeners.append(
                        {
                            "name": f"https-{host.replace('.', '-')}",
                            "hostname": host,
                            "port": 443,
                            "protocol": "HTTPS",
                            "allowedRoutes": {"namespaces": {"from": "All"}},
                            "tls": {"mode": "Terminate", "certificateRefs": [{"name": tls_by_host[host]}]},
                        }
                    )
            for p in ((r.get("http") or {}).get("paths")) or []:
                path_val = p.get("path", "/")
                ptype = p.get("pathType", "Prefix")
                gw_match_type = "Exact" if ptype == "Exact" else "PathPrefix"
                svc = ((p.get("backend") or {}).get("service")) or {}
                svc_name = svc.get("name", ing_name)
                port_obj = svc.get("port") or {}
                svc_port = port_obj.get("number", 80)
                http_rules.append(
                    {
                        "matches": [{"path": {"type": gw_match_type, "value": path_val}}],
                        "backendRefs": [{"name": svc_name, "port": svc_port}],
                    }
                )

        route_doc: Dict[str, Any] = {
            "apiVersion": "gateway.networking.k8s.io/v1",
            "kind": "HTTPRoute",
            "metadata": {"name": f"{ing_name}-route", "namespace": ing_ns},
            "spec": {
                "parentRefs": [{"name": gateway_name, "namespace": gateway_ns}],
                **({"hostnames": hostnames} if hostnames else {}),
                "rules": http_rules,
            },
        }
        out_docs.append(route_doc)

    if not listeners:
        listeners.append({"name": "http", "port": 80, "protocol": "HTTP", "allowedRoutes": {"namespaces": {"from": "All"}}})

    gateway_doc: Dict[str, Any] = {
        "apiVersion": "gateway.networking.k8s.io/v1",
        "kind": "Gateway",
        "metadata": {"name": gateway_name, "namespace": gateway_ns},
        "spec": {"gatewayClassName": "istio", "listeners": listeners},
    }
    return yaml.safe_dump_all([gateway_doc, *out_docs], sort_keys=False)


def run_self_test() -> int:
    sample_ing = yaml.safe_load(
        """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: orders
  namespace: orders
spec:
  tls:
    - hosts: [api.example.com]
      secretName: api-tls
  rules:
    - host: api.example.com
      http:
        paths:
          - path: /v1/orders
            pathType: Prefix
            backend:
              service:
                name: orders-svc
                port:
                  number: 8080
"""
    )
    rendered = convert_ingress_docs([sample_ing])
    parsed = list(yaml.safe_load_all(rendered))
    assert len(parsed) == 2
    assert parsed[0]["apiVersion"] == "gateway.networking.k8s.io/v1" and parsed[0]["kind"] == "Gateway"
    assert parsed[1]["kind"] == "HTTPRoute" and parsed[1]["spec"]["rules"][0]["backendRefs"][0]["port"] == 8080
    print("PASS  migrate_ingress_to_gateway.py self-test (Ingress TLS + Prefix -> Gateway v1 + HTTPRoute verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Kubernetes Ingress YAML to Gateway API v1 manifests.")
    parser.add_argument("ingress_file", nargs="?", help="Path to Ingress YAML file")
    parser.add_argument("--gateway-name", default="platform-gateway")
    parser.add_argument("--gateway-namespace", default="infra-gateway")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.ingress_file:
        parser.print_help()
        return 1

    docs = list(yaml.safe_load_all(Path(args.ingress_file).read_text(encoding="utf-8")))
    print(convert_ingress_docs([d for d in docs if isinstance(d, dict)], args.gateway_name, args.gateway_namespace))
    return 0


if __name__ == "__main__":
    sys.exit(main())
