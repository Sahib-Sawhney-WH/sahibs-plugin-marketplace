"""
End-to-End Tests for Unified Dapr Validator (`validate_dapr.py`) & Generator (`generate_resource.py`)
=====================================================================================================
"""

import importlib.util
import io
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VALIDATE_SCRIPT = PLUGIN_ROOT / "skills" / "dapr-review-and-validate" / "scripts" / "validate_dapr.py"
GENERATE_SCRIPT = PLUGIN_ROOT / "skills" / "dapr-review-and-validate" / "scripts" / "generate_resource.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


validate_mod = _load_module("validate_dapr", VALIDATE_SCRIPT)
generate_mod = _load_module("generate_resource", GENERATE_SCRIPT)


class TestValidateDaprEngine:
    """Verify upstream Go-CRD rules, ACA rules, dapr-agents rules, and HTTP middleware rules."""

    def test_root_scopes_pass_and_spec_scopes_fail(self, temp_dir):
        bad = temp_dir / "spec_scopes.yaml"
        bad.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: prod
spec:
  type: state.postgresql
  version: v2
  metadata:
    - name: connectionString
      secretKeyRef:
        name: pg
        key: uri
  scopes:
    - orders-api
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="k8s")
        assert not v.validate_paths([bad])
        assert "DCRD-001" in {f.code for f in v.findings}

    def test_aca_rejects_k8s_crd_and_secretkeyref(self, temp_dir):
        aca_bad = temp_dir / "cosmos.aca.yaml"
        aca_bad.write_text(
            """
componentType: state.azure.cosmosdb
version: v1
metadata:
  - name: url
    value: https://myacct.documents.azure.com:443/
  - name: masterKey
    secretKeyRef:
      name: cosmos
      key: key
scopes:
  - orders-api
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="aca")
        assert not v.validate_paths([aca_bad])
        assert "DACA-002" in {f.code for f in v.findings}

    def test_agent_registry_requires_keyprefix_none(self, temp_dir):
        reg = temp_dir / "agent-registry.yaml"
        reg.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: agent-registry
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: localhost:6379
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="local")
        assert not v.validate_paths([reg])
        assert "DAG-MEM-008" in {f.code for f in v.findings}

    def test_middleware_opa_and_pipeline_ordering(self, temp_dir):
        mw = temp_dir / "middleware-pipeline.yaml"
        mw.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: bad-oauth
  namespace: prod
spec:
  type: middleware.http.oauth2
  version: v1
  metadata:
    - name: clientId
      secretKeyRef:
        name: oauth
        key: id
    - name: clientSecret
      secretKeyRef:
        name: oauth
        key: secret
    - name: authURL
      value: "http://idp.example.com/auth"
    - name: tokenURL
      value: "https://idp.example.com/token"
scopes:
  - gateway
---
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: wrong-order
  namespace: prod
spec:
  httpPipeline:
    handlers:
      - name: oidc
        type: middleware.http.bearer
      - name: rl
        type: middleware.http.ratelimit
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="k8s")
        assert not v.validate_paths([mw])
        codes = {f.code for f in v.findings}
        assert "DMW-001" in codes
        assert "DMW-004" in codes

    def test_all_generated_templates_pass_validation(self, temp_dir):
        for raw_kind in generate_mod.AVAILABLE_KINDS:
            is_aca = "(aca)" in raw_kind
            kind_key = raw_kind.replace(" (aca)", "").strip()
            target = "aca" if is_aca else "k8s"
            name = "agent-registry" if kind_key == "agent-registry-redis" else "test-res"
            rendered = generate_mod.render_template(
                kind=kind_key,
                name=name,
                target=target,
                namespace="orders",
                app_id="orders-api",
                secret_name="orders-secrets",
                host="",
            )
            out_file = temp_dir / f"{kind_key}-{target}.yaml"
            out_file.write_text(rendered, encoding="utf-8")
            v = validate_mod.DaprProjectValidator(mode=target)
            passed = v.validate_paths([out_file])
            assert passed, f"Template {raw_kind} failed validation: {v.findings}"

    def test_secrets_file_and_non_secret_metadata_never_trigger_dsec001(self, temp_dir):
        comp = temp_dir / "local-secretstore.yaml"
        comp.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: local-secrets
  namespace: orders
spec:
  type: secretstores.local.file
  version: v1
  metadata:
    - name: secretsFile
      value: ./secrets.json
    - name: nestedSeparator
      value: ":"
    - name: partitionKey
      value: tenantId
    - name: maxTokens
      value: "4096"
scopes:
  - orders-api
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="k8s")
        v.validate_paths([comp])
        assert "DSEC-001" not in {f.code for f in v.findings}

    def test_actor_state_store_scoped_per_folder_and_namespace(self, temp_dir):
        local_dir = temp_dir / "dapr" / "components"
        infra_dir = temp_dir / "infra" / "dev"
        local_dir.mkdir(parents=True)
        infra_dir.mkdir(parents=True)
        for idx, folder in enumerate((local_dir, infra_dir)):
            (folder / "state.yaml").write_text(
                f"""
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: state-{idx}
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
        v_separate = validate_mod.DaprProjectValidator(mode="auto")
        assert v_separate.validate_paths([local_dir, infra_dir])
        assert "DAG-MEM-009" not in {f.code for f in v_separate.findings}

        # Two actorStateStores in the SAME folder MUST trigger DAG-MEM-009
        (local_dir / "state-extra.yaml").write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: state-extra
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
        v_same = validate_mod.DaprProjectValidator(mode="local")
        assert not v_same.validate_paths([local_dir])
        assert "DAG-MEM-009" in {f.code for f in v_same.findings}

    def test_raw_helm_template_and_stdin_piped_manifests(self, temp_dir, monkeypatch):
        chart_tpl = temp_dir / "deployment.yaml"
        chart_tpl.write_text(
            """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "app.fullname" . }}
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: {{ .Values.appId | quote }}
        dapr.io/sidecar-memory-limit: "256Mi"
""",
            encoding="utf-8",
        )
        v_helm = validate_mod.DaprProjectValidator(mode="k8s")
        assert v_helm.validate_paths([chart_tpl])
        helm_codes = {f.code for f in v_helm.findings}
        assert "PARSE-001" not in helm_codes
        assert "DK8S-003" in helm_codes

        rendered_stdin = """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders-worker
  namespace: prod
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "orders-worker"
        dapr.io/app-port: "8080"
        dapr.io/http-max-request-size: "64"
        dapr.io/max-body-size: "64Mi"
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "128Mi"
        dapr.io/sidecar-cpu-limit: "500m"
        dapr.io/sidecar-memory-limit: "256Mi"
"""
        monkeypatch.setattr(sys, "stdin", io.StringIO(rendered_stdin))
        v_stdin = validate_mod.DaprProjectValidator(mode="k8s")
        v_stdin.validate_paths([Path("-")])
        stdin_codes = {f.code for f in v_stdin.findings}
        assert "DK8S-007" in stdin_codes
        assert "DK8S-008" in stdin_codes

    def test_dead_helm_values_and_umbrella_subchart_exemption(self, temp_dir):
        chart = temp_dir / "svc-chart"
        (chart / "templates").mkdir(parents=True)
        (chart / "Chart.yaml").write_text("apiVersion: v2\nname: svc\nversion: 0.1.0\n", encoding="utf-8")
        (chart / "values.yaml").write_text(
            "dapr:\n  enabled: true\n  appId: svc\n  maxBodySize: 64Mi\n  memoryLimit: 256Mi\n",
            encoding="utf-8",
        )
        (chart / "templates" / "deployment.yaml").write_text(
            """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: svc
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
        v = validate_mod.DaprProjectValidator(mode="k8s")
        v.validate_paths([chart])
        codes = {f.code for f in v.findings}
        assert "DHELM-001" in codes
        assert "DK8S-007" in codes

        umbrella = temp_dir / "platform-chart"
        (umbrella / "templates").mkdir(parents=True)
        (umbrella / "Chart.yaml").write_text(
            "apiVersion: v2\nname: platform\nversion: 0.1.0\ndependencies:\n  - name: dapr\n    version: 1.19.0\n",
            encoding="utf-8",
        )
        (umbrella / "values.yaml").write_text("dapr:\n  global:\n    ha:\n      enabled: true\n", encoding="utf-8")
        (umbrella / "templates" / "notes.yaml").write_text("# umbrella\n", encoding="utf-8")
        v_umb = validate_mod.DaprProjectValidator(mode="k8s")
        assert v_umb.validate_paths([umbrella])
        assert v_umb.findings == []

    def test_upstream_go_crd_and_pod_annotation_traps(self, temp_dir):
        manifest = temp_dir / "traps.yaml"
        manifest.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: app-cfg
  namespace: orders
spec:
  mtls:
    enabled: true
  accessControl:
    trustDomain: public
    policies:
      - appId: gateway
        defaultAction: allow
  workflow:
    dispatchMode: pull
    maxConcurrentActivityInvocations: 25
---
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: app-res
  namespace: orders
spec:
  policies: {}
  targets:
    components:
      pubsub:
        outbound:
          circuitBreaker: missingCb
scopes:
  - orders-api
---
apiVersion: dapr.io/v1alpha1
kind: WorkflowAccessPolicy
metadata:
  name: wf-pol
  namespace: orders
spec:
  rules:
    - callers:
        - appID: gateway
      workflows:
        - name: OrderWf
          operations: ["schedule"]
          requires:
            - eventType: activity.completed
              name: FraudCheck
              appID: gateway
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
        dapr.io/grpc-max-request-size: "16"
        dapr.io/graceful-shutdown-seconds: "10s"
        dapr.io/block-shutdown-duration: "20"
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "256Mi"
        dapr.io/sidecar-memory-limit: "512Mi"
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="k8s")
        assert not v.validate_paths([manifest])
        codes = {f.code for f in v.findings}
        assert {"DCRD-012", "DCRD-015", "DCRD-016", "DCRD-018", "DCRD-019", "DK8S-010", "DK8S-011"} <= codes

    def test_non_transactional_actor_state_store_flagged(self, temp_dir):
        bad_firestore = temp_dir / "firestore_actor.yaml"
        bad_firestore.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: prod
spec:
  type: state.gcp.firestore
  version: v1
  metadata:
    - name: projectId
      value: demo-proj
    - name: actorStateStore
      value: "true"
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="k8s")
        assert not v.validate_paths([bad_firestore])
        assert "DCRD-020" in {f.code for f in v.findings}

    def test_wap_schema_pod_workload_misplaced_dapr_enabled_and_sub_v2_route(self, temp_dir):
        bad_mix = temp_dir / "wap_and_pod.yaml"
        bad_mix.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: WorkflowAccessPolicy
metadata:
  name: bad-wap
  namespace: prod
spec:
  defaultAction: deny
  rules:
    - appId: caller
      workflows:
        - name: ShipWf
          operations: ["raiseEvent"]
scopes:
  - target-svc
---
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: sub-v2-singular
  namespace: prod
spec:
  pubsubname: missing-broker
  topic: orders
  route: /orders
scopes:
  - target-svc
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: prod
spec:
  type: pubsub.kafka
  version: v1
  metadata:
    - name: brokers
      value: kafka:9092
scopes:
  - target-svc
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: misplaced-ann
  namespace: prod
  annotations:
    dapr.io/enabled: "true"
    dapr.io/app-id: "target-svc"
spec:
  template:
    metadata:
      labels:
        app: target-svc
---
apiVersion: v1
kind: Pod
metadata:
  name: standalone-pod
  namespace: prod
  annotations:
    dapr.io/enabled: "true"
    dapr.io/app-id: "pod-svc"
    dapr.io/app-port: "9090"
    dapr.io/sidecar-cpu-request: "100m"
    dapr.io/sidecar-memory-request: "256Mi"
""",
            encoding="utf-8",
        )
        v = validate_mod.DaprProjectValidator(mode="k8s")
        assert not v.validate_paths([bad_mix])
        codes = {f.code for f in v.findings}
        assert {"DCRD-005", "DPS-CFG-010", "DPS-CFG-011", "DK8S-010", "DK8S-002"} <= codes
