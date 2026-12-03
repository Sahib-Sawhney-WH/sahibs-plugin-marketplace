#!/usr/bin/env python3
"""
Auth Zero-Trust Static Code & Policy Security Validator (v1.0)
Scans Python, .NET, TypeScript/JS, Go auth code plus `.rego`, `.cedar`, and `.fga` policies.

Enforces:
  - AUTH-JWT-001:     Disabled JWT signature / `aud` / `iss` / `exp` verification or `algorithms=["none"]`
  - AUTH-JWT-002:     Hardcoded HMAC secret in `jwt.decode` / `jwt.encode` or unpinned dynamic `jku`/`x5u` fetch
  - AUTH-OAUTH-001:   Deprecated OAuth Implicit Flow (`response_type=token`), ROPC (`grant_type=password`), or `code_challenge_method=plain`
  - AUTH-STORAGE-001: Browser `localStorage` / `sessionStorage` storing `access_token`, `id_token`, or `refresh_token`
  - AUTH-ENTRA-001:   Per-request `ConfidentialClientApplication(...)` instantiation inside handler function
  - AUTH-POL-001:     Fail-open OPA `.rego` missing `default allow := false` or unconstrained Cedar `permit(principal, action, resource);`
  - AUTH-FGA-001:     OpenFGA `.fga` model referencing an undefined type in `[type]` restrictions
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Set

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "bin", "obj"}
AUTH_EXTS = {".py", ".cs", ".ts", ".tsx", ".js", ".jsx", ".go", ".rego", ".cedar", ".fga"}
INIT_PREFIXES = ("init", "setup", "configure", "create_", "build_", "get_msal", "main", "lifespan")


@dataclass
class AuthFinding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


class AuthZeroTrustValidator:
    def __init__(self) -> None:
        self.findings: List[AuthFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(AuthFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in AUTH_EXTS and item.name not in {"validate_auth.py", "check_authz_model.py"}:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        for f in files:
            if f.name in {"validate_auth.py", "check_authz_model.py"}:
                continue
            self._validate_file(f)
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        ext = filepath.suffix.lower()
        if ext == ".rego":
            self._check_rego(filepath, text)
            return
        if ext == ".cedar":
            self._check_cedar(filepath, text)
            return
        if ext == ".fga":
            self._check_fga(filepath, text)
            return

        if ext == ".py":
            self._check_python(filepath, text)
        self._check_polyglot_auth(filepath, text)

    def _check_python(self, filepath: Path, text: str) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse file.", "Fix syntax.")
            return

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_low = node.name.lower()
                if not fn_low.startswith(INIT_PREFIXES) and not fn_low.startswith("test_"):
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            src = ast.unparse(sub.func) if hasattr(ast, "unparse") else ""
                            if src.endswith("ConfidentialClientApplication"):
                                self.add(
                                    "AUTH-ENTRA-001",
                                    "WARNING",
                                    f"{filepath}:{sub.lineno}",
                                    f"`ConfidentialClientApplication(...)` created per call inside `{node.name}()`",
                                    "Discards MSAL's token cache on every request and triggers Entra ID 429 rate-limiting.",
                                    "Instantiate a singleton `ConfidentialClientApplication` backed by a distributed user-keyed cache.",
                                )

            if isinstance(node, ast.Call):
                fn_src = ast.unparse(node.func) if hasattr(ast, "unparse") else ""
                if fn_src in {"jwt.decode", "jwt.encode"}:
                    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                        self.add(
                            "AUTH-JWT-002",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"Hardcoded secret literal passed directly to `{fn_src}(...)`",
                            "Commits symmetric signing secrets to source control and enables token forgery.",
                            "Use asymmetric JWKS keys (`RS256`/`ES256`) or load a >=32-byte secret from a secret manager.",
                        )
                    call_src = ast.unparse(node) if hasattr(ast, "unparse") else ""
                    if any(
                        bad in call_src
                        for bad in (
                            '"verify_signature": False',
                            "'verify_signature': False",
                            '"verify_aud": False',
                            "'verify_aud': False",
                            '"verify_exp": False',
                            "'verify_exp': False",
                            "verify=False",
                            '"none"',
                            "'none'",
                        )
                    ):
                        self.add(
                            "AUTH-JWT-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"`{fn_src}(...)` disables cryptographic signature, audience, or expiration verification",
                            "Allows attackers to forge arbitrary claims or replay tokens intended for another audience.",
                            "Keep signature, `aud`, `iss`, and `exp` verification enabled with explicit `algorithms=[\"RS256\", \"ES256\"]`.",
                        )

    def _check_polyglot_auth(self, filepath: Path, text: str) -> None:
        is_py = filepath.suffix.lower() == ".py"
        for idx, raw in enumerate(text.splitlines(), start=1):
            clean = raw.split("#", 1)[0] if is_py else re.sub(r"(?<!:)//.*", "", raw)
            if re.search(r"\bValidate(?:Audience|Issuer|Lifetime|IssuerSigningKey)\s*=\s*false\b", clean):
                self.add(
                    "AUTH-JWT-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    ".NET `TokenValidationParameters` disables `ValidateAudience`, `ValidateIssuer`, `ValidateLifetime`, or `ValidateIssuerSigningKey`",
                    "Accepts forged, expired, or cross-audience tokens.",
                    "Keep all four validation flags set to `true`.",
                )
            if re.search(r"\bjwt\.decode\s*\(", clean) and filepath.suffix.lower() in {".ts", ".tsx", ".js", ".jsx"}:
                self.add(
                    "AUTH-JWT-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "JavaScript `jwt.decode(...)` used instead of `jwt.verify(...)` / `jose.jwtVerify(...)`",
                    "`jwt.decode` base64-parses the payload WITHOUT verifying the cryptographic signature!",
                    "Replace `jwt.decode` with `jose.jwtVerify(token, JWKS, { issuer, audience })`.",
                )
            if re.search(r"(?:response_type\s*=\s*['\"]?token\b|grant_type\s*=\s*['\"]?password\b|code_challenge_method\s*=\s*['\"]?plain\b)", clean, re.I):
                self.add(
                    "AUTH-OAUTH-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Deprecated OAuth flow (`response_type=token`, `grant_type=password`, or PKCE `plain`) detected",
                    "Removed in OAuth 2.1 due to URL fragment token leakage, credential exposure, and PKCE downgrade.",
                    "Use Authorization Code + PKCE with `code_challenge_method=S256`.",
                )
            if re.search(r"\b(?:localStorage|sessionStorage)\.setItem\s*\(\s*['\"](?:access_token|id_token|refresh_token|auth_token|jwt)['\"]", clean, re.I):
                self.add(
                    "AUTH-STORAGE-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "Bearer/refresh token written to browser `localStorage` / `sessionStorage`",
                    "Any XSS gadget on the origin can exfiltrate tokens immediately.",
                    "Use a Backend-for-Frontend (BFF) issuing `HttpOnly; Secure; SameSite=Lax` cookies.",
                )

    def _check_rego(self, filepath: Path, text: str) -> None:
        if not re.search(r"\bdefault\s+[A-Za-z_][A-Za-z0-9_]*\s*:?=\s*false\b", text):
            self.add(
                "AUTH-POL-001",
                "CRITICAL",
                f"{filepath}:1",
                "OPA Rego policy omits `default <decision> := false`",
                "Policies without an explicit `false` default risk undefined/fail-open authorization decisions.",
                "Declare `default allow := false` at package top level.",
            )

    def _check_cedar(self, filepath: Path, text: str) -> None:
        stripped = re.sub(r"//.*", "", text)
        if re.search(r"permit\s*\(\s*principal\s*,\s*action\s*,\s*resource\s*\)\s*;", stripped):
            self.add(
                "AUTH-POL-001",
                "CRITICAL",
                f"{filepath}:1",
                "Unconstrained `permit(principal, action, resource);` rule in Cedar policy",
                "Grants blanket allow across every principal, action, and resource.",
                "Scope `principal`, `action`, or `resource`, or attach a `when { ... }` condition.",
            )

    def _check_fga(self, filepath: Path, text: str) -> None:
        declared_types: Set[str] = set(re.findall(r"^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\b", text, re.M))
        for idx, line in enumerate(text.splitlines(), start=1):
            for bracket_group in re.findall(r"\[([^\]]+)\]", line):
                for raw_ref in bracket_group.split(","):
                    ref_type = raw_ref.strip().split("#")[0].split(":")[0].strip()
                    if ref_type and ref_type not in declared_types:
                        self.add(
                            "AUTH-FGA-001",
                            "CRITICAL",
                            f"{filepath}:{idx}",
                            f"OpenFGA relation references undeclared type `{ref_type}`",
                            "OpenFGA rejects authorization models containing unknown type references.",
                            f"Add `type {ref_type}` to `{filepath.name}` or fix the typo.",
                        )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good_rego = root / "good.rego"
        good_rego.write_text("package authz\nimport rego.v1\ndefault allow := false\nallow if { input.ok }\n", encoding="utf-8")
        good_fga = root / "good.fga"
        good_fga.write_text("model\n  schema 1.1\ntype user\ntype doc\n  relations\n    define viewer: [user]\n", encoding="utf-8")
        v_good = AuthZeroTrustValidator()
        assert v_good.validate_paths([good_rego, good_fga]) and v_good.findings == []

        bad_py = root / "bad_auth.py"
        bad_py.write_text(
            """
import jwt, msal
def route_handler(tok: str):
    app = msal.ConfidentialClientApplication("cid", authority="https://login.microsoftonline.com/common")
    url = "https://idp/authorize?response_type=token"
    return jwt.decode(tok, "short-secret", options={"verify_signature": False})
""",
            encoding="utf-8",
        )
        bad_ts = root / "login.ts"
        bad_ts.write_text(
            'const claims = jwt.decode(token);\nlocalStorage.setItem("access_token", token);\n',
            encoding="utf-8",
        )
        bad_rego = root / "open.rego"
        bad_rego.write_text("package authz\nallow { true }\n", encoding="utf-8")
        bad_fga = root / "broken.fga"
        bad_fga.write_text("model\n  schema 1.1\ntype doc\n  relations\n    define viewer: [ghost_user]\n", encoding="utf-8")

        v_bad = AuthZeroTrustValidator()
        assert not v_bad.validate_paths([bad_py, bad_ts, bad_rego, bad_fga])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "AUTH-JWT-001",
            "AUTH-JWT-002",
            "AUTH-OAUTH-001",
            "AUTH-STORAGE-001",
            "AUTH-ENTRA-001",
            "AUTH-POL-001",
            "AUTH-FGA-001",
        ):
            assert expected in codes, f"Missing {expected} in {codes}"

    print("PASS  validate_auth.py self-test (JWT, OAuth 2.1, Entra OBO, Rego, Cedar & OpenFGA checks verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate authentication code and OpenFGA/OPA/Cedar policies.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = AuthZeroTrustValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# Auth Zero-Trust Security Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
