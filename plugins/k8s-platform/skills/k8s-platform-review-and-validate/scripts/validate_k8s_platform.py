#!/usr/bin/env python3
"""
Kubernetes Platform Engineering Multi-CRD Validator (v1.0)
Validates Gateway API v1, Argo CD, KEDA, Karpenter v1, External Secrets, Cert-Manager,
Restricted Pod Security Standards, PodDisruptionBudgets, and Kyverno / Admission policies.

Enforces:
  - KPLAT-API-001:  Retired `apiVersion` or removed `kind` (`karpenter.sh/v1alpha5` `Provisioner`, `gateway.networking.k8s.io/v1alpha2`, `external-secrets.io/v1alpha1`, `networking.k8s.io/v1beta1` `Ingress`)
  - KPLAT-SEC-001:  `privileged: true`, `hostNetwork: true`, `:latest` image tag, or missing `runAsNonRoot` / `allowPrivilegeEscalation: false`
  - KPLAT-PDB-001:  Node-drain deadlock `PodDisruptionBudget` (`maxUnavailable: 0` / `"0%"` or `minAvailable: "100%"`)
  - KPLAT-GW-001:   Cross-namespace `HTTPRoute` / `GRPCRoute` `backendRefs` without matching `ReferenceGrant` in target namespace
  - KPLAT-KEDA-001: Both `HorizontalPodAutoscaler` and KEDA `ScaledObject` targeting the same workload
  - KPLAT-ARGO-001: Argo CD `Application` syncing CRD paths without `ServerSideApply=true`
  - KPLAT-ESO-001:  `ExternalSecret` missing `secretStoreRef` or setting `refreshInterval: "0"`
  - KPLAT-ADM-001:  `ValidatingWebhookConfiguration` / Kyverno `ClusterPolicy` with `failurePolicy: Fail` missing `kube-system` exclusion
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Set, Tuple

import yaml

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
RETIRED_API_VERSIONS: Dict[str, str] = {
    "gateway.networking.k8s.io/v1alpha2": "gateway.networking.k8s.io/v1 (or v1beta1 for ReferenceGrant)",
    "karpenter.sh/v1alpha5": "karpenter.sh/v1 (NodePool)",
    "karpenter.k8s.aws/v1alpha1": "karpenter.k8s.aws/v1 (EC2NodeClass)",
    "external-secrets.io/v1alpha1": "external-secrets.io/v1beta1 or external-secrets.io/v1",
    "kubernetes-client.io/v1": "external-secrets.io/v1beta1 (ExternalSecret)",
    "certmanager.k8s.io/v1alpha1": "cert-manager.io/v1",
    "cert-manager.io/v1alpha2": "cert-manager.io/v1",
    "networking.k8s.io/v1beta1": "gateway.networking.k8s.io/v1 (HTTPRoute) or networking.k8s.io/v1",
    "extensions/v1beta1": "apps/v1 or gateway.networking.k8s.io/v1",
}


@dataclass
class K8sFinding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


class K8sPlatformValidator:
    def __init__(self) -> None:
        self.findings: List[K8sFinding] = []
        self._hpa_targets: Dict[Tuple[str, str], str] = {}
        self._keda_targets: Dict[Tuple[str, str], str] = {}
        self._cross_ns_backends: List[Tuple[str, str, str, str]] = []  # (from_ns, to_ns, kind, loc)
        self._ref_grants: Set[Tuple[str, str]] = set()  # (from_ns, target_ns)

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(K8sFinding(code, severity, location, message, why, fix))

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
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        self._hpa_targets.clear()
        self._keda_targets.clear()
        self._cross_ns_backends.clear()
        self._ref_grants.clear()

        for f in files:
            self._validate_file(f)

        self._run_cross_resource_checks()
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        try:
            raw = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return
        if "{{" in raw:
            return
        try:
            docs = list(yaml.safe_load_all(raw))
        except Exception as exc:  # noqa: BLE001
            self.add("PARSE-001", "CRITICAL", str(filepath), f"YAML parse error: {exc}", "Invalid YAML.", "Fix syntax.")
            return

        for idx, doc in enumerate(docs, start=1):
            if not isinstance(doc, dict):
                continue
            self._validate_doc(doc, f"{filepath}#doc{idx}")

    def _validate_doc(self, doc: Dict[str, Any], loc: str) -> None:
        api = str(doc.get("apiVersion", ""))
        kind = str(doc.get("kind", ""))
        meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
        name = str(meta.get("name", "<unnamed>"))
        ns = str(meta.get("namespace", "default"))
        spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}

        if api in RETIRED_API_VERSIONS:
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                f"{loc}:{api}",
                f"`{kind}` `{name}` uses retired `apiVersion: {api}`",
                "Removed or deprecated API versions are rejected by modern Kubernetes clusters.",
                f"Upgrade to `{RETIRED_API_VERSIONS[api]}`.",
            )
        if kind == "Provisioner" and "karpenter" in api:
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"Removed Karpenter `Provisioner` `{name}` used",
                "Karpenter v1 replaced `Provisioner` with `karpenter.sh/v1` `NodePool`.",
                "Migrate to `apiVersion: karpenter.sh/v1` `kind: NodePool`.",
            )

        if kind in {"Deployment", "StatefulSet", "DaemonSet", "Job"}:
            self._check_workload_security(kind, name, spec, loc)
        elif kind == "PodDisruptionBudget":
            self._check_pdb(name, spec, loc)
        elif kind in {"HTTPRoute", "GRPCRoute"}:
            self._check_route(kind, name, ns, spec, loc)
        elif kind == "ReferenceGrant":
            self._record_reference_grant(ns, spec)
        elif kind == "HorizontalPodAutoscaler":
            tgt = (spec.get("scaleTargetRef") or {}).get("name")
            if tgt:
                self._hpa_targets[(ns, str(tgt))] = loc
        elif kind == "ScaledObject":
            tgt = (spec.get("scaleTargetRef") or {}).get("name")
            if tgt:
                self._keda_targets[(ns, str(tgt))] = loc
        elif kind == "Application" and api.startswith("argoproj.io/"):
            self._check_argo_app(name, spec, loc)
        elif kind == "ExternalSecret":
            self._check_external_secret(name, spec, loc)
        elif kind in {"ValidatingWebhookConfiguration", "ClusterPolicy"}:
            self._check_admission(kind, name, doc, spec, loc)

    def _check_workload_security(self, kind: str, name: str, spec: Dict[str, Any], loc: str) -> None:
        tpl_spec = ((spec.get("template") or {}).get("spec")) if isinstance(spec.get("template"), dict) else {}
        if not isinstance(tpl_spec, dict):
            return
        if tpl_spec.get("hostNetwork") is True or tpl_spec.get("hostPID") is True:
            self.add(
                "KPLAT-SEC-001",
                "CRITICAL",
                f"{loc}:spec.template.spec",
                f"`{kind}` `{name}` enables `hostNetwork` or `hostPID`",
                "Breaks pod network/process namespace isolation and fails Restricted Pod Security Standards.",
                "Remove `hostNetwork: true` / `hostPID: true` on application workloads.",
            )
        pod_sc = tpl_spec.get("securityContext") if isinstance(tpl_spec.get("securityContext"), dict) else {}
        pod_non_root = pod_sc.get("runAsNonRoot") is True

        for c in tpl_spec.get("containers") or []:
            if not isinstance(c, dict):
                continue
            cname = str(c.get("name", "app"))
            img = str(c.get("image", ""))
            if img.endswith(":latest") or (img and ":" not in img and "@" not in img):
                self.add(
                    "KPLAT-SEC-001",
                    "CRITICAL",
                    f"{loc}:container.{cname}.image",
                    f"Container `{cname}` in `{name}` uses mutable image tag `{img}`",
                    "Mutable `:latest` tags break reproducible rollbacks and supply-chain verification.",
                    "Pin an immutable semantic version tag or `@sha256:...` digest.",
                )
            csc = c.get("securityContext") if isinstance(c.get("securityContext"), dict) else {}
            if csc.get("privileged") is True:
                self.add(
                    "KPLAT-SEC-001",
                    "CRITICAL",
                    f"{loc}:container.{cname}.securityContext",
                    f"Container `{cname}` in `{name}` runs with `privileged: true`",
                    "Grants full host root capabilities and trivial container escape.",
                    "Set `privileged: false`, `allowPrivilegeEscalation: false`, and `capabilities.drop: [\"ALL\"]`.",
                )
            if csc.get("allowPrivilegeEscalation") is not False or not (pod_non_root or csc.get("runAsNonRoot") is True):
                self.add(
                    "KPLAT-SEC-001",
                    "CRITICAL",
                    f"{loc}:container.{cname}.securityContext",
                    f"Container `{cname}` in `{name}` omits `runAsNonRoot: true` or `allowPrivilegeEscalation: false`",
                    "Violates Kubernetes Restricted Pod Security Standards (`pod-security.kubernetes.io/enforce: restricted`).",
                    "Set `runAsNonRoot: true` and `allowPrivilegeEscalation: false`.",
                )

    def _check_pdb(self, name: str, spec: Dict[str, Any], loc: str) -> None:
        max_unavail = spec.get("maxUnavailable")
        min_avail = spec.get("minAvailable")
        if max_unavail in (0, "0", "0%") or str(min_avail).strip() == "100%":
            self.add(
                "KPLAT-PDB-001",
                "CRITICAL",
                loc,
                f"`PodDisruptionBudget` `{name}` sets zero voluntary disruptions (`maxUnavailable={max_unavail}`, `minAvailable={min_avail}`)",
                "Permanently blocks `kubectl drain`, node OS patching, and Karpenter consolidation.",
                "Set `maxUnavailable: 1` (or `\"25%\"`) and run `replicas >= 2`.",
            )

    def _check_route(self, kind: str, name: str, ns: str, spec: Dict[str, Any], loc: str) -> None:
        for rule in spec.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            for bref in rule.get("backendRefs") or []:
                if isinstance(bref, dict) and bref.get("namespace") and str(bref["namespace"]) != ns:
                    self._cross_ns_backends.append((ns, str(bref["namespace"]), kind, f"{loc}:{name}"))

    def _record_reference_grant(self, ns: str, spec: Dict[str, Any]) -> None:
        for frm in spec.get("from") or []:
            if isinstance(frm, dict) and frm.get("namespace"):
                self._ref_grants.add((str(frm["namespace"]), ns))

    def _check_argo_app(self, name: str, spec: Dict[str, Any], loc: str) -> None:
        src_path = str(((spec.get("source") or {}).get("path")) or "")
        sync_opts = ((spec.get("syncPolicy") or {}).get("syncOptions")) or []
        if "crd" in src_path.lower() and "ServerSideApply=true" not in sync_opts:
            self.add(
                "KPLAT-ARGO-001",
                "WARNING",
                loc,
                f"Argo CD `Application` `{name}` syncs CRD path `{src_path}` without `ServerSideApply=true`",
                "Client-side apply fails when CRD OpenAPI schemas exceed Kubernetes's 262 KB annotation limit.",
                "Add `ServerSideApply=true` under `spec.syncPolicy.syncOptions`.",
            )

    def _check_external_secret(self, name: str, spec: Dict[str, Any], loc: str) -> None:
        if "secretStoreRef" not in spec:
            self.add("KPLAT-ESO-001", "WARNING", loc, f"`ExternalSecret` `{name}` omits `secretStoreRef`", "External Secrets Operator cannot resolve the upstream secret backend.", "Specify `spec.secretStoreRef.name` and `kind`.")
        elif str(spec.get("refreshInterval", "1h")).strip() in {"0", "0s"}:
            self.add("KPLAT-ESO-001", "WARNING", loc, f"`ExternalSecret` `{name}` disables rotation (`refreshInterval: 0`)", "Rotated cloud credentials will never propagate to the Kubernetes `Secret`.", "Set `refreshInterval: 1h` (or appropriate rotation cadence).")

    def _check_admission(self, kind: str, name: str, doc: Dict[str, Any], spec: Dict[str, Any], loc: str) -> None:
        raw_str = json.dumps(doc)
        if kind == "ValidatingWebhookConfiguration":
            for wh in doc.get("webhooks") or []:
                if isinstance(wh, dict) and wh.get("failurePolicy") == "Fail" and "kube-system" not in json.dumps(wh):
                    self.add(
                        "KPLAT-ADM-001",
                        "WARNING",
                        loc,
                        f"`ValidatingWebhookConfiguration` `{name}` sets `failurePolicy: Fail` without excluding `kube-system`",
                        "If webhook pods go down during node recovery, `kube-system` CNI/CoreDNS pods cannot start (cluster deadlock).",
                        "Add a `namespaceSelector` excluding `kubernetes.io/metadata.name: kube-system`.",
                    )
                    break
        elif kind == "ClusterPolicy":
            if spec.get("failurePolicy") == "Fail" and "kube-system" not in raw_str:
                self.add(
                    "KPLAT-ADM-001",
                    "WARNING",
                    loc,
                    f"Kyverno `ClusterPolicy` `{name}` sets `failurePolicy: Fail` without excluding `kube-system`",
                    "Risks blocking critical `kube-system` pods when Kyverno admission replicas restart.",
                    "Exclude `kube-system` in `exclude.any[].resources.namespaces`.",
                )

    def _run_cross_resource_checks(self) -> None:
        for key, keda_loc in self._keda_targets.items():
            if key in self._hpa_targets:
                ns, tgt = key
                self.add(
                    "KPLAT-KEDA-001",
                    "CRITICAL",
                    keda_loc,
                    f"Both `HorizontalPodAutoscaler` and KEDA `ScaledObject` target `{ns}/{tgt}`",
                    "KEDA creates and manages its own HPA; attaching a second manual HPA causes continuous replica thrashing.",
                    f"Delete the standalone `HorizontalPodAutoscaler` targeting `{tgt}` and configure scaling exclusively on `ScaledObject`.",
                )

        for from_ns, to_ns, kind, rloc in self._cross_ns_backends:
            if (from_ns, to_ns) not in self._ref_grants:
                self.add(
                    "KPLAT-GW-001",
                    "CRITICAL",
                    rloc,
                    f"`{kind}` in `{from_ns}` routes to `backendRefs` in `{to_ns}` without a `ReferenceGrant` in `{to_ns}`",
                    "Gateway API blocks cross-namespace backend references unless explicitly permitted by a `ReferenceGrant`.",
                    f"Add a `gateway.networking.k8s.io/v1beta1` `ReferenceGrant` in namespace `{to_ns}` allowing `{from_ns}` `{kind}`.",
                )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good = root / "good.yaml"
        good.write_text(
            """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders
  namespace: orders
spec:
  template:
    spec:
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: app
          image: ghcr.io/acme/orders:1.2.3
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: orders-pdb
  namespace: orders
spec:
  maxUnavailable: 1
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: orders-route
  namespace: orders
spec:
  rules:
    - backendRefs:
        - name: shared-auth
          namespace: auth
          port: 8080
---
apiVersion: gateway.networking.k8s.io/v1beta1
kind: ReferenceGrant
metadata:
  name: allow-orders
  namespace: auth
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: orders
  to:
    - group: ""
      kind: Service
""",
            encoding="utf-8",
        )
        v_good = K8sPlatformValidator()
        assert v_good.validate_paths([good]) and v_good.findings == [], f"Unexpected: {v_good.findings}"

        bad = root / "bad.yaml"
        bad.write_text(
            """
apiVersion: karpenter.sh/v1alpha5
kind: Provisioner
metadata:
  name: legacy
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: insecure-app
  namespace: apps
spec:
  template:
    spec:
      containers:
        - name: app
          image: nginx:latest
          securityContext:
            privileged: true
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: deadlock-pdb
  namespace: apps
spec:
  maxUnavailable: 0
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: cross-ns
  namespace: apps
spec:
  rules:
    - backendRefs:
        - name: billing-svc
          namespace: billing
          port: 80
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: app-hpa
  namespace: apps
spec:
  scaleTargetRef:
    name: insecure-app
---
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: app-keda
  namespace: apps
spec:
  scaleTargetRef:
    name: insecure-app
---
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: crds-app
spec:
  source:
    path: charts/crds
  syncPolicy:
    syncOptions: []
---
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: no-store
spec: {}
---
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata:
  name: risky-pol
spec:
  failurePolicy: Fail
""",
            encoding="utf-8",
        )
        v_bad = K8sPlatformValidator()
        assert not v_bad.validate_paths([bad])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "KPLAT-API-001",
            "KPLAT-SEC-001",
            "KPLAT-PDB-001",
            "KPLAT-GW-001",
            "KPLAT-KEDA-001",
            "KPLAT-ARGO-001",
            "KPLAT-ESO-001",
            "KPLAT-ADM-001",
        ):
            assert expected in codes, f"Missing {expected} in {codes}"

    print("PASS  validate_k8s_platform.py self-test (Gateway API, PDB, KEDA/HPA, Argo CD, ESO, PSS & Admission checks verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Kubernetes & CNCF platform manifests.")
    parser.add_argument("paths", nargs="*", help="YAML files or directories")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = K8sPlatformValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# K8s Platform Engineering Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
