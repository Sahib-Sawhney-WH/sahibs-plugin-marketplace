#!/usr/bin/env python3
"""
Legacy Kubernetes `Ingress` -> Gateway API `v1` (`Gateway` + `HTTPRoute` + `ReferenceGrant`) Converter (v1.1.0)

Features:
  - Emits Gateway API v1.5+ `gateway.networking.k8s.io/v1` `Gateway`, `HTTPRoute`, and `ReferenceGrant`.
  - Translates safe portable annotations (`rewrite-target` -> `URLRewrite`, `ssl-redirect` -> HTTPS `RequestRedirect`
    route, `proxy-read-timeout` -> `timeouts.request`).
  - Translates regex paths (`use-regex: "true"` + `ImplementationSpecific` or regex metacharacters) to
    `path.type: RegularExpression` with an Extended-conformance warning instead of broken `PathPrefix`.
  - Never guesses port `80` on named Service ports (`service.port.name` without numeric `port.number`); emits
    `port: null` with a loud `MIGRATION-WARNING` placeholder requiring Service `spec.ports` lookup.
  - Never silently drops `nginx.ingress.kubernetes.io/*`, ALB, GCE/GKE, Traefik, Kong, HAProxy, or Contour
    annotations (`auth-url`, `auth-signin`, `whitelist-source-range`, `limit-rps`, `configuration-snippet`,
    `server-snippet`, `auth-tls-*`, etc.); emits `# MIGRATION-WARNING:` comments, stderr logs, and `--json` warnings.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml

REGEX_META_RE = re.compile(r"[\(\)\[\]\^\$\*\+\?\|\\\{\}]")
CAPTURE_REF_RE = re.compile(r"(\$\d+|\\\d+)")
DURATION_RE = re.compile(r"^\d+(?:ms|s|m|h)$")
UNRESOLVED_PORT_RE = re.compile(r"port:\s*['\"]?__UNRESOLVED_NAMED_PORT__:([^:'\"\n]+):([^'\"\n]+)['\"]?")

CONTROLLER_ANNOTATION_PREFIXES: Tuple[str, ...] = (
    "nginx.ingress.kubernetes.io/",
    "alb.ingress.kubernetes.io/",
    "kubernetes.io/ingress.",
    "networking.gke.io/",
    "cloud.google.com/",
    "traefik.ingress.kubernetes.io/",
    "konghq.com/",
    "haproxy.org/",
    "projectcontour.io/",
)

IGNORED_NON_ROUTING_PREFIXES: Tuple[str, ...] = (
    "kubectl.kubernetes.io/",
    "argocd.argoproj.io/",
    "meta.helm.sh/",
    "helm.sh/",
)


def _safe_listener_name(prefix: str, host: str) -> str:
    slug = host.replace("*.", "wildcard-").replace(".", "-").lower()
    slug = re.sub(r"[^a-z0-9-]+", "-", slug).strip("-") or "default"
    return f"{prefix}-{slug}"[:63]


def _normalize_timeout(raw_val: str) -> Optional[str]:
    val = raw_val.strip()
    if val.isdigit():
        return f"{val}s"
    if DURATION_RE.match(val):
        return val
    return None


def _analyze_ingress_annotations(
    ing_ns: str,
    ing_name: str,
    annotations: Dict[str, Any],
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Inspect all Ingress annotations, extracting safe Gateway API v1 translations and recording
    explicit warnings for every security-critical or non-portable controller annotation.
    """
    ing_id = f"{ing_ns}/{ing_name}"
    warnings: List[str] = []
    directives: Dict[str, Any] = {
        "use_regex": False,
        "static_rewrite": None,
        "ssl_redirect": False,
        "allow_http_explicit_false": False,
        "request_timeout": None,
        "gateway_annotations": {},
    }

    str_anns: Dict[str, str] = {str(k): str(v) for k, v in annotations.items() if v is not None}
    use_regex_raw = str_anns.get("nginx.ingress.kubernetes.io/use-regex", "").strip().lower()
    if use_regex_raw == "true":
        directives["use_regex"] = True

    for key, val in str_anns.items():
        if key.startswith(IGNORED_NON_ROUTING_PREFIXES):
            continue

        if key in {"cert-manager.io/cluster-issuer", "cert-manager.io/issuer"}:
            directives["gateway_annotations"][key] = val
            continue

        if key == "nginx.ingress.kubernetes.io/use-regex":
            if val.strip().lower() not in {"true", "false"}:
                warnings.append(f"Ingress '{ing_id}' has invalid '{key}: {val}' value.")
            continue

        if key == "nginx.ingress.kubernetes.io/rewrite-target":
            if directives["use_regex"] or CAPTURE_REF_RE.search(val):
                warnings.append(
                    f"Ingress '{ing_id}' uses regex '{key}: {val}'; Gateway API Standard URLRewrite does not support "
                    "capture-group backreferences ($1/$2). Refactor to static PathPrefix + ReplacePrefixMatch or a controller extension filter."
                )
            else:
                directives["static_rewrite"] = val
            continue

        if key in {
            "nginx.ingress.kubernetes.io/ssl-redirect",
            "nginx.ingress.kubernetes.io/force-ssl-redirect",
            "alb.ingress.kubernetes.io/ssl-redirect",
        }:
            if val.strip().lower() in {"true", "443"}:
                directives["ssl_redirect"] = True
            continue

        if key == "kubernetes.io/ingress.allow-http":
            if val.strip().lower() == "false":
                directives["ssl_redirect"] = True
                directives["allow_http_explicit_false"] = True
            continue

        if key == "nginx.ingress.kubernetes.io/proxy-read-timeout":
            norm = _normalize_timeout(val)
            if norm:
                directives["request_timeout"] = norm
            else:
                warnings.append(
                    f"Ingress '{ing_id}' annotation '{key}: {val}' could not be parsed as a Gateway API duration; set HTTPRoute timeouts.request manually."
                )
            continue

        # Security-critical external auth annotations
        if (
            key.startswith("nginx.ingress.kubernetes.io/auth-tls-")
            or key == "alb.ingress.kubernetes.io/mutual-authentication"
        ):
            warnings.append(
                f"[SECURITY] Ingress '{ing_id}' client mTLS annotation '{key}: {val}' cannot be represented in core HTTPRoute; "
                "configure downstream mTLS on the Gateway HTTPS listener / controller ClientTrafficPolicy or Envoy Gateway SecurityPolicy."
            )
            continue

        if (
            key in {
                "nginx.ingress.kubernetes.io/auth-url",
                "nginx.ingress.kubernetes.io/auth-signin",
                "nginx.ingress.kubernetes.io/auth-method",
                "nginx.ingress.kubernetes.io/auth-response-headers",
                "nginx.ingress.kubernetes.io/auth-request-redirect",
                "nginx.ingress.kubernetes.io/auth-cache-key",
                "nginx.ingress.kubernetes.io/auth-snippet",
                "nginx.ingress.kubernetes.io/auth-type",
                "nginx.ingress.kubernetes.io/auth-secret",
                "nginx.ingress.kubernetes.io/auth-realm",
            }
            or key.startswith("alb.ingress.kubernetes.io/auth-")
        ):
            warnings.append(
                f"[SECURITY] Ingress '{ing_id}' authentication annotation '{key}: {val}' has no core HTTPRoute equivalent; "
                "dropping it exposes backends unauthenticated! Configure Envoy Gateway SecurityPolicy (extAuth/basicAuth) or Istio AuthorizationPolicy (CUSTOM) before cutover."
            )
            continue

        if key in {
            "nginx.ingress.kubernetes.io/whitelist-source-range",
            "nginx.ingress.kubernetes.io/denylist-source-range",
            "alb.ingress.kubernetes.io/inbound-cidrs",
        }:
            warnings.append(
                f"[SECURITY] Ingress '{ing_id}' IP source restriction '{key}: {val}' is not enforced by core HTTPRoute; "
                "enforce CIDR allowlists/denylists via Envoy Gateway SecurityPolicy, Istio AuthorizationPolicy (ipBlocks), Cloud WAF, or NetworkPolicy."
            )
            continue

        if key.startswith("nginx.ingress.kubernetes.io/limit-"):
            warnings.append(
                f"[SECURITY] Ingress '{ing_id}' rate-limiting annotation '{key}: {val}' has no core HTTPRoute field; "
                "attach Envoy Gateway BackendTrafficPolicy (rateLimit) or service-mesh rate limiting."
            )
            continue

        if key in {
            "nginx.ingress.kubernetes.io/configuration-snippet",
            "nginx.ingress.kubernetes.io/server-snippet",
            "nginx.ingress.kubernetes.io/stream-snippet",
            "nginx.ingress.kubernetes.io/modsecurity-snippet",
        }:
            warnings.append(
                f"[SECURITY] Ingress '{ing_id}' raw NGINX snippet '{key}' is retired (CVE-2021-25742 / CVE-2023-5043) and cannot be auto-translated; "
                "replace with typed HTTPRoute RequestHeaderModifier/ResponseHeaderModifier/URLRewrite filters or controller policy CRDs."
            )
            continue

        if key in {
            "nginx.ingress.kubernetes.io/backend-protocol",
            "alb.ingress.kubernetes.io/backend-protocol",
        }:
            warnings.append(
                f"Ingress '{ing_id}' upstream protocol annotation '{key}: {val}' requires a Gateway API v1 BackendTLSPolicy (for HTTPS/GRPCS) or GRPCRoute (for GRPC)."
            )
            continue

        if key.startswith("nginx.ingress.kubernetes.io/cors-") or key == "nginx.ingress.kubernetes.io/enable-cors":
            warnings.append(
                f"Ingress '{ing_id}' CORS annotation '{key}: {val}' requires HTTPRoute CORS filter (Gateway API Extended) or ResponseHeaderModifier."
            )
            continue

        if key.startswith("nginx.ingress.kubernetes.io/canary"):
            warnings.append(
                f"Ingress '{ing_id}' canary annotation '{key}: {val}' should be merged into the primary HTTPRoute using weighted backendRefs or header matches."
            )
            continue

        if key == "kubernetes.io/ingress.class":
            warnings.append(
                f"Ingress '{ing_id}' legacy '{key}: {val}' annotation detected; verify generated Gateway.spec.gatewayClassName matches your cluster GatewayClass."
            )
            continue

        if key.startswith(CONTROLLER_ANNOTATION_PREFIXES):
            warnings.append(
                f"Ingress '{ing_id}' controller annotation '{key}: {val}' has no portable Gateway API v1 core field; review and map to a GatewayClass policy resource."
            )

    return directives, warnings


def convert_ingress_with_report(
    docs: List[Dict[str, Any]],
    gateway_name: str = "platform-gateway",
    gateway_ns: str = "infra-gateway",
    gateway_class: str = "istio",
) -> Dict[str, Any]:
    route_docs: List[Dict[str, Any]] = []
    grant_docs: List[Dict[str, Any]] = []
    listeners: List[Dict[str, Any]] = []
    seen_listeners: Set[Tuple[str, int, str]] = set()
    granted_secret_ns: Set[str] = set()
    needs_http_listener = False
    warnings: List[str] = []
    gateway_annotations: Dict[str, str] = {}

    for doc in docs:
        if not isinstance(doc, dict) or doc.get("kind") != "Ingress":
            continue
        meta = doc.get("metadata") or {}
        ing_name = str(meta.get("name", "app"))
        ing_ns = str(meta.get("namespace", "default"))
        ing_id = f"{ing_ns}/{ing_name}"
        annotations = meta.get("annotations") if isinstance(meta.get("annotations"), dict) else {}
        spec = doc.get("spec") or {}

        directives, ann_warnings = _analyze_ingress_annotations(ing_ns, ing_name, annotations)
        warnings.extend(ann_warnings)
        gateway_annotations.update(directives["gateway_annotations"])

        if directives["ssl_redirect"]:
            needs_http_listener = True

        if isinstance(spec.get("defaultBackend"), dict):
            warnings.append(
                f"Ingress '{ing_id}' defines spec.defaultBackend; map catch-all fallback routing to an explicit catch-all HTTPRoute rule."
            )

        tls_by_host: Dict[str, str] = {}
        for t in spec.get("tls") or []:
            if not isinstance(t, dict):
                continue
            sec = str(t.get("secretName", f"{ing_name}-tls"))
            for h in t.get("hosts") or ["*"]:
                tls_by_host[str(h)] = sec

        hostnames: List[str] = []
        http_rules: List[Dict[str, Any]] = []
        regex_warned_paths: Set[str] = set()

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
                                        "apiVersion": "gateway.networking.k8s.io/v1",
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
                path_val = str(p.get("path", "/"))
                ptype = str(p.get("pathType", "Prefix"))

                is_regex_path = bool(
                    REGEX_META_RE.search(path_val)
                    or (directives["use_regex"] and ptype in {"ImplementationSpecific", "Prefix"})
                )
                if is_regex_path:
                    gw_match_type = "RegularExpression"
                    if path_val not in regex_warned_paths:
                        regex_warned_paths.add(path_val)
                        warnings.append(
                            f"Ingress '{ing_id}' path '{path_val}' (pathType={ptype}) emitted as HTTPRoute path.type=RegularExpression "
                            "(Extended conformance in Gateway API v1; verify your GatewayClass controller supports RegularExpression)."
                        )
                elif ptype == "Exact":
                    gw_match_type = "Exact"
                else:
                    gw_match_type = "PathPrefix"

                svc = ((p.get("backend") or {}).get("service")) or {}
                svc_name = str(svc.get("name", ing_name))
                port_obj = svc.get("port") if isinstance(svc.get("port"), dict) else {}
                bref: Dict[str, Any] = {"name": svc_name}
                port_num = port_obj.get("number")
                if isinstance(port_num, int) and not isinstance(port_num, bool):
                    bref["port"] = port_num
                else:
                    port_name = str(port_obj.get("name") or "<unnamed-port>")
                    bref["port"] = f"__UNRESOLVED_NAMED_PORT__:{port_name}:{svc_name}"
                    warnings.append(
                        f"Ingress '{ing_id}' path '{path_val}' references Service '{svc_name}' via named port '{port_name}' "
                        f"without a numeric port.number; look up 'spec.ports' on Service '{svc_name}' and replace placeholder 'port: null'."
                    )

                rule_entry: Dict[str, Any] = {
                    "matches": [{"path": {"type": gw_match_type, "value": path_val}}],
                }
                if directives["static_rewrite"] is not None:
                    rw_target = str(directives["static_rewrite"])
                    if gw_match_type == "Exact":
                        rw_path = {"type": "ReplaceFullPath", "replaceFullPath": rw_target}
                    else:
                        rw_path = {"type": "ReplacePrefixMatch", "replacePrefixMatch": rw_target}
                    rule_entry["filters"] = [{"type": "URLRewrite", "urlRewrite": {"path": rw_path}}]

                if directives["request_timeout"] is not None:
                    rule_entry["timeouts"] = {"request": directives["request_timeout"]}

                rule_entry["backendRefs"] = [bref]
                http_rules.append(rule_entry)

        if directives["ssl_redirect"]:
            redirect_route: Dict[str, Any] = {
                "apiVersion": "gateway.networking.k8s.io/v1",
                "kind": "HTTPRoute",
                "metadata": {"name": f"{ing_name}-https-redirect", "namespace": ing_ns},
                "spec": {
                    "parentRefs": [{"name": gateway_name, "namespace": gateway_ns, "sectionName": "http"}],
                    **({"hostnames": hostnames} if hostnames else {}),
                    "rules": [
                        {
                            "filters": [
                                {
                                    "type": "RequestRedirect",
                                    "requestRedirect": {"scheme": "https", "statusCode": 301},
                                }
                            ]
                        }
                    ],
                },
            }
            route_docs.append(redirect_route)

        parent_ref: Dict[str, Any] = {"name": gateway_name, "namespace": gateway_ns}
        route_doc: Dict[str, Any] = {
            "apiVersion": "gateway.networking.k8s.io/v1",
            "kind": "HTTPRoute",
            "metadata": {"name": f"{ing_name}-route", "namespace": ing_ns},
            "spec": {
                "parentRefs": [parent_ref],
                **({"hostnames": hostnames} if hostnames else {}),
                "rules": http_rules,
            },
        }
        route_docs.append(route_doc)

    if not listeners or needs_http_listener:
        listeners.append(
            {
                "name": "http",
                "port": 80,
                "protocol": "HTTP",
                "allowedRoutes": {"namespaces": {"from": "All"}},
            }
        )

    gw_meta: Dict[str, Any] = {"name": gateway_name, "namespace": gateway_ns}
    if gateway_annotations:
        gw_meta["annotations"] = gateway_annotations

    gateway_doc: Dict[str, Any] = {
        "apiVersion": "gateway.networking.k8s.io/v1",
        "kind": "Gateway",
        "metadata": gw_meta,
        "spec": {"gatewayClassName": gateway_class, "listeners": listeners},
    }

    all_docs = [gateway_doc, *grant_docs, *route_docs]
    raw_yaml = yaml.safe_dump_all(all_docs, sort_keys=False)
    rendered_body = UNRESOLVED_PORT_RE.sub(
        r"port: null # MIGRATION-WARNING: Lookup numeric port for named port '\1' from target Service '\2' spec.ports",
        raw_yaml,
    )
    if warnings:
        comment_header = "\n".join(f"# MIGRATION-WARNING: {w}" for w in warnings) + "\n"
        rendered_yaml = comment_header + rendered_body
    else:
        rendered_yaml = rendered_body

    return {
        "yaml": rendered_yaml,
        "warnings": warnings,
        "warning_count": len(warnings),
    }


def convert_ingress_docs(
    docs: List[Dict[str, Any]],
    gateway_name: str = "platform-gateway",
    gateway_ns: str = "infra-gateway",
    warnings_out: Optional[List[str]] = None,
) -> str:
    report = convert_ingress_with_report(docs, gateway_name=gateway_name, gateway_ns=gateway_ns)
    if warnings_out is not None:
        warnings_out.extend(report["warnings"])
    return str(report["yaml"])


def run_self_test() -> int:
    # 1. Clean TLS + multi-host Ingress -> Gateway + v1 ReferenceGrant + HTTPRoute (zero warnings)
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
    clean_warnings: List[str] = []
    rendered = convert_ingress_docs([sample_ing], warnings_out=clean_warnings)
    assert clean_warnings == [], f"Unexpected warnings on clean Ingress: {clean_warnings}"
    parsed = list(yaml.safe_load_all(rendered))
    assert len(parsed) == 3  # Gateway + cross-ns v1 Secret ReferenceGrant + HTTPRoute
    assert parsed[0]["apiVersion"] == "gateway.networking.k8s.io/v1" and parsed[0]["kind"] == "Gateway"
    assert parsed[1]["apiVersion"] == "gateway.networking.k8s.io/v1" and parsed[1]["kind"] == "ReferenceGrant"
    assert parsed[1]["metadata"]["namespace"] == "orders"
    assert parsed[2]["kind"] == "HTTPRoute" and parsed[2]["spec"]["rules"][0]["backendRefs"][0]["port"] == 8080

    # 2. Safe static rewrite-target + ssl-redirect + proxy-read-timeout translation
    portable_ing = yaml.safe_load(
        """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: web
  namespace: web
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: "/"
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
    nginx.ingress.kubernetes.io/proxy-read-timeout: "60"
spec:
  tls:
    - hosts: ["app.example.com"]
      secretName: web-tls
  rules:
    - host: app.example.com
      http:
        paths:
          - path: /legacy
            pathType: Prefix
            backend:
              service:
                name: web-svc
                port:
                  number: 3000
"""
    )
    rep_portable = convert_ingress_with_report([portable_ing])
    assert rep_portable["warnings"] == [], f"Unexpected warnings: {rep_portable['warnings']}"
    p_docs = list(yaml.safe_load_all(rep_portable["yaml"]))
    routes = [d for d in p_docs if d["kind"] == "HTTPRoute"]
    assert len(routes) == 2  # https-redirect + primary route
    assert routes[0]["spec"]["rules"][0]["filters"][0]["type"] == "RequestRedirect"
    main_rule = routes[1]["spec"]["rules"][0]
    assert main_rule["filters"][0]["urlRewrite"]["path"]["replacePrefixMatch"] == "/"
    assert main_rule["timeouts"]["request"] == "60s"

    # 3. Security annotations (auth-url, whitelist, snippet) + regex path + named Service port
    risky_ing = yaml.safe_load(
        """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: admin
  namespace: sec
  annotations:
    nginx.ingress.kubernetes.io/auth-url: "https://oauth2.sec.svc/oauth2/auth"
    nginx.ingress.kubernetes.io/whitelist-source-range: "10.0.0.0/8"
    nginx.ingress.kubernetes.io/configuration-snippet: "more_set_headers 'X-Test: 1';"
    nginx.ingress.kubernetes.io/use-regex: "true"
spec:
  rules:
    - host: admin.example.com
      http:
        paths:
          - path: /api/v[0-9]+/users
            pathType: ImplementationSpecific
            backend:
              service:
                name: admin-svc
                port:
                  name: https-api
"""
    )
    rep_risky = convert_ingress_with_report([risky_ing])
    w_blob = "\n".join(rep_risky["warnings"])
    assert "auth-url" in w_blob
    assert "whitelist-source-range" in w_blob
    assert "configuration-snippet" in w_blob
    assert "RegularExpression" in w_blob
    assert "https-api" in w_blob
    assert "# MIGRATION-WARNING:" in rep_risky["yaml"]
    r_docs = list(yaml.safe_load_all(rep_risky["yaml"]))
    r_route = [d for d in r_docs if d["kind"] == "HTTPRoute"][0]
    assert r_route["spec"]["rules"][0]["matches"][0]["path"]["type"] == "RegularExpression"
    assert r_route["spec"]["rules"][0]["backendRefs"][0]["port"] is None

    print("PASS  migrate_ingress_to_gateway.py self-test (v1 ReferenceGrant, URLRewrite/Redirect/Timeout, auth-url/regex/named-port warnings verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Kubernetes Ingress YAML to Gateway API v1 manifests.")
    parser.add_argument("ingress_file", nargs="?", help="Path to Ingress YAML file")
    parser.add_argument("--gateway-name", default="platform-gateway")
    parser.add_argument("--gateway-namespace", default="infra-gateway")
    parser.add_argument("--gateway-class", default="istio")
    parser.add_argument("--json", action="store_true", help="Output structured JSON with yaml and warnings list")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.ingress_file:
        parser.print_help()
        return 1

    docs = list(yaml.safe_load_all(Path(args.ingress_file).read_text(encoding="utf-8")))
    report = convert_ingress_with_report(
        [d for d in docs if isinstance(d, dict)],
        gateway_name=args.gateway_name,
        gateway_ns=args.gateway_namespace,
        gateway_class=args.gateway_class,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for w in report["warnings"]:
            print(f"MIGRATION-WARNING: {w}", file=sys.stderr)
        print(report["yaml"], end="" if report["yaml"].endswith("\n") else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
