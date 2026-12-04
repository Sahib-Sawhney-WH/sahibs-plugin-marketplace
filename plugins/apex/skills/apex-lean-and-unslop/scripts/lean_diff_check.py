#!/usr/bin/env python3
"""
Apex Lean Diff & Anti-Slop Scanner (`lean_diff_check.py`)
=========================================================

Enforces `Subtract Before You Add` and catches AI-generated code slop across Python,
TypeScript/JavaScript, Go, Rust, C#, and Java files (or active `git diff`):

- SLOP-001 (WARNING):  AI narration / conversational residue comments (`# Step 1:`, `// Updated to fix...`)
- SLOP-002 (CRITICAL): Truncation / unimplemented placeholder stubs (`...existing code...`, `pass # placeholder`)
- SLOP-003 (CRITICAL): Silent exception swallowing (`except Exception: pass`, `except: pass`, empty `catch {}`)
- SLOP-004 (WARNING):  Leftover debug traps (`debugger;`, `breakpoint()`, `print("DEBUG`, `console.log("DEBUG`)
- SLOP-005 (WARNING):  Oversized >90-line Python functions hurting reader load

Run `python lean_diff_check.py --self-test` to verify all checks offline.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".venv",
    "venv",
    "dist",
    "build",
    "out",
    "bin",
    "obj",
}
CODE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".cs", ".go", ".rs", ".java"}

NARRATION_COMMENT_RE = re.compile(
    r"""(?ix)
    ^\s*(?:\#|//)\s*(?:
        step\s+\d+\s*:
        |here\s+we\s+(?:initialize|define|create|handle|update|check|return)\b
        |updated?\s+(?:to\s+fix|per\s+user|as\s+requested)\b
        |added?\s+(?:new\s+helper|error\s+handling\s+here)\b
    )
    """
)

TRUNCATION_STUB_RE = re.compile(
    r"""(?ix)
    (?:
        (?:\#|//|/\*)\s*\.\.\.\s*(?:existing|rest\s+of|previous|remaining|unchanged)\s+code
        |^\s*\.\.\.\s*(?:\#|//)\s*existing
        |\bpass\s*\#\s*(?:todo|placeholder|implement\s+me)\b
        |\braise\s+NotImplementedError\s*\(\s*["']TODO
        |\bthrow\s+new\s+Error\s*\(\s*["']TODO:\s*implement
    )
    """
)

DEBUG_ARTIFACT_RE = re.compile(
    r"""(?x)
    \bdebugger\s*;
    |\bbreakpoint\s*\(\s*\)
    |\bconsole\.log\s*\(\s*["'`]DEBUG\b
    |\bprint\s*\(\s*[f"']*DEBUG\b
    """
)

EMPTY_JS_CATCH_RE = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{(?:\s|//[^\n]*|/\*[\s\S]*?\*/)*\}", re.MULTILINE)


@dataclass
class SlopFinding:
    code: str
    severity: str
    location: str
    message: str
    why: str
    fix: str


class LeanDiffScanner:
    def __init__(self, max_func_lines: int = 90) -> None:
        self.max_func_lines = max_func_lines
        self.findings: List[SlopFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(SlopFinding(code, severity, location, message, why, fix))

    def scan_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in CODE_EXTS:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Target path does not exist", "Cannot inspect missing path.", "Pass an existing file or folder.")

        for f in files:
            if f.name == "lean_diff_check.py":
                continue
            self._scan_file(f)

        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _scan_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if TRUNCATION_STUB_RE.search(line):
                self.add(
                    "SLOP-002",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Truncation / unimplemented placeholder artifact left in code",
                    "Incomplete placeholder stubs break production execution immediately.",
                    "Write the complete implementation or delete the unused stub.",
                )
            if NARRATION_COMMENT_RE.search(line):
                self.add(
                    "SLOP-001",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "AI narration comment restates what the code already says",
                    "Step-by-step narration comments add reader noise and rot as code evolves (`P-06 Minimize Reader Load`).",
                    "Delete narration comments; keep comments only for non-obvious *why* invariants.",
                )
            is_comment_line = line.lstrip().startswith(("#", "//", "*", "/*"))
            if DEBUG_ARTIFACT_RE.search(line) and not is_comment_line:
                self.add(
                    "SLOP-004",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "Leftover interactive debug trap or `DEBUG` print statement",
                    "Halts runtime execution or leaks noisy debug logs in production.",
                    "Remove `debugger;` / `breakpoint()` / `DEBUG` print statements before finishing.",
                )

        suffix = filepath.suffix.lower()
        if suffix == ".py":
            self._scan_python_ast(filepath, text)
        elif suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".cs", ".java"}:
            for m in EMPTY_JS_CATCH_RE.finditer(text):
                prefix = text[: m.start()]
                cur_line = prefix[prefix.rfind("\n") + 1 :]
                if cur_line.lstrip().startswith("//"):
                    continue
                lineno = prefix.count("\n") + 1
                self.add(
                    "SLOP-003",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Empty `catch {}` block silently swallows runtime exceptions",
                    "Masks root causes and leaves state half-mutated without telemetry.",
                    "Propagate the error, handle a specific expected error code explicitly, or log context.",
                )

    def _scan_python_ast(self, filepath: Path, text: str) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "File cannot run.", "Fix syntax error.")
            return

        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                is_broad = (
                    node.type is None
                    or (isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"})
                    or (
                        isinstance(node.type, ast.Tuple)
                        and any(isinstance(el, ast.Name) and el.id in {"Exception", "BaseException"} for el in node.type.elts)
                    )
                )
                is_noop = len(node.body) == 1 and (
                    isinstance(node.body[0], ast.Pass)
                    or (isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and node.body[0].value.value is Ellipsis)
                )
                if is_broad and is_noop:
                    self.add(
                        "SLOP-003",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        "Broad `except Exception: pass` / bare `except: pass` silently swallows failures",
                        "Hides real bugs and corrupts downstream state.",
                        "Catch only the narrow expected exception type (e.g. `FileNotFoundError`) or re-raise/log.",
                    )

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and getattr(node, "end_lineno", None):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                if span > self.max_func_lines:
                    self.add(
                        "SLOP-005",
                        "WARNING",
                        f"{filepath}:{node.lineno}",
                        f"Function `{node.name}` spans {span} lines (threshold: {self.max_func_lines})",
                        "Long monolithic functions obscure invariants and resist isolated unit testing.",
                        "Extract cohesive pure helper functions or simplify branching via early returns.",
                    )


def git_diff_stats(cwd: Path) -> dict:
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), "diff", "--no-renames", "--numstat", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        added = 0
        removed = 0
        changed_files: List[str] = []
        if proc.returncode == 0:
            for line in proc.stdout.strip().splitlines():
                parts = line.split("\t")
                if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                    added += int(parts[0])
                    removed += int(parts[1])
                    changed_files.append(parts[2])
        untracked = subprocess.run(
            ["git", "-C", str(cwd), "ls-files", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if untracked.returncode == 0:
            for rel in untracked.stdout.strip().splitlines():
                rel_clean = rel.strip()
                if rel_clean and rel_clean not in changed_files:
                    changed_files.append(rel_clean)
        return {"added": added, "removed": removed, "net_delta": added - removed, "files": changed_files}
    except Exception:  # noqa: BLE001
        return {"added": 0, "removed": 0, "net_delta": 0, "files": []}


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        clean_py = root / "clean.py"
        clean_py.write_text(
            "def parse_port(raw: str) -> int:\n    port = int(raw)\n    if not (1 <= port <= 65535):\n        raise ValueError(raw)\n    return port\n",
            encoding="utf-8",
        )
        s_clean = LeanDiffScanner()
        assert s_clean.scan_paths([clean_py]) and s_clean.findings == []

        sloppy_py = root / "sloppy.py"
        sloppy_py.write_text(
            """
# Step 1: Initialize data
def run():
    breakpoint()
    try:
        # ... existing code ...
        x = 1
    except Exception:
        pass
""",
            encoding="utf-8",
        )
        sloppy_ts = root / "sloppy.ts"
        sloppy_ts.write_text(
            """
export function load() {
  debugger;
  try { fetch("/api"); } catch (err) {}
}
""",
            encoding="utf-8",
        )
        s_bad = LeanDiffScanner()
        assert not s_bad.scan_paths([sloppy_py, sloppy_ts])
        codes = {f.code for f in s_bad.findings}
        assert {"SLOP-001", "SLOP-002", "SLOP-003", "SLOP-004"}.issubset(codes), f"Got codes: {codes}"

    print("PASS  lean_diff_check.py self-test (narration comments, truncation stubs, swallowed exceptions & debug traps succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Apex Lean Diff & Anti-Slop Scanner")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--git", action="store_true", help="Scan changed files from `git diff HEAD` in current workspace")
    parser.add_argument("--max-func-lines", type=int, default=90)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    cwd = Path.cwd()
    stats = git_diff_stats(cwd) if args.git else None
    targets: List[Path] = [Path(p) for p in args.paths]
    if args.git and not targets and stats:
        targets = [cwd / rel for rel in stats["files"] if (cwd / rel).is_file()]

    if not targets and not args.git:
        parser.error("Pass target paths, `--git`, or `--self-test`.")

    scanner = LeanDiffScanner(max_func_lines=args.max_func_lines)
    passed = scanner.scan_paths(targets) if targets else True

    if args.json:
        print(json.dumps({"passed": passed, "diff_stats": stats, "findings": [asdict(f) for f in scanner.findings]}, indent=2))
    else:
        crit = [f for f in scanner.findings if f.severity == "CRITICAL"]
        warn = [f for f in scanner.findings if f.severity == "WARNING"]
        print("# Apex Lean Diff Report\n")
        if stats:
            print(f"Diff Footprint: +{stats['added']} / -{stats['removed']} (net {stats.get('net_delta', 0):+d} lines across {len(stats['files'])} files)")
        print(f"Found: {len(crit)} critical, {len(warn)} warnings\n")
        for f in scanner.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}` - {f.message}\n  Fix: {f.fix}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
