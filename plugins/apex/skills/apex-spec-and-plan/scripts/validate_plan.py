#!/usr/bin/env python3
"""
Apex Implementation Plan Validator (`validate_plan.py`)
=======================================================

Verifies that architectural implementation plans are concrete, file-scoped, and
verifiable (preventing vague hand-waving and unbounded subagent repo crawls):

- PLAN-001 (CRITICAL): Plan contains zero structured task blocks (`### Task` or `- [ ]`)
- PLAN-002 (WARNING):  Task block omits explicit file paths (`Files:` or backticked file path)
- PLAN-003 (CRITICAL): Plan or task omits executable verification commands (`Verify:` / `Proof:`)
- PLAN-004 (WARNING):  Plan contains hand-waving placeholders (`TBD`, `update as needed`, `handle edge cases appropriately`)

Run `python validate_plan.py --self-test` to verify offline.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List

TASK_HEADER_RE = re.compile(r"^(#{2,4})\s+(Task|Step|Slice)\s+\d+", re.IGNORECASE | re.MULTILINE)
FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
CHECKBOX_RE = re.compile(r"^\s*-\s*\[[ xX]\]\s+", re.MULTILINE)
FILE_PATH_RE = re.compile(r"(?:\bFiles?\s*:|`[A-Za-z0-9_./\\\[\]+@-]+\.[a-zA-Z0-9]{1,8}(?::\d+(?:-\d+)?)?`)", re.IGNORECASE)
VERIFY_CMD_RE = re.compile(r"(?:\b(?:Verify(?:\s+(?:RED|GREEN))?|Verification|Proof|Test\s+Command)\s*:\s*\S+|```(?:bash|sh|powershell|cmd)\s*\r?\n\s*\S+)", re.IGNORECASE)
VAGUE_PHRASE_RE = re.compile(
    r"\b(?:TBD|TODO:\s*fill\s+in|update\s+as\s+needed|handle\s+edge\s+cases\s+appropriately|adjust\s+accordingly|etc\.\s+as\s+necessary)\b",
    re.IGNORECASE,
)


def _mask_fences(text: str) -> str:
    out: List[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines(keepends=True):
        nl = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
        body = line[: len(line) - len(nl)]
        m = FENCE_OPEN_RE.match(body)
        if not fence_char:
            if m:
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
            out.append(line)
        else:
            close_m = re.match(rf"^\s{{0,3}}{re.escape(fence_char)}{{{fence_len},}}\s*$", body)
            out.append((" " * len(body)) + nl)
            if close_m:
                fence_char = ""
                fence_len = 0
    return "".join(out)


@dataclass
class PlanFinding:
    code: str
    severity: str
    location: str
    message: str
    fix: str


def validate_plan_text(text: str, label: str = "<plan>") -> List[PlanFinding]:
    findings: List[PlanFinding] = []
    masked = _mask_fences(text)
    raw_matches = list(TASK_HEADER_RE.finditer(masked))
    primary = [m for m in raw_matches if m.group(2).lower() in ("task", "slice")]
    chosen = primary if primary else raw_matches
    top_level = min((len(m.group(1)) for m in chosen), default=0)
    task_matches = [m for m in chosen if len(m.group(1)) == top_level]
    has_checkboxes = bool(CHECKBOX_RE.search(masked))

    if not task_matches and not has_checkboxes:
        findings.append(
            PlanFinding(
                "PLAN-001",
                "CRITICAL",
                label,
                "Plan contains no structured task headings (`### Task N: ...`) or checklist items (`- [ ] ...`).",
                "Break the plan into numbered, file-scoped tasks (`### Task 1: ...`).",
            )
        )

    if not VERIFY_CMD_RE.search(text):
        findings.append(
            PlanFinding(
                "PLAN-003",
                "CRITICAL",
                label,
                "Plan defines no `Verify:` / `Proof:` section or runnable verification command block.",
                "Add exact test/CLI verification commands (`Verify: pytest tests/test_x.py`) to each task.",
            )
        )

    for idx, m in enumerate(task_matches):
        start = m.start()
        end = task_matches[idx + 1].start() if idx + 1 < len(task_matches) else len(text)
        block = text[start:end]
        lineno = text[:start].count("\n") + 1
        title = m.group(0).strip()
        if not FILE_PATH_RE.search(block):
            findings.append(
                PlanFinding(
                    "PLAN-002",
                    "WARNING",
                    f"{label}:{lineno}",
                    f"`{title}` specifies no explicit target file path (`Files:` or `` `path/to/file.ext` ``).",
                    "List exact files to create/modify so `slice-builder` subagents stay tightly scoped.",
                )
            )
        if not VERIFY_CMD_RE.search(block):
            findings.append(
                PlanFinding(
                    "PLAN-003",
                    "CRITICAL",
                    f"{label}:{lineno}",
                    f"`{title}` specifies no `Verify:` / `Proof:` command.",
                    "Include an exact runnable command proving the task slice works before moving on.",
                )
            )

    for lineno, line in enumerate(masked.splitlines(), start=1):
        vm = VAGUE_PHRASE_RE.search(line)
        if vm:
            findings.append(
                PlanFinding(
                    "PLAN-004",
                    "WARNING",
                    f"{label}:{lineno}",
                    f"Vague hand-waving phrase `{vm.group(0)}` leaves ambiguity for implementation subagents.",
                    "State the exact behavior, edge condition, or file change concretely.",
                )
            )

    return findings


def _run_self_test() -> int:
    good_plan = """# Auth Token Refresh Plan

### Task 1: Add token expiry parser
- Files: `src/auth/token.py`, `tests/test_token.py`
- Action: Parse `exp` claim into UTC `datetime` and reject skew >60s.
- Verify: `pytest tests/test_token.py -q`

### Task 2: Wire refresh middleware
- Files: `src/api/middleware.py`
- Verify: `pytest tests/test_middleware.py -q`
"""
    assert validate_plan_text(good_plan, "good.md") == []

    bad_plan = """# Vague Plan
We should refactor auth and update as needed.
### Task 1: Do auth stuff
Make it work and TBD later.
"""
    bad_findings = validate_plan_text(bad_plan, "bad.md")
    codes = {f.code for f in bad_findings}
    assert {"PLAN-002", "PLAN-003", "PLAN-004"}.issubset(codes), f"Got {codes}"

    print("PASS  validate_plan.py self-test (task structure, file scoping, proof commands & anti-handwaving checks succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Apex engineering plans")
    parser.add_argument("path", nargs="?", help="Markdown plan file to validate")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())
    if not args.path:
        parser.error("Provide a plan file path or `--self-test`.")

    target = Path(args.path)
    if not target.is_file():
        missing = [PlanFinding("PARSE-000", "CRITICAL", str(target), "Plan file does not exist or is a directory.", "Pass an existing Markdown plan file.")]
        if args.json:
            print(json.dumps({"passed": False, "findings": [asdict(f) for f in missing]}, indent=2))
        else:
            print(f"- [PARSE-000] (CRITICAL) `{target}` - Plan file does not exist or is a directory.")
        sys.exit(1)
    findings = validate_plan_text(target.read_text(encoding="utf-8"), str(target))
    passed = not any(f.severity == "CRITICAL" for f in findings)
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in findings]}, indent=2))
    else:
        for f in findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}` - {f.message}\n  Fix: {f.fix}")
        if not findings:
            print(f"PASS  {target} is concrete, file-scoped, and verifiable.")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
