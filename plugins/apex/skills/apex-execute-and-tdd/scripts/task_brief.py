#!/usr/bin/env python3
"""
Apex Plan Task Brief Extractor (`task_brief.py`)
================================================

Extracts `### Task N:` slices (plus plan-level Goal, Global Constraints, and
matching Review Focus items) from an Apex implementation plan into self-contained
`apex:slice-builder` dispatch briefs (`.apex/briefs/task-<N>.md`), and computes
safe execution waves across tasks (respecting file overlap, case/`./` normalization,
explicit `Depends on: Task K`, and `Produces` -> `Consumes` dependencies).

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
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Set, Tuple

RAW_HEADING_RE = re.compile(
    r"^(#{2,4})\s+(Task|Slice|Step)\s+(\d+)\s*[:.-]?\s*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
FILE_HEADER_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*Files?(?:\s+Owned)?\*\*|Files?(?:\s+Owned)?|\*\*(?:Create|Modify|Test|Update|Delete)\*\*|(?:Create|Modify|Test|Update|Delete))\s*:(.*)$",
    re.IGNORECASE,
)
ACTION_BULLET_RE = re.compile(
    r"^\s*[-*]\s*(?:\*\*)?(Create|Modify|Test|Update|Delete)(?:\*\*)?\s+(.+)$",
    re.IGNORECASE,
)
NON_OWNED_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:Consumes?|Produces?|Entry-Point\s+Boundary|Interfaces?|Verify(?:\s+(?:RED|GREEN))?|Proof|Test\s+Command)\b",
    re.IGNORECASE,
)
DEPENDS_RE = re.compile(
    r"\b(?:Depends\s+on|After|Requires)\s+Tasks?\s+([\d,\s]+)",
    re.IGNORECASE,
)
COMMON_TYPE_WORDS = {
    "str", "int", "float", "bool", "bytes", "dict", "list", "set", "tuple",
    "any", "none", "optional", "union", "callable", "iterable", "sequence",
    "mapping", "path", "object", "string", "number", "boolean", "void",
    "promise", "record", "array", "error", "result", "request", "response",
    "true", "false", "async", "def", "function", "class", "raises", "raw",
}


@dataclass
class TaskSlice:
    number: int
    title: str
    files: List[str]
    verify_commands: List[str]
    raw_markdown: str
    created_files: List[str] = field(default_factory=list)
    produced_symbols: List[str] = field(default_factory=list)
    consumes_text: str = ""
    depends_on: List[int] = field(default_factory=list)


@dataclass
class ParsedPlan:
    plan_path: str
    title: str
    goal: str
    global_constraints: str
    review_focus: List[str]
    tasks: List[TaskSlice]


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
    cand = raw.strip().strip("`'\"")
    cand = re.sub(r":\d+(?:-\d+)?$", "", cand)
    cand = cand.replace("\\", "/")
    cand = re.sub(r"^\./+", "", cand)
    return cand


def _is_probable_file_path(cand: str, require_slash: bool = False) -> bool:
    if not cand or any(ch in cand for ch in ("(", ")", "->", "<", ">", ";", "=")):
        return False
    if " " in cand and not re.match(r"^[A-Za-z]:/", cand) and "/" not in cand:
        return False
    if require_slash and "/" not in cand:
        return False
    base = cand.rsplit("/", 1)[-1]
    if base.startswith("+"):
        base = base[1:]
    ext_m = re.search(r"\.([A-Za-z][A-Za-z0-9]{0,9})$", base)
    if not ext_m:
        return False
    stem = base[: ext_m.start()]
    return bool(stem) and not stem.isdigit()


def _collect_paths_from_segment(segment: str, files: List[str], created: List[str], default_create: bool = False) -> None:
    backticked = list(re.finditer(r"`([^`]+)`", segment))
    if backticked:
        for bm in backticked:
            prefix = segment[: bm.start()]
            is_create = default_create or bool(re.search(r"\bCreate\b[^`]*$", prefix, re.IGNORECASE))
            cand = _clean_path_token(bm.group(1))
            if _is_probable_file_path(cand, require_slash=False):
                if cand not in files:
                    files.append(cand)
                if is_create and cand not in created:
                    created.append(cand)
        return
    for part in re.split(r"[,;]", segment):
        cleaned = re.sub(r"^\s*(?:\*\*)?(?:Create|Modify|Test|Update|Delete)(?:\*\*)?\s*:?\s*", "", part, flags=re.IGNORECASE)
        is_create = default_create or bool(re.search(r"\bCreate\b", part, re.IGNORECASE))
        cand = _clean_path_token(cleaned)
        if _is_probable_file_path(cand, require_slash=False):
            if cand not in files:
                files.append(cand)
            if is_create and cand not in created:
                created.append(cand)


def _extract_files_from_block(block: str, masked_block: str) -> Tuple[List[str], List[str]]:
    files: List[str] = []
    created: List[str] = []
    lines = block.splitlines()
    masked_lines = masked_block.splitlines()
    in_files_list = False

    for raw_line, m_line in zip(lines, masked_lines):
        if not m_line.strip():
            in_files_list = False
            continue
        hdr = FILE_HEADER_RE.match(raw_line)
        if hdr:
            is_create_hdr = bool(re.match(r"^\s*(?:[-*]\s*)?\*\*?Create\b", raw_line, re.IGNORECASE))
            _collect_paths_from_segment(hdr.group(1), files, created, default_create=is_create_hdr)
            in_files_list = bool(re.search(r"\bFiles?\b", raw_line, re.IGNORECASE))
            continue
        act = ACTION_BULLET_RE.match(raw_line)
        if act and not NON_OWNED_LINE_RE.match(raw_line):
            _collect_paths_from_segment(act.group(2), files, created, default_create=act.group(1).lower() == "create")
            continue
        if in_files_list and re.match(r"^\s{2,}[-*]\s+", raw_line):
            _collect_paths_from_segment(re.sub(r"^\s*[-*]\s+", "", raw_line), files, created)
            continue
        in_files_list = False

    if not files:
        for raw_line, m_line in zip(lines, masked_lines):
            if not m_line.strip() or NON_OWNED_LINE_RE.match(raw_line) or raw_line.lstrip().startswith("#"):
                continue
            for bm in re.finditer(r"`([^`]+)`", raw_line):
                cand = _clean_path_token(bm.group(1))
                if _is_probable_file_path(cand, require_slash=True) and cand not in files:
                    files.append(cand)
    return files, created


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


def _extract_dependencies_and_contracts(block: str, masked_block: str, created_files: List[str]) -> Tuple[List[int], List[str], str]:
    depends_on: List[int] = []
    produced_symbols: List[str] = []
    consumes_parts: List[str] = []

    for dm in DEPENDS_RE.finditer(masked_block):
        for tok in re.findall(r"\d+", dm.group(1)):
            val = int(tok)
            if val not in depends_on:
                depends_on.append(val)

    for cf in created_files:
        stem = Path(cf).stem
        if len(stem) >= 3 and stem not in ("__init__", "index", "main", "conftest") and not stem.startswith("test_"):
            if stem not in produced_symbols:
                produced_symbols.append(stem)

    for line in block.splitlines():
        pm = re.match(r"^\s*(?:[-*]\s*)?(?:\*\*)?Produces?(?:\*\*)?\s*:\s*(.+)$", line, re.IGNORECASE)
        if pm:
            for ident in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\b", pm.group(1)):
                if ident.lower() not in COMMON_TYPE_WORDS and ident not in produced_symbols:
                    produced_symbols.append(ident)
        cm = re.match(r"^\s*(?:[-*]\s*)?(?:\*\*)?Consumes?(?:\*\*)?\s*:\s*(.+)$", line, re.IGNORECASE)
        if cm:
            consumes_parts.append(cm.group(1).strip())

    return depends_on, produced_symbols, "\n".join(consumes_parts)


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
        raw_title = text[m.start(4) : m.end(4)].strip() or f"Task {num}"
        spans.append((num, start, start + len(raw_slice), raw_title))
    return spans


def _extract_preamble_fields(preamble: str, fallback_title: str) -> Tuple[str, str, List[str]]:
    goal_m = re.search(r"\*\*Goal\*\*\s*:\s*(.+)", preamble)
    if not goal_m:
        goal_m = re.search(r"^Goal\s*:\s*(.+)$", preamble, re.MULTILINE)
    goal = goal_m.group(1).strip() if goal_m else fallback_title

    global_constraints = ""
    gc_inline = re.search(
        r"^(?:\*\*Global Constraints\*\*|#{2,3}\s+Global Constraints)\s*:?[ \t]*([^\n]*)\n?([\s\S]*?)(?=^#{2,3}\s+|^---+\s*$|\Z)",
        preamble,
        re.IGNORECASE | re.MULTILINE,
    )
    if gc_inline:
        first_line = gc_inline.group(1).strip()
        rest_lines = [
            ln for ln in gc_inline.group(2).splitlines()
            if ln.strip() and not re.match(r"^---+\s*$", ln.strip()) and not re.match(r"^\*\*[A-Za-z ]+\*\*\s*:", ln.strip())
        ]
        combined = ([first_line] if first_line else []) + rest_lines
        global_constraints = "\n".join(combined).strip()

    rf_m = re.search(
        r"(?im)^#{2,3}\s+Review\s+Focus[^\n]*\n([\s\S]*?)(?=^#{2,3}\s+|^---+\s*$|\Z)",
        preamble,
    )
    review_focus = [
        ln.strip()
        for ln in (rf_m.group(1).splitlines() if rf_m else [])
        if ln.strip() and not re.match(r"^---+\s*$", ln.strip())
    ]
    return goal, global_constraints, review_focus


def parse_plan(plan_path: Path) -> ParsedPlan:
    text = plan_path.read_text(encoding="utf-8")
    masked = _mask_fences(text)
    title_m = re.search(r"^#\s+(.+)$", masked, re.MULTILINE)
    title = text[title_m.start(1) : title_m.end(1)].strip() if title_m else plan_path.stem

    spans = _find_task_spans(text, masked)
    preamble = text[: spans[0][1]] if spans else text
    goal, global_constraints, review_focus = _extract_preamble_fields(preamble, title)

    tasks: List[TaskSlice] = []
    for num, start, end, t_title in spans:
        raw_block = text[start:end].strip()
        masked_block = masked[start:end].strip()
        files, created = _extract_files_from_block(raw_block, masked_block)
        deps, produced_syms, consumes_txt = _extract_dependencies_and_contracts(raw_block, masked_block, created)
        tasks.append(
            TaskSlice(
                number=num,
                title=t_title,
                files=files,
                verify_commands=_extract_verify_commands(raw_block),
                raw_markdown=raw_block,
                created_files=created,
                produced_symbols=produced_syms,
                consumes_text=consumes_txt,
                depends_on=deps,
            )
        )

    return ParsedPlan(
        plan_path=plan_path.as_posix(),
        title=title,
        goal=goal,
        global_constraints=global_constraints,
        review_focus=review_focus,
        tasks=tasks,
    )


def _file_key(path_str: str) -> str:
    return re.sub(r"^\./+", "", path_str.replace("\\", "/")).lower()


def _depends_on_earlier(later: TaskSlice, earlier: TaskSlice) -> bool:
    if earlier.number in later.depends_on:
        return True
    haystack = f"{later.consumes_text}\n{later.raw_markdown}"
    for sym in earlier.produced_symbols:
        if re.search(rf"\b{re.escape(sym)}\b", haystack):
            return True
    for cf in earlier.created_files:
        if cf in haystack:
            return True
    return False


def compute_execution_waves(tasks: List[TaskSlice]) -> List[dict]:
    """Group tasks into waves where multi-task `parallel-wave` entries have disjoint files and zero inter-task dependencies."""
    waves: List[dict] = []
    current_tasks: List[TaskSlice] = []
    current_keys: Set[str] = set()

    for t in tasks:
        t_keys = {_file_key(f) for f in t.files}
        if not current_tasks:
            current_tasks = [t]
            current_keys = set(t_keys)
            continue
        has_dep = any(_depends_on_earlier(t, prev) for prev in current_tasks)
        if not t_keys or not current_keys or (t_keys & current_keys) or has_dep:
            mode = "parallel-wave" if len(current_tasks) > 1 else "serial"
            waves.append({"wave": len(waves) + 1, "mode": mode, "tasks": [x.number for x in current_tasks]})
            current_tasks = [t]
            current_keys = set(t_keys)
        else:
            current_tasks.append(t)
            current_keys |= t_keys

    if current_tasks:
        mode = "parallel-wave" if len(current_tasks) > 1 else "serial"
        waves.append({"wave": len(waves) + 1, "mode": mode, "tasks": [x.number for x in current_tasks]})
    return waves


def render_task_brief(plan: ParsedPlan, task_number: int, mode: str = "serial") -> str:
    matching = [t for t in plan.tasks if t.number == task_number]
    if not matching:
        available = ", ".join(str(t.number) for t in plan.tasks) or "none"
        raise ValueError(f"Task {task_number} not found in {plan.plan_path} (available: {available})")
    task = matching[0]

    pinned_focus = [
        rf for rf in plan.review_focus if re.search(rf"\bTask\s+{task_number}\b", rf, re.IGNORECASE)
    ] or plan.review_focus

    files_line = ", ".join(f"`{f}`" for f in task.files) if task.files else "(see task body below)"
    constraints_block = plan.global_constraints or "- Follow repository conventions and existing boundary types."
    focus_block = "\n".join(f"  {rf}" for rf in pinned_focus) if pinned_focus else "  - None specified."

    suite_rule = (
        "Run ONLY your target test file(s) during this `parallel-wave`; the orchestrator runs the suite gate at wave join."
        if mode == "parallel-wave"
        else "Run both your target test and the project's suite gate."
    )

    return (
        f"# Apex `slice-builder` Brief - Task {task.number}: {task.title}\n\n"
        f"- **Plan**: `{plan.plan_path}`\n"
        f"- **Goal**: {plan.goal}\n"
        f"- **Execution Mode**: `{mode}` ({suite_rule})\n"
        f"- **Files Owned**: {files_line} (do NOT edit outside these files without reporting `NEEDS_CONTEXT`)\n\n"
        f"## Global Constraints\n{constraints_block}\n\n"
        f"## Pinned Review Focus\n{focus_block}\n\n"
        f"## Task Specification\n{task.raw_markdown}\n\n"
        f"## Worker Return Contract (`<200` words)\n"
        f"1. Write failing behavioral test first -> verify RED -> implement minimal code -> verify GREEN ({mode}).\n"
        f"2. Test Admission: Pin only real recorded runtime shapes or reachable safety invariants (1 parametrized test per behavior; zero mock tautologies, zero 2^N boolean flag grids).\n"
        f"3. Do NOT spawn subagents or leave AI narration comments, stubs, or swallowed exceptions.\n"
        f"4. Return: `Status` (`DONE` | `DONE_WITH_CONCERNS` | `NEEDS_CONTEXT` | `BLOCKED`), modified files + `+/- LOC`, exact test command + pass count, and any concerns.\n"
    )


def emit_all_briefs(plan: ParsedPlan, out_dir: Path) -> List[dict]:
    if not plan.tasks:
        raise ValueError(f"No structured Task/Slice headings found in {plan.plan_path}")
    waves = compute_execution_waves(plan.tasks)
    out_dir.mkdir(parents=True, exist_ok=True)
    emitted: List[dict] = []
    for w in waves:
        mode = w["mode"]
        paths: List[str] = []
        for tnum in w["tasks"]:
            brief_text = render_task_brief(plan, tnum, mode=mode)
            dest = out_dir / f"task-{tnum}.md"
            dest.write_text(brief_text, encoding="utf-8")
            paths.append(dest.as_posix())
        emitted.append({"wave": w["wave"], "mode": mode, "tasks": w["tasks"], "briefs": paths})
    return emitted


def _run_self_test() -> int:
    sample_plan = """# Utility & Auth Implementation Plan

**Goal**: Add clamp, slug, and dependent middleware slices cleanly.
**Global Constraints**: Python 3.11+ stdlib only.

## Review Focus (Top Failure Modes Pinned to Tasks)
1. Inverted bounds (`lo > hi`) -> pinned in Task 1
2. Unicode dash normalization -> pinned in Task 2
3. Expired token handling -> pinned in Task 3

---

### Task 1: Clamp helper
- **Files**:
  - Create `src/util/clamp.py:1-40`
  - Test `tests/test_clamp.py`
- **Entry-Point Boundary**: Validated `int` arguments (`src/http/router.py:12`)
- **Interfaces**:
  - Consumes: `val: int` (`30.0` timeout in `req.headers` stays untouched)
  - Produces: `clamp_int(val: int, lo: int, hi: int) -> int`
#### Step 1: Example doc block (must not split Task 1)
```markdown
### Task 2: Fake task inside fence
```
- [ ] Verify GREEN: pytest tests/test_clamp.py -q

### Task 2: Slug helper (independent of Task 1)
- **Files**: Create `app/[id]/+page.tsx`, Test `tests/test_slug.py`
- **Interfaces**:
  - Produces: `slugify_label(raw: str) -> str`
- [ ] Verify GREEN: `pytest tests/test_slug.py -q`

### Task 3: Clamp middleware (consumes `clamp_int` from Task 1)
- **Files**: Create `src/http/clamp_mw.py`, Test `tests/test_clamp_mw.py`
- **Interfaces**:
  - Consumes: `clamp_int(val: int, lo: int, hi: int) -> int`
  - Produces: `apply_clamp_middleware() -> None`
- [ ] Verify GREEN: `pytest tests/test_clamp_mw.py -q`

## Rollout Notes
Deploy behind canary first.
"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        plan_file = root / "2026-12-04-plan.md"
        plan_file.write_text(sample_plan, encoding="utf-8")
        parsed = parse_plan(plan_file)
        assert len(parsed.tasks) == 3
        assert parsed.global_constraints == "Python 3.11+ stdlib only."
        assert "---" not in parsed.review_focus
        assert parsed.tasks[0].files == ["src/util/clamp.py", "tests/test_clamp.py"]
        assert parsed.tasks[1].files == ["app/[id]/+page.tsx", "tests/test_slug.py"]
        assert "Rollout Notes" not in parsed.tasks[2].raw_markdown
        waves = compute_execution_waves(parsed.tasks)
        assert waves == [
            {"wave": 1, "mode": "parallel-wave", "tasks": [1, 2]},
            {"wave": 2, "mode": "serial", "tasks": [3]},
        ], f"Unexpected waves: {waves}"
        emitted = emit_all_briefs(parsed, root / ".apex" / "briefs")
        assert len(emitted) == 2
        b1 = (root / ".apex" / "briefs" / "task-1.md").read_text(encoding="utf-8")
        assert "Python 3.11+ stdlib only." in b1
        assert "Fake task inside fence" in b1
        assert "Execution Mode**: `parallel-wave`" in b1
        assert "Execution Mode**: `serial`" in (root / ".apex" / "briefs" / "task-3.md").read_text(encoding="utf-8")

    print("PASS  task_brief.py self-test (fence-safe parsing, dependency-aware waves & scoped brief extraction succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract self-contained slice-builder briefs from an Apex plan")
    parser.add_argument("plan", nargs="?", help="Path to saved implementation plan markdown file")
    parser.add_argument("--task", type=int, default=None, help="Task number to extract (e.g. 1)")
    parser.add_argument("--mode", choices=("serial", "parallel-wave"), default="serial", help="Slice execution mode")
    parser.add_argument("--out", default=None, help="Optional output file path (e.g. .apex/briefs/task-1.md)")
    parser.add_argument("--emit-all", default=None, metavar="DIR", help="Write all task-<N>.md briefs with auto-computed wave modes into DIR")
    parser.add_argument("--list", action="store_true", help="List tasks and auto-computed disjoint execution waves")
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
            emitted = emit_all_briefs(parsed, Path(args.emit_all))
            if args.json:
                print(json.dumps({"plan": parsed.plan_path, "waves": emitted}, indent=2))
            else:
                print(f"# Plan Tasks & Waves: {parsed.title} ({len(parsed.tasks)} tasks)")
                for w in emitted:
                    print(f"- Wave {w['wave']} (`{w['mode']}`): Tasks {w['tasks']} -> {', '.join(w['briefs'])}")
            return
        if args.list or args.task is None:
            if not parsed.tasks:
                sys.stderr.write(f"Error: no structured Task/Slice headings found in {plan_path}\n")
                sys.exit(1)
            waves = compute_execution_waves(parsed.tasks)
            if args.json:
                print(json.dumps({"plan": asdict(parsed), "waves": waves}, indent=2))
            else:
                print(f"# Plan Tasks & Waves: {parsed.title} ({len(parsed.tasks)} tasks)")
                for t in parsed.tasks:
                    print(f"- Task {t.number}: {t.title} -> files: {', '.join(t.files) or 'unspecified'}")
                print("\n## Execution Waves")
                for w in waves:
                    print(f"- Wave {w['wave']} (`{w['mode']}`): Tasks {w['tasks']}")
            return
        brief = render_task_brief(parsed, args.task, mode=args.mode)
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        sys.exit(1)

    if args.out:
        out_file = Path(args.out)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(brief, encoding="utf-8")
        if args.json:
            print(json.dumps({"task": args.task, "mode": args.mode, "out": out_file.as_posix()}, indent=2))
        else:
            print(f"Wrote Task {args.task} brief ({args.mode}) to {out_file.as_posix()}")
    else:
        print(brief)


if __name__ == "__main__":
    main()
