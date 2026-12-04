#!/usr/bin/env python3
"""
Legacy Kubernetes `Ingress` -> Gateway API `v1` (`Gateway` + `HTTPRoute` + `ReferenceGrant`) Converter (v1.0.1)
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import yaml


def _safe_listener_name(prefix: str, host: str) -> str:
    slug = host.replace("*.", "wildcard-").replace(".", "-").lower()
    slug = re.sub(r"[^a-z0-9-]+", "-", slug).strip("-") or "default"
    return f"{prefix}-{slug}"[:63]


def convert_ingress_docs(
    docs: List[Dict[str, Any]],
    gateway_name: str = "platform-gateway",
    gateway_ns: str = "infra-gateway",
) -> str:
    route_docs: List[Dict[str, Any]] = []
    grant_docs: List[Dict[str, Any]] = []
    listeners: List[Dict[str, Any]] = []
    seen_listeners: Set[Tuple[str, int, str]] = set()
    granted_secret_ns: Set[str] = set()
    needs_http_listener = False

    for doc in docs:
        if not isinstance(doc, dict) or doc.get("kind") != "Ingress":
            continue
        meta = doc.get("metadata") or {}
        ing_name = str(meta.get("name", "app"))
        ing_ns = str(meta.get("namespace", "default"))
        spec = doc.get("spec") or {}

        tls_by_host: Dict[str, str] = {}
        for t in spec.get("tls") or []:
            if not isinstance(t, dict):
                continue
            sec = str(t.get("secretName", f"{ing_name}-tls"))
            for h in t.get("hosts") or ["*"]:
                tls_by_host[str(h)] = sec

        hostnames: List[str] = []
        http_rules: List[Dict[str, Any]] = []
        for r in spec.get("rules") or []:
            if not isinstance(r, dict):
                continue
            host = r.get("host")
            matched_tls_secret = None
            if host:
                host_str = str(host)
                if host_str not in hostnames:
                    hostnames.append(host_str)
                matched_tls_secret = tls_by_host.get(host_str) or tls_by_host.get("*")
                if matched_tls_secret:
                    lkey = ("HTTPS", 443, host_str)
                    if lkey not in seen_listeners:
                        seen_listeners.add(lkey)
                        cert_ref: Dict[str, Any] = {"name": matched_tls_secret}
                        if ing_ns != gateway_ns:
                            cert_ref["namespace"] = ing_ns
                            if ing_ns not in granted_secret_ns:
                                granted_secret_ns.add(ing_ns)
                                grant_docs.append(
                                    {
                                        "apiVersion": "gateway.networking.k8s.io/v1beta1",
                                        "kind": "ReferenceGrant",
                                        "metadata": {
                                            "name": f"allow-{gateway_name}-tls",
                                            "namespace": ing_ns,
                                        },
                                        "spec": {
                                            "from": [
                                                {
                                                    "group": "gateway.networking.k8s.io",
                                                    "kind": "Gateway",
                                                    "namespace": gateway_ns,
                                                }
                                            ],
                                            "to": [{"group": "", "kind": "Secret"}],
                                        },
                                    }
                                )
                        listeners.append(
                            {
                                "name": _safe_listener_name("https", host_str),
                                "hostname": host_str,
                                "port": 443,
                                "protocol": "HTTPS",
                                "allowedRoutes": {"namespaces": {"from": "All"}},
                                "tls": {"mode": "Terminate", "certificateRefs": [cert_ref]},
                            }
                        )
                else:
                    needs_http_listener = True
            else:
                needs_http_listener = True

            for p in ((r.get("http") or {}).get("paths")) or []:
                if not isinstance(p, dict):
                    continue
                path_val = p.get("path", "/")
                ptype = p.get("pathType", "Prefix")
                gw_match_type = "Exact" if ptype == "Exact" else "PathPrefix"
                svc = ((p.get("backend") or {}).get("service")) or {}
                svc_name = svc.get("name", ing_name)
                port_obj = svc.get("port") or {}
                bref: Dict[str, Any] = {"name": svc_name}
                if "number" in port_obj:
                    bref["port"] = port_obj["number"]
                else:
                    bref["port"] = 80
                http_rules.append(
                    {
                        "matches": [{"path": {"type": gw_match_type, "value": path_val}}],
                        "backendRefs": [bref],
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
        route_docs.append(route_doc)

    if not listeners or needs_http_listener:
        listeners.append({"name": "http", "port": 80, "protocol": "HTTP", "allowedRoutes": {"namespaces": {"from": "All"}}})

    gateway_doc: Dict[str, Any] = {
        "apiVersion": "gateway.networking.k8s.io/v1",
        "kind": "Gateway",
        "metadata": {"name": gateway_name, "namespace": gateway_ns},
        "spec": {"gatewayClassName": "istio", "listeners": listeners},
    }
    return yaml.safe_dump_all([gateway_doc, *grant_docs, *route_docs], sort_keys=False)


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
    - hosts: ["api.example.com", "*.example.com"]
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
    - host: "*.example.com"
      http:
        paths:
          - path: /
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
    assert len(parsed) == 3  # Gateway + cross-ns Secret ReferenceGrant + HTTPRoute
    assert parsed[0]["apiVersion"] == "gateway.networking.k8s.io/v1" and parsed[0]["kind"] == "Gateway"
    assert parsed[1]["kind"] == "ReferenceGrant" and parsed[1]["metadata"]["namespace"] == "orders"
    assert parsed[2]["kind"] == "HTTPRoute" and parsed[2]["spec"]["rules"][0]["backendRefs"][0]["port"] == 8080
    print("PASS  migrate_ingress_to_gateway.py self-test (Ingress TLS + cross-ns Secret ReferenceGrant + HTTPRoute verified)")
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
