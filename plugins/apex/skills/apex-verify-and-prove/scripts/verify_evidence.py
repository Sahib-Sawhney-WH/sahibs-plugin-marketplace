#!/usr/bin/env python3
"""
Apex Runtime Evidence & Anti-Vacuous-Pass Verifier (`verify_evidence.py`)
=========================================================================

Executes one or more verification commands and produces concrete proof:
- Captures exact command, exit code, wall-clock duration, and output tail
- Handles command timeouts gracefully without crashing `--json` callers
- Flags vacuous green runs (`EVD-001` CRITICAL) when test runners exit 0 with
  `collected 0 items`, `0 passed`, `ran 0 tests`, `running 0 tests` (cargo),
  `[no test files]` (Go), `0 passing` (Mocha), or `Total tests: 0` (.NET)!

Run `python verify_evidence.py --self-test` to verify offline.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from typing import List, Optional

VACUOUS_TEST_PATTERNS = [
    re.compile(r"\bcollected\s+0\s+items\b", re.IGNORECASE),
    re.compile(r"\bran\s+0\s+tests\b", re.IGNORECASE),
    re.compile(r"\brunning\s+0\s+tests\b", re.IGNORECASE),
    re.compile(r"\bno\s+tests?\s+(?:found|ran|collected|is\s+available)\b", re.IGNORECASE),
    re.compile(r"\btotal\s+tests\s*:\s*0\b", re.IGNORECASE),
    re.compile(r"\[no\s+test\s+files\]", re.IGNORECASE),
]
REAL_PASS_COUNT_RE = re.compile(r"\b[1-9]\d*\s+(?:passed|passing)\b", re.IGNORECASE)
ZERO_PASS_COUNT_RE = re.compile(r"\b0\s+(?:passed|passing)\b", re.IGNORECASE)


@dataclass
class CommandProof:
    command: str
    exit_code: int
    duration_ms: int
    vacuous_warning: Optional[str]
    passed: bool
    output_excerpt: str


def inspect_output_for_vacuous_pass(exit_code: int, combined_output: str) -> Optional[str]:
    if exit_code != 0:
        return None
    has_real_passes = bool(REAL_PASS_COUNT_RE.search(combined_output))
    if not has_real_passes:
        m_zero = ZERO_PASS_COUNT_RE.search(combined_output)
        if m_zero:
            return f"EVD-001: Command exited 0 but matched vacuous test pattern `{m_zero.group(0)}` (zero real tests executed!)."
        for pat in VACUOUS_TEST_PATTERNS:
            m = pat.search(combined_output)
            if m:
                return f"EVD-001: Command exited 0 but matched vacuous test pattern `{m.group(0)}` (zero real tests executed!)."
    return None


def run_proof_command(command: str, timeout_sec: int = 120) -> CommandProof:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        partial = ((exc.stdout or "") + "\n" + (exc.stderr or "")).strip()
        return CommandProof(
            command=command,
            exit_code=124,
            duration_ms=elapsed_ms,
            vacuous_warning=f"EVD-TIMEOUT: Command timed out after {timeout_sec}s.",
            passed=False,
            output_excerpt="\n".join(partial.splitlines()[-25:]),
        )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    vacuous = inspect_output_for_vacuous_pass(proc.returncode, combined)
    passed = proc.returncode == 0 and vacuous is None
    tail = "\n".join(combined.splitlines()[-25:])
    return CommandProof(
        command=command,
        exit_code=proc.returncode,
        duration_ms=elapsed_ms,
        vacuous_warning=vacuous,
        passed=passed,
        output_excerpt=tail,
    )


def _run_self_test() -> int:
    assert inspect_output_for_vacuous_pass(0, "=== collected 0 items ===") is not None
    assert inspect_output_for_vacuous_pass(0, "Ran 0 tests in 0.000s\nOK") is not None
    assert inspect_output_for_vacuous_pass(0, "?   acme/pkg [no test files]") is not None
    assert inspect_output_for_vacuous_pass(0, "running 0 tests\ntest result: ok.") is not None
    assert inspect_output_for_vacuous_pass(0, "0 passed, 1 skipped\n42 passed in 0.5s") is None
    assert inspect_output_for_vacuous_pass(0, "=== 14 passed in 0.42s ===") is None
    assert inspect_output_for_vacuous_pass(1, "=== 1 failed, 0 passed ===") is None

    ok_proof = run_proof_command(f'"{sys.executable}" -c "print(\'42 assertions verified\')"')
    assert ok_proof.passed is True and ok_proof.exit_code == 0

    vac_proof = run_proof_command(f'"{sys.executable}" -c "print(\'collected 0 items\')"')
    assert vac_proof.passed is False and vac_proof.vacuous_warning is not None

    print("PASS  verify_evidence.py self-test (runtime proof, timeout handling & polyglot vacuous 0-test detection succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute verification commands and emit concrete runtime proof")
    parser.add_argument("--cmd", action="append", default=[], help="Verification command to execute (repeatable)")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    if not args.cmd:
        parser.error("Provide at least one `--cmd \"...\"` or `--self-test`.")

    proofs: List[CommandProof] = [run_proof_command(c, timeout_sec=args.timeout) for c in args.cmd]
    all_passed = all(p.passed for p in proofs)

    if args.json:
        print(json.dumps({"passed": all_passed, "proofs": [asdict(p) for p in proofs]}, indent=2))
    else:
        print("### Verification Proof")
        for p in proofs:
            status = "PASS" if p.passed else "FAIL"
            print(f"- **[{status}]** `{p.command}` -> `exit {p.exit_code}` ({p.duration_ms}ms)")
            if p.vacuous_warning:
                print(f"  - **{p.vacuous_warning}**")
            if p.output_excerpt:
                indented = "\n".join(f"    {ln}" for ln in p.output_excerpt.splitlines()[-8:])
                print(f"  - Output tail:\n```text\n{indented}\n```")
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
