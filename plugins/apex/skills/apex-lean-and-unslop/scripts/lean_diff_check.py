#!/usr/bin/env python3
"""
Apex Lean Diff, Anti-Slop & Test-Hygiene Scanner (`lean_diff_check.py`)
=======================================================================

Enforces `Subtract Before You Add` across both product code and test suites in Python,
TypeScript/JavaScript, Go, Rust, C#, and Java files (or active `git diff`):

- SLOP-001 (WARNING):  AI narration / conversational residue comments (`# Step 1:`, `// Updated to fix...`)
- SLOP-002 (CRITICAL): Truncation / unimplemented placeholder stubs (`...existing code...`, `pass # placeholder`)
- SLOP-003 (CRITICAL): Silent exception swallowing (`except Exception: pass`, `except: pass`, empty `catch {}`)
- SLOP-004 (WARNING):  Leftover debug traps (`debugger;`, `breakpoint()`, `print("DEBUG`, `console.log("DEBUG`)
- SLOP-005 (WARNING):  Oversized >90-line Python functions hurting reader load
- TEST-001 (WARNING):  Module/session-scoped whole-tree AST/source retention in tests (CI RAM blowup)
- TEST-002 (WARNING):  Combinatorial `2^N` boolean flag grids (`itertools.product`, >=3 boolean comprehensions/loops, or >=3 stacked boolean `@parametrize`)
- TEST-003 (WARNING):  Mock `return_value = X` -> `assert mock() == X` tautologies with zero real SUT call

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
from typing import Dict, Iterable, List, Optional, Set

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
TEST_DIR_NAMES = {"tests", "test", "__tests__"}
FIXTURE_FOLDER_SEGMENTS = {"fixtures", "fixture", "testdata", "goldens", "snapshots", "samples"}
JS_TEST_SUFFIXES = (
    ".test.ts",
    ".spec.ts",
    ".test.tsx",
    ".spec.tsx",
    ".test.js",
    ".spec.js",
    ".test.mjs",
    ".spec.mjs",
    ".test.cjs",
    ".spec.cjs",
)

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

JS_BOOL_GRID_RE = re.compile(
    r"""(?x)
    (?:
        for\s*\(\s*(?:const|let)\s+\w+\s+of\s+\[\s*(?:true\s*,\s*false|false\s*,\s*true)\s*\](?:\s+as\s+const)?\s*\)\s*\{?\s*
        for\s*\(\s*(?:const|let)\s+\w+\s+of\s+\[\s*(?:true\s*,\s*false|false\s*,\s*true)\s*\](?:\s+as\s+const)?\s*\)\s*\{?\s*
        for\s*\(\s*(?:const|let)\s+\w+\s+of\s+\[\s*(?:true\s*,\s*false|false\s*,\s*true)\s*\](?:\s+as\s+const)?\s*\)
    )
    |(?:
        \bcartesian(?:Product)?\s*\(\s*
        (?:\[\s*(?:true\s*,\s*false|false\s*,\s*true)\s*\](?:\s+as\s+const)?\s*,\s*){2,}
        \[\s*(?:true\s*,\s*false|false\s*,\s*true)\s*\](?:\s+as\s+const)?\s*\)
    )
    """,
    re.MULTILINE,
)

MOCK_CONSTRUCTORS = {"Mock", "MagicMock", "AsyncMock", "NonCallableMock", "create_autospec"}
JS_TEST_BLOCK_START_RE = re.compile(r"\b(?:it|test)(?:\.(?:only|concurrent))?(?:\.each\s*\([^)]*\))?\s*\(")
JS_MOCK_DECL_RE = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::(?:[^=;\n]|=>)+)?=\s*(?:vi|jest)\s*\.\s*(?:fn|spyOn)\b([^;]*)",
    re.DOTALL,
)
JS_OBJ_MOCK_PROP_RE = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=;\n]+)?=\s*\{([^{}]*)\}",
    re.DOTALL,
)
JS_PROP_FN_ENTRY_RE = re.compile(
    r"\b([A-Za-z_$][\w$]*)\s*:\s*(?:vi|jest)\s*\.\s*fn\b([^,}\n;]*)"
)
JS_DIRECT_MOCK_CFG_RE = re.compile(
    r"""(?x)
    (?:
        (?:vi|jest)\s*\.\s*mocked\s*\(\s*([A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s*\)
        |\(\s*([A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s+as\s+[^)]+\)
        |([A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*)
    )
    \s*\.\s*mock(?:ReturnValue|ResolvedValue|RejectedValue|Implementation)(?:Once)?\s*\(
    """
)
JS_ROOT_CALL_RE = re.compile(r"(?<![.\w$])([A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s*(?:<[^()\n]*>)?\s*\(")
JS_KEYWORDS_AND_TEST_GLOBALS = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "function",
    "return",
    "typeof",
    "await",
    "vi",
    "jest",
    "expect",
    "assert",
    "Boolean",
    "Number",
    "String",
    "Object",
    "Array",
    "JSON",
    "Promise",
    "Math",
    "Error",
    "TypeError",
    "RangeError",
    "SyntaxError",
    "URIError",
    "ReferenceError",
}


def _scrub_js_comments_and_strings(src: str) -> str:
    """Blank JS/TS comments and string literals while preserving line numbers and `${...}` expressions."""
    out: List[str] = []
    template_brace_stack: List[int] = []
    in_template_text = False
    i = 0
    n = len(src)

    while i < n:
        if in_template_text:
            ch = src[i]
            nxt = src[i + 1] if i + 1 < n else ""
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
            elif ch == "`":
                out.append("`")
                in_template_text = False
                i += 1
            elif ch == "$" and nxt == "{":
                out.append("  ")
                template_brace_stack.append(0)
                in_template_text = False
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
        elif ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n and not (src[i] == "*" and i + 1 < n and src[i + 1] == "/"):
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
        elif ch in {"'", '"'}:
            quote = ch
            out.append(quote)
            i += 1
            while i < n and src[i] != quote:
                if src[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append(quote)
                i += 1
        elif ch == "`":
            out.append("`")
            in_template_text = True
            i += 1
        elif ch == "{" and template_brace_stack:
            template_brace_stack[-1] += 1
            out.append("{")
            i += 1
        elif ch == "}" and template_brace_stack:
            if template_brace_stack[-1] == 0:
                template_brace_stack.pop()
                out.append(" ")
                in_template_text = True
            else:
                template_brace_stack[-1] -= 1
                out.append("}")
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _iter_js_test_blocks(scrubbed: str) -> Iterable[tuple[int, str]]:
    n = len(scrubbed)
    for m in JS_TEST_BLOCK_START_RE.finditer(scrubbed):
        # Scan arguments inside outer `it(` / `test(` call at paren_depth == 1 to find the callback `{`
        paren_depth = 1
        pos = m.end()
        brace_idx = -1
        while pos < n and paren_depth > 0:
            c = scrubbed[pos]
            if c == "(":
                paren_depth += 1
            elif c == ")":
                paren_depth -= 1
            elif paren_depth == 1:
                if c == "=" and pos + 1 < n and scrubbed[pos + 1] == ">":
                    tail_m = re.match(r"=>\s*\{", scrubbed[pos : min(n, pos + 40)])
                    if tail_m:
                        brace_idx = pos + tail_m.end() - 1
                        break
                elif scrubbed.startswith("function", pos) and (pos == 0 or not (scrubbed[pos - 1].isalnum() or scrubbed[pos - 1] in "_$")):
                    fn_m = re.match(r"function\b[^{;]*\{", scrubbed[pos : min(n, pos + 160)])
                    if fn_m:
                        brace_idx = pos + fn_m.end() - 1
                        break
            pos += 1

        if brace_idx == -1:
            continue
        depth = 1
        bpos = brace_idx + 1
        while bpos < n and depth > 0:
            bc = scrubbed[bpos]
            if bc == "{":
                depth += 1
            elif bc == "}":
                depth -= 1
            bpos += 1
        if depth == 0:
            lineno = scrubbed[: m.start()].count("\n") + 1
            yield lineno, scrubbed[brace_idx + 1 : bpos - 1]
SAFE_ASSERT_BUILTINS = {
    "len",
    "str",
    "int",
    "float",
    "bool",
    "list",
    "dict",
    "set",
    "tuple",
    "isinstance",
    "issubclass",
    "getattr",
    "hasattr",
    "repr",
    "any",
    "all",
    "enumerate",
    "zip",
    "range",
    "sorted",
}


def _is_test_file(filepath: Path) -> bool:
    low_name = filepath.name.lower()
    if low_name == "conftest.py" or low_name.startswith("test_"):
        return True
    if low_name.endswith(("_test.py", "_tests.py")) or low_name.endswith(JS_TEST_SUFFIXES):
        return True
    return any(part.lower() in TEST_DIR_NAMES for part in filepath.parts[:-1])


def _iter_shallow_expr(node: ast.AST) -> Iterable[ast.AST]:
    """Walk AST nodes in top-to-bottom source pre-order without descending into nested def/class scopes."""
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        children = [
            child
            for child in ast.iter_child_nodes(cur)
            if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        for child in reversed(children):
            stack.append(child)


def _is_recursive_walk_call(n: ast.AST) -> bool:
    if not isinstance(n, ast.Call):
        return False
    if isinstance(n.func, ast.Attribute):
        if n.func.attr in {"rglob", "walk"}:
            return True
        if n.func.attr == "glob" and n.args:
            first = n.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str) and "**" in first.value:
                return True
    elif isinstance(n.func, ast.Name) and n.func.id == "walk":
        return True
    return False


def _expr_references_narrow_fixtures(expr: ast.AST, fixture_vars: Optional[Set[str]] = None) -> bool:
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            parts = [seg.lower() for seg in re.split(r"[\\/]", sub.value) if seg]
            if any(seg in FIXTURE_FOLDER_SEGMENTS for seg in parts):
                return True
        elif isinstance(sub, ast.Name):
            if fixture_vars and sub.id in fixture_vars:
                return True
            tokens = [tok.lower() for tok in re.split(r"_+", sub.id) if tok]
            if any(tok in FIXTURE_FOLDER_SEGMENTS for tok in tokens):
                return True
    return False


def _collect_fixture_path_vars(nodes: Iterable[ast.AST], initial: Optional[Set[str]] = None) -> Set[str]:
    out: Set[str] = set(initial or ())
    node_list = list(nodes)
    changed = True
    while changed:
        changed = False
        for n in node_list:
            if isinstance(n, ast.Assign) and _expr_references_narrow_fixtures(n.value, out):
                for t in n.targets:
                    if isinstance(t, ast.Name) and t.id not in out:
                        out.add(t.id)
                        changed = True
            elif isinstance(n, ast.AnnAssign) and n.value is not None and _expr_references_narrow_fixtures(n.value, out):
                if isinstance(n.target, ast.Name) and n.target.id not in out:
                    out.add(n.target.id)
                    changed = True
    return out


def _has_broad_recursive_walk(nodes: Iterable[ast.AST], fixture_vars: Optional[Set[str]] = None) -> bool:
    node_list = list(nodes)
    fvars = _collect_fixture_path_vars(node_list, fixture_vars)
    walk_calls = [n for n in node_list if isinstance(n, ast.Call) and _is_recursive_walk_call(n)]
    if not walk_calls:
        return False
    return any(not _expr_references_narrow_fixtures(c, fvars) for c in walk_calls)


def _is_heavy_load_call(n: ast.AST) -> bool:
    if not isinstance(n, ast.Call):
        return False
    if isinstance(n.func, ast.Attribute) and n.func.attr in {"parse", "read_text", "read_bytes", "read", "readlines"}:
        return True
    if isinstance(n.func, ast.Name) and n.func.id == "parse":
        return True
    return False


def _expr_contains_heavy_call(expr: ast.AST) -> bool:
    return any(_is_heavy_load_call(sub) for sub in ast.walk(expr))


def _expr_retains_heavy_var(expr: ast.AST, heavy_vars: Set[str]) -> bool:
    if isinstance(expr, ast.Name):
        return expr.id in heavy_vars
    if isinstance(expr, (ast.Tuple, ast.List, ast.Set)):
        return any(_expr_retains_heavy_var(el, heavy_vars) for el in expr.elts)
    if isinstance(expr, ast.Dict):
        return any(_expr_retains_heavy_var(v, heavy_vars) for v in expr.values if v is not None)
    if isinstance(expr, ast.IfExp):
        return _expr_retains_heavy_var(expr.body, heavy_vars) or _expr_retains_heavy_var(expr.orelse, heavy_vars)
    if isinstance(expr, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
        return _expr_retains_heavy_var(expr.elt, heavy_vars)
    if isinstance(expr, ast.DictComp):
        return _expr_retains_heavy_var(expr.value, heavy_vars)
    if isinstance(expr, ast.Call):
        if isinstance(expr.func, ast.Name) and expr.func.id in {"list", "tuple", "set", "dict"} and expr.args:
            return _expr_retains_heavy_var(expr.args[0], heavy_vars)
        if isinstance(expr.func, ast.Attribute) and expr.func.attr == "splitlines":
            return _expr_retains_heavy_var(expr.func.value, heavy_vars)
    return False


def _retains_heavy_source_objects(nodes: List[ast.AST], *, is_module_level: bool = False) -> bool:
    heavy_vars: Set[str] = set()
    changed = True
    while changed:
        changed = False
        for n in nodes:
            if isinstance(n, ast.Assign):
                if _expr_contains_heavy_call(n.value) or _expr_retains_heavy_var(n.value, heavy_vars):
                    for t in n.targets:
                        if isinstance(t, ast.Name) and t.id not in heavy_vars:
                            heavy_vars.add(t.id)
                            changed = True
                        elif isinstance(t, ast.Subscript):
                            return True
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                if _expr_contains_heavy_call(n.value) or _expr_retains_heavy_var(n.value, heavy_vars):
                    if isinstance(n.target, ast.Name) and n.target.id not in heavy_vars:
                        heavy_vars.add(n.target.id)
                        changed = True
                    elif isinstance(n.target, ast.Subscript):
                        return True

    if is_module_level and heavy_vars:
        return True

    for n in nodes:
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            if _expr_contains_heavy_call(n.elt) or _expr_retains_heavy_var(n.elt, heavy_vars):
                return True
        elif isinstance(n, ast.DictComp):
            if (
                _expr_contains_heavy_call(n.key)
                or _expr_contains_heavy_call(n.value)
                or _expr_retains_heavy_var(n.value, heavy_vars)
            ):
                return True
        elif isinstance(n, (ast.Return, ast.Yield, ast.YieldFrom)) and n.value is not None:
            if _expr_contains_heavy_call(n.value) or _expr_retains_heavy_var(n.value, heavy_vars):
                return True
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"append", "extend", "update", "setdefault"}:
            for arg in n.args:
                if _expr_contains_heavy_call(arg) or _expr_retains_heavy_var(arg, heavy_vars):
                    return True
    return False


def _is_long_lived_test_cache_decorator(dec: ast.AST) -> bool:
    if isinstance(dec, ast.Name) and dec.id in {"lru_cache", "cache"}:
        return True
    if isinstance(dec, ast.Attribute) and dec.attr in {"lru_cache", "cache"}:
        return True
    if isinstance(dec, ast.Call):
        callee_name = ""
        if isinstance(dec.func, ast.Name):
            callee_name = dec.func.id
        elif isinstance(dec.func, ast.Attribute):
            callee_name = dec.func.attr
        if callee_name in {"lru_cache", "cache"}:
            return True
        if callee_name == "fixture":
            if dec.args and isinstance(dec.args[0], ast.Constant) and dec.args[0].value in {"session", "package", "module"}:
                return True
            for kw in dec.keywords:
                if kw.arg == "scope" and isinstance(kw.value, ast.Constant) and kw.value.value in {"session", "package", "module"}:
                    return True
    return False


def _is_bool_pair(node: ast.AST, bool_pair_vars: Optional[Set[str]] = None) -> bool:
    if bool_pair_vars and isinstance(node, ast.Name) and node.id in bool_pair_vars:
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)) and len(node.elts) == 2:
        vals = [el.value for el in node.elts if isinstance(el, ast.Constant) and isinstance(el.value, bool)]
        return len(vals) == 2 and set(vals) == {True, False}
    return False


def _nested_bool_for_depth(for_node: ast.For, bool_pair_vars: Set[str], visited: Set[int]) -> int:
    if not _is_bool_pair(for_node.iter, bool_pair_vars):
        return 0
    visited.add(id(for_node))
    best_child = 0
    for stmt in for_node.body:
        if isinstance(stmt, ast.For):
            best_child = max(best_child, _nested_bool_for_depth(stmt, bool_pair_vars, visited))
    return 1 + best_child


def _call_root_name(func: ast.AST) -> Optional[str]:
    cur = func
    while isinstance(cur, ast.Attribute):
        cur = cur.value
    if isinstance(cur, ast.Name):
        return cur.id
    return None


def _dotted_attr_chain(expr: ast.AST) -> Optional[str]:
    parts: List[str] = []
    cur = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _is_patch_callee(func: ast.AST) -> Optional[str]:
    """Return 'patch' or 'patch.object' if func is a mock patch entrypoint, else None."""
    if isinstance(func, ast.Name) and func.id == "patch":
        return "patch"
    if isinstance(func, ast.Attribute):
        if func.attr == "patch":
            return "patch"
        if func.attr == "object":
            recv = func.value
            if (isinstance(recv, ast.Name) and recv.id == "patch") or (isinstance(recv, ast.Attribute) and recv.attr == "patch"):
                return "patch.object"
    return None


def _is_default_sentinel(val: ast.AST) -> bool:
    return (isinstance(val, ast.Name) and val.id == "DEFAULT") or (isinstance(val, ast.Attribute) and val.attr == "DEFAULT")


def _count_patch_decorators_injecting_arg(decorators: List[ast.expr]) -> int:
    count = 0
    for dec in decorators:
        if not isinstance(dec, ast.Call):
            continue
        kind = _is_patch_callee(dec.func)
        if not kind:
            continue
        has_explicit_new = any(kw.arg == "new" and not _is_default_sentinel(kw.value) for kw in dec.keywords)
        if not has_explicit_new:
            pos_new_idx = 1 if kind == "patch" else 2
            if len(dec.args) > pos_new_idx and not _is_default_sentinel(dec.args[pos_new_idx]):
                has_explicit_new = True
        if not has_explicit_new:
            count += 1
    return count


def _is_mock_creation_call(call: ast.Call) -> bool:
    if _is_patch_callee(call.func) is not None:
        return True
    if isinstance(call.func, ast.Name) and call.func.id in MOCK_CONSTRUCTORS:
        return True
    if isinstance(call.func, ast.Attribute) and call.func.attr in MOCK_CONSTRUCTORS:
        return True
    return False


def _is_self_assert_call(call: ast.Call) -> bool:
    return (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "self"
        and call.func.attr.startswith("assert")
    )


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
                if p.suffix.lower() in CODE_EXTS:
                    files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in CODE_EXTS:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Target path does not exist", "Cannot inspect missing path.", "Pass an existing file or folder.")

        for f in files:
            if f.name in {"lean_diff_check.py", "post-edit-lean-guard.mjs", "test_apex_suite.py"}:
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

        is_test = _is_test_file(filepath)
        suffix = filepath.suffix.lower()
        if suffix == ".py":
            self._scan_python_ast(filepath, text, is_test=is_test)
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
            if is_test:
                for m in JS_BOOL_GRID_RE.finditer(text):
                    lineno = text[: m.start()].count("\n") + 1
                    self.add(
                        "TEST-002",
                        "WARNING",
                        f"{filepath}:{lineno}",
                        "Combinatorial `2^N` boolean flag grid in test",
                        "Full Cartesian grids of independent boolean flags explode test counts exponentially without testing new logic.",
                        "Test each independent boolean flag linearly in one table (`N + 1` rows) plus only coupled pairs.",
                    )
                self._scan_js_mock_tautologies(filepath, text)

    def _scan_python_ast(self, filepath: Path, text: str, *, is_test: bool = False) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "File cannot run.", "Fix syntax error.")
            return

        if is_test:
            self._scan_python_test_hygiene(filepath, tree)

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

    def _scan_scope_bool_grids(
        self,
        filepath: Path,
        scope_nodes: List[ast.AST],
        inherited_bool_vars: Set[str],
        visited_bool_fors: Set[int],
    ) -> None:
        local_bool_vars: Set[str] = set(inherited_bool_vars)
        for n in scope_nodes:
            if isinstance(n, ast.Assign):
                is_bp = _is_bool_pair(n.value, local_bool_vars)
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        if is_bp:
                            local_bool_vars.add(t.id)
                        else:
                            local_bool_vars.discard(t.id)
            elif isinstance(n, ast.AnnAssign) and n.value is not None and isinstance(n.target, ast.Name):
                if _is_bool_pair(n.value, local_bool_vars):
                    local_bool_vars.add(n.target.id)
                else:
                    local_bool_vars.discard(n.target.id)

            if isinstance(n, ast.Call):
                callee = n.func.id if isinstance(n.func, ast.Name) else (n.func.attr if isinstance(n.func, ast.Attribute) else "")
                if callee == "product":
                    repeat_val = 1
                    for kw in n.keywords:
                        if kw.arg == "repeat" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, int):
                            repeat_val = kw.value.value
                    bool_arg_count = sum(1 for a in n.args if _is_bool_pair(a, local_bool_vars))
                    if (bool_arg_count >= 1 and repeat_val >= 3) or bool_arg_count >= 3:
                        self.add(
                            "TEST-002",
                            "WARNING",
                            f"{filepath}:{n.lineno}",
                            "Combinatorial `2^N` boolean flag grid via `itertools.product`",
                            "Full Cartesian grids of independent on/off flags multiply test counts exponentially without exercising new code paths.",
                            "Test each independent boolean flag linearly in one `@pytest.mark.parametrize` table (`N + 1` rows) plus only coupled pairs.",
                        )
            elif isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                bool_gens = sum(1 for gen in n.generators if _is_bool_pair(gen.iter, local_bool_vars))
                if bool_gens >= 3:
                    self.add(
                        "TEST-002",
                        "WARNING",
                        f"{filepath}:{n.lineno}",
                        f"Combinatorial `2^{bool_gens}` boolean flag comprehension in test",
                        "Cartesian comprehensions over independent boolean flags multiply test cases exponentially without adding coverage.",
                        "Replace the Cartesian comprehension with a linear `@pytest.mark.parametrize` table (`N + 1` rows) plus only coupled pairs.",
                    )
            elif isinstance(n, ast.For) and id(n) not in visited_bool_fors:
                depth = _nested_bool_for_depth(n, local_bool_vars, visited_bool_fors)
                if depth >= 3:
                    self.add(
                        "TEST-002",
                        "WARNING",
                        f"{filepath}:{n.lineno}",
                        f"Nested `{depth}`-level boolean flag loop (`2^{depth}` Cartesian grid) in test",
                        "Nested boolean flag loops explode assertion counts without testing distinct logic paths.",
                        "Test each independent boolean flag linearly in one `@pytest.mark.parametrize` table (`N + 1` rows).",
                    )

    def _scan_python_test_hygiene(self, filepath: Path, tree: ast.Module) -> None:
        module_walk_vars: Set[str] = set()
        module_bool_vars: Set[str] = set()
        top_level_helpers: Dict[str, ast.FunctionDef] = {
            s.name: s for s in tree.body if isinstance(s, ast.FunctionDef)
        }
        module_shallow: List[ast.AST] = []
        for s in tree.body:
            if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                module_shallow.extend(_iter_shallow_expr(s))
        module_fixture_vars = _collect_fixture_path_vars(module_shallow)

        # 1. Module top-level TEST-001 (whole-tree walk + AST/text retention, including helper calls) & module_bool_vars
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
                continue
            shallow_nodes = list(_iter_shallow_expr(stmt))
            has_walk = _has_broad_recursive_walk(shallow_nodes, module_fixture_vars)
            refs_walk_var = any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in module_walk_vars for n in shallow_nodes)

            if isinstance(stmt, ast.Assign):
                if has_walk:
                    for t in stmt.targets:
                        if isinstance(t, ast.Name):
                            module_walk_vars.add(t.id)
                if _is_bool_pair(stmt.value, module_bool_vars):
                    for t in stmt.targets:
                        if isinstance(t, ast.Name):
                            module_bool_vars.add(t.id)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                if has_walk:
                    module_walk_vars.add(stmt.target.id)
                if _is_bool_pair(stmt.value, module_bool_vars):
                    module_bool_vars.add(stmt.target.id)

            direct_retain = (has_walk or refs_walk_var) and _retains_heavy_source_objects(shallow_nodes, is_module_level=True)
            helper_retain = False
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                for n in shallow_nodes:
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in top_level_helpers:
                        h_nodes = list(_iter_shallow_expr(top_level_helpers[n.func.id]))
                        h_walk = _has_broad_recursive_walk(h_nodes, module_fixture_vars) or any(
                            isinstance(hn, ast.Name) and isinstance(hn.ctx, ast.Load) and hn.id in module_walk_vars for hn in h_nodes
                        )
                        if h_walk and _retains_heavy_source_objects(h_nodes):
                            helper_retain = True
                            break

            if direct_retain or helper_retain:
                self.add(
                    "TEST-001",
                    "WARNING",
                    f"{filepath}:{stmt.lineno}",
                    "Module-level recursive repo scan retains parsed ASTs or file text in memory for the entire test run",
                    "Module-global source-tree caches pin hundreds of MBs to 1+ GB of RAM across every pytest worker.",
                    "Move the file scan inside the test function so AST/source objects are freed immediately, or cache only compact scalar tuples.",
                )

        # 2. Scope-isolated TEST-002 checks (module scope + each class/function scope without cross-function variable leakage)
        visited_bool_fors: Set[int] = set()
        self._scan_scope_bool_grids(filepath, module_shallow, module_bool_vars, visited_bool_fors)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                cls_shallow: List[ast.AST] = []
                for s in node.body:
                    if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        cls_shallow.extend(_iter_shallow_expr(s))
                self._scan_scope_bool_grids(filepath, cls_shallow, module_bool_vars, visited_bool_fors)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_body_shallow: List[ast.AST] = []
                for s in node.body:
                    fn_body_shallow.extend(_iter_shallow_expr(s))
                for dec in node.decorator_list:
                    fn_body_shallow.extend(_iter_shallow_expr(dec))
                self._scan_scope_bool_grids(filepath, fn_body_shallow, module_bool_vars, visited_bool_fors)

        # 3. Function-level checks: TEST-001 (session/module/cached fixtures), TEST-002 (stacked boolean @parametrize), TEST-003 (mock tautologies)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            if any(_is_long_lived_test_cache_decorator(d) for d in node.decorator_list):
                fn_nodes = list(_iter_shallow_expr(node))
                has_walk = _has_broad_recursive_walk(fn_nodes, module_fixture_vars) or any(
                    isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in module_walk_vars for n in fn_nodes
                )
                if has_walk and _retains_heavy_source_objects(fn_nodes):
                    self.add(
                        "TEST-001",
                        "WARNING",
                        f"{filepath}:{node.lineno}",
                        f"Session/module-cached test fixture `{node.name}` retains whole-tree AST or file text in memory",
                        "Long-lived fixtures holding parsed ASTs or raw source strings keep gigabytes pinned in RAM for the whole run.",
                        "Use function scope with streaming per-file checks, or return only lightweight `(path, symbol, lineno)` scalar tuples.",
                    )

            stacked_bool_params = 0
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call):
                    dec_name = dec.func.id if isinstance(dec.func, ast.Name) else (dec.func.attr if isinstance(dec.func, ast.Attribute) else "")
                    if dec_name == "parametrize" and len(dec.args) >= 2 and _is_bool_pair(dec.args[1], module_bool_vars):
                        stacked_bool_params += 1
            if stacked_bool_params >= 3:
                self.add(
                    "TEST-002",
                    "WARNING",
                    f"{filepath}:{node.lineno}",
                    f"Test `{node.name}` stacks {stacked_bool_params} boolean `@parametrize` decorators (`2^{stacked_bool_params}` Cartesian grid)",
                    "Stacking independent boolean `@parametrize` decorators creates a `2^N` test explosion.",
                    "Replace stacked boolean decorators with a single `@pytest.mark.parametrize` table covering independent flag toggles.",
                )

            if node.name.startswith("test_"):
                self._check_mock_tautology(filepath, node)

    def _check_mock_tautology(self, filepath: Path, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        mock_roots: Set[str] = set()
        has_return_config = False
        mock_creation_calls: Set[int] = set()

        patch_count = _count_patch_decorators_injecting_arg(fn.decorator_list)
        if patch_count > 0 and fn.args.args:
            non_self = [a.arg for a in fn.args.args if a.arg not in {"self", "cls"}]
            for a_name in non_self:
                if a_name.startswith("mock_"):
                    mock_roots.add(a_name)
            # unittest.mock.patch injects positional mock args BEFORE pytest fixtures / parametrize args
            for a_name in non_self[:patch_count]:
                mock_roots.add(a_name)

        body_nodes: List[ast.AST] = []
        for stmt in fn.body:
            body_nodes.extend(_iter_shallow_expr(stmt))

        for n in body_nodes:
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and _is_mock_creation_call(n.value):
                mock_creation_calls.add(id(n.value))
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        mock_roots.add(t.id)
                if any(kw.arg == "return_value" for kw in n.value.keywords):
                    has_return_config = True
            elif isinstance(n, ast.AnnAssign) and isinstance(n.value, ast.Call) and _is_mock_creation_call(n.value):
                mock_creation_calls.add(id(n.value))
                if isinstance(n.target, ast.Name):
                    mock_roots.add(n.target.id)
                if any(kw.arg == "return_value" for kw in n.value.keywords):
                    has_return_config = True
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for item in n.items:
                    if isinstance(item.context_expr, ast.Call) and _is_mock_creation_call(item.context_expr):
                        mock_creation_calls.add(id(item.context_expr))
                        if isinstance(item.optional_vars, ast.Name):
                            mock_roots.add(item.optional_vars.id)
                        if any(kw.arg == "return_value" for kw in item.context_expr.keywords):
                            has_return_config = True

        configured_attr_targets: Set[str] = set()
        for n in body_nodes:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Attribute) and t.attr == "return_value":
                        chain = _dotted_attr_chain(t.value)
                        if chain:
                            configured_attr_targets.add(chain)
                            has_return_config = True
                        if _call_root_name(t) in mock_roots:
                            has_return_config = True
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr == "return_value":
                chain = _dotted_attr_chain(n.target.value)
                if chain:
                    configured_attr_targets.add(chain)
                    has_return_config = True
                if _call_root_name(n.target) in mock_roots:
                    has_return_config = True

        if not (mock_roots or configured_attr_targets) or not has_return_config:
            return

        has_assert = any(
            isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and _is_self_assert_call(n))
            for n in body_nodes
        )
        if not has_assert:
            return

        direct_mock_calls = 0
        real_sut_calls = 0
        for n in body_nodes:
            if not isinstance(n, ast.Call) or id(n) in mock_creation_calls:
                continue
            if _is_self_assert_call(n):
                continue
            if isinstance(n.func, ast.Attribute) and n.func.attr.startswith("assert_"):
                continue
            root = _call_root_name(n.func)
            call_chain = _dotted_attr_chain(n.func)
            if root in SAFE_ASSERT_BUILTINS or root == "pytest":
                continue
            if root in mock_roots or (call_chain and call_chain in configured_attr_targets):
                direct_mock_calls += 1
            else:
                real_sut_calls += 1

        if direct_mock_calls >= 1 and real_sut_calls == 0:
            self.add(
                "TEST-003",
                "WARNING",
                f"{filepath}:{fn.lineno}",
                f"Mock tautology in `{fn.name}`: configures `return_value` and asserts on calling the mock itself with no real SUT call",
                "Asserting that a mock returns the exact value you just configured proves nothing about production code.",
                "Invoke the real function/service under test with the mock dependency, or delete this zero-value test.",
            )

    def _scan_js_mock_tautologies(self, filepath: Path, text: str) -> None:
        scrubbed = _scrub_js_comments_and_strings(text)
        for lineno, body in _iter_js_test_blocks(scrubbed):
            if not re.search(r"\b(?:expect|assert)\b", body):
                continue
            configured_targets: Set[str] = set()
            all_mock_targets: Set[str] = set()

            for dm in JS_MOCK_DECL_RE.finditer(body):
                var_name, tail = dm.group(1), dm.group(2)
                all_mock_targets.add(var_name)
                if re.search(r"\.\s*mock(?:ReturnValue|ResolvedValue|RejectedValue|Implementation)(?:Once)?\s*\(|=>", tail):
                    configured_targets.add(var_name)

            for om in JS_OBJ_MOCK_PROP_RE.finditer(body):
                obj_name, props_body = om.group(1), om.group(2)
                for pm in JS_PROP_FN_ENTRY_RE.finditer(props_body):
                    prop_target = f"{obj_name}.{pm.group(1)}"
                    all_mock_targets.add(prop_target)
                    if re.search(r"\.\s*mock(?:ReturnValue|ResolvedValue|RejectedValue|Implementation)(?:Once)?\s*\(|=>", pm.group(2)):
                        configured_targets.add(prop_target)

            for cfg_m in JS_DIRECT_MOCK_CFG_RE.finditer(body):
                raw_target = cfg_m.group(1) or cfg_m.group(2) or cfg_m.group(3)
                if raw_target:
                    norm_target = re.sub(r"\s*\.\s*", ".", raw_target)
                    if norm_target not in {"vi.fn", "jest.fn"} and not norm_target.startswith(("vi.", "jest.")):
                        all_mock_targets.add(norm_target)
                        configured_targets.add(norm_target)

            if not configured_targets:
                continue

            direct_mock_calls = 0
            real_sut_calls = 0
            for cm in JS_ROOT_CALL_RE.finditer(body):
                chain = re.sub(r"\s*\.\s*", ".", cm.group(1))
                root_id = chain.split(".", 1)[0]
                if root_id in JS_KEYWORDS_AND_TEST_GLOBALS:
                    continue
                if re.search(r"\.mock[A-Z]\w*$", chain):
                    continue
                if chain in configured_targets:
                    direct_mock_calls += 1
                elif chain in all_mock_targets:
                    continue
                else:
                    real_sut_calls += 1

            if direct_mock_calls >= 1 and real_sut_calls == 0:
                self.add(
                    "TEST-003",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "Mock tautology in JS/TS test: configures mock return value and asserts on calling the mock itself with no real SUT call",
                    "Asserting that `mockReturnValue(X)` returns `X` proves nothing about production code.",
                    "Pass the mock into the real function/component under test, or delete this zero-value test.",
                )


def git_diff_stats(cwd: Path) -> dict:
    try:
        top = subprocess.run(
            ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if top.returncode != 0 or not top.stdout.strip():
            return {"repo_root": str(cwd), "added": 0, "removed": 0, "net_delta": 0, "files": []}
        repo_root = Path(top.stdout.strip())

        proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--no-renames", "--numstat", "HEAD"],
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
            ["git", "-C", str(repo_root), "ls-files", "--others", "--exclude-standard"],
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
        return {
            "repo_root": str(repo_root),
            "added": added,
            "removed": removed,
            "net_delta": added - removed,
            "files": changed_files,
        }
    except Exception:  # noqa: BLE001
        return {"repo_root": str(cwd), "added": 0, "removed": 0, "net_delta": 0, "files": []}


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        clean_py = root / "clean.py"
        clean_py.write_text(
            "def parse_port(raw: str) -> int:\n    port = int(raw)\n    if not (1 <= port <= 65535):\n        raise ValueError(raw)\n    return port\n",
            encoding="utf-8",
        )
        clean_test = root / "test_clean.py"
        clean_test.write_text(
            """
import ast
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

@pytest.fixture(scope="session")
def symbol_index():
    rows = []
    for p in Path("src").rglob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        rows.extend((str(p), n.name, n.lineno) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef))
    return tuple(rows)

@patch("pkg.billing.charge")
@pytest.mark.parametrize("flag_a,flag_b,expected", [(False, False, 0), (True, False, 1), (False, True, 2)])
def test_real_service_with_mock_and_fixture(mock_charge, order_service, flag_a, flag_b, expected):
    mock_charge.return_value = expected
    assert order_service.checkout(flag_a=flag_a, flag_b=flag_b) == expected
""",
            encoding="utf-8",
        )
        clean_ts_test = root / "clean.test.ts"
        clean_ts_test.write_text(
            'it("passes mock into real sut", () => { const f = vi.fn().mockReturnValue(7); expect(computeTotal(f)).toBe(7); });\n',
            encoding="utf-8",
        )
        s_clean = LeanDiffScanner()
        assert s_clean.scan_paths([clean_py, clean_test, clean_ts_test]) and s_clean.findings == [], f"Unexpected findings: {s_clean.findings}"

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
        bloated_test = root / "test_bloated.py"
        bloated_test.write_text(
            """
import ast
import itertools
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

@pytest.fixture("session")
def repo_trees():
    yield {p: ast.parse(p.read_text(encoding="utf-8")) for p in Path(".").rglob("*.py")}

@pytest.mark.parametrize("combo", list(itertools.product([True, False], repeat=4)))
def test_flag_grid(combo):
    assert len(combo) == 4

def test_ctx_mock_tautology():
    with patch("pkg.client.get") as mock_get:
        mock_get.return_value = {"ok": True}
        assert mock_get("/health") == {"ok": True}
""",
            encoding="utf-8",
        )
        sloppy_ts_test = root / "tautology.spec.ts"
        sloppy_ts_test.write_text(
            'it("mock tautology", () => { const f = vi.fn().mockReturnValue(7); expect(f()).toBe(7); });\n',
            encoding="utf-8",
        )
        s_bad = LeanDiffScanner()
        assert not s_bad.scan_paths([sloppy_py, sloppy_ts, bloated_test, sloppy_ts_test])
        codes = {f.code for f in s_bad.findings}
        expected_codes = {"SLOP-001", "SLOP-002", "SLOP-003", "SLOP-004", "TEST-001", "TEST-002", "TEST-003"}
        assert expected_codes.issubset(codes), f"Got codes: {codes}"
        assert sum(1 for f in s_bad.findings if f.code == "TEST-003") == 2

    print(
        "PASS  lean_diff_check.py self-test "
        "(narration comments, stubs, swallowed exceptions, debug traps, repo-AST memory hogs, 2^N flag grids & mock tautologies succeeded)"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Apex Lean Diff, Anti-Slop & Test-Hygiene Scanner")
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
        repo_base = Path(stats.get("repo_root", str(cwd)))
        targets = [repo_base / rel for rel in stats["files"] if (repo_base / rel).is_file()]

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
