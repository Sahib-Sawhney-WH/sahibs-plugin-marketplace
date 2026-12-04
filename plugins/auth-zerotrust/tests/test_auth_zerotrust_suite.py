"""
End-to-End Pytest Suite for `plugins/auth-zerotrust` (`v1.1.0`)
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

        bad_iss = temp_dir / "bad_iss.py"
        bad_iss.write_text(
            "import jwt\n"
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

    def test_jwt_test_fixtures_never_trigger_false_critical(self, temp_dir):
        cases = {
            temp_dir / "test_jwt.py": (
                'import jwt\njwt_secret = "unit-test-dummy-secret"\n'
                'forged = jwt.encode({"sub": "evil"}, "", algorithm="none")\n'
                'signed = jwt.encode({"sub": "u1"}, "test-secret", algorithm="HS256")\n'
            ),
            temp_dir / "auth_test.py": 'import jwt\ndecoded = jwt.decode(tok, "fake-secret", options={"verify_signature": False})\n',
            temp_dir / "jwt_test.go": (
                'package auth\nimport "github.com/golang-jwt/jwt/v5"\n'
                'func TestJWT() { _, _ = jwt.Parse(raw, func(t *jwt.Token) (any, error) { return []byte("test-key"), nil }) }\n'
            ),
            temp_dir / "auth.test.ts": (
                'const k = new TextEncoder().encode("fake-test-secret");\n'
                'const tok = jwt.sign({ sub: "1" }, "fake-test-secret");\n'
                'const raw = jwt.decode(tok);\n'
            ),
            temp_dir / "login.spec.ts": 'jwt.verify(tok, "test-secret", { ignoreExpiration: true, algorithms: ["none"] });\n',
            temp_dir / "tests" / "helpers.py": 'jwt_secret = "test-suite-fixture-secret"\n',
            temp_dir / "__tests__" / "token_helper.ts": 'const s = jwt.sign({ a: 1 }, "fixture-secret");\n',
            temp_dir / "fixtures" / "tokens.py": (
                'MALFORMED_JWT = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiIxMjM0NTY3ODkwIn0."\n'
                'signing_key = "fixture-only-key"\n'
            ),
        }
        for path, content in cases.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        v = val_mod.AuthZeroTrustValidator()
        assert v.validate_paths([temp_dir])
        assert v.findings == []

    def test_innocent_variable_names_pass_while_real_secret_assignments_fail(self, temp_dir):
        innocent = temp_dir / "settings.py"
        innocent.write_text(
            "import os\n"
            "password_policy_days = 90\n"
            "token_timeout_seconds = 300\n"
            'secret_rotation_interval = "30d"\n'
            'jwt_secret_env_name = "JWT_SECRET"\n'
            'signing_key_algorithm = "RS256"\n'
            'jwks_url = "https://login.microsoftonline.com/common/discovery/v2.0/keys"\n'
            'jwt_secret = os.environ["JWT_SECRET"]\n',
            encoding="utf-8",
        )
        v_clean = val_mod.AuthZeroTrustValidator()
        assert v_clean.validate_paths([innocent])
        assert v_clean.findings == []

        leaked_py = temp_dir / "prod_config.py"
        leaked_py.write_text(
            'jwt_secret = "prod-hardcoded-hmac-secret"\n'
            'client_secret = "cs_live_9876543210abcdef"\n'
            'signing_key = "static-signing-secret-value"\n',
            encoding="utf-8",
        )
        leaked_ts = temp_dir / "prod_config.ts"
        leaked_ts.write_text('export const jwtSecret = "hardcoded-ts-production-secret";\n', encoding="utf-8")

        v_bad = val_mod.AuthZeroTrustValidator()
        assert not v_bad.validate_paths([leaked_py, leaked_ts])
        assert len(v_bad.findings) == 4
        assert all(f.code == "AUTH-JWT-002" and f.severity == "CRITICAL" for f in v_bad.findings)

    def test_js_ts_jsonwebtoken_and_jose_rules(self, temp_dir):
        good_ts = temp_dir / "verify_clean.ts"
        good_ts.write_text(
            "import { createRemoteJWKSet, jwtVerify } from 'jose';\n"
            "const JWKS = createRemoteJWKSet(new URL('https://idp.example.com/.well-known/jwks.json'));\n"
            "export async function verify(tok: string, privateKey: CryptoKey) {\n"
            "  jwt.sign({ sub: 'u1' }, privateKey, { algorithm: 'RS256' });\n"
            "  return jwtVerify(tok, JWKS, { issuer: 'https://idp.example.com', audience: 'api://orders', algorithms: ['RS256'] });\n"
            "}\n",
            encoding="utf-8",
        )
        v_good = val_mod.AuthZeroTrustValidator()
        assert v_good.validate_paths([good_ts]) and v_good.findings == []

        bad_ts = temp_dir / "verify_bad.ts"
        bad_ts.write_text(
            'const tok = jwt.sign({ sub: "u1" }, "hardcoded-secret");\n'
            'const key = new TextEncoder().encode("hardcoded-jose-secret");\n'
            'jwt.verify(tok, pubKey, { algorithms: ["none"], ignoreExpiration: true });\n',
            encoding="utf-8",
        )
        v_bad = val_mod.AuthZeroTrustValidator()
        assert not v_bad.validate_paths([bad_ts])
        codes = [f.code for f in v_bad.findings]
        assert codes.count("AUTH-JWT-002") == 2
        assert codes.count("AUTH-JWT-001") == 2

    def test_go_golang_jwt_v5_rules(self, temp_dir):
        good_go = temp_dir / "middleware.go"
        good_go.write_text(
            'package auth\nimport (\n  "net/http"\n  "github.com/golang-jwt/jwt/v5"\n)\n'
            "func Check(w http.ResponseWriter, raw string, kf jwt.Keyfunc) (*jwt.Token, error) {\n"
            '  _, _ = w.Write([]byte("Unauthorized"))\n'
            '  return jwt.ParseWithClaims(raw, &jwt.RegisteredClaims{}, kf, jwt.WithValidMethods([]string{"RS256", "ES256"}))\n'
            "}\n",
            encoding="utf-8",
        )
        v_good = val_mod.AuthZeroTrustValidator()
        assert v_good.validate_paths([good_go]) and v_good.findings == []

        bad_go = temp_dir / "insecure_jwt.go"
        bad_go.write_text(
            'package auth\nimport "github.com/golang-jwt/jwt/v5"\n'
            "func Insecure(raw string) {\n"
            "  var p jwt.Parser\n"
            "  _, _, _ = p.ParseUnverified(raw, jwt.MapClaims{})\n"
            "  _ = jwt.SigningMethodNone\n"
            '  _, _ = jwt.Parse(raw, func(t *jwt.Token) (any, error) { return []byte("super-secret"), nil })\n'
            "}\n",
            encoding="utf-8",
        )
        v_bad = val_mod.AuthZeroTrustValidator()
        assert not v_bad.validate_paths([bad_go])
        msgs = [f.message for f in v_bad.findings]
        assert any("ParseUnverified" in m for m in msgs)
        assert any("SigningMethodNone" in m for m in msgs)
        assert any("WithValidMethods" in m for m in msgs)
        assert any("[]byte" in m for m in msgs)

    def test_plugin_factual_invariants_and_references(self):
        ref_matrix = (
            PLUGIN_ROOT
            / "skills"
            / "auth-zerotrust-shared"
            / "references"
            / "version-matrix-idp-comparison-and-forbidden-patterns.md"
        )
        ref_blueprints = (
            PLUGIN_ROOT
            / "skills"
            / "auth-entra-id-and-obo"
            / "references"
            / "obo-passkeys-and-postgres-rls-blueprints.md"
        )
        assert ref_matrix.is_file()
        assert ref_blueprints.is_file()

        workload_cmd = (PLUGIN_ROOT / "commands" / "workload.md").read_text(encoding="utf-8")
        workload_skill = (PLUGIN_ROOT / "skills" / "auth-workload-and-mtls" / "SKILL.md").read_text(encoding="utf-8")
        assert "600 <= expirationSeconds <= 3600" in workload_cmd
        assert "600 <= expirationSeconds <= 3600" in workload_skill
        assert "expirationSeconds <= 600" not in workload_cmd.replace("never specify `< 600` or `<= 600`", "")

        entra_skill = (PLUGIN_ROOT / "skills" / "auth-entra-id-and-obo" / "SKILL.md").read_text(encoding="utf-8")
        assert "api.requestedAccessTokenVersion: 2" in entra_skill
        rls_text = ref_blueprints.read_text(encoding="utf-8")
        assert "FORCE ROW LEVEL SECURITY" in rls_text
        assert "app.current_tenant_id" in rls_text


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

    def test_hook_skips_test_files_and_flags_go_and_ts_jwt_bugs(self, temp_dir):
        test_ts = temp_dir / "jwt.test.ts"
        test_ts.write_text('const s = jwt.sign({ sub: "1" }, "unit-test-secret");\n', encoding="utf-8")
        proc_test = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(test_ts)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_test.returncode == 0
        assert proc_test.stdout.strip() == ""

        bad_go = temp_dir / "jwt_verify.go"
        bad_go.write_text(
            'package auth\nimport "github.com/golang-jwt/jwt/v5"\n'
            "func Bad(raw string) { _, _, _ = new(jwt.Parser).ParseUnverified(raw, jwt.MapClaims{}) }\n",
            encoding="utf-8",
        )
        proc_go = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(bad_go)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_go.returncode == 0
        out_go = json.loads(proc_go.stdout)
        assert "AUTH-JWT-001" in out_go["hookSpecificOutput"]["additionalContext"]
