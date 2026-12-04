#!/usr/bin/env python3
"""
Kubernetes Platform Engineering Multi-CRD Validator (v1.1.0)
Validates Gateway API v1.5 (including v1 and v1beta1 ReferenceGrant), Argo CD, KEDA, Karpenter v1,
External Secrets v1, Cert-Manager v1, Restricted Pod Security Standards (across Pod, CronJob,
Deployment, StatefulSet, DaemonSet, Job, ReplicaSet, initContainers, and ephemeralContainers),
PodDisruptionBudgets, and CEL/Kyverno admission policies.

Enforces:
  - KPLAT-API-001:  Retired/invalid `apiVersion` or removed `kind` (`karpenter.sh/v1alpha5` `Provisioner`, `EC2NodeClass` under `karpenter.sh/v1`, ESO `v1alpha1`/`v1beta1`, `networking.k8s.io/v1beta1` `Ingress`, `ReferencePolicy`)
  - KPLAT-SEC-001:  `privileged: true`, `hostNetwork`/`hostPID`/`hostIPC: true`, `:latest`/untagged image, or missing `runAsNonRoot` / `allowPrivilegeEscalation: false`
  - KPLAT-PDB-001:  Node-drain deadlock `PodDisruptionBudget` (`maxUnavailable: 0`/`"0%"`, `minAvailable: "100%"`, both fields set, or `minAvailable >= replicas`)
  - KPLAT-GW-001:   Cross-namespace `HTTPRoute`/`GRPCRoute` `backendRefs` or `Gateway` `certificateRefs` without matching `ReferenceGrant` in target namespace, or unresolved `port: null` backendRef
  - KPLAT-KEDA-001: Both `HorizontalPodAutoscaler` and KEDA `ScaledObject` targeting the same workload
  - KPLAT-ARGO-001: Argo CD `Application` / `ApplicationSet` syncing CRD paths without `ServerSideApply=true`
  - KPLAT-ESO-001:  `ExternalSecret` missing `secretStoreRef.name` or setting `refreshInterval: "0"` without `CreatedOnce`/`OnChange`
  - KPLAT-ADM-001:  `ValidatingWebhookConfiguration` / `MutatingWebhookConfiguration` / Kyverno policy with `failurePolicy: Fail` missing `kube-system` exclusion
  - K8S-POL-001:    Legacy JMESPath `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy` (deprecated in Kyverno 1.17, removed in 1.20) instead of `policies.kyverno.io/v1` `ValidatingPolicy` or `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy`
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import yaml

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
HELM_CONTROL_RE = re.compile(r"\{\{-?\s*(?:if|range|with|define|include|template)\b")
RETIRED_API_VERSIONS: Dict[str, str] = {
    "gateway.networking.k8s.io/v1alpha2": "gateway.networking.k8s.io/v1 (Gateway, HTTPRoute, GRPCRoute, ReferenceGrant)",
    "karpenter.sh/v1alpha5": "karpenter.sh/v1 (NodePool)",
    "karpenter.sh/v1beta1": "karpenter.sh/v1 (NodePool)",
    "karpenter.k8s.aws/v1alpha1": "karpenter.k8s.aws/v1 (EC2NodeClass)",
    "karpenter.k8s.aws/v1beta1": "karpenter.k8s.aws/v1 (EC2NodeClass)",
    "kubernetes-client.io/v1": "external-secrets.io/v1 (ExternalSecret)",
    "certmanager.k8s.io/v1alpha1": "cert-manager.io/v1",
    "cert-manager.io/v1alpha2": "cert-manager.io/v1",
    "networking.k8s.io/v1beta1": "gateway.networking.k8s.io/v1 (HTTPRoute) or networking.k8s.io/v1",
    "extensions/v1beta1": "apps/v1 or gateway.networking.k8s.io/v1",
    "policy/v1beta1": "policy/v1 (PodDisruptionBudget)",
    "autoscaling/v2beta1": "autoscaling/v2 (HorizontalPodAutoscaler)",
    "autoscaling/v2beta2": "autoscaling/v2 (HorizontalPodAutoscaler)",
    "batch/v1beta1": "batch/v1 (CronJob)",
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
        self._hpa_targets: Dict[Tuple[str, str, str], str] = {}
        self._keda_targets: Dict[Tuple[str, str, str], str] = {}
        # (from_ns, from_kind, to_ns, to_kind, to_name, loc)
        self._cross_ns_refs: List[Tuple[str, str, str, str, str, str]] = []
        # list of (from_ns, from_kind, target_ns, to_kind, optional_to_name)
        self._ref_grants: List[Tuple[str, str, str, str, str]] = []
        # (ns, labels_tuple, replicas)
        self._workloads: List[Tuple[str, Dict[str, str], int]] = []
        # (ns, match_labels, min_avail_int, pdb_name, loc)
        self._pdbs: List[Tuple[str, Dict[str, str], int, str, str]] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(K8sFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        sibling_grant_files: List[Path] = []
        seen_files: set[Path] = set()
        for p in paths:
            if p.is_file():
                resolved = p.resolve()
                files.append(p)
                seen_files.add(resolved)
                for sib in sorted(p.parent.iterdir()):
                    if sib.is_file() and sib.suffix.lower() in {".yaml", ".yml"} and sib.resolve() not in seen_files:
                        sibling_grant_files.append(sib)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in {".yaml", ".yml"}:
                            files.append(item)
                            seen_files.add(item.resolve())
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        self._hpa_targets.clear()
        self._keda_targets.clear()
        self._cross_ns_refs.clear()
        self._ref_grants.clear()
        self._workloads.clear()
        self._pdbs.clear()

        for f in files:
            self._validate_file(f)

        for sib in sibling_grant_files:
            if sib.resolve() not in seen_files:
                self._collect_grants_only(sib)

        self._run_cross_resource_checks()
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _collect_grants_only(self, filepath: Path) -> None:
        try:
            docs = list(yaml.safe_load_all(filepath.read_text(encoding="utf-8")))
        except (OSError, yaml.YAMLError):
            return
        for doc in docs:
            if not isinstance(doc, dict) or doc.get("kind") != "ReferenceGrant":
                continue
            meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
            ns = str(meta.get("namespace", "default"))
            spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
            self._record_reference_grant(ns, spec)

    def _validate_file(self, filepath: Path) -> None:
        try:
            raw = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return
        try:
            docs = list(yaml.safe_load_all(raw))
        except Exception as exc:  # noqa: BLE001
            if HELM_CONTROL_RE.search(raw):
                return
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
        elif kind in {"Provisioner", "AWSNodeTemplate"} and "karpenter" in api:
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"Removed Karpenter `{kind}` `{name}` used",
                "Karpenter v1 replaced `Provisioner` / `AWSNodeTemplate` with `karpenter.sh/v1` `NodePool` and `karpenter.k8s.aws/v1` `EC2NodeClass`.",
                "Migrate to `apiVersion: karpenter.sh/v1` `kind: NodePool` and provider `*NodeClass`.",
            )
        elif kind == "EC2NodeClass" and api == "karpenter.sh/v1":
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"`EC2NodeClass` `{name}` uses wrong group `karpenter.sh/v1`",
                "Provider NodeClasses live in provider API groups, not core `karpenter.sh/v1`.",
                "Set `apiVersion: karpenter.k8s.aws/v1`.",
            )
        elif kind == "AKSNodeClass" and api == "karpenter.sh/v1":
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"`AKSNodeClass` `{name}` uses wrong group `karpenter.sh/v1`",
                "Azure Karpenter `AKSNodeClass` lives in `karpenter.azure.com`, not `karpenter.sh/v1`.",
                "Set `apiVersion: karpenter.azure.com/v1beta1`.",
            )
        elif kind in {"Gateway", "GatewayClass", "HTTPRoute"} and api == "gateway.networking.k8s.io/v1beta1":
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"`{kind}` `{name}` uses legacy `gateway.networking.k8s.io/v1beta1`",
                f"`{kind}` graduated to `gateway.networking.k8s.io/v1`.",
                "Upgrade `apiVersion` to `gateway.networking.k8s.io/v1`.",
            )
        elif kind == "ReferencePolicy":
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"Removed Gateway API `ReferencePolicy` `{name}` used",
                "`ReferencePolicy` (`v1alpha2`) was replaced by `ReferenceGrant` (`gateway.networking.k8s.io/v1` in Gateway API v1.5+, or `v1beta1` on older clusters).",
                "Migrate to `apiVersion: gateway.networking.k8s.io/v1` `kind: ReferenceGrant`.",
            )
        elif kind == "ReferenceGrant" and api not in {"gateway.networking.k8s.io/v1", "gateway.networking.k8s.io/v1beta1"}:
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"`ReferenceGrant` `{name}` uses unsupported `apiVersion: {api}`",
                "Gateway API v1.5+ serves `ReferenceGrant` under `gateway.networking.k8s.io/v1` (with `v1beta1` supported on older clusters).",
                "Set `apiVersion: gateway.networking.k8s.io/v1` (or `gateway.networking.k8s.io/v1beta1` on pre-v1.5 clusters).",
            )
        elif kind in {"ExternalSecret", "SecretStore", "ClusterSecretStore"} and api == "external-secrets.io/v1alpha1":
            self.add(
                "KPLAT-API-001",
                "CRITICAL",
                loc,
                f"`{kind}` `{name}` uses removed `external-secrets.io/v1alpha1`",
                "External Secrets Operator removed `v1alpha1` for ExternalSecret and SecretStore.",
                "Upgrade to `apiVersion: external-secrets.io/v1`.",
            )
        elif kind in {"ExternalSecret", "SecretStore", "ClusterSecretStore"} and api == "external-secrets.io/v1beta1":
            self.add(
                "KPLAT-API-001",
                "WARNING",
                loc,
                f"`{kind}` `{name}` uses `external-secrets.io/v1beta1` (removed in ESO v0.17+)",
                "External Secrets Operator v0.17.0+ stopped serving `v1beta1` in favor of `external-secrets.io/v1`.",
                "Upgrade `apiVersion` to `external-secrets.io/v1`.",
            )

        if kind in {"Deployment", "StatefulSet", "DaemonSet", "Job", "ReplicaSet", "Pod", "CronJob"}:
            self._check_workload_security(kind, name, ns, spec, loc)
        elif kind == "PodDisruptionBudget":
            self._check_pdb(name, ns, spec, loc)
        elif kind == "Gateway":
            self._check_gateway(name, ns, spec, loc)
        elif kind in {"HTTPRoute", "GRPCRoute"}:
            self._check_route(kind, name, ns, spec, loc)
        elif kind == "ReferenceGrant" and api in {"gateway.networking.k8s.io/v1", "gateway.networking.k8s.io/v1beta1"}:
            self._record_reference_grant(ns, spec)
        elif kind == "HorizontalPodAutoscaler":
            ref = spec.get("scaleTargetRef") if isinstance(spec.get("scaleTargetRef"), dict) else {}
            tgt = ref.get("name")
            tkind = str(ref.get("kind", "Deployment"))
            if tgt:
                self._hpa_targets[(ns, tkind, str(tgt))] = loc
        elif kind == "ScaledObject":
            ref = spec.get("scaleTargetRef") if isinstance(spec.get("scaleTargetRef"), dict) else {}
            tgt = ref.get("name")
            tkind = str(ref.get("kind", "Deployment"))
            if tgt:
                self._keda_targets[(ns, tkind, str(tgt))] = loc
        elif kind in {"Application", "ApplicationSet"} and api.startswith("argoproj.io/"):
            self._check_argo_app(kind, name, spec, loc)
        elif kind == "ExternalSecret":
            self._check_external_secret(name, spec, loc)
        elif kind in {
            "ValidatingWebhookConfiguration",
            "MutatingWebhookConfiguration",
            "ClusterPolicy",
            "Policy",
            "CleanupPolicy",
            "ClusterCleanupPolicy",
            "ValidatingPolicy",
            "MutatingPolicy",
            "ImageValidatingPolicy",
        }:
            self._check_admission(api, kind, name, doc, spec, loc)

    def _extract_pod_spec_and_labels(self, kind: str, spec: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Dict[str, str]]:
        if kind == "Pod":
            return spec, {}
        if kind == "CronJob":
            jt = spec.get("jobTemplate") if isinstance(spec.get("jobTemplate"), dict) else {}
            jt_spec = jt.get("spec") if isinstance(jt.get("spec"), dict) else {}
            tpl = jt_spec.get("template") if isinstance(jt_spec.get("template"), dict) else {}
            pod_spec = tpl.get("spec") if isinstance(tpl.get("spec"), dict) else None
            tpl_meta = tpl.get("metadata") if isinstance(tpl.get("metadata"), dict) else {}
            labels = tpl_meta.get("labels") if isinstance(tpl_meta.get("labels"), dict) else {}
            return pod_spec, {str(k): str(v) for k, v in labels.items()}
        tpl = spec.get("template") if isinstance(spec.get("template"), dict) else {}
        pod_spec = tpl.get("spec") if isinstance(tpl.get("spec"), dict) else None
        tpl_meta = tpl.get("metadata") if isinstance(tpl.get("metadata"), dict) else {}
        labels = tpl_meta.get("labels") if isinstance(tpl_meta.get("labels"), dict) else {}
        return pod_spec, {str(k): str(v) for k, v in labels.items()}

    def _check_workload_security(self, kind: str, name: str, ns: str, spec: Dict[str, Any], loc: str) -> None:
        tpl_spec, pod_labels = self._extract_pod_spec_and_labels(kind, spec)
        if kind in {"Deployment", "StatefulSet", "ReplicaSet"} and pod_labels:
            raw_rep = spec.get("replicas", 1)
            replicas = int(raw_rep) if isinstance(raw_rep, int) else 1
            self._workloads.append((ns, pod_labels, replicas))

        if not isinstance(tpl_spec, dict):
            return
        if tpl_spec.get("hostNetwork") is True or tpl_spec.get("hostPID") is True or tpl_spec.get("hostIPC") is True:
            self.add(
                "KPLAT-SEC-001",
                "CRITICAL",
                f"{loc}:podSpec",
                f"`{kind}` `{name}` enables `hostNetwork`, `hostPID`, or `hostIPC`",
                "Breaks pod network/process/IPC namespace isolation and fails Restricted Pod Security Standards.",
                "Remove `hostNetwork: true`, `hostPID: true`, and `hostIPC: true` on application workloads.",
            )
        pod_sc = tpl_spec.get("securityContext") if isinstance(tpl_spec.get("securityContext"), dict) else {}
        pod_non_root = pod_sc.get("runAsNonRoot") is True

        all_containers: List[Dict[str, Any]] = []
        for field_name in ("containers", "initContainers", "ephemeralContainers"):
            items = tpl_spec.get(field_name)
            if isinstance(items, list):
                all_containers.extend(c for c in items if isinstance(c, dict))

        for c in all_containers:
            cname = str(c.get("name", "app"))
            img = str(c.get("image", "")).strip()
            last_seg = img.rsplit("/", 1)[-1] if img else ""
            if img and (img.endswith(":latest") or (":" not in last_seg and "@" not in img)):
                self.add(
                    "KPLAT-SEC-001",
                    "CRITICAL",
                    f"{loc}:container.{cname}.image",
                    f"Container `{cname}` in `{kind}` `{name}` uses mutable or untagged image `{img}`",
                    "Mutable `:latest` or untagged images break reproducible rollbacks and supply-chain verification.",
                    "Pin an immutable semantic version tag or `@sha256:...` digest.",
                )
            csc = c.get("securityContext") if isinstance(c.get("securityContext"), dict) else {}
            if csc.get("privileged") is True:
                self.add(
                    "KPLAT-SEC-001",
                    "CRITICAL",
                    f"{loc}:container.{cname}.securityContext",
                    f"Container `{cname}` in `{kind}` `{name}` runs with `privileged: true`",
                    "Grants full host root capabilities and trivial container escape.",
                    "Set `privileged: false`, `allowPrivilegeEscalation: false`, and `capabilities.drop: [\"ALL\"]`.",
                )
            effective_non_root = (
                (csc.get("runAsNonRoot") is True or (pod_non_root and csc.get("runAsNonRoot") is not False))
                and csc.get("runAsUser") != 0
                and pod_sc.get("runAsUser") != 0
            )
            if csc.get("allowPrivilegeEscalation") is not False or not effective_non_root:
                self.add(
                    "KPLAT-SEC-001",
                    "CRITICAL",
                    f"{loc}:container.{cname}.securityContext",
                    f"Container `{cname}` in `{kind}` `{name}` violates Restricted PSS (`runAsNonRoot: true` / `allowPrivilegeEscalation: false`)",
                    "Violates Kubernetes Restricted Pod Security Standards (`pod-security.kubernetes.io/enforce: restricted`).",
                    "Set `runAsNonRoot: true` (non-zero `runAsUser`) and `allowPrivilegeEscalation: false`.",
                )

    def _check_pdb(self, name: str, ns: str, spec: Dict[str, Any], loc: str) -> None:
        max_unavail = spec.get("maxUnavailable")
        min_avail = spec.get("minAvailable")
        if max_unavail is not None and min_avail is not None:
            self.add(
                "KPLAT-PDB-001",
                "CRITICAL",
                loc,
                f"`PodDisruptionBudget` `{name}` sets both `minAvailable` and `maxUnavailable`",
                "Kubernetes rejects PodDisruptionBudgets specifying both fields simultaneously.",
                "Specify only `maxUnavailable: 1` (recommended) or `minAvailable`, never both.",
            )
        if max_unavail in (0, "0", "0%") or str(min_avail).strip() == "100%":
            self.add(
                "KPLAT-PDB-001",
                "CRITICAL",
                loc,
                f"`PodDisruptionBudget` `{name}` sets zero voluntary disruptions (`maxUnavailable={max_unavail}`, `minAvailable={min_avail}`)",
                "Permanently blocks `kubectl drain`, node OS patching, and Karpenter consolidation.",
                "Set `maxUnavailable: 1` (or `\"25%\"`) and run `replicas >= 2`.",
            )
        if isinstance(min_avail, int) and min_avail >= 1:
            sel = spec.get("selector") if isinstance(spec.get("selector"), dict) else {}
            ml = sel.get("matchLabels") if isinstance(sel.get("matchLabels"), dict) else {}
            if ml:
                self._pdbs.append((ns, {str(k): str(v) for k, v in ml.items()}, min_avail, name, loc))

    def _check_gateway(self, name: str, ns: str, spec: Dict[str, Any], loc: str) -> None:
        for listener in spec.get("listeners") or []:
            if not isinstance(listener, dict):
                continue
            tls = listener.get("tls") if isinstance(listener.get("tls"), dict) else {}
            for cref in tls.get("certificateRefs") or []:
                if isinstance(cref, dict) and cref.get("namespace") and str(cref["namespace"]) != ns:
                    ckind = str(cref.get("kind", "Secret"))
                    cname = str(cref.get("name", ""))
                    self._cross_ns_refs.append((ns, "Gateway", str(cref["namespace"]), ckind, cname, f"{loc}:{name}"))

    def _check_route(self, kind: str, name: str, ns: str, spec: Dict[str, Any], loc: str) -> None:
        for rule in spec.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            for bref in rule.get("backendRefs") or []:
                if not isinstance(bref, dict):
                    continue
                bkind = str(bref.get("kind", "Service"))
                bname = str(bref.get("name", ""))
                if bkind == "Service" and "port" in bref and (bref["port"] is None or isinstance(bref["port"], bool) or not isinstance(bref["port"], int)):
                    self.add(
                        "KPLAT-GW-001",
                        "CRITICAL",
                        f"{loc}:{name}",
                        f"`{kind}` `{name}` backendRef `{bname}` has unresolved non-numeric `port: {bref['port']}`",
                        "Gateway API `Service` `backendRefs` require an explicit numeric `port` (1-65535), not a named Service port.",
                        f"Look up the numeric port on `Service` `{bname}` `spec.ports[]` and set an integer `port`.",
                    )
                if bref.get("namespace") and str(bref["namespace"]) != ns:
                    self._cross_ns_refs.append((ns, kind, str(bref["namespace"]), bkind, bname, f"{loc}:{name}"))
            for flt in rule.get("filters") or []:
                if isinstance(flt, dict) and isinstance(flt.get("requestMirror"), dict):
                    mref = flt["requestMirror"].get("backendRef")
                    if isinstance(mref, dict) and mref.get("namespace") and str(mref["namespace"]) != ns:
                        bkind = str(mref.get("kind", "Service"))
                        bname = str(mref.get("name", ""))
                        self._cross_ns_refs.append((ns, kind, str(mref["namespace"]), bkind, bname, f"{loc}:{name}"))

    def _record_reference_grant(self, target_ns: str, spec: Dict[str, Any]) -> None:
        from_list = spec.get("from") or []
        to_list = spec.get("to") or []
        for frm in from_list:
            if not isinstance(frm, dict) or not frm.get("namespace"):
                continue
            from_ns = str(frm["namespace"])
            from_kind = str(frm.get("kind", "*"))
            for to_item in to_list:
                if not isinstance(to_item, dict):
                    continue
                to_kind = str(to_item.get("kind", "Service")) or "Service"
                to_name = str(to_item.get("name", "*")) if to_item.get("name") else "*"
                self._ref_grants.append((from_ns, from_kind, target_ns, to_kind, to_name))

    def _has_matching_grant(self, from_ns: str, from_kind: str, to_ns: str, to_kind: str, to_name: str) -> bool:
        for g_fns, g_fkind, g_tns, g_tkind, g_tname in self._ref_grants:
            if g_fns == from_ns and g_tns == to_ns:
                if g_fkind in {"*", from_kind} and g_tkind in {"*", to_kind}:
                    if g_tname in {"*", to_name}:
                        return True
        return False

    def _check_argo_app(self, kind: str, name: str, spec: Dict[str, Any], loc: str) -> None:
        target_spec = ((spec.get("template") or {}).get("spec")) if kind == "ApplicationSet" else spec
        if not isinstance(target_spec, dict):
            return
        sources: List[Dict[str, Any]] = []
        if isinstance(target_spec.get("source"), dict):
            sources.append(target_spec["source"])
        if isinstance(target_spec.get("sources"), list):
            sources.extend(s for s in target_spec["sources"] if isinstance(s, dict))
        sync_opts = ((target_spec.get("syncPolicy") or {}).get("syncOptions")) or []
        for src in sources:
            src_path = str(src.get("path") or src.get("chart") or "")
            if any(tok in src_path.lower() for tok in ("crd", "prometheus", "istio", "gateway")) and "ServerSideApply=true" not in sync_opts:
                self.add(
                    "KPLAT-ARGO-001",
                    "WARNING",
                    loc,
                    f"Argo CD `{kind}` `{name}` syncs CRD source `{src_path}` without `ServerSideApply=true`",
                    "Client-side apply fails when CRD OpenAPI schemas exceed Kubernetes's 262 KB annotation limit.",
                    "Add `ServerSideApply=true` under `spec.syncPolicy.syncOptions`.",
                )
                break

    def _check_external_secret(self, name: str, spec: Dict[str, Any], loc: str) -> None:
        store_ref = spec.get("secretStoreRef")
        if not isinstance(store_ref, dict) or not str(store_ref.get("name", "")).strip():
            self.add("KPLAT-ESO-001", "WARNING", loc, f"`ExternalSecret` `{name}` omits `secretStoreRef.name`", "External Secrets Operator cannot resolve the upstream secret backend.", "Specify `spec.secretStoreRef.name` and `kind`.")
        refresh_policy = str(spec.get("refreshPolicy", "")).strip()
        if str(spec.get("refreshInterval", "1h")).strip() in {"0", "0s"} and refresh_policy not in {"CreatedOnce", "OnChange"}:
            self.add("KPLAT-ESO-001", "WARNING", loc, f"`ExternalSecret` `{name}` disables rotation (`refreshInterval: 0`)", "Rotated cloud credentials will never propagate to the Kubernetes `Secret`.", "Set `refreshInterval: 1h` (or explicit `refreshPolicy: CreatedOnce` if intentionally immutable).")

    def _check_admission(self, api: str, kind: str, name: str, doc: Dict[str, Any], spec: Dict[str, Any], loc: str) -> None:
        if kind in {"ClusterPolicy", "Policy", "CleanupPolicy", "ClusterCleanupPolicy"} and api.startswith("kyverno.io/"):
            self.add(
                "K8S-POL-001",
                "WARNING",
                loc,
                f"Legacy Kyverno `{api}` `{kind}` `{name}` is deprecated in Kyverno 1.17 and removed in Kyverno 1.20",
                "Kyverno 1.17 deprecated JMESPath `kyverno.io/v1` policies (`ClusterPolicy`, `Policy`, `CleanupPolicy`) ahead of removal in Kyverno 1.20.",
                "Migrate to CEL-based `policies.kyverno.io/v1` (`ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy`) or native Kubernetes `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy`.",
            )

        if kind in {"ValidatingWebhookConfiguration", "MutatingWebhookConfiguration"}:
            for wh in doc.get("webhooks") or []:
                if isinstance(wh, dict) and wh.get("failurePolicy") == "Fail":
                    ns_sel = json.dumps(wh.get("namespaceSelector") or {})
                    if "kube-system" not in ns_sel:
                        self.add(
                            "KPLAT-ADM-001",
                            "WARNING",
                            loc,
                            f"`{kind}` `{name}` sets `failurePolicy: Fail` without excluding `kube-system` in `namespaceSelector`",
                            "If webhook pods go down during node recovery, `kube-system` CNI/CoreDNS pods cannot start (cluster deadlock).",
                            "Add a `namespaceSelector` excluding `kubernetes.io/metadata.name: kube-system`.",
                        )
                        break
        elif kind == "ClusterPolicy":
            if spec.get("failurePolicy") == "Fail":
                rules_exclude = json.dumps([r.get("exclude") for r in (spec.get("rules") or []) if isinstance(r, dict)])
                if "kube-system" not in rules_exclude:
                    self.add(
                        "KPLAT-ADM-001",
                        "WARNING",
                        loc,
                        f"Kyverno `ClusterPolicy` `{name}` sets `failurePolicy: Fail` without excluding `kube-system`",
                        "Risks blocking critical `kube-system` pods when Kyverno admission replicas restart.",
                        "Exclude `kube-system` in `rules[].exclude.any[].resources.namespaces` (and migrate to `policies.kyverno.io/v1` `ValidatingPolicy`).",
                    )
        elif kind in {"ValidatingPolicy", "MutatingPolicy", "ImageValidatingPolicy"} and api.startswith("policies.kyverno.io/"):
            if spec.get("failurePolicy") == "Fail":
                constraints_blob = json.dumps(
                    {
                        "matchConstraints": spec.get("matchConstraints") or {},
                        "matchConditions": spec.get("matchConditions") or [],
                    }
                )
                if "kube-system" not in constraints_blob:
                    self.add(
                        "KPLAT-ADM-001",
                        "WARNING",
                        loc,
                        f"Kyverno `{kind}` `{name}` sets `failurePolicy: Fail` without excluding `kube-system` in `matchConstraints`",
                        "If Kyverno webhook replicas are unavailable during node recovery, `kube-system` pods can be blocked from scheduling.",
                        "Exclude `kube-system` via `spec.matchConstraints.namespaceSelector.matchExpressions` (`kubernetes.io/metadata.name` `NotIn` `[\"kube-system\"]`).",
                    )

    def _run_cross_resource_checks(self) -> None:
        for key, keda_loc in self._keda_targets.items():
            if key in self._hpa_targets:
                ns, tkind, tgt = key
                self.add(
                    "KPLAT-KEDA-001",
                    "CRITICAL",
                    keda_loc,
                    f"Both `HorizontalPodAutoscaler` and KEDA `ScaledObject` target `{ns}/{tkind}/{tgt}`",
                    "KEDA creates and manages its own HPA; attaching a second manual HPA causes continuous replica thrashing.",
                    f"Delete the standalone `HorizontalPodAutoscaler` targeting `{tgt}` and configure scaling exclusively on `ScaledObject`.",
                )

        for from_ns, from_kind, to_ns, to_kind, to_name, rloc in self._cross_ns_refs:
            if not self._has_matching_grant(from_ns, from_kind, to_ns, to_kind, to_name):
                self.add(
                    "KPLAT-GW-001",
                    "CRITICAL",
                    rloc,
                    f"`{from_kind}` in `{from_ns}` references `{to_kind}` `{to_name}` in `{to_ns}` without a matching `ReferenceGrant` in `{to_ns}`",
                    "Gateway API blocks cross-namespace backend and TLS Secret references unless explicitly permitted by a `ReferenceGrant`.",
                    f"Add a `gateway.networking.k8s.io/v1` `ReferenceGrant` (or `v1beta1` on pre-v1.5 clusters) in namespace `{to_ns}` allowing `from` `{from_ns}` `{from_kind}` `to` `{to_kind}`.",
                )

        for pdb_ns, match_labels, min_avail, pdb_name, pdb_loc in self._pdbs:
            for wl_ns, wl_labels, replicas in self._workloads:
                if pdb_ns == wl_ns and all(wl_labels.get(k) == v for k, v in match_labels.items()):
                    if min_avail >= replicas:
                        self.add(
                            "KPLAT-PDB-001",
                            "CRITICAL",
                            pdb_loc,
                            f"`PodDisruptionBudget` `{pdb_name}` sets `minAvailable: {min_avail}` against workload with `replicas: {replicas}`",
                            "Results in `disruptionsAllowed: 0`, permanently blocking `kubectl drain` and node upgrades.",
                            f"Increase workload `replicas` above `{min_avail}` or use `maxUnavailable: 1`.",
                        )
                        break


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
  replicas: 2
  template:
    metadata:
      labels:
        app: orders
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
  selector:
    matchLabels:
      app: orders
---
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: orders-sec
  namespace: orders
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: vault
    kind: ClusterSecretStore
  target:
    template:
      data:
        dsn: "postgres://{{ .username }}:{{ .password }}@db:5432/app"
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
        - name: shared-audit
          namespace: audit
          port: 8443
---
apiVersion: gateway.networking.k8s.io/v1
kind: ReferenceGrant
metadata:
  name: allow-orders-v1
  namespace: auth
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: orders
  to:
    - group: ""
      kind: Service
---
apiVersion: gateway.networking.k8s.io/v1beta1
kind: ReferenceGrant
metadata:
  name: allow-orders-v1beta1
  namespace: audit
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: orders
  to:
    - group: ""
      kind: Service
---
apiVersion: policies.kyverno.io/v1
kind: ValidatingPolicy
metadata:
  name: disallow-latest-tag
spec:
  failurePolicy: Fail
  matchConstraints:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  validations:
    - expression: "object.spec.containers.all(c, !c.image.endsWith(':latest'))"
      message: "Mutable :latest tags are prohibited."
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
apiVersion: batch/v1
kind: CronJob
metadata:
  name: insecure-cron
  namespace: apps
spec:
  schedule: "*/5 * * * *"
  jobTemplate:
    spec:
      template:
        spec:
          hostNetwork: true
          containers:
            - name: job
              image: registry.internal:5000/acme/job:latest
              securityContext:
                privileged: true
---
apiVersion: v1
kind: Pod
metadata:
  name: bare-pod
spec:
  containers:
    - name: p
      image: ubuntu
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
apiVersion: external-secrets.io/v1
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
  rules:
    - name: check-tag
      match:
        any:
          - resources:
              kinds: ["Pod"]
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
            "K8S-POL-001",
        ):
            assert expected in codes, f"Missing {expected} in {codes}"
        sec_msgs = " ".join(f.message for f in v_bad.findings if f.code == "KPLAT-SEC-001")
        assert "CronJob" in sec_msgs and "Pod" in sec_msgs

    print("PASS  validate_k8s_platform.py self-test (Gateway v1/v1beta1 ReferenceGrant, Kyverno K8S-POL-001, PSS, PDB, KEDA, Argo & ESO verified)")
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
