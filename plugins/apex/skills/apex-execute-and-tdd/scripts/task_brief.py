#!/usr/bin/env python3
"""
Apex Plan Task Brief Extractor (`task_brief.py`)
================================================

Extracts `### Task N:` slices from an Apex (or `.superpowers/`) implementation
plan into lean, self-contained `apex:slice-builder` briefs (`.apex/briefs/task-<N>.md`),
emits one shared `.apex/briefs/constraints.md` + `.apex/briefs/plan-context.md` per
plan (copying `builder-house-rules.md` & `auditor-house-rules.md` beside the briefs and
inlining only task-tagged constraint groups), and computes fail-closed execution
waves across tasks.

Usage:
  python task_brief.py docs/apex/plans/2026-12-04-auth.md --list
  python task_brief.py docs/apex/plans/2026-12-04-auth.md --emit-all .apex/briefs
  python task_brief.py docs/apex/plans/2026-12-04-auth.md --task 1 --mode serial --out .apex/briefs/task-1.md
  python task_brief.py --self-test
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REFS_DIR = SCRIPT_DIR.parent / "references"
BUILDER_RULES_PATH = REFS_DIR / "builder-house-rules.md"
AUDITOR_RULES_PATH = REFS_DIR / "auditor-house-rules.md"

RAW_HEADING_RE = re.compile(
    r"^(#{2,4})\s+(?:\*\*)?(Task|Slice|Step)\s+(\d+)\s*[:.-]?(?:\*\*)?\s*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
FILES_SECTION_HEADING_RE = re.compile(
    r"^\s*#{2,5}\s+(?:\*\*)?Files?(?:\s+(?:Owned|Touched|Modified|Created|Changed))?\s*:?(?:\*\*)?\s*$",
    re.IGNORECASE,
)
FILES_LABEL_RE = re.compile(
    r"^(\s*)(?:[-*]\s*)?(?:\*\*)?Files?(?:\s+(?:Owned|Touched|Modified|Created|Changed))?(?:\*\*\s*:|:\s*\*\*|\s*:)(.*)$",
    re.IGNORECASE,
)
STOP_FILES_BLOCK_RE = re.compile(
    r"^\s*(?:[-*]\s*\[[ xX]\]\s+|(?:\*\*)?Step\s+\d+\b|[-*]\s*\*\*Step\s+\d+\b|\d+\.\s+|#{1,6}\s+(?!(?:\*\*)?Files?\b)|(?:[-*]\s*)?(?:\*\*)?(?:Entry-Point\s+Boundary|Boundary|Interfaces?|Consumes?|Produces?|Depends\s+on|After|Requires|Constraint\s+Tags?|Steps?|Actions?|Implementation|Verify(?:\s+(?:RED|GREEN))?|Verification|Proof|Test\s+Command|Acceptance|Notes?|Goal|Why)(?:\*\*\s*:|:\s*\*\*|\s*:))",
    re.IGNORECASE,
)
NON_OWNED_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:Consumes?|Produces?|Entry-Point\s+Boundary|Boundary|Interfaces?|Depends\s+on|After|Requires|Constraint\s+Tags?|Steps?|Step\s+\d+|Actions?|Implementation|Verify(?:\s+(?:RED|GREEN))?|Verification|Proof|Test\s+Command|Acceptance|Notes?|Goal|Why)\b",
    re.IGNORECASE,
)
CONSTRAINT_TAGS_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?Constraint\s+Tags?(?:\*\*\s*:|:\s*\*\*|\s*:)\s*(.+)$",
    re.IGNORECASE,
)
TASK_LIST_EXPR = r"(\d+(?:\s*(?:\.\.|-)\s*\d+|\s*(?:,|and|&)\s*(?:Tasks?\s+)?\d+)*)"
DEPENDS_RE = re.compile(
    r"\b(?:Depends\s+on|After|Requires)\s+Tasks?\s+(\d+(?:-\d+|\.\.\d+|\s*(?:,|and|&)\s*(?:Tasks?\s+)?\d+)*)",
    re.IGNORECASE,
)
EXTENSIONLESS_FILES = {
    "dockerfile", "makefile", "justfile", "procfile", "jenkinsfile", "codeowners", "license", "readme",
}
KNOWN_DOTFILES = {
    ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig", ".npmrc", ".nvmrc",
    ".env", ".env.example", ".env.sample", ".env.local", ".env.test", ".eslintrc", ".prettierrc",
}
GENERIC_FILE_STEMS = {
    "__init__", "index", "main", "conftest", "page", "layout", "route", "loading",
    "error", "template", "middleware", "types", "utils", "helpers", "config", "models", "schema",
}
COMMON_TYPE_WORDS = {
    "str", "int", "float", "bool", "bytes", "dict", "list", "set", "tuple",
    "any", "none", "optional", "union", "callable", "iterable", "sequence",
    "mapping", "path", "object", "string", "number", "boolean", "void",
    "promise", "record", "array", "error", "result", "request", "response",
    "true", "false", "async", "def", "function", "class", "raises", "raw",
}


@dataclass
class ConstraintGroup:
    tags: List[str]
    heading: str
    tasks: List[int]
    body: str


@dataclass
class TaskSlice:
    number: int
    title: str
    files: List[str]
    verify_commands: List[str]
    raw_markdown: str
    heading_line: int = 1
    created_files: List[str] = field(default_factory=list)
    file_lines: Dict[str, int] = field(default_factory=dict)
    unparsed_file_lines: List[Tuple[int, str]] = field(default_factory=list)
    produced_symbols: List[str] = field(default_factory=list)
    consumes_text: str = ""
    depends_on: List[int] = field(default_factory=list)
    constraint_tags: List[str] = field(default_factory=list)


@dataclass
class ParsedPlan:
    plan_path: str
    title: str
    goal: str
    global_constraints: str
    review_focus: List[str]
    tasks: List[TaskSlice]
    constraint_groups: List[ConstraintGroup] = field(default_factory=list)


def _mask_fences(text: str) -> str:
    """Replace lines inside ``` or ~~~ fenced blocks with spaces of equal length."""
    out: List[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines(keepends=True):
        nl = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
        body = line[: len(line) - len(nl)]
        m = FENCE_OPEN_RE.match(body)
        if not fence_char:
            if m:
                marker = m.group(1)
                fence_char = marker[0]
                fence_len = len(marker)
            out.append(line)
        else:
            close_m = re.match(rf"^\s{{0,3}}{re.escape(fence_char)}{{{fence_len},}}\s*$", body)
            out.append((" " * len(body)) + nl)
            if close_m:
                fence_char = ""
                fence_len = 0
    return "".join(out)


def _clean_path_token(raw: str) -> str:
    cand = raw.strip().strip("`'\".,;")
    if cand.startswith("(") and cand.endswith(")"):
        cand = cand[1:-1].strip()
    cand = re.sub(r"#L\d+(?:-L?\d+)?$", "", cand)
    cand = re.sub(r":\d+(?:-\d+)?$", "", cand)
    cand = cand.replace("\\", "/")
    cand = re.sub(r"^\./+", "", cand)
    return cand


def _has_illegal_parens(cand: str) -> bool:
    if "(" not in cand and ")" not in cand:
        return False
    # Allow Next.js/Remix route groups like `(auth)` or `app/(marketing)/page.tsx`
    stripped = re.sub(r"(?:^|/)\([A-Za-z0-9_.-]+\)(?=/|$)", "", cand)
    return "(" in stripped or ")" in stripped


def _is_probable_file_path(cand: str, require_slash: bool = False) -> bool:
    if not cand or any(ch in cand for ch in ("->", "<", ">", ";", "=", "*", "|")) or _has_illegal_parens(cand):
        return False
    if " " in cand and not re.match(r"^[A-Za-z]:/", cand) and "/" not in cand:
        return False
    if require_slash and "/" not in cand:
        return False
    base = cand.rsplit("/", 1)[-1]
    low_base = base.lower()
    if low_base in EXTENSIONLESS_FILES or low_base in KNOWN_DOTFILES:
        return True
    if base.startswith("."):
        return "/" in cand and len(base) > 2 and bool(re.match(r"^\.[a-z0-9._-]+$", low_base))
    if base.startswith("+"):
        base = base[1:]
    ext_m = re.search(r"\.([A-Za-z0-9]{1,10})$", base)
    if not ext_m:
        return False
    ext = ext_m.group(1)
    stem = base[: ext_m.start()]
    if not stem or stem.isdigit() or ext.isdigit():
        return False
    # Reject C#/Java/Python dotted symbols like `Program.Main` or `System.IO` where extension starts uppercase
    if ext[0].isupper() and ext not in ("R", "C", "S"):
        return False
    return bool(re.match(r"^[a-z][a-z0-9]{0,9}$", ext)) or ext in ("R", "C", "S")


def _strip_prose_parentheticals(segment: str) -> str:
    """Drop trailing/inline `(prose explanation ...)` outside backticks when outer text already names backticked paths."""
    if "`" not in segment:
        return segment
    out: List[str] = []
    in_bt = False
    depth = 0
    buf: List[str] = []
    for ch in segment:
        if ch == "`":
            in_bt = not in_bt
            (buf if depth > 0 else out).append(ch)
        elif not in_bt and ch == "(":
            depth += 1
            buf.append(ch)
        elif not in_bt and ch == ")" and depth > 0:
            depth -= 1
            buf.append(ch)
            if depth == 0:
                inner = "".join(buf)
                # Keep parenthetical only if it mentions a file action verb or contains no spaces
                if re.search(r"\b(?:Create|Modify|Extend|Append|Update|Edit|Add|Delete|Test|and|or)\b\s*`", inner, re.I):
                    out.append(inner)
                buf.clear()
        else:
            (buf if depth > 0 else out).append(ch)
    if buf:
        out.extend(buf)
    candidate = "".join(out)
    return candidate if "`" in candidate else segment


def _extract_paths_from_item(segment: str, default_create: bool = False) -> List[Tuple[str, bool]]:
    cleaned_seg = _strip_prose_parentheticals(segment)
    found: List[Tuple[str, bool]] = []
    backticked = list(re.finditer(r"`([^`]+)`", cleaned_seg))
    if backticked:
        for bm in backticked:
            prefix = cleaned_seg[: bm.start()]
            is_create = default_create or bool(re.search(r"\b(?:Create|Add|New)\b[^`]*$", prefix, re.IGNORECASE))
            raw_inner = bm.group(1).strip()
            parts = [p.strip() for p in raw_inner.split(",")] if "," in raw_inner else [raw_inner]
            for part in parts:
                cand = _clean_path_token(part)
                if _is_probable_file_path(cand, require_slash=False):
                    found.append((cand, is_create))
        if found:
            return found

    stripped_verbs = re.sub(
        r"^\s*(?:[-*]\s*)?(?:\*\*)?[A-Za-z_-]+(?:\*\*\s*:|:\s*\*\*|\s*:|\s+)",
        "",
        cleaned_seg,
        count=1,
    )
    for part in re.split(r"[,;]", stripped_verbs):
        is_create = default_create or bool(re.search(r"\b(?:Create|Add|New)\b", part, re.IGNORECASE))
        cand = _clean_path_token(part)
        if _is_probable_file_path(cand, require_slash=False):
            found.append((cand, is_create))
    return found


def _coalesce_files_section_items(raw_rows: List[Tuple[int, str, bool]]) -> List[Tuple[int, str, List[Tuple[int, str]]]]:
    """Group physical lines inside a Files section into logical bullets so wrapped 2-line bullets stay together."""
    items: List[Tuple[int, str, List[Tuple[int, str]]]] = []
    for lineno, text, is_hdr_tail in raw_rows:
        is_bullet = bool(re.match(r"^\s*[-*]\s+", text))
        if is_hdr_tail or is_bullet or not items:
            clean_start = re.sub(r"^\s*[-*]\s+", "", text).strip()
            items.append((lineno, clean_start, [(lineno, text)]))
        else:
            prev_ln, prev_txt, prev_phys = items[-1]
            items[-1] = (prev_ln, f"{prev_txt} {text.strip()}", [*prev_phys, (lineno, text)])
    return items


def _extract_files_from_block(
    block: str, masked_block: str, start_lineno: int
) -> Tuple[List[str], List[str], Dict[str, int], List[Tuple[int, str]]]:
    files: List[str] = []
    created: List[str] = []
    file_lines: Dict[str, int] = {}
    unparsed: List[Tuple[int, str]] = []

    lines = block.splitlines()
    masked_lines = masked_block.splitlines()
    in_files = False
    saw_files_header = False
    header_info: Optional[Tuple[int, str]] = None
    section_rows: List[Tuple[int, str, bool]] = []

    for offset, (raw_line, m_line) in enumerate(zip(lines, masked_lines)):
        lineno = start_lineno + offset
        stripped_m = m_line.strip()
        if not stripped_m:
            if in_files and section_rows:
                in_files = False
            continue
        if STOP_FILES_BLOCK_RE.match(raw_line):
            in_files = False
            continue
        if FILES_SECTION_HEADING_RE.match(raw_line):
            in_files = True
            saw_files_header = True
            header_info = (lineno, raw_line.strip())
            continue
        flabel = FILES_LABEL_RE.match(raw_line)
        if flabel:
            in_files = True
            saw_files_header = True
            header_info = (lineno, raw_line.strip())
            tail = re.sub(r"^\*+\s*", "", flabel.group(2)).strip()
            if tail:
                section_rows.append((lineno, tail, True))
            continue
        if in_files:
            if re.match(r"^---+\s*$", stripped_m):
                in_files = False
                continue
            section_rows.append((lineno, raw_line, False))

    if saw_files_header:
        if not section_rows and header_info:
            unparsed.append(header_info)
            return files, created, file_lines, unparsed
        for item_lineno, combined_text, phys_lines in _coalesce_files_section_items(section_rows):
            default_create = bool(re.match(r"^(?:\*\*)?(?:Create|Add|New)\b", combined_text, re.IGNORECASE))
            hits = _extract_paths_from_item(combined_text, default_create=default_create)
            if not hits:
                unparsed.append((item_lineno, phys_lines[0][1].strip()))
                continue
            for cand, is_create in hits:
                if cand not in files:
                    first_ln = next((pln for pln, ptxt in phys_lines if Path(cand).name in ptxt), item_lineno)
                    files.append(cand)
                    file_lines[cand] = first_ln
                if is_create and cand not in created:
                    created.append(cand)
        return files, created, file_lines, unparsed
    return _extract_fallback_bullet_files(lines, masked_lines, start_lineno)


def _extract_fallback_bullet_files(
    lines: List[str], masked_lines: List[str], start_lineno: int
) -> Tuple[List[str], List[str], Dict[str, int], List[Tuple[int, str]]]:
    files: List[str] = []
    created: List[str] = []
    file_lines: Dict[str, int] = {}
    bullet_items: List[Tuple[int, str, List[Tuple[int, str]]]] = []
    active_bullet = False

    for offset, (raw_line, m_line) in enumerate(zip(lines[1:], masked_lines[1:]), start=1):
        lineno = start_lineno + offset
        if not m_line.strip():
            active_bullet = False
            continue
        if STOP_FILES_BLOCK_RE.match(raw_line) or NON_OWNED_LINE_RE.match(raw_line):
            if re.match(r"^\s*(?:[-*]\s*\[[ xX]\]|(?:\*\*)?Step\s+\d+|\d+\.\s+|#{1,6}\s+)", raw_line, re.I):
                break
            active_bullet = False
            continue
        if re.match(r"^\s*[-*]\s+", raw_line):
            clean = re.sub(r"^\s*[-*]\s+", "", raw_line).strip()
            bullet_items.append((lineno, clean, [(lineno, raw_line)]))
            active_bullet = True
        elif active_bullet and bullet_items:
            pln, ptxt, pphys = bullet_items[-1]
            bullet_items[-1] = (pln, f"{ptxt} {raw_line.strip()}", [*pphys, (lineno, raw_line)])

    for item_lineno, combined_text, phys_lines in bullet_items:
        if "`" not in combined_text:
            continue
        default_create = bool(re.match(r"^(?:\*\*)?(?:Create|Add|New)\b", combined_text, re.IGNORECASE))
        for cand, is_create in _extract_paths_from_item(combined_text, default_create=default_create):
            if cand not in files:
                first_ln = next((pln for pln, ptxt in phys_lines if Path(cand).name in ptxt), item_lineno)
                files.append(cand)
                file_lines[cand] = first_ln
            if is_create and cand not in created:
                created.append(cand)
    return files, created, file_lines, []


def _extract_verify_commands(block: str) -> List[str]:
    cmds: List[str] = []
    for line in block.splitlines():
        m_bt = re.search(r"\b(?:Verify(?:\s+(?:RED|GREEN))?|Verification|Proof|Test\s+Command)\s*:\s*`([^`]+)`", line, re.IGNORECASE)
        if m_bt:
            cmd = m_bt.group(1).strip()
            if cmd and cmd not in cmds:
                cmds.append(cmd)
            continue
        m_plain = re.search(r"\b(?:Verify(?:\s+(?:RED|GREEN))?|Verification|Proof|Test\s+Command)\s*:\s*([^\n`]+)", line, re.IGNORECASE)
        if m_plain:
            cmd = re.sub(r"\s+\([^)]*\)\s*$", "", m_plain.group(1).strip())
            if cmd and cmd not in cmds:
                cmds.append(cmd)
    for fm in re.finditer(r"```(?:bash|sh|powershell|cmd)\s*\r?\n([\s\S]*?)```", block, re.IGNORECASE):
        for ln in fm.group(1).splitlines():
            stripped = ln.strip()
            if stripped and not stripped.startswith("#") and stripped not in cmds:
                cmds.append(stripped)
    return cmds


def _parse_tight_task_numbers(spec_text: str) -> List[int]:
    """Expand tight ranges (`1-3` or `1..3`) and lists (`1, 2 and 4`) without exploding spaced prose (`1 - 50 MiB`)."""
    nums: List[int] = []
    for m in re.finditer(r"(\d+)(?:(?:-|\.\.)(\d+))?", spec_text):
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else lo
        if hi - lo > 200:
            nums.append(lo)
            continue
        for val in range(min(lo, hi), max(lo, hi) + 1):
            if val not in nums:
                nums.append(val)
    return nums


def _extract_produced_identifiers(prod_line: str) -> List[str]:
    cleaned = re.sub(r"\([^)]*raises[^)]*\)", "", prod_line, flags=re.IGNORECASE)
    syms: List[str] = []
    # 1. Function/method names right before `(`
    for fn_m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\s*\(", cleaned):
        name = fn_m.group(1)
        if name.lower() not in COMMON_TYPE_WORDS and not name.endswith(("Error", "Exception")) and name not in syms:
            syms.append(name)
    # 2. Custom return/domain types after `->` or `class`/`type`/`interface`
    for ret_m in re.finditer(r"(?:->|\b(?:class|type|interface|struct)\s+)\s*([A-Za-z_][A-Za-z0-9_]{2,})", cleaned):
        tname = ret_m.group(1)
        if tname.lower() not in COMMON_TYPE_WORDS and not tname.endswith(("Error", "Exception")) and tname not in syms:
            syms.append(tname)
    # 3. Fallback when no signature parens exist (e.g. `Produces: AuthTokenValidator`)
    if not syms and "(" not in cleaned:
        for ident in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\b", cleaned):
            if ident.lower() not in COMMON_TYPE_WORDS and not ident.endswith(("Error", "Exception")) and ident not in syms:
                syms.append(ident)
    return syms


def _extract_dependencies_and_contracts(
    block: str, masked_block: str, created_files: List[str]
) -> Tuple[List[int], List[str], str, List[str]]:
    depends_on: List[int] = []
    produced_symbols: List[str] = []
    consumes_parts: List[str] = []
    constraint_tags: List[str] = []

    for dm in DEPENDS_RE.finditer(masked_block):
        for val in _parse_tight_task_numbers(dm.group(1)):
            if val not in depends_on:
                depends_on.append(val)

    for cf in created_files:
        stem = Path(cf).stem
        if len(stem) >= 3 and stem.lower() not in GENERIC_FILE_STEMS and not stem.startswith("test_"):
            if stem not in produced_symbols:
                produced_symbols.append(stem)

    for line in block.splitlines():
        pm = re.match(r"^\s*(?:[-*]\s*)?(?:\*\*)?Produces?(?:\*\*\s*:|:\s*\*\*|\s*:)\s*(.+)$", line, re.IGNORECASE)
        if pm:
            for ident in _extract_produced_identifiers(pm.group(1)):
                if ident not in produced_symbols:
                    produced_symbols.append(ident)
        cm = re.match(r"^\s*(?:[-*]\s*)?(?:\*\*)?Consumes?(?:\*\*\s*:|:\s*\*\*|\s*:)\s*(.+)$", line, re.IGNORECASE)
        if cm:
            consumes_parts.append(cm.group(1).strip())
        if re.match(r"^\s*(?:from\s+\S+\s+import\s+|import\s+)", line):
            consumes_parts.append(line.strip())
        tm = CONSTRAINT_TAGS_LINE_RE.match(line)
        if tm:
            for tag in re.findall(r"[A-Za-z0-9_-]+", tm.group(1)):
                low = tag.lower()
                if low not in constraint_tags:
                    constraint_tags.append(low)

    return depends_on, produced_symbols, "\n".join(consumes_parts), constraint_tags


def _parse_constraint_groups(constraints_text: str) -> List[ConstraintGroup]:
    if not constraints_text.strip():
        return []
    heading_re = re.compile(r"^(#{3,4})\s+(.+)$", re.MULTILINE)
    bullet_grp_re = re.compile(
        r"^[-*]\s*\*\*((?:\[[A-Za-z0-9_-]+\]\s*)+[^*]*|[^*]*\bTasks?\s+\d[^*]*)\*\*\s*:?\s*(.*)$",
        re.IGNORECASE | re.MULTILINE,
    )
    groups: List[ConstraintGroup] = []
    h_matches = list(heading_re.finditer(constraints_text))
    if h_matches:
        for idx, m in enumerate(h_matches):
            raw_hdr = m.group(2).strip()
            end = h_matches[idx + 1].start() if idx + 1 < len(h_matches) else len(constraints_text)
            body = constraints_text[m.end() : end].strip()
            tags = [t.lower() for t in re.findall(r"\[([A-Za-z0-9_-]+)\]", raw_hdr)]
            task_specs = re.findall(
                r"\bTasks?\s+(\d+(?:-\d+|\.\.\d+|\s*(?:,|and|&)\s*(?:Tasks?\s+)?\d+)*)",
                raw_hdr,
                flags=re.IGNORECASE,
            )
            tnums: List[int] = []
            for spec in task_specs:
                for n in _parse_tight_task_numbers(spec):
                    if n not in tnums:
                        tnums.append(n)
            if tags or tnums:
                groups.append(ConstraintGroup(tags=tags, heading=raw_hdr, tasks=tnums, body=body or raw_hdr))
        return groups

    lines = constraints_text.splitlines()
    i = 0
    while i < len(lines):
        bm = bullet_grp_re.match(lines[i])
        if not bm:
            i += 1
            continue
        raw_hdr = bm.group(1).strip()
        body_lines = [bm.group(2).strip()] if bm.group(2).strip() else []
        i += 1
        while i < len(lines) and (not lines[i].strip() or re.match(r"^\s{2,}\S", lines[i])):
            if lines[i].strip():
                body_lines.append(lines[i].strip())
            i += 1
        tags = [t.lower() for t in re.findall(r"\[([A-Za-z0-9_-]+)\]", raw_hdr)]
        task_specs = re.findall(
            r"\bTasks?\s+(\d+(?:-\d+|\.\.\d+|\s*(?:,|and|&)\s*(?:Tasks?\s+)?\d+)*)",
            raw_hdr,
            flags=re.IGNORECASE,
        )
        tnums = []
        for spec in task_specs:
            for n in _parse_tight_task_numbers(spec):
                if n not in tnums:
                    tnums.append(n)
        if tags or tnums:
            groups.append(ConstraintGroup(tags=tags, heading=raw_hdr, tasks=tnums, body="\n".join(body_lines) or raw_hdr))
    return groups


def _find_task_spans(text: str, masked: str) -> List[Tuple[int, int, int, str]]:
    all_matches = list(RAW_HEADING_RE.finditer(masked))
    if not all_matches:
        return []
    primary = [m for m in all_matches if m.group(2).lower() in ("task", "slice")]
    chosen = primary if primary else all_matches
    top_level = min(len(m.group(1)) for m in chosen)
    top_matches = [m for m in chosen if len(m.group(1)) == top_level]

    boundary_re = re.compile(rf"^#{{1,{top_level}}}\s+\S", re.MULTILINE)
    spans: List[Tuple[int, int, int, str]] = []
    seen_numbers: Set[int] = set()

    for idx, m in enumerate(top_matches):
        num = int(m.group(3))
        if num in seen_numbers:
            raise ValueError(f"Duplicate Task {num} heading found at top heading level")
        seen_numbers.add(num)
        start = m.start()
        limit = top_matches[idx + 1].start() if idx + 1 < len(top_matches) else len(text)
        sub_masked = masked[m.end() : limit]
        stop_m = boundary_re.search(sub_masked)
        end = (m.end() + stop_m.start()) if stop_m else limit
        raw_slice = re.sub(r"(?:\r?\n---\s*)+\Z", "", text[start:end]).strip()
        raw_title = text[m.start(4) : m.end(4)].strip().rstrip("*").strip() or f"Task {num}"
        spans.append((num, start, start + len(raw_slice), raw_title))
    return spans


def _extract_preamble_fields(
    preamble: str, masked_preamble: str, fallback_title: str
) -> Tuple[str, str, List[str], List[ConstraintGroup]]:
    goal_m = re.search(r"\*\*Goal(?:\*\*\s*:|:\s*\*\*)\s*(.+)", preamble)
    if not goal_m:
        goal_m = re.search(r"^Goal\s*:\s*(.+)$", preamble, re.MULTILINE)
    goal = goal_m.group(1).strip() if goal_m else fallback_title

    global_constraints = ""
    gc_hdr = re.search(
        r"^(?:\*\*Global Constraints(?:\*\*\s*:|:\s*\*\*)|#{2,3}\s+Global Constraints\s*:?)[ \t]*([^\n]*)",
        masked_preamble,
        re.IGNORECASE | re.MULTILINE,
    )
    if gc_hdr:
        first_line = preamble[gc_hdr.start(1) : gc_hdr.end(1)].strip()
        rest_start = gc_hdr.end()
        stop_m = re.search(
            r"^(?:#{2}\s+(?!Global\s+Constraints)|#{2,3}\s+Review\s+Focus|---+\s*$)",
            masked_preamble[rest_start:],
            re.IGNORECASE | re.MULTILINE,
        )
        rest_end = (rest_start + stop_m.start()) if stop_m else len(preamble)
        rest_raw = preamble[rest_start:rest_end]
        rest_lines = [
            ln
            for ln in rest_raw.splitlines()
            if not re.match(r"^\*\*(?:Goal|Spec|Review Focus)(?:\*\*\s*:|:\s*\*\*)", ln.strip())
        ]
        combined = ([first_line] if first_line else []) + rest_lines
        global_constraints = "\n".join(combined).strip()

    rf_hdr = re.search(r"(?im)^#{2,3}\s+Review\s+Focus[^\n]*\n", masked_preamble)
    review_focus: List[str] = []
    if rf_hdr:
        rf_start = rf_hdr.end()
        rf_stop = re.search(r"^(?:#{2,3}\s+|---+\s*$)", masked_preamble[rf_start:], re.MULTILINE)
        rf_end = (rf_start + rf_stop.start()) if rf_stop else len(preamble)
        review_focus = [ln.strip() for ln in preamble[rf_start:rf_end].splitlines() if ln.strip()]

    return goal, global_constraints, review_focus, _parse_constraint_groups(global_constraints)


def parse_plan(plan_path: Path) -> ParsedPlan:
    text = plan_path.read_text(encoding="utf-8")
    masked = _mask_fences(text)
    title_m = re.search(r"^#\s+(.+)$", masked, re.MULTILINE)
    title = text[title_m.start(1) : title_m.end(1)].strip() if title_m else plan_path.stem

    spans = _find_task_spans(text, masked)
    cut = spans[0][1] if spans else len(text)
    goal, global_constraints, review_focus, constraint_groups = _extract_preamble_fields(
        text[:cut], masked[:cut], title
    )

    tasks: List[TaskSlice] = []
    for num, start, end, t_title in spans:
        start_lineno = text[:start].count("\n") + 1
        raw_block = text[start:end]
        masked_block = masked[start:end]
        files, created, file_lines, unparsed = _extract_files_from_block(raw_block, masked_block, start_lineno)
        deps, produced_syms, consumes_txt, c_tags = _extract_dependencies_and_contracts(raw_block, masked_block, created)
        tasks.append(
            TaskSlice(
                number=num,
                title=t_title,
                files=files,
                verify_commands=_extract_verify_commands(raw_block),
                raw_markdown=raw_block.strip(),
                heading_line=start_lineno,
                created_files=created,
                file_lines=file_lines,
                unparsed_file_lines=unparsed,
                produced_symbols=produced_syms,
                consumes_text=consumes_txt,
                depends_on=deps,
                constraint_tags=c_tags,
            )
        )

    return ParsedPlan(
        plan_path=plan_path.as_posix(),
        title=title,
        goal=goal,
        global_constraints=global_constraints,
        review_focus=review_focus,
        tasks=tasks,
        constraint_groups=constraint_groups,
    )


def _file_key(path_str: str) -> str:
    return re.sub(r"^\./+", "", path_str.replace("\\", "/")).lower()


def _files_collide(path_a: str, path_b: str) -> bool:
    ka = _file_key(path_a)
    kb = _file_key(path_b)
    if ka == kb:
        return True
    if "/" not in ka or "/" not in kb:
        return Path(ka).name == Path(kb).name
    return False


def collect_wave_warnings(tasks: List[TaskSlice]) -> Tuple[List[str], Set[int]]:
    """Fail-closed checks: warn and force serial on unparsed Files lines, empty Files, or bare-filename matches."""
    warnings: List[str] = []
    force_serial: Set[int] = set()

    for t in tasks:
        if t.unparsed_file_lines:
            force_serial.add(t.number)
            for lineno, raw_ln in t.unparsed_file_lines:
                warnings.append(
                    f"WARNING [task_brief]: Task {t.number} Files line {lineno} yielded no file path ({raw_ln!r}); forcing serial execution."
                )
        elif not t.files:
            force_serial.add(t.number)
            warnings.append(
                f"WARNING [task_brief]: Task {t.number} (line {t.heading_line}) declares no owned files; forcing serial execution."
            )

    for idx, t1 in enumerate(tasks):
        for t2 in tasks[idx + 1 :]:
            for f1 in t1.files:
                for f2 in t2.files:
                    k1, k2 = _file_key(f1), _file_key(f2)
                    if ("/" not in k1 or "/" not in k2) and Path(k1).name == Path(k2).name:
                        ln1 = t1.file_lines.get(f1, t1.heading_line)
                        ln2 = t2.file_lines.get(f2, t2.heading_line)
                        bare_f, bare_t, bare_ln, other_f, other_t, other_ln = (
                            (f1, t1.number, ln1, f2, t2.number, ln2)
                            if "/" not in k1
                            else (f2, t2.number, ln2, f1, t1.number, ln1)
                        )
                        warnings.append(
                            f"WARNING [task_brief]: Bare file name '{bare_f}' in Task {bare_t} (line {bare_ln}) "
                            f"matches '{other_f}' in Task {other_t} (line {other_ln}); forcing serial execution."
                        )
                        force_serial.add(t1.number)
                        force_serial.add(t2.number)
    return warnings, force_serial


def _depends_on_earlier(later: TaskSlice, earlier: TaskSlice) -> bool:
    if earlier.number in later.depends_on:
        return True
    if later.consumes_text:
        for sym in earlier.produced_symbols:
            if re.search(rf"\b{re.escape(sym)}\b", later.consumes_text):
                return True
    for cf in earlier.created_files:
        if cf in later.consumes_text or cf in later.raw_markdown:
            return True
    return False


def compute_execution_waves(tasks: List[TaskSlice], emit_warnings: bool = True) -> List[dict]:
    """Group tasks into waves; tasks with unparsed Files lines, bare-name ambiguity, overlap, or deps serialize."""
    warnings, force_serial = collect_wave_warnings(tasks)
    if emit_warnings:
        for w_msg in warnings:
            sys.stderr.write(w_msg + "\n")

    waves: List[dict] = []
    current_tasks: List[TaskSlice] = []

    def flush_current() -> None:
        if not current_tasks:
            return
        mode = "parallel-wave" if len(current_tasks) > 1 else "serial"
        waves.append({"wave": len(waves) + 1, "mode": mode, "tasks": [x.number for x in current_tasks]})
        current_tasks.clear()

    for t in tasks:
        if t.number in force_serial:
            flush_current()
            waves.append({"wave": len(waves) + 1, "mode": "serial", "tasks": [t.number]})
            continue
        if not current_tasks:
            current_tasks.append(t)
            continue
        overlaps = any(_files_collide(f_cur, f_new) for prev in current_tasks for f_cur in prev.files for f_new in t.files)
        has_dep = any(_depends_on_earlier(t, prev) for prev in current_tasks)
        if overlaps or has_dep:
            flush_current()
        current_tasks.append(t)

    flush_current()
    return waves


def _git_single_value(cwd: Path, git_args: List[str], fallback: str) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), *git_args],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        val = proc.stdout.strip()
        return val if proc.returncode == 0 and val else fallback
    except OSError:
        return fallback


def copy_house_rules(out_dir: Path) -> Tuple[Path, Path]:
    """Copy the builder/auditor house rules next to the briefs, so briefs never point into a
    versioned plugin install folder that disappears after an upgrade."""
    out_dir.mkdir(parents=True, exist_ok=True)
    builder = out_dir / BUILDER_RULES_PATH.name
    auditor = out_dir / AUDITOR_RULES_PATH.name
    shutil.copyfile(BUILDER_RULES_PATH, builder)
    shutil.copyfile(AUDITOR_RULES_PATH, auditor)
    return builder, auditor


def write_shared_plan_files(
    plan: ParsedPlan, out_dir: Path, worktree: Optional[str] = None, branch: Optional[str] = None
) -> Tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    wt_path = Path(worktree).resolve() if worktree else Path.cwd().resolve()
    resolved_branch = branch or _git_single_value(wt_path, ["rev-parse", "--abbrev-ref", "HEAD"], "uninitialized")
    base_sha = _git_single_value(wt_path, ["rev-parse", "--short", "HEAD"], "uncommitted")
    builder_rules, auditor_rules = copy_house_rules(out_dir)

    constraints_file = out_dir / "constraints.md"
    constraints_body = plan.global_constraints or "- Follow repository conventions and existing boundary types."
    constraints_file.write_text(
        f"# Shared Global Constraints - {plan.title}\n\n"
        f"- **Plan**: `{plan.plan_path}`\n\n"
        f"{constraints_body}\n",
        encoding="utf-8",
    )

    context_file = out_dir / "plan-context.md"
    context_file.write_text(
        f"# Apex Plan Execution Context\n\n"
        f"- **Plan Path**: `{plan.plan_path}`\n"
        f"- **Worktree**: `{wt_path.as_posix()}`\n"
        f"- **Branch**: `{resolved_branch}` (`BASE_SHA`: `{base_sha}`)\n"
        f"- **Shared Global Constraints**: `{constraints_file.as_posix()}`\n"
        f"- **Builder House Rules**: `{builder_rules.as_posix()}`\n"
        f"- **Auditor House Rules**: `{auditor_rules.as_posix()}`\n"
        f"- **Plain Single Git Command Rule**: Run ONLY plain, single git commands (one command per Bash call; NEVER chain with `&&`, `;`, `||`, or `cd ... && git ...`, which worktree-isolated sessions refuse).\n"
        f"- **Parallel-Wave Commit Rule**: In `parallel-wave`, builders leave edits uncommitted on disk; at wave join, the orchestrator commits each task's `Files Owned` individually (`git add -- <files>`, then `git commit -m ...`) so every task gets one clean `<base>..<head>` range in `.apex/ledger/`.\n",
        encoding="utf-8",
    )
    return constraints_file, context_file


def _matching_constraint_groups(plan: ParsedPlan, task: TaskSlice) -> List[ConstraintGroup]:
    matched: List[ConstraintGroup] = []
    task_tag_set = set(task.constraint_tags)
    for grp in plan.constraint_groups:
        by_num = task.number in grp.tasks
        by_tag = bool(set(grp.tags) & task_tag_set)
        if by_num or by_tag:
            matched.append(grp)
    return matched


def render_task_brief(
    plan: ParsedPlan,
    task_number: int,
    mode: str = "serial",
    constraints_path: Optional[str] = None,
    context_path: Optional[str] = None,
    rules_path: Optional[str] = None,
) -> str:
    matching = [t for t in plan.tasks if t.number == task_number]
    if not matching:
        available = ", ".join(str(t.number) for t in plan.tasks) or "none"
        raise ValueError(f"Task {task_number} not found in {plan.plan_path} (available: {available})")
    task = matching[0]

    pinned_focus = [
        rf for rf in plan.review_focus if re.search(rf"\bTask\s+{task_number}\b", rf, re.IGNORECASE)
    ] or plan.review_focus

    files_line = ", ".join(f"`{f}`" for f in task.files) if task.files else "(see task body below)"
    focus_block = "\n".join(f"  {rf}" for rf in pinned_focus) if pinned_focus else "  - None specified."

    rules_ref = rules_path or BUILDER_RULES_PATH.as_posix()
    tagged_groups = _matching_constraint_groups(plan, task)
    c_ref = constraints_path or ".apex/briefs/constraints.md"
    ctx_ref = context_path or ".apex/briefs/plan-context.md"
    constraints_lines = [f"- **Shared Plan Constraints (read once)**: `{c_ref}`"]
    if tagged_groups:
        constraints_lines.append("- **Task-Tagged Constraints (inlined for this task)**:")
        for grp in tagged_groups:
            constraints_lines.append(f"  - **{grp.heading}**:\n    " + "\n    ".join(grp.body.splitlines()))
    elif constraints_path is None and plan.global_constraints:
        constraints_lines.append(plan.global_constraints)

    mode_rule = (
        "Run ONLY your target test file(s) and leave all changes UNCOMMITTED on disk (do NOT touch git index); the orchestrator runs the suite gate and commits each task's `Files Owned` at wave join."
        if mode == "parallel-wave"
        else "Run only your target test(s), the tests of direct importers of what you changed, and any regression check named here; do NOT run the suite gate or the full suite (the orchestrator runs the suite gate once after the last task). Use plain single git commands only."
    )

    return (
        f"# Apex `slice-builder` Brief - Task {task.number}: {task.title}\n\n"
        f"- **Plan Context**: `{ctx_ref}`\n"
        f"- **Builder House Rules**: `{rules_ref}`\n"
        f"- **Goal**: {plan.goal}\n"
        f"- **Execution Mode**: `{mode}` ({mode_rule})\n"
        f"- **Files Owned**: {files_line} (do NOT edit outside these files without reporting `NEEDS_CONTEXT`)\n\n"
        f"## Constraints\n" + "\n".join(constraints_lines) + "\n\n"
        f"## Pinned Review Focus\n{focus_block}\n\n"
        f"## Task Specification\n{task.raw_markdown}\n\n"
        f"## Worker Return Contract (`<200` words)\n"
        f"1. Follow `{rules_ref}`: RED -> GREEN TDD, Lean Test Admission, and plain single git commands only (never `&&` chains).\n"
        f"2. If `parallel-wave`, leave edits uncommitted; never run `git add` or `git commit`.\n"
        f"3. Return `<200` words: `Status` (`DONE` | `DONE_WITH_CONCERNS` | `NEEDS_CONTEXT` | `BLOCKED`), files + `+/- LOC`, exact test command + pass count, and concerns.\n"
    )


def emit_all_briefs(
    plan: ParsedPlan,
    out_dir: Path,
    worktree: Optional[str] = None,
    branch: Optional[str] = None,
    emit_warnings: bool = True,
) -> dict:
    if not plan.tasks:
        raise ValueError(f"No structured Task/Slice headings found in {plan.plan_path}")
    warnings, _ = collect_wave_warnings(plan.tasks)
    waves = compute_execution_waves(plan.tasks, emit_warnings=emit_warnings)
    constraints_file, context_file = write_shared_plan_files(plan, out_dir, worktree=worktree, branch=branch)

    emitted_waves: List[dict] = []
    for w in waves:
        mode = w["mode"]
        paths: List[str] = []
        for tnum in w["tasks"]:
            brief_text = render_task_brief(
                plan,
                tnum,
                mode=mode,
                constraints_path=constraints_file.as_posix(),
                context_path=context_file.as_posix(),
                rules_path=(out_dir / BUILDER_RULES_PATH.name).as_posix(),
            )
            dest = out_dir / f"task-{tnum}.md"
            dest.write_text(brief_text, encoding="utf-8")
            paths.append(dest.as_posix())
        emitted_waves.append({"wave": w["wave"], "mode": mode, "tasks": w["tasks"], "briefs": paths})

    return {
        "plan": plan.plan_path,
        "constraints": constraints_file.as_posix(),
        "context": context_file.as_posix(),
        "builder_rules": (out_dir / BUILDER_RULES_PATH.name).as_posix(),
        "auditor_rules": (out_dir / AUDITOR_RULES_PATH.name).as_posix(),
        "warnings": warnings,
        "waves": emitted_waves,
    }


_SELFTEST_UPLOAD_PLAN = """# Upload & UI Gate Plan

**Goal**: Harden upload validation and add status badge.

## Global Constraints
- Shared rule: .NET 10, nullable enabled, zero compiler warnings.

### [upload] [security] Upload Package Rules (Tasks 1, 2 and 3 - 50 MiB limit)
- Reject multipart payloads >50 MiB at boundary before buffering.

### [ui] UI Component Rules (Task 4)
- Every interactive control exposes keyboard focus ring.

## Review Focus
1. Oversized multipart header -> pinned in Task 1

---

### Task 1: MIME header check
**Files:**
- Extend `src/Upload/UploadGate.cs` (wire `Program.Main` hook and `.zip` guard via `System.IO`),
  Append `src/Upload/UploadOptions.cs`,
  and Test `tests/Upload/UploadGateMimeTests.cs`
**Step 1: Write the failing test**
- [ ] Verify GREEN: `dotnet test --filter Mime`

### Task 2: Archive zip-slip guard
- **Files:**
  - Extend the multipart archive scanner in
    `src/Upload/UploadGate.cs` and `src/Upload/ArchiveScanner.cs`
  - Test `tests/Upload/UploadGateArchiveTests.cs`
- [ ] Verify GREEN: `dotnet test --filter Archive`

### Task 3: Audit counter on UploadGate (bare filename without folder!)
- **Files**: Append `UploadGate.cs`, Test `tests/Upload/UploadGateAuditTests.cs`
- [ ] Verify GREEN: `dotnet test --filter Audit`

### Task 4: Upload status badge UI (Next.js route group)
- Configure `app/(dashboard)/StatusBadge.tsx`
- Test `tests/Web/StatusBadgeTests.ts`
- [ ] Verify GREEN: `npm test -- StatusBadge`
"""

_SELFTEST_UNPARSED_PLAN = """# Ambiguous Files Plan

**Goal**: Test fail-closed wave planning on unreadable Files lines.

### Task 1: Clean slice
- **Files**: Create `src/a.py`, Test `tests/test_a.py`
- [ ] Verify GREEN: `pytest tests/test_a.py -q`

### Task 2: Unreadable Files bullet
- **Files**:
  - Create `src/b.py`
  - Also touch whichever startup module wires middleware
- [ ] Verify GREEN: `pytest tests/test_b.py -q`
"""


def _run_self_test() -> int:
    assert BUILDER_RULES_PATH.is_file(), f"Missing {BUILDER_RULES_PATH}"
    assert AUDITOR_RULES_PATH.is_file(), f"Missing {AUDITOR_RULES_PATH}"

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        p1 = root / "upload.md"
        p1.write_text(_SELFTEST_UPLOAD_PLAN, encoding="utf-8")
        parsed1 = parse_plan(p1)
        assert parsed1.tasks[0].files == [
            "src/Upload/UploadGate.cs",
            "src/Upload/UploadOptions.cs",
            "tests/Upload/UploadGateMimeTests.cs",
        ], parsed1.tasks[0].files
        assert parsed1.tasks[0].unparsed_file_lines == [], parsed1.tasks[0].unparsed_file_lines
        assert parsed1.tasks[1].files == [
            "src/Upload/UploadGate.cs",
            "src/Upload/ArchiveScanner.cs",
            "tests/Upload/UploadGateArchiveTests.cs",
        ], parsed1.tasks[1].files
        assert parsed1.tasks[1].unparsed_file_lines == [], parsed1.tasks[1].unparsed_file_lines
        assert parsed1.tasks[2].files == ["UploadGate.cs", "tests/Upload/UploadGateAuditTests.cs"]
        assert parsed1.tasks[3].files == ["app/(dashboard)/StatusBadge.tsx", "tests/Web/StatusBadgeTests.ts"]

        warns1, _ = collect_wave_warnings(parsed1.tasks)
        assert any("UploadGate.cs" in w and "line " in w for w in warns1), warns1
        waves1 = compute_execution_waves(parsed1.tasks, emit_warnings=False)
        assert waves1 == [
            {"wave": 1, "mode": "serial", "tasks": [1]},
            {"wave": 2, "mode": "serial", "tasks": [2]},
            {"wave": 3, "mode": "serial", "tasks": [3]},
            {"wave": 4, "mode": "serial", "tasks": [4]},
        ]

        bundle = emit_all_briefs(parsed1, root / ".apex" / "briefs", worktree=str(root), branch="feat/upload", emit_warnings=False)
        b1 = (root / ".apex" / "briefs" / "task-1.md").read_text(encoding="utf-8")
        b3 = (root / ".apex" / "briefs" / "task-3.md").read_text(encoding="utf-8")
        b4 = (root / ".apex" / "briefs" / "task-4.md").read_text(encoding="utf-8")
        assert "Upload Package Rules" in b1 and "Upload Package Rules" in b3
        assert "UI Component Rules" in b4 and "Upload Package Rules" not in b4
        assert "Shared rule: .NET 10" not in b4
        briefs_dir = (root / ".apex" / "briefs").as_posix()
        assert (root / ".apex" / "briefs" / "builder-house-rules.md").is_file(), "house rules copied next to briefs"
        assert f"`{briefs_dir}/builder-house-rules.md`" in b1 and REFS_DIR.as_posix() not in b1, "briefs must not point into the plugin install folder"
        assert REFS_DIR.as_posix() not in (root / ".apex" / "briefs" / "plan-context.md").read_text(encoding="utf-8")
        assert bundle["builder_rules"] == f"{briefs_dir}/builder-house-rules.md"

        p2 = root / "unparsed.md"
        p2.write_text(_SELFTEST_UNPARSED_PLAN, encoding="utf-8")
        parsed2 = parse_plan(p2)
        warns2, forced2 = collect_wave_warnings(parsed2.tasks)
        assert 2 in forced2
        assert any("Task 2 Files line" in w and "whichever startup module" in w for w in warns2), warns2
        assert compute_execution_waves(parsed2.tasks, emit_warnings=False) == [
            {"wave": 1, "mode": "serial", "tasks": [1]},
            {"wave": 2, "mode": "serial", "tasks": [2]},
        ]

    print("PASS  task_brief.py self-test (Superpowers **Files:**, wrapped/verb/route files, fail-closed waves & shared constraints succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract self-contained slice-builder briefs from an Apex plan")
    parser.add_argument("plan", nargs="?", help="Path to saved implementation plan markdown file")
    parser.add_argument("--task", type=int, default=None, help="Task number to extract (e.g. 1)")
    parser.add_argument("--mode", choices=("serial", "parallel-wave"), default="serial", help="Slice execution mode")
    parser.add_argument("--out", default=None, help="Optional output file path (e.g. .apex/briefs/task-1.md)")
    parser.add_argument("--emit-all", default=None, metavar="DIR", help="Write constraints.md, plan-context.md & all task-<N>.md briefs into DIR")
    parser.add_argument("--worktree", default=None, help="Optional worktree root recorded in plan-context.md")
    parser.add_argument("--branch", default=None, help="Optional branch name recorded in plan-context.md")
    parser.add_argument("--list", action="store_true", help="List tasks, warnings, and auto-computed execution waves")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())
    if not args.plan:
        parser.error("Provide a `<plan_path>` or `--self-test`.")

    plan_path = Path(args.plan)
    if not plan_path.is_file():
        sys.stderr.write(f"Error: plan file not found: {plan_path}\n")
        sys.exit(1)

    try:
        parsed = parse_plan(plan_path)
        if args.emit_all:
            bundle = emit_all_briefs(parsed, Path(args.emit_all), worktree=args.worktree, branch=args.branch, emit_warnings=True)
            if args.json:
                print(json.dumps(bundle, indent=2))
            else:
                print(f"# Plan Tasks & Waves: {parsed.title} ({len(parsed.tasks)} tasks)")
                print(f"- Context: {bundle['context']} | Constraints: {bundle['constraints']}")
                for w in bundle["waves"]:
                    print(f"- Wave {w['wave']} (`{w['mode']}`): Tasks {w['tasks']} -> {', '.join(w['briefs'])}")
            return
        if args.list or args.task is None:
            if not parsed.tasks:
                sys.stderr.write(f"Error: no structured Task/Slice headings found in {plan_path}\n")
                sys.exit(1)
            warnings, _ = collect_wave_warnings(parsed.tasks)
            waves = compute_execution_waves(parsed.tasks, emit_warnings=True)
            if args.json:
                print(json.dumps({"plan": asdict(parsed), "warnings": warnings, "waves": waves}, indent=2))
            else:
                print(f"# Plan Tasks & Waves: {parsed.title} ({len(parsed.tasks)} tasks)")
                for t in parsed.tasks:
                    print(f"- Task {t.number}: {t.title} -> files: {', '.join(t.files) or 'unspecified'}")
                print("\n## Execution Waves")
                for w in waves:
                    print(f"- Wave {w['wave']} (`{w['mode']}`): Tasks {w['tasks']}")
            return
        for w_msg in collect_wave_warnings(parsed.tasks)[0]:
            sys.stderr.write(w_msg + "\n")
        if args.out:
            out_file = Path(args.out)
            c_file, ctx_file = write_shared_plan_files(parsed, out_file.parent, worktree=args.worktree, branch=args.branch)
            brief = render_task_brief(
                parsed,
                args.task,
                mode=args.mode,
                constraints_path=c_file.as_posix(),
                context_path=ctx_file.as_posix(),
                rules_path=(out_file.parent / BUILDER_RULES_PATH.name).as_posix(),
            )
            out_file.write_text(brief, encoding="utf-8")
            if args.json:
                print(json.dumps({"task": args.task, "mode": args.mode, "out": out_file.as_posix()}, indent=2))
            else:
                print(f"Wrote Task {args.task} brief ({args.mode}) to {out_file.as_posix()}")
            return
        print(render_task_brief(parsed, args.task, mode=args.mode))
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
