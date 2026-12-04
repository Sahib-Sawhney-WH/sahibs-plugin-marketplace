"""
End-to-End Pytest Suite for `plugins/k8s-platform` (`v1.1.0`)
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import yaml

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VAL_PATH = PLUGIN_ROOT / "skills" / "k8s-platform-review-and-validate" / "scripts" / "validate_k8s_platform.py"
MIG_PATH = PLUGIN_ROOT / "skills" / "k8s-gateway-api-and-mesh" / "scripts" / "migrate_ingress_to_gateway.py"
HOOK_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


val_mod = _load_mod("validate_k8s_platform", VAL_PATH)
mig_mod = _load_mod("migrate_ingress_to_gateway", MIG_PATH)


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestK8sPlatformValidator:
    def test_migrated_ingress_passes_gateway_api_validator(self, temp_dir):
        ing = yaml.safe_load(
            """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: payments
  namespace: payments
spec:
  tls:
    - hosts: [pay.example.com]
      secretName: pay-tls
  rules:
    - host: pay.example.com
      http:
        paths:
          - path: /v1
            pathType: Prefix
            backend:
              service:
                name: payments-api
                port:
                  number: 8443
"""
        )
        converted = mig_mod.convert_ingress_docs([ing])
        docs = list(yaml.safe_load_all(converted))
        grants = [d for d in docs if d["kind"] == "ReferenceGrant"]
        assert len(grants) == 1
        assert grants[0]["apiVersion"] == "gateway.networking.k8s.io/v1"

        out = temp_dir / "gateway.yaml"
        out.write_text(converted, encoding="utf-8")

        v = val_mod.K8sPlatformValidator()
        assert v.validate_paths([out])
        assert v.findings == []

    def test_reference_grant_v1_and_v1beta1_both_pass_zero_findings(self, temp_dir):
        good_grants = temp_dir / "grants.yaml"
        good_grants.write_text(
            """
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: checkout-route
  namespace: checkout
spec:
  rules:
    - backendRefs:
        - name: auth-svc
          namespace: auth
          port: 8080
        - name: ledger-svc
          namespace: ledger
          port: 9090
---
apiVersion: gateway.networking.k8s.io/v1
kind: ReferenceGrant
metadata:
  name: allow-checkout-v1
  namespace: auth
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: checkout
  to:
    - group: ""
      kind: Service
---
apiVersion: gateway.networking.k8s.io/v1beta1
kind: ReferenceGrant
metadata:
  name: allow-checkout-v1beta1
  namespace: ledger
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: checkout
  to:
    - group: ""
      kind: Service
""",
            encoding="utf-8",
        )
        v = val_mod.K8sPlatformValidator()
        assert v.validate_paths([good_grants])
        assert v.findings == []

        retired_grant = temp_dir / "retired_grant.yaml"
        retired_grant.write_text(
            """
apiVersion: gateway.networking.k8s.io/v1alpha2
kind: ReferencePolicy
metadata:
  name: old-policy
  namespace: auth
""",
            encoding="utf-8",
        )
        v_bad = val_mod.K8sPlatformValidator()
        assert not v_bad.validate_paths([retired_grant])
        assert any(f.code == "KPLAT-API-001" for f in v_bad.findings)

    def test_kyverno_clusterpolicy_emits_k8s_pol_001_while_cel_policies_pass(self, temp_dir):
        modern_policies = temp_dir / "modern-cel.yaml"
        modern_policies.write_text(
            r"""
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: deny-latest
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  validations:
    - expression: "object.spec.containers.all(c, !c.image.endsWith(':latest'))"
      message: "No :latest images."
---
apiVersion: policies.kyverno.io/v1
kind: ValidatingPolicy
metadata:
  name: require-non-root
spec:
  failurePolicy: Fail
  matchConstraints:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
  validations:
    - expression: "true"
---
apiVersion: policies.kyverno.io/v1
kind: ImageValidatingPolicy
metadata:
  name: verify-cosign
spec:
  failurePolicy: Fail
  matchConstraints:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
  attestors:
    - name: sigstore
      cosign:
        keyless:
          identities:
            - issuer: "https://token.actions.githubusercontent.com"
              subjectRegExp: "^https://github\\.com/acme/.*$"
""",
            encoding="utf-8",
        )
        v_modern = val_mod.K8sPlatformValidator()
        assert v_modern.validate_paths([modern_policies])
        assert v_modern.findings == []

        legacy_kyverno = temp_dir / "legacy-kyverno.yaml"
        legacy_kyverno.write_text(
            """
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata:
  name: legacy-require-labels
spec:
  failurePolicy: Ignore
  rules:
    - name: check-team
      match:
        any:
          - resources:
              kinds: ["Pod"]
""",
            encoding="utf-8",
        )
        v_legacy = val_mod.K8sPlatformValidator()
        assert v_legacy.validate_paths([legacy_kyverno])  # WARNING does not block CRITICAL exit
        pol_warnings = [f for f in v_legacy.findings if f.code == "K8S-POL-001"]
        assert len(pol_warnings) == 1
        assert pol_warnings[0].severity == "WARNING"
        assert "policies.kyverno.io/v1" in pol_warnings[0].fix
        assert "ValidatingAdmissionPolicy" in pol_warnings[0].fix

    def test_catches_cross_crd_hpa_keda_pdb_refgrant_and_pss_traps(self, temp_dir):
        bad = temp_dir / "platform-bugs.yaml"
        bad.write_text(
            """
apiVersion: karpenter.sh/v1alpha5
kind: Provisioner
metadata:
  name: old-prov
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: worker
  namespace: jobs
spec:
  template:
    spec:
      hostNetwork: true
      containers:
        - name: worker
          image: worker:latest
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: worker-pdb
  namespace: jobs
spec:
  minAvailable: "100%"
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: worker-hpa
  namespace: jobs
spec:
  scaleTargetRef:
    name: worker
---
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: worker-keda
  namespace: jobs
spec:
  scaleTargetRef:
    name: worker
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: worker-route
  namespace: jobs
spec:
  rules:
    - backendRefs:
        - name: core-svc
          namespace: core
          port: 80
""",
            encoding="utf-8",
        )
        v = val_mod.K8sPlatformValidator()
        assert not v.validate_paths([bad])
        codes = {f.code for f in v.findings}
        assert {"KPLAT-API-001", "KPLAT-SEC-001", "KPLAT-PDB-001", "KPLAT-KEDA-001", "KPLAT-GW-001"} <= codes

    def test_catches_privileged_cronjob_bare_pod_initcontainer_and_single_replica_pdb(self, temp_dir):
        cron_and_pod = temp_dir / "cron_pod.yaml"
        cron_and_pod.write_text(
            """
apiVersion: batch/v1
kind: CronJob
metadata:
  name: nightly
spec:
  schedule: "0 2 * * *"
  jobTemplate:
    spec:
      template:
        spec:
          hostNetwork: true
          containers:
            - name: c
              image: alpine:latest
              securityContext:
                privileged: true
---
apiVersion: v1
kind: Pod
metadata:
  name: debug-pod
spec:
  initContainers:
    - name: init
      image: busybox
  containers:
    - name: app
      image: ghcr.io/acme/app:1.0.0
      securityContext:
        runAsNonRoot: true
        allowPrivilegeEscalation: false
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: solo
  namespace: apps
spec:
  replicas: 1
  template:
    metadata:
      labels:
        app: solo
    spec:
      securityContext:
        runAsNonRoot: true
      containers:
        - name: app
          image: ghcr.io/acme/solo:1.0.0
          securityContext:
            allowPrivilegeEscalation: false
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: solo-pdb
  namespace: apps
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app: solo
""",
            encoding="utf-8",
        )
        v = val_mod.K8sPlatformValidator()
        assert not v.validate_paths([cron_and_pod])
        msgs = "\n".join(f.message for f in v.findings)
        assert "CronJob" in msgs
        assert "Pod" in msgs
        assert "replicas: 1" in msgs


class TestIngressToGatewayConverter:
    def test_portable_rewrite_ssl_redirect_and_timeout_translations(self):
        ing = yaml.safe_load(
            """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: portal
  namespace: web
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
    nginx.ingress.kubernetes.io/rewrite-target: /
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
    nginx.ingress.kubernetes.io/proxy-read-timeout: "90"
spec:
  tls:
    - hosts: [portal.example.com]
      secretName: portal-tls
  rules:
    - host: portal.example.com
      http:
        paths:
          - path: /app
            pathType: Prefix
            backend:
              service:
                name: portal-svc
                port:
                  number: 3000
"""
        )
        report = mig_mod.convert_ingress_with_report([ing])
        assert report["warnings"] == []
        docs = list(yaml.safe_load_all(report["yaml"]))
        gw = docs[0]
        assert gw["metadata"]["annotations"]["cert-manager.io/cluster-issuer"] == "letsencrypt-prod"
        routes = [d for d in docs if d["kind"] == "HTTPRoute"]
        assert len(routes) == 2
        assert routes[0]["metadata"]["name"] == "portal-https-redirect"
        assert routes[0]["spec"]["rules"][0]["filters"][0]["requestRedirect"]["scheme"] == "https"
        rule = routes[1]["spec"]["rules"][0]
        assert rule["filters"][0]["urlRewrite"]["path"]["replacePrefixMatch"] == "/"
        assert rule["timeouts"]["request"] == "90s"

    def test_security_annotations_auth_url_mtls_whitelist_ratelimit_snippets_emit_warnings(self, temp_dir):
        ing_file = temp_dir / "sec-ingress.yaml"
        ing_file.write_text(
            """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: internal-admin
  namespace: admin
  annotations:
    nginx.ingress.kubernetes.io/auth-url: "https://oauth2-proxy.auth.svc/oauth2/auth"
    nginx.ingress.kubernetes.io/auth-signin: "https://oauth2-proxy.auth.svc/oauth2/start"
    nginx.ingress.kubernetes.io/auth-tls-secret: "admin/client-ca"
    nginx.ingress.kubernetes.io/whitelist-source-range: "10.20.0.0/16"
    nginx.ingress.kubernetes.io/limit-rps: "25"
    nginx.ingress.kubernetes.io/configuration-snippet: "more_set_headers 'X-Frame: DENY';"
    nginx.ingress.kubernetes.io/server-snippet: "client_header_buffer_size 64k;"
spec:
  rules:
    - host: admin.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: admin-ui
                port:
                  number: 8080
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [sys.executable, str(MIG_PATH), str(ing_file), "--json"],
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        payload = json.loads(proc.stdout)
        assert payload["warning_count"] == 7
        joined_warnings = "\n".join(payload["warnings"])
        for expected_ann in (
            "auth-url",
            "auth-signin",
            "auth-tls-secret",
            "whitelist-source-range",
            "limit-rps",
            "configuration-snippet",
            "server-snippet",
        ):
            assert expected_ann in joined_warnings
            assert f"# MIGRATION-WARNING:" in payload["yaml"]

        # Verify CLI default mode writes MIGRATION-WARNING lines to stderr
        proc_stderr = subprocess.run(
            [sys.executable, str(MIG_PATH), str(ing_file)],
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        assert "MIGRATION-WARNING:" in proc_stderr.stderr
        assert "auth-url" in proc_stderr.stderr

    def test_regex_paths_and_named_service_ports_emit_warnings_and_placeholders(self, temp_dir):
        ing = yaml.safe_load(
            """
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: users-api
  namespace: users
  annotations:
    nginx.ingress.kubernetes.io/use-regex: "true"
spec:
  rules:
    - host: api.example.com
      http:
        paths:
          - path: /v[0-9]+/users/(.*)
            pathType: ImplementationSpecific
            backend:
              service:
                name: users-svc
                port:
                  name: https-api
"""
        )
        warnings_list: list[str] = []
        rendered = mig_mod.convert_ingress_docs([ing], warnings_out=warnings_list)
        w_text = "\n".join(warnings_list)
        assert "RegularExpression" in w_text
        assert "https-api" in w_text
        assert "port: null # MIGRATION-WARNING:" in rendered

        parsed = list(yaml.safe_load_all(rendered))
        route = [d for d in parsed if d["kind"] == "HTTPRoute"][0]
        assert route["spec"]["rules"][0]["matches"][0]["path"]["type"] == "RegularExpression"
        assert route["spec"]["rules"][0]["backendRefs"][0]["port"] is None

        # Validator blocks unresolved `port: null` placeholder until numeric port is filled in
        out_file = temp_dir / "unresolved-route.yaml"
        out_file.write_text(rendered, encoding="utf-8")
        v = val_mod.K8sPlatformValidator()
        assert not v.validate_paths([out_file])
        assert any(f.code == "KPLAT-GW-001" and "non-numeric" in f.message for f in v.findings)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook test")
class TestK8sPlatformHook:
    def test_hook_flags_deadlock_pdb_on_edit(self, temp_dir):
        pdb = temp_dir / "pdb.yaml"
        pdb.write_text(
            "apiVersion: policy/v1\nkind: PodDisruptionBudget\nmetadata:\n  name: bad\nspec:\n  maxUnavailable: 0\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(pdb)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "KPLAT-PDB-001" in out["hookSpecificOutput"]["additionalContext"]

    def test_hook_allows_gateway_v1_reference_grant_cleanly(self, temp_dir):
        grant = temp_dir / "refgrant-v1.yaml"
        grant.write_text(
            """apiVersion: gateway.networking.k8s.io/v1
kind: ReferenceGrant
metadata:
  name: allow-gateway-tls
  namespace: orders
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: Gateway
      namespace: infra-gateway
  to:
    - group: ""
      kind: Secret
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(grant)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        assert proc.stdout == ""

    def test_hook_surfaces_k8s_pol_001_on_legacy_kyverno_clusterpolicy(self, temp_dir):
        cpol = temp_dir / "clusterpolicy.yaml"
        cpol.write_text(
            """apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata:
  name: old-jmespath
spec:
  failurePolicy: Ignore
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(cpol)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "K8S-POL-001" in out["hookSpecificOutput"]["additionalContext"]

    def test_hook_and_single_file_validator_discover_sibling_referencegrant_without_false_positive(self, temp_dir):
        grant = temp_dir / "referencegrant.yaml"
        grant.write_text(
            """apiVersion: gateway.networking.k8s.io/v1
kind: ReferenceGrant
metadata:
  name: allow-edge-routes
  namespace: orders
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: edge
  to:
    - group: ""
      kind: Service
""",
            encoding="utf-8",
        )
        route = temp_dir / "httproute.yaml"
        route.write_text(
            """apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: orders-route
  namespace: edge
spec:
  rules:
    - backendRefs:
        - name: orders-svc
          namespace: orders
          port: 8080
""",
            encoding="utf-8",
        )
        v = val_mod.K8sPlatformValidator()
        assert v.validate_paths([route]) is True
        assert v.findings == []

        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(route)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        assert proc.stdout == ""
