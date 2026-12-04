"""
End-to-End Pytest Suite for `plugins/k8s-platform` (`v1.0.0`)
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
        out = temp_dir / "gateway.yaml"
        out.write_text(converted, encoding="utf-8")

        v = val_mod.K8sPlatformValidator()
        assert v.validate_paths([out])
        assert v.findings == []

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
