#!/usr/bin/env python3
"""
Apex Cross-Agent Hook Installer (`install_hooks.py`)
====================================================

Claude Code loads Apex's enforcement hooks from the plugin (`hooks/hooks.json`). Other agents
read hooks from per-repo config, so this script registers the same Node guards there, each
called with `--host <agent>` so it reads and answers in that agent's own hook format:

| Host          | File written                  | Events                                         |
| ------------- | ----------------------------- | ---------------------------------------------- |
| `codex`       | `.codex/hooks.json`           | PreToolUse, PostToolUse, Stop                  |
| `copilot`     | `.github/hooks/apex.json`     | preToolUse, postToolUse, agentStop             |
| `cursor`      | `.cursor/hooks.json`          | beforeShellExecution, preToolUse, postToolUse, stop |
| `gemini`      | `.gemini/settings.json`       | BeforeTool, AfterTool, AfterAgent              |
| `antigravity` | `.agents/hooks.json`          | PreToolUse, Stop                               |

Existing hooks in those files are kept; earlier Apex entries are replaced, so re-running is safe.
Commands point at this plugin's absolute `hooks/` path: re-run after moving or updating the plugin.

Usage:
    python install_hooks.py --host all [--repo .] [--dry-run]
    python install_hooks.py --host cursor --uninstall
    python install_hooks.py --self-test
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

HOOKS_DIR = Path(__file__).resolve().parent.parent / "hooks"
SCRIPTS = ("pre-tool-guard.mjs", "post-edit-lean-guard.mjs", "stop-ledger-audit.mjs")
HOSTS = ("codex", "copilot", "cursor", "gemini", "antigravity")


def command(script: str, host: str) -> str:
    return f'node "{(HOOKS_DIR / script).as_posix()}" --host {host}'


def is_apex_entry(entry: Any) -> bool:
    text = json.dumps(entry)
    return any(f"/hooks/{s}" in text for s in SCRIPTS) and "--host" in text


def apex_hooks(host: str) -> Dict[str, List[Dict[str, Any]]]:
    pre, post, stop = (command(s, host) for s in SCRIPTS)
    if host == "codex":
        h = lambda c: {"type": "command", "command": c, "timeout": 10}
        return {
            "PreToolUse": [{"matcher": "^(Bash|apply_patch|Edit|Write)$", "hooks": [h(pre)]}],
            "PostToolUse": [{"matcher": "^(apply_patch|Edit|Write)$", "hooks": [h(post)]}],
            "Stop": [{"hooks": [h(stop)]}],
        }
    if host == "copilot":
        h = lambda c: {"type": "command", "command": c, "timeoutSec": 10}
        return {"preToolUse": [h(pre)], "postToolUse": [h(post)], "agentStop": [h(stop)]}
    if host == "cursor":
        return {
            "beforeShellExecution": [{"command": pre}],
            "preToolUse": [{"command": pre, "matcher": "Write"}],
            "postToolUse": [{"command": post, "matcher": "Write"}],
            "stop": [{"command": stop}],
        }
    if host == "gemini":
        h = lambda name, c: {"name": name, "type": "command", "command": c, "timeout": 10000}
        return {
            "BeforeTool": [{"matcher": "run_shell_command|write_file|replace", "hooks": [h("apex-pre-tool-guard", pre)]}],
            "AfterTool": [{"matcher": "write_file|replace", "hooks": [h("apex-post-edit-guard", post)]}],
            "AfterAgent": [{"matcher": "*", "hooks": [h("apex-ledger-stop", stop)]}],
        }
    if host == "antigravity":
        h = lambda c: {"type": "command", "command": c, "timeout": 10}
        return {
            "PreToolUse": [{"matcher": "run_command|write_file|edit_file", "hooks": [h(pre)]}],
            "Stop": [h(stop)],
        }
    raise ValueError(f"unknown host {host!r}")


def merge_events(existing: Dict[str, Any], ours: Dict[str, List[Any]], remove_only: bool) -> Dict[str, Any]:
    merged = dict(existing)
    for event in list(existing) + [k for k in ours if k not in existing]:
        kept = [e for e in existing.get(event, []) if not is_apex_entry(e)] if isinstance(existing.get(event), list) else existing.get(event, [])
        new = kept + ([] if remove_only else ours.get(event, []))
        if new:
            merged[event] = new
        else:
            merged.pop(event, None)
    return merged


def target(host: str) -> Tuple[str, Callable[[Dict[str, Any], bool], Dict[str, Any]]]:
    ours = apex_hooks(host)
    if host == "codex":
        return ".codex/hooks.json", lambda d, rm: {**d, "hooks": merge_events(d.get("hooks", {}), ours, rm)}
    if host == "copilot":
        return ".github/hooks/apex.json", lambda d, rm: {} if rm else {"version": 1, "hooks": ours}
    if host == "cursor":
        return ".cursor/hooks.json", lambda d, rm: {**d, "version": d.get("version", 1), "hooks": merge_events(d.get("hooks", {}), ours, rm)}
    if host == "gemini":
        return ".gemini/settings.json", lambda d, rm: {**d, "hooks": merge_events(d.get("hooks", {}), ours, rm)}
    if host == "antigravity":
        def apply(d: Dict[str, Any], rm: bool) -> Dict[str, Any]:
            out = {k: v for k, v in d.items() if k != "apex"}
            if not rm:
                out["apex"] = ours
            return out
        return ".agents/hooks.json", apply
    raise ValueError(f"unknown host {host!r}")


def install(repo: Path, host: str, uninstall: bool = False, dry_run: bool = False) -> str:
    rel, apply = target(host)
    path = repo / rel
    existing: Dict[str, Any] = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8") or "{}")
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{rel}: not valid JSON ({exc}); fix or move it, then re-run")
    result = apply(existing, uninstall)
    if dry_run:
        return f"--- {rel}\n{json.dumps(result, indent=2)}"
    if uninstall and host == "copilot":
        if path.exists():
            path.unlink()
        return f"removed {rel}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return f"{'cleaned' if uninstall else 'wrote'} {rel}"


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="apex_hooks_") as tmp:
        repo = Path(tmp)
        user_hook = {"matcher": "write_file", "hooks": [{"name": "fmt", "type": "command", "command": "prettier"}]}
        (repo / ".gemini").mkdir()
        (repo / ".gemini" / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": {"AfterTool": [user_hook]}}))
        for _ in range(2):
            for host in HOSTS:
                install(repo, host)
        gem = json.loads((repo / ".gemini" / "settings.json").read_text())
        assert gem["theme"] == "dark", "unrelated settings must survive"
        assert gem["hooks"]["AfterTool"][0] == user_hook and len(gem["hooks"]["AfterTool"]) == 2, "user hook kept, Apex added once"
        codex = json.loads((repo / ".codex" / "hooks.json").read_text())
        assert len(codex["hooks"]["PreToolUse"]) == 1 and "--host codex" in json.dumps(codex)
        cursor = json.loads((repo / ".cursor" / "hooks.json").read_text())
        assert cursor["version"] == 1 and set(cursor["hooks"]) == {"beforeShellExecution", "preToolUse", "postToolUse", "stop"}
        assert "apex" in json.loads((repo / ".agents" / "hooks.json").read_text())
        assert json.loads((repo / ".github" / "hooks" / "apex.json").read_text())["hooks"]["agentStop"]
        for host in HOSTS:
            install(repo, host, uninstall=True)
        gem = json.loads((repo / ".gemini" / "settings.json").read_text())
        assert gem["hooks"] == {"AfterTool": [user_hook]}, "uninstall removes only Apex entries"
        assert not (repo / ".github" / "hooks" / "apex.json").exists()
        assert "apex" not in json.loads((repo / ".agents" / "hooks.json").read_text())
    print("PASS  install_hooks.py self-test (5 hosts, idempotent merge, user hooks preserved, clean uninstall)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Register Apex enforcement hooks for non-Claude coding agents in a repo")
    parser.add_argument("--host", choices=HOSTS + ("all",), help="Agent to install for, or all")
    parser.add_argument("--repo", default=".", help="Repository root (default: current directory)")
    parser.add_argument("--uninstall", action="store_true", help="Remove Apex entries instead of adding them")
    parser.add_argument("--dry-run", action="store_true", help="Print the resulting config without writing")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        sys.exit(_run_self_test())
    if not args.host:
        parser.error("Provide --host <agent|all> or --self-test")
    repo = Path(args.repo).resolve()
    for host in HOSTS if args.host == "all" else (args.host,):
        print(install(repo, host, uninstall=args.uninstall, dry_run=args.dry_run))
    if not args.uninstall and not args.dry_run:
        print("Codex: open /hooks once to trust the new project hooks. Cursor: reload the window.")


if __name__ == "__main__":
    main()
