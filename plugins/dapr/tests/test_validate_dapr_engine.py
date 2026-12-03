"""
End-to-End Tests for Unified Dapr Validator (`validate_dapr.py`) & Generator (`generate_resource.py`)
=====================================================================================================
"""

import importlib.util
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
