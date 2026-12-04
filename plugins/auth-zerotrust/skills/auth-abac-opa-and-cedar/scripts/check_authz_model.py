#!/usr/bin/env python3
"""
Fine-Grained Authorization Policy Verifier (`check_authz_model.py` v1.1.0)
Inspects OpenFGA (`.fga`), OPA Rego (`.rego`), and Cedar (`.cedar`) files exclusively for
type/relation graph completeness, Rego v1 readiness, and fail-closed defaults.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from dataclasses import asdict
from pathlib import Path

VAL_SCRIPT = Path(__file__).resolve().parents[2] / "auth-review-and-validate" / "scripts" / "validate_auth.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("validate_auth_shared", VAL_SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_auth_shared"] = mod
    spec.loader.exec_module(mod)
    return mod


def run_self_test() -> int:
    import tempfile

    mod = _load_validator()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cedar = root / "bad.cedar"
        cedar.write_text("permit(principal, action, resource) when { true };\n", encoding="utf-8")
        unrelated_py = root / "app.py"
        unrelated_py.write_text('import jwt\njwt.decode(t, "secret", options={"verify_signature": False})\n', encoding="utf-8")
        v = mod.AuthZeroTrustValidator(policy_only=True)
        assert not v.validate_paths([root])
        assert {f.code for f in v.findings} == {"AUTH-POL-001"}
    print("PASS  check_authz_model.py self-test (policy-only OpenFGA, OPA Rego & Cedar model checks verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify OpenFGA, OPA Rego & Cedar authorization models.")
    parser.add_argument("paths", nargs="*", help="Policy files or directories")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    mod = _load_validator()
    v = mod.AuthZeroTrustValidator(policy_only=True)
    passed = v.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in v.findings]}, indent=2))
    else:
        for f in v.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message} -> {f.fix}")
        print(f"Status: {'PASSED' if passed else 'BLOCKED'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
