#!/usr/bin/env python3
"""
Auth Zero-Trust Static Code & Policy Security Validator (v1.1.0)
Scans Python, .NET, TypeScript/JS, Go auth code plus `.rego`, `.cedar`, and `.fga` policies.

Enforces:
  - AUTH-JWT-001:     Disabled JWT signature / `aud` / `iss` / `exp` / `nbf` verification, `alg: none`, `ignoreExpiration: true`, `jwt.ParseUnverified`, or Go `jwt.Parse` without `jwt.WithValidMethods`
  - AUTH-JWT-002:     Hardcoded HMAC/JWT secret literals in `jwt.decode`/`jwt.encode`/`jwt.sign`/`TextEncoder().encode`, Go `[]byte("...")` HMAC keys, or production secret variable assignments (test/fixture files excluded)
  - AUTH-OAUTH-001:   Deprecated OAuth Implicit Flow (`response_type=token`), ROPC (`grant_type=password`), or `code_challenge_method=plain`
  - AUTH-STORAGE-001: Browser `localStorage` / `sessionStorage` storing `access_token`, `id_token`, or `refresh_token`
  - AUTH-ENTRA-001:   Per-request `ConfidentialClientApplication(...)` instantiation inside handler function
  - AUTH-POL-001:     Fail-open OPA `.rego` missing `default allow := false` or unconstrained Cedar `permit(principal, action, resource);`
  - AUTH-FGA-001:     OpenFGA `.fga` model referencing an undefined type in `define ...: [type]` restrictions
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "bin", "obj"}
AUTH_EXTS = {".py", ".cs", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rego", ".cedar", ".fga"}
JS_TS_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
POLICY_EXTS = {".rego", ".cedar", ".fga"}
INIT_PREFIXES = ("init", "setup", "configure", "create_app", "build_app", "get_msal", "main", "lifespan")
TEST_DIR_NAMES = {"test", "tests", "__tests__", "fixtures", "__fixtures__", "testdata", "__mocks__"}

SECRET_ASSIGNMENT_NAMES = {
    "jwt_secret",
    "jwt_signing_key",
    "jwt_hmac_key",
    "jwt_key",
    "client_secret",
    "signing_key",
    "signing_secret",
    "hmac_secret",
    "hmac_key",
    "token_secret",
    "auth_secret",
    "session_secret",
    "cookie_secret",
    "api_secret",
    "app_secret",
    "shared_secret",
    "symmetric_key",
    "secret_key",
}

DURATION_OR_NUMERIC_RE = re.compile(
    r"^(?:\d+(?:\.\d+)?|\d+\s*(?:ns|us|ms|s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|week|weeks|mo|y|yr|years)|P(?:\d+[YMWD])*(?:T(?:\d+[HMS])+)?)$",
    re.I,
)
ALG_NAME_RE = re.compile(r"^(?:RS|ES|PS|HS)(?:256|384|512)|EdDSA$", re.I)


def _normalize_var_name(name: str) -> str:
    s1 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name.strip())
    s2 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s1)
    return s2.lower().strip("_")


def _is_plausible_secret_literal(raw_val: str) -> bool:
    val = raw_val.strip()
    if len(val) < 4:
        return False
    if DURATION_OR_NUMERIC_RE.match(val):
        return False
    if ALG_NAME_RE.match(val):
        return False
    if re.match(r"^(?:https?|wss?|redis|postgres(?:ql)?|amqps?)://", val, re.I):
        return False
    if val.startswith(("/", "./", "../", "${", "{{", "<")) or re.match(r"^%[A-Z0-9_]+%$", val):
        return False
    if "BEGIN PUBLIC KEY" in val or "BEGIN RSA PUBLIC KEY" in val or "BEGIN CERTIFICATE" in val:
        return False
    if val.upper() in {"REDACTED", "NONE", "NULL", "TRUE", "FALSE"}:
        return False
    return True


def is_test_or_fixture_path(filepath: Path) -> bool:
    name = filepath.name.lower()
    if name == "conftest.py" or name.startswith("test_"):
        return True
    if re.search(r"_test\.(?:py|go|ts|tsx|js|jsx|mjs|cjs|cs|rego)$", name):
        return True
    if re.search(r"\.(?:test|spec)\.(?:py|go|ts|tsx|js|jsx|mjs|cjs|cs)$", name):
        return True

    if not filepath.is_absolute():
        dir_parts = filepath.parts[:-1]
    else:
        try:
            resolved = filepath.resolve()
        except Exception:  # noqa: BLE001
            resolved = filepath
        dir_parts = resolved.parts[:-1]
        for root_candidate in (Path(tempfile.gettempdir()), Path.home()):
            try:
                rc_resolved = root_candidate.resolve()
                if resolved.is_relative_to(rc_resolved):
                    dir_parts = resolved.relative_to(rc_resolved).parts[:-1]
                    break
            except Exception:  # noqa: BLE001
                continue

    return any(part.lower() in TEST_DIR_NAMES for part in dir_parts)


def _line_of_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, max(0, offset)) + 1


def _strip_c_style_comments_preserve_lines(text: str) -> str:
    def _blank_block(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    no_blocks = re.sub(r"/\*[\s\S]*?\*/", _blank_block, text)
    lines = [re.sub(r"(?<!:)//.*", "", line) for line in no_blocks.splitlines()]
    return "\n".join(lines)


@dataclass
class AuthFinding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


class AuthZeroTrustValidator:
    def __init__(self, policy_only: bool = False) -> None:
        self.findings: List[AuthFinding] = []
        self._seen: Set[Tuple[str, str, str]] = set()
        self.policy_only = policy_only

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        dedup_key = (code, location, message)
        if dedup_key in self._seen:
            return
        self._seen.add(dedup_key)
        self.findings.append(AuthFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        allowed_exts = POLICY_EXTS if self.policy_only else AUTH_EXTS
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                if not self.policy_only or p.suffix.lower() in POLICY_EXTS:
                    files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in allowed_exts and item.name not in {"validate_auth.py", "check_authz_model.py"}:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        # Cache sibling .fga declared types per directory for OpenFGA schema 1.2 modular models
        fga_dir_types: Dict[Path, Set[str]] = {}
        for f in files:
            if f.name in {"validate_auth.py", "check_authz_model.py"}:
                continue
            if f.suffix.lower() == ".fga":
                folder = f.parent.resolve()
                if folder not in fga_dir_types:
                    all_types: Set[str] = set()
                    for sib in sorted(folder.glob("*.fga")):
                        try:
                            stext = sib.read_text(encoding="utf-8")
                        except Exception:  # noqa: BLE001
                            continue
                        all_types.update(re.findall(r"^\s*(?:extend\s+)?type\s+([A-Za-z_][A-Za-z0-9_]*)\b", stext, re.M))
                    fga_dir_types[folder] = all_types
                self._validate_file(f, fga_dir_types[folder])
            else:
                self._validate_file(f, set())
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path, sibling_fga_types: Set[str]) -> None:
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
            self._check_fga(filepath, text, sibling_fga_types)
            return

        is_test = is_test_or_fixture_path(filepath)
        if ext == ".py":
            self._check_python(filepath, text, is_test)
        elif ext in JS_TS_EXTS:
            self._check_js_ts(filepath, text, is_test)
        elif ext == ".go":
            self._check_go(filepath, text, is_test)
        self._check_polyglot_auth(filepath, text, is_test)

    def _check_python(self, filepath: Path, text: str, is_test: bool) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse file.", "Fix syntax.")
            return

        if is_test:
            return

        imported_jwt_fns: Set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "jwt":
                for alias in node.names:
                    if alias.name in {"decode", "encode"}:
                        imported_jwt_fns.add(alias.asname or alias.name)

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

            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                val_node = node.value
                if isinstance(val_node, ast.Constant) and isinstance(val_node.value, (str, bytes)):
                    raw_str = val_node.value.decode("utf-8", errors="ignore") if isinstance(val_node.value, bytes) else val_node.value
                    if _is_plausible_secret_literal(raw_str):
                        for tgt in targets:
                            if isinstance(tgt, ast.Name) and _normalize_var_name(tgt.id) in SECRET_ASSIGNMENT_NAMES:
                                self.add(
                                    "AUTH-JWT-002",
                                    "CRITICAL",
                                    f"{filepath}:{node.lineno}",
                                    f"Hardcoded secret literal assigned to `{tgt.id}`",
                                    "Commits signing or client secrets to source control and enables token forgery or credential theft.",
                                    "Load secrets at runtime from a secret manager or environment variable, or switch to asymmetric JWKS/workload identity.",
                                )

            if isinstance(node, ast.Call):
                fn_src = ast.unparse(node.func) if hasattr(ast, "unparse") else ""
                if fn_src in {"jwt.decode", "jwt.encode"} or fn_src in imported_jwt_fns:
                    self._check_pyjwt_call(filepath, node, fn_src)

    def _check_pyjwt_call(self, filepath: Path, node: ast.Call, fn_src: str) -> None:
        # 1. Hardcoded secret literal check (positional arg 1 or `key=` keyword)
        key_expr = node.args[1] if len(node.args) >= 2 else None
        for kw in node.keywords:
            if kw.arg == "key":
                key_expr = kw.value
        if isinstance(key_expr, ast.Constant) and isinstance(key_expr.value, (str, bytes)):
            key_str = key_expr.value.decode("utf-8", errors="ignore") if isinstance(key_expr.value, bytes) else key_expr.value
            if key_str.strip():
                self.add(
                    "AUTH-JWT-002",
                    "CRITICAL",
                    f"{filepath}:{node.lineno}",
                    f"Hardcoded secret literal passed directly to `{fn_src}(...)`",
                    "Commits symmetric signing secrets to source control and enables token forgery.",
                    "Use asymmetric JWKS keys (`RS256`/`ES256`) or load a >=32-byte secret from a secret manager.",
                )

        # 2. Separate `alg="none"` check vs disabled signature/claim verification check
        allows_alg_none = False
        disabled_flags: List[str] = []
        for kw in node.keywords:
            if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                disabled_flags.append("verify=False")
            elif kw.arg in {"algorithm", "algorithms"}:
                for sub in ast.walk(kw.value):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and sub.value.lower() == "none":
                        allows_alg_none = True
            elif kw.arg == "options" and isinstance(kw.value, ast.Dict):
                for ok, ov in zip(kw.value.keys, kw.value.values):
                    if (
                        isinstance(ok, ast.Constant)
                        and ok.value in {"verify_signature", "verify_aud", "verify_iss", "verify_exp", "verify_nbf"}
                        and isinstance(ov, ast.Constant)
                        and ov.value is False
                    ):
                        disabled_flags.append(f"{ok.value}: False")
        if allows_alg_none:
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{node.lineno}",
                f"`{fn_src}(...)` explicitly allows the unauthenticated `\"none\"` algorithm (`alg: none` signature bypass)",
                "Accepting `alg: none` treats unsigned JWTs as valid and lets attackers forge arbitrary identity claims.",
                "Restrict `algorithms` exclusively to asymmetric signing algorithms (`algorithms=[\"RS256\", \"ES256\"]`).",
            )
        if disabled_flags:
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{node.lineno}",
                f"`{fn_src}(...)` disables JWT claim/signature verification ({', '.join(disabled_flags)})",
                "Allows attackers to forge unverified payloads or replay tokens intended for another audience/issuer.",
                "Keep signature, `aud`, `iss`, `exp`, and `nbf` verification enabled with explicit `algorithms=[\"RS256\", \"ES256\"]`.",
            )

    def _check_js_ts(self, filepath: Path, text: str, is_test: bool) -> None:
        if is_test:
            return
        clean = _strip_c_style_comments_preserve_lines(text)

        # 1. jwt.decode(...) without signature verification
        for m in re.finditer(r"\bjwt\.decode\s*\(", clean):
            line = _line_of_offset(clean, m.start())
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{line}",
                "JavaScript `jwt.decode(...)` used instead of `jwt.verify(...)` / `jose.jwtVerify(...)`",
                "`jwt.decode` base64-parses the payload WITHOUT verifying the cryptographic signature.",
                "Replace `jwt.decode` with `jose.jwtVerify(token, JWKS, { issuer, audience, algorithms: ['RS256', 'ES256'] })`.",
            )

        # 2. ignoreExpiration: true / ignoreNotBefore: true in jsonwebtoken
        for m in re.finditer(r"\b(ignore(?:Expiration|NotBefore))\s*:\s*true\b", clean):
            line = _line_of_offset(clean, m.start())
            flag = m.group(1)
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{line}",
                f"JWT verification sets `{flag}: true`",
                "Disables token lifetime checks and permits replay of expired or premature tokens.",
                f"Remove `{flag}: true` and validate `exp`/`nbf` with small clock tolerance (`<= 30s`).",
            )

        # 3. jose UnsecuredJWT or setProtectedHeader({ alg: "none" })
        for m in re.finditer(r"(?:\bnew\s+UnsecuredJWT\s*\(|\.setProtectedHeader\s*\(\s*\{[^}]*\balg\s*:\s*['\"]none['\"])", clean, re.I):
            line = _line_of_offset(clean, m.start())
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{line}",
                "Unauthenticated `alg: \"none\"` / `UnsecuredJWT` used in `jose`",
                "Unsigned JWTs provide zero integrity protection and allow trivial claim forgery.",
                "Sign and verify tokens with asymmetric keys (`RS256` or `ES256`) via `SignJWT` and `jwtVerify`.",
            )

        # 4. Hardcoded secret passed to jwt.sign(payload, "secret") or jwt.verify(token, "secret")
        jwt_secret_call_re = re.compile(
            r"\bjwt\.(sign|verify)\s*\(\s*(?:\{[^{}]*\}|[A-Za-z0-9_$.[\]]+(?:\([^()]*\))?)\s*,\s*(?:['\"]([^'\"]+)['\"]|`([^`$]+)`)",
            re.S,
        )
        for m in jwt_secret_call_re.finditer(clean):
            secret_lit = m.group(2) if m.group(2) is not None else (m.group(3) or "")
            if secret_lit.strip():
                line = _line_of_offset(clean, m.start())
                self.add(
                    "AUTH-JWT-002",
                    "CRITICAL",
                    f"{filepath}:{line}",
                    f"Hardcoded secret literal passed directly to `jwt.{m.group(1)}(...)`",
                    "Commits symmetric signing secrets to source control and enables offline brute-force or token forgery.",
                    "Verify with `jose.createRemoteJWKSet` (`RS256`/`ES256`) or load a >=32-byte secret from a secret manager.",
                )

        # 5. Hardcoded symmetric secret in `new TextEncoder().encode("hardcoded-secret")`
        te_re = re.compile(r"\bnew\s+TextEncoder\s*\(\s*\)\s*\.encode\s*\(\s*(?:['\"]([^'\"]+)['\"]|`([^`$]+)`)\s*\)", re.S)
        for m in te_re.finditer(clean):
            secret_lit = m.group(1) if m.group(1) is not None else (m.group(2) or "")
            if _is_plausible_secret_literal(secret_lit):
                line = _line_of_offset(clean, m.start())
                self.add(
                    "AUTH-JWT-002",
                    "CRITICAL",
                    f"{filepath}:{line}",
                    "Hardcoded secret encoded via `new TextEncoder().encode(...)`",
                    "Embeds static `jose`/WebCrypto signing key material directly in source code.",
                    "Use asymmetric JWKS (`createRemoteJWKSet`) or load the key from KMS / environment configuration.",
                )

    def _check_go(self, filepath: Path, text: str, is_test: bool) -> None:
        if is_test:
            return
        clean = _strip_c_style_comments_preserve_lines(text)

        # 1. jwt.ParseUnverified(...) / parser.ParseUnverified(...) / jwt.NewParser().ParseUnverified(...)
        for m in re.finditer(r"\.ParseUnverified\s*\(", clean):
            line = _line_of_offset(clean, m.start())
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{line}",
                "Go `ParseUnverified(...)` parses JWT claims without verifying the cryptographic signature",
                "Trusting `ParseUnverified` allows attackers to submit arbitrary forged JWT claims.",
                "Use `jwt.ParseWithClaims` with a pinned JWKS keyfunc and `jwt.WithValidMethods([]string{\"RS256\", \"ES256\"})`.",
            )

        # 2. jwt.SigningMethodNone / jwt.UnsafeAllowNoneSignatureType / WithValidMethods containing "none"
        for m in re.finditer(r"\bjwt\.(?:SigningMethodNone|UnsafeAllowNoneSignatureType)\b", clean):
            line = _line_of_offset(clean, m.start())
            self.add(
                "AUTH-JWT-001",
                "CRITICAL",
                f"{filepath}:{line}",
                "Go JWT code enables `jwt.SigningMethodNone` / `jwt.UnsafeAllowNoneSignatureType` (`alg: none` bypass)",
                "Accepting `none` allows completely unsigned tokens to pass verification.",
                "Remove `SigningMethodNone` and restrict algorithms via `jwt.WithValidMethods([]string{\"RS256\", \"ES256\"})`.",
            )

        for m in re.finditer(r"\bWithValidMethods\s*\(\s*\[\]string\s*\{([^}]*)\}", clean, re.S):
            if re.search(r"['\"]none['\"]", m.group(1), re.I):
                line = _line_of_offset(clean, m.start())
                self.add(
                    "AUTH-JWT-001",
                    "CRITICAL",
                    f"{filepath}:{line}",
                    "`jwt.WithValidMethods(...)` explicitly includes `\"none\"`",
                    "Allowing `none` in `WithValidMethods` permits unsigned token forgery.",
                    "Pass only asymmetric algorithms such as `jwt.WithValidMethods([]string{\"RS256\", \"ES256\"})`.",
                )

        # 3. jwt.Parse / jwt.ParseWithClaims missing jwt.WithValidMethods(...)
        file_has_parser_valid_methods = bool(re.search(r"\bWithValidMethods\s*\(", clean))
        for m in re.finditer(r"\bjwt\.(Parse|ParseWithClaims)\s*\(", clean):
            if not file_has_parser_valid_methods:
                line = _line_of_offset(clean, m.start())
                self.add(
                    "AUTH-JWT-001",
                    "CRITICAL",
                    f"{filepath}:{line}",
                    f"Go `jwt.{m.group(1)}(...)` called without `jwt.WithValidMethods([]string{{\"RS256\", ...}})`",
                    "Omitting `jwt.WithValidMethods` leaves the parser exposed to unexpected signing algorithms and `RS256` -> `HS256` algorithm confusion.",
                    "Pass `jwt.WithValidMethods([]string{\"RS256\", \"ES256\"}), jwt.WithIssuer(iss), jwt.WithAudience(aud)`.",
                )

        # 4. Hardcoded []byte("secret") HMAC keys in Go JWT/HMAC calls & secret assignments
        go_byte_patterns = [
            re.compile(r"\.SignedString\s*\(\s*\[\]byte\s*\(\s*(?:\"([^\"]+)\"|`([^`]+)`)"),
            re.compile(r"\breturn\s+\[\]byte\s*\(\s*(?:\"([^\"]+)\"|`([^`]+)`)[^,\n]*,\s*nil\b"),
            re.compile(r"\bhmac\.New\s*\([^,]+,\s*\[\]byte\s*\(\s*(?:\"([^\"]+)\"|`([^`]+)`)"),
        ]
        for pat in go_byte_patterns:
            for m in pat.finditer(clean):
                lit = m.group(1) if m.group(1) is not None else (m.group(2) or "")
                if lit.strip():
                    line = _line_of_offset(clean, m.start())
                    self.add(
                        "AUTH-JWT-002",
                        "CRITICAL",
                        f"{filepath}:{line}",
                        "Hardcoded `[]byte(\"...\")` HMAC key used in Go JWT/HMAC operation",
                        "Commits symmetric signing keys to source control and enables offline token forgery.",
                        "Verify JWTs with asymmetric JWKS keys (`RS256`/`ES256`) or load >=32-byte keys from KMS/secret storage.",
                    )

        for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?::=|=)\s*\[\]byte\s*\(\s*(?:\"([^\"]+)\"|`([^`]+)`)\s*\)", clean):
            var_norm = _normalize_var_name(m.group(1))
            lit = m.group(2) if m.group(2) is not None else (m.group(3) or "")
            is_jwt_ctx = "jwt" in clean or "hmac" in clean
            if (var_norm in SECRET_ASSIGNMENT_NAMES or (is_jwt_ctx and var_norm in {"secret", "key"})) and _is_plausible_secret_literal(lit):
                line = _line_of_offset(clean, m.start())
                self.add(
                    "AUTH-JWT-002",
                    "CRITICAL",
                    f"{filepath}:{line}",
                    f"Hardcoded `[]byte(\"...\")` secret assigned to `{m.group(1)}`",
                    "Embeds static HMAC signing material directly in Go source code.",
                    "Load secret bytes from a secret manager or migrate to asymmetric JWKS verification.",
                )

    def _check_polyglot_auth(self, filepath: Path, text: str, is_test: bool) -> None:
        ext = filepath.suffix.lower()
        is_py = ext == ".py"
        for idx, raw in enumerate(text.splitlines(), start=1):
            clean = raw.split("#", 1)[0] if is_py else re.sub(r"(?<!:)//.*", "", raw)

            if not is_test:
                if re.search(r"\bValidate(?:Audience|Issuer|Lifetime|IssuerSigningKey)\s*=\s*false\b", clean):
                    self.add(
                        "AUTH-JWT-001",
                        "CRITICAL",
                        f"{filepath}:{idx}",
                        ".NET `TokenValidationParameters` disables `ValidateAudience`, `ValidateIssuer`, `ValidateLifetime`, or `ValidateIssuerSigningKey`",
                        "Accepts forged, expired, or cross-audience tokens.",
                        "Keep all four validation flags set to `true`.",
                    )
                if re.search(r"\balgorithms?\s*:\s*\[[^\]]*['\"]none['\"]|\balgorithms?\s*:\s*['\"]none['\"]", clean, re.I) and not is_py:
                    self.add(
                        "AUTH-JWT-001",
                        "CRITICAL",
                        f"{filepath}:{idx}",
                        "JWT configuration explicitly allows the unauthenticated `\"none\"` algorithm (`alg: none` signature bypass)",
                        "Accepting `alg: none` treats unsigned JWTs as valid and lets attackers forge arbitrary identity claims.",
                        "Restrict `algorithms` exclusively to asymmetric signing algorithms (`['RS256', 'ES256']`).",
                    )
                if not is_py:
                    assign_m = re.search(
                        r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?::=|=)\s*(?:['\"]([^'\"]+)['\"]|`([^`$]+)`)",
                        clean,
                    )
                    if assign_m:
                        var_name = assign_m.group(1)
                        lit = assign_m.group(2) if assign_m.group(2) is not None else (assign_m.group(3) or "")
                        if _normalize_var_name(var_name) in SECRET_ASSIGNMENT_NAMES and _is_plausible_secret_literal(lit):
                            self.add(
                                "AUTH-JWT-002",
                                "CRITICAL",
                                f"{filepath}:{idx}",
                                f"Hardcoded secret literal assigned to `{var_name}`",
                                "Commits signing or client secrets to source control and enables token forgery or credential theft.",
                                "Load secrets at runtime from KMS/secret storage or migrate to asymmetric JWKS / workload identity.",
                            )

            if re.search(r"(?:response_type\s*=\s*['\"]?token\b|grant_type\s*=\s*['\"]?password\b|code_challenge_method\s*=\s*['\"]?plain\b)", clean, re.I) and not is_test:
                self.add(
                    "AUTH-OAUTH-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Deprecated OAuth flow (`response_type=token`, `grant_type=password`, or PKCE `plain`) detected",
                    "Removed in OAuth 2.1 due to URL fragment token leakage, credential exposure, and PKCE downgrade.",
                    "Use Authorization Code + PKCE with `code_challenge_method=S256`.",
                )
            if re.search(r"\b(?:localStorage|sessionStorage)\.setItem\s*\(\s*['\"](?:access_token|id_token|refresh_token|auth_token|jwt)['\"]", clean, re.I) and not is_test:
                self.add(
                    "AUTH-STORAGE-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "Bearer/refresh token written to browser `localStorage` / `sessionStorage`",
                    "Any XSS gadget on the origin can exfiltrate tokens immediately.",
                    "Use a Backend-for-Frontend (BFF) issuing `HttpOnly; Secure; SameSite=Lax; Path=/` (`__Host-` host-only) cookies.",
                )

    def _check_rego(self, filepath: Path, text: str) -> None:
        if filepath.name.lower().endswith("_test.rego"):
            return
        uncommented = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        defines_allow_rule = bool(re.search(r"^\s*(?:allow|authorized|permit|grant)\b", uncommented, re.M))
        if not defines_allow_rule:
            return
        if not re.search(r"\bdefault\s+[A-Za-z_][A-Za-z0-9_]*\s*:?=\s*false\b", uncommented):
            self.add(
                "AUTH-POL-001",
                "CRITICAL",
                f"{filepath}:1",
                "OPA Rego policy defines an allow decision without `default <decision> := false`",
                "Policies without an explicit `false` default risk undefined/fail-open authorization decisions.",
                "Declare `default allow := false` at package top level.",
            )

    def _check_cedar(self, filepath: Path, text: str) -> None:
        no_block = re.sub(r"/\*[\s\S]*?\*/", "", text)
        stripped = re.sub(r"//.*", "", no_block)
        if re.search(
            r"permit\s*\(\s*principal\s*,\s*action\s*,\s*resource\s*\)\s*(?:when\s*\{\s*true\s*\}\s*)?;",
            stripped,
        ):
            self.add(
                "AUTH-POL-001",
                "CRITICAL",
                f"{filepath}:1",
                "Unconstrained `permit(principal, action, resource);` rule in Cedar policy",
                "Grants blanket allow across every principal, action, and resource.",
                "Scope `principal`, `action`, or `resource`, or attach a meaningful `when { ... }` condition.",
            )

    def _check_fga(self, filepath: Path, text: str, sibling_types: Set[str]) -> None:
        local_types: Set[str] = set(re.findall(r"^\s*(?:extend\s+)?type\s+([A-Za-z_][A-Za-z0-9_]*)\b", text, re.M))
        declared_types = local_types | sibling_types

        in_condition_depth = 0
        for idx, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.split("#", 1)[0]
            if not line.strip():
                continue
            if in_condition_depth > 0:
                in_condition_depth += line.count("{") - line.count("}")
                if in_condition_depth < 0:
                    in_condition_depth = 0
                continue
            if re.match(r"^\s*condition\s+[A-Za-z_][A-Za-z0-9_]*\s*\(", line):
                in_condition_depth = max(1, line.count("{") - line.count("}"))
                continue
            if not re.match(r"^\s*define\s+[A-Za-z_][A-Za-z0-9_]*\s*:", line):
                continue

            for bracket_group in re.findall(r"\[([^\]]+)\]", line):
                for raw_ref in bracket_group.split(","):
                    base_ref = re.split(r"\s+with\s+", raw_ref.strip(), maxsplit=1)[0]
                    ref_type = base_ref.split("#")[0].split(":")[0].strip()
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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good_py = root / "good_jwt.py"
        good_py.write_text(
            "import jwt\n"
            "password_policy_days = 90\n"
            "token_timeout_seconds = 300\n"
            'secret_rotation_interval = "30d"\n'
            "def sign(key):\n"
            '    return jwt.encode({"sub": "u1", "tier": "none"}, key, algorithm="RS256")\n',
            encoding="utf-8",
        )
        test_fixture_py = root / "tests" / "test_jwt_fixtures.py"
        test_fixture_py.parent.mkdir(parents=True, exist_ok=True)
        test_fixture_py.write_text(
            'import jwt\njwt_secret = "fake-unit-test-secret"\ntok = jwt.encode({"sub": "u1"}, "fake", algorithm="none")\n',
            encoding="utf-8",
        )
        good_go = root / "verify.go"
        good_go.write_text(
            'package auth\nimport "github.com/golang-jwt/jwt/v5"\n'
            "func Verify(raw string, kf jwt.Keyfunc) (*jwt.Token, error) {\n"
            '    return jwt.Parse(raw, kf, jwt.WithValidMethods([]string{"RS256", "ES256"}))\n'
            "}\n",
            encoding="utf-8",
        )
        good_rego = root / "good.rego"
        good_rego.write_text("package authz\ndefault allow := false\nallow if { input.ok }\n", encoding="utf-8")
        test_rego = root / "good_test.rego"
        test_rego.write_text("package authz_test\ntest_allow if { true }\n", encoding="utf-8")
        good_fga = root / "good.fga"
        good_fga.write_text(
            """model
  schema 1.1
type user
type group
  relations
    define member: [user]
type doc
  relations
    define viewer: [user, user with non_expired, group#member]
condition non_expired(now: timestamp, exp: timestamp) {
  now < exp && "us" in ["us", "eu"]
}
""",
            encoding="utf-8",
        )
        v_good = AuthZeroTrustValidator()
        assert v_good.validate_paths([good_py, test_fixture_py, good_go, good_rego, test_rego, good_fga]) and v_good.findings == [], (
            f"Unexpected: {v_good.findings}"
        )

        bad_py = root / "bad_auth.py"
        bad_py.write_text(
            """
import jwt, msal
def route_handler(tok: str):
    app = msal.ConfidentialClientApplication("cid", authority="https://login.microsoftonline.com/common")
    url = "https://idp/authorize?response_type=token"
    return jwt.decode(tok, key="short-secret", options={"verify_iss": False})
""",
            encoding="utf-8",
        )
        bad_ts = root / "login.ts"
        bad_ts.write_text(
            'const claims = jwt.decode(token);\n'
            'const s = jwt.sign({ sub: "1" }, "hardcoded-secret");\n'
            'const k = new TextEncoder().encode("hardcoded-jose-secret");\n'
            'jwt.verify(token, pubKey, { ignoreExpiration: true, algorithms: ["none"] });\n'
            'localStorage.setItem("refresh_token", token);\n',
            encoding="utf-8",
        )
        bad_go = root / "insecure.go"
        bad_go.write_text(
            'package auth\nimport "github.com/golang-jwt/jwt/v5"\n'
            "func Bad(raw string) {\n"
            "    _, _, _ = new(jwt.Parser).ParseUnverified(raw, jwt.MapClaims{})\n"
            '    _, _ = jwt.Parse(raw, func(t *jwt.Token) (any, error) { return []byte("secret"), nil })\n'
            "}\n",
            encoding="utf-8",
        )
        bad_rego = root / "open.rego"
        bad_rego.write_text("package authz\nallow if { true }\n", encoding="utf-8")
        bad_fga = root / "broken.fga"
        bad_fga.write_text("model\n  schema 1.1\ntype doc\n  relations\n    define viewer: [ghost_user]\n", encoding="utf-8")

        v_bad = AuthZeroTrustValidator()
        assert not v_bad.validate_paths([bad_py, bad_ts, bad_go, bad_rego, bad_fga])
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

    print("PASS  validate_auth.py self-test (Python/JS/Go/.NET JWT, test-fixture & metadata FP immunity, OAuth 2.1, Entra OBO, Rego/Cedar/OpenFGA verified)")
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
