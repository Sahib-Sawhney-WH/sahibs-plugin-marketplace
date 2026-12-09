#!/usr/bin/env python3
"""
Apex Append-Only Decision Trail Logger (`log_decision.py`)
==========================================================

Maintains an append-only TSV audit trail (`.apex/decisions.tsv` by default)
for autonomous (`autopilot`) and multi-slice (`execute`) runs so humans can
inspect every fork, rejected alternative, and empirical proof on return.

Schema (`ts\tphase\tdecision\twhy\tevidence\tresult`):
- `ts`:       UTC ISO-8601 timestamp (`YYYY-MM-DDTHH:MM:SSZ`)
- `phase`:    `start`, `spec`, `spike`, `slice`, `debug`, `verify`, `ruling`, `pause`
- `decision`: What choice or ruling was made (or session Exit Predicate on `start`)
- `why`:      Why this path beat the alternatives
- `evidence`: Concrete file:line, benchmark delta, or command output backing the choice
- `result`:   Outcome (`active`, `kept`, `reverted`, `proven`, `blocked`)

Safety:
- Strips `\t`, `\r`, and `\n` so every entry stays strictly single-line TSV.
- Prefixes leading `=`, `+`, `-`, or `@` with `'` to neutralize spreadsheet
  formula injection if opened in Excel or Google Sheets.

Run `python log_decision.py --self-test` to verify offline.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List

HEADER = ("ts", "phase", "decision", "why", "evidence", "result")
FORMULA_PREFIXES = ("=", "+", "-", "@")


def sanitize_cell(value: str) -> str:
    cleaned = value.replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
    if not cleaned:
        return "n/a"
    if cleaned.startswith(FORMULA_PREFIXES):
        return "'" + cleaned
    return cleaned


def append_decision(
    tsv_path: Path,
    phase: str,
    decision: str,
    why: str = "n/a",
    evidence: str = "n/a",
    result: str = "kept",
    timestamp: str | None = None,
) -> Path:
    tsv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not tsv_path.exists() or tsv_path.stat().st_size == 0
    now_iso = timestamp or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = [
        sanitize_cell(now_iso),
        sanitize_cell(phase),
        sanitize_cell(decision),
        sanitize_cell(why),
        sanitize_cell(evidence),
        sanitize_cell(result),
    ]
    with tsv_path.open("a", encoding="utf-8", newline="\n") as handle:
        if write_header:
            handle.write("\t".join(HEADER) + "\n")
        handle.write("\t".join(row) + "\n")
    return tsv_path


SESSION_MARKERS = ("ledger", "models.json", "briefs", "plans")


def resolve_session_root(start: Path | None = None) -> Path:
    """Apex session root: `APEX_ROOT`, else the nearest ancestor whose `.apex/` holds session state
    (ledger, models.json, briefs, plans), else the git top level, else the current folder.
    Keeps the decision log in one place when the shell's folder drifts into a subfolder or nested repo."""
    env_root = os.environ.get("APEX_ROOT", "").strip()
    if env_root:
        return Path(env_root).resolve()
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        apex = folder / ".apex"
        if apex.is_dir() and any((apex / m).exists() for m in SESSION_MARKERS):
            return folder
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(here), capture_output=True, text=True, timeout=5, check=False)
        if top.returncode == 0 and top.stdout.strip():
            return Path(top.stdout.strip()).resolve()
    except (OSError, subprocess.SubprocessError):
        pass
    return here


def read_latest_session_rows(tsv_path: Path, all_sessions: bool = False) -> List[List[str]]:
    if not tsv_path.is_file():
        return []
    lines = [ln for ln in tsv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) <= 1:
        return []
    rows = [ln.split("\t") for ln in lines[1:]]
    if all_sessions:
        return rows
    last_start_idx = 0
    for idx, row in enumerate(rows):
        if len(row) > 1 and row[1] == "start":
            last_start_idx = idx
    return rows[last_start_idx:]


def render_markdown_summary(tsv_path: Path, all_sessions: bool = False) -> str:
    rows = read_latest_session_rows(tsv_path, all_sessions=all_sessions)
    if not rows:
        return f"No decisions recorded in `{tsv_path}`."
    out = [
        "| Timestamp (UTC) | Phase | Decision | Why | Evidence | Result |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for row in rows:
        padded = (row + ["n/a"] * 6)[:6]
        escaped = [cell.replace("|", "\\|") for cell in padded]
        out.append(f"| {escaped[0]} | `{escaped[1]}` | {escaped[2]} | {escaped[3]} | {escaped[4]} | `{escaped[5]}` |")
    return "\n".join(out)


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tsv = Path(tmp) / ".apex" / "decisions.tsv"
        append_decision(tsv, phase="start", decision="Old session", why="prior run", result="proven")
        append_decision(tsv, phase="slice", decision="Old choice", why="prior slice", result="kept")
        append_decision(
            tsv,
            phase="start",
            decision="Exit Predicate: pytest green + p95 < 40ms",
            why="Autopilot session start",
            evidence="src/api.py",
            result="active",
        )
        append_decision(
            tsv,
            phase="ruling",
            decision="=SUM(A1:A2)\tTabbed\nLine",
            why="-avoid mock-only harness",
            evidence="bench: 24ms vs 61ms",
            result="kept",
        )

        raw_lines = tsv.read_text(encoding="utf-8").splitlines()
        assert len(raw_lines) == 5, f"Expected header + 4 rows, got {len(raw_lines)}"
        assert raw_lines[0] == "ts\tphase\tdecision\twhy\tevidence\tresult"
        last_cols = raw_lines[-1].split("\t")
        assert len(last_cols) == 6
        assert last_cols[2].startswith("'=SUM(A1:A2) Tabbed Line")
        assert last_cols[3] == "'-avoid mock-only harness"

        latest = read_latest_session_rows(tsv, all_sessions=False)
        assert len(latest) == 2, f"Expected 2 rows since latest start marker, got {len(latest)}"
        md = render_markdown_summary(tsv, all_sessions=False)
        assert "Exit Predicate" in md and "| `ruling` |" in md

        root = Path(tmp).resolve() / "repo"
        nested = root / "aegis" / "src"
        nested.mkdir(parents=True)
        (root / ".apex" / "ledger").mkdir(parents=True)
        (root / "aegis" / ".apex").mkdir()
        saved = os.environ.pop("APEX_ROOT", None)
        try:
            assert resolve_session_root(nested) == root, "drifted shell folder must resolve to the session root"
            os.environ["APEX_ROOT"] = str(nested)
            assert resolve_session_root(root) == nested.resolve(), "APEX_ROOT overrides discovery"
        finally:
            os.environ.pop("APEX_ROOT", None)
            if saved is not None:
                os.environ["APEX_ROOT"] = saved

    print("PASS  log_decision.py self-test (append-only TSV, start-marker slicing, formula-injection escaping & session-root resolution succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Append or summarize Apex decision trail (.apex/decisions.tsv)")
    parser.add_argument("--file", default=None, help="Path to TSV decision log (default: <session root>/.apex/decisions.tsv; root = APEX_ROOT, nearest .apex/ with ledger/models.json/briefs/plans, or git top level)")
    parser.add_argument("--start", default=None, help="Record a new session `start` row with the given Goal / Exit Predicate")
    parser.add_argument("--phase", default="ruling", help="Lifecycle phase: start, spec, spike, slice, debug, verify, ruling, pause")
    parser.add_argument("--decision", default=None, help="Decision or ruling made")
    parser.add_argument("--why", default="n/a", help="Rationale for choosing this option over alternatives")
    parser.add_argument("--evidence", default="n/a", help="File:line, test command, or benchmark measurement")
    parser.add_argument("--result", default="kept", help="Outcome tag (active, kept, reverted, proven, blocked)")
    parser.add_argument("--summary", action="store_true", help="Print Markdown summary of the latest session's decisions")
    parser.add_argument("--all-sessions", action="store_true", help="Include all historical sessions when rendering --summary")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    tsv_path = Path(args.file) if args.file else resolve_session_root() / ".apex" / "decisions.tsv"
    if args.summary:
        print(render_markdown_summary(tsv_path, all_sessions=args.all_sessions))
        return

    if args.start:
        append_decision(
            tsv_path,
            phase="start",
            decision=args.start,
            why=args.why if args.why != "n/a" else "Session boundary & falsifiable exit predicate",
            evidence=args.evidence,
            result="active",
        )
        print(f"Logged session start in {tsv_path}")
        return

    if not args.decision:
        parser.error("Provide --decision \"...\", --start \"...\", --summary, or --self-test")

    append_decision(
        tsv_path,
        phase=args.phase,
        decision=args.decision,
        why=args.why,
        evidence=args.evidence,
        result=args.result,
    )
    print(f"Appended `{args.phase}` decision to {tsv_path}")


if __name__ == "__main__":
    main()
