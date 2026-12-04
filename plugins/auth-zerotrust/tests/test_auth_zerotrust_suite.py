"""
End-to-End Pytest Suite for `plugins/auth-zerotrust` (`v1.0.0`)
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

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VAL_PATH = PLUGIN_ROOT / "skills" / "auth-review-and-validate" / "scripts" / "validate_auth.py"
HOOK_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


val_mod = _load_mod("validate_auth", VAL_PATH)


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestAuthZeroTrustValidator:
    def test_clean_jwks_rego_cedar_and_openfga_pass(self, temp_dir):
        py = temp_dir / "verify.py"
        py.write_text(
            """
import jwt
from jwt import PyJWKClient
jwks = PyJWKClient("https://login.microsoftonline.com/common/discovery/v2.0/keys")
def verify(token: str):
    key = jwks.get_signing_key_from_jwt(token)
    return jwt.decode(token, key.key, algorithms=["RS256"], audience="api://app", issuer="https://issuer")
""",
            encoding="utf-8",
        )
        rego = temp_dir / "orders.rego"
        rego.write_text("package orders\nimport rego.v1\ndefault allow := false\nallow if { input.admin }\n", encoding="utf-8")
        cedar = temp_dir / "orders.cedar"
        cedar.write_text('permit(principal, action == Action::"Read", resource) when { principal.org == resource.org };\n', encoding="utf-8")
        fga = temp_dir / "model.fga"
        fga.write_text("model\n  schema 1.1\ntype user\ntype order\n  relations\n    define viewer: [user]\n", encoding="utf-8")

        v = val_mod.AuthZeroTrustValidator()
        assert v.validate_paths([py, rego, cedar, fga])
        assert v.findings == []

    def test_catches_jwt_oauth21_entra_storage_rego_cedar_and_fga_vulnerabilities(self, temp_dir):
        bad_py = temp_dir / "bad.py"
        bad_py.write_text(
            """
import jwt, msal
def handle(tok: str):
    c = msal.ConfidentialClientApplication("id")
    u = "https://idp/auth?response_type=token"
    return jwt.decode(tok, "hardcoded-secret", options={"verify_aud": False})
""",
            encoding="utf-8",
        )
        bad_cs = temp_dir / "Startup.cs"
        bad_cs.write_text("opts.TokenValidationParameters.ValidateAudience = false;\n", encoding="utf-8")
        bad_ts = temp_dir / "spa.ts"
        bad_ts.write_text('const p = jwt.decode(t);\nlocalStorage.setItem("access_token", t);\n', encoding="utf-8")
        bad_rego = temp_dir / "failopen.rego"
        bad_rego.write_text("package p\nallow { true }\n", encoding="utf-8")
        bad_cedar = temp_dir / "open.cedar"
        bad_cedar.write_text("permit(principal, action, resource);\n", encoding="utf-8")
        bad_fga = temp_dir / "bad.fga"
        bad_fga.write_text("model\n  schema 1.1\ntype doc\n  relations\n    define viewer: [missing_type]\n", encoding="utf-8")

        v = val_mod.AuthZeroTrustValidator()
        assert not v.validate_paths([temp_dir])
        codes = {f.code for f in v.findings}
        assert {
            "AUTH-JWT-001",
            "AUTH-JWT-002",
            "AUTH-OAUTH-001",
            "AUTH-STORAGE-001",
            "AUTH-ENTRA-001",
            "AUTH-POL-001",
            "AUTH-FGA-001",
        } <= codes

    def test_false_positive_immunity_and_advanced_policy_semantics(self, temp_dir):
        # 1. Ordinary dict with "none", Rego test/deny files, Cedar block comments, OpenFGA conditions & split files
        clean_py = temp_dir / "billing.py"
        clean_py.write_text('PLANS = {"tier": "none", "algorithm": "none"}\n', encoding="utf-8")
        rego_test = temp_dir / "orders_test.rego"
        rego_test.write_text("package orders\ntest_allow if { true }\n", encoding="utf-8")
        rego_deny = temp_dir / "guard.rego"
        rego_deny.write_text('package guard\ndeny contains msg if { msg := "blocked" }\n', encoding="utf-8")
        fga_core = temp_dir / "core.fga"
        fga_core.write_text("model\n  schema 1.1\ntype user\n", encoding="utf-8")
        fga_doc = temp_dir / "doc.fga"
        fga_doc.write_text(
            "type doc\n  relations\n    define viewer: [user with non_expired]\n"
            "condition non_expired(now: timestamp, exp: timestamp) {\n  now < exp\n}\n",
            encoding="utf-8",
        )
        v = val_mod.AuthZeroTrustValidator()
        assert v.validate_paths([clean_py, rego_test, rego_deny, fga_doc])
        assert v.findings == []

        # 2. alg="none" vs verify_iss=False emit distinct AUTH-JWT-001 messages, and Cedar vacuous when { true } is caught
        bad_iss = temp_dir / "bad_iss.py"
        bad_iss.write_text(
            'import jwt\n'
            'jwt.decode(t, k, algorithms=["none"])\n'
            'jwt.decode(t, k, algorithms=["RS256"], options={"verify_iss": False})\n',
            encoding="utf-8",
        )
        bad_cedar = temp_dir / "vacuous.cedar"
        bad_cedar.write_text("/* header */\npermit(principal, action, resource) when { true };\n", encoding="utf-8")
        v2 = val_mod.AuthZeroTrustValidator()
        assert not v2.validate_paths([bad_iss, bad_cedar])
        codes2 = {f.code for f in v2.findings}
        assert {"AUTH-JWT-001", "AUTH-POL-001"} <= codes2
        jwt_msgs = [f.message for f in v2.findings if f.code == "AUTH-JWT-001"]
        assert any("alg: none" in m for m in jwt_msgs)
        assert any("verify_iss: False" in m for m in jwt_msgs)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook test")
class TestAuthZeroTrustHook:
    def test_hook_flags_fail_open_rego_policy(self, temp_dir):
        rego = temp_dir / "policy.rego"
        rego.write_text("package api\nallow { input.user == 'bob' }\n", encoding="utf-8")
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(rego)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "AUTH-POL-001" in out["hookSpecificOutput"]["additionalContext"]
