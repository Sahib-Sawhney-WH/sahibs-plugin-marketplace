#!/usr/bin/env python3
"""
Apex Cross-Agent Hook Installer (`install_hooks.py`)
====================================================

Claude Code loads Apex's enforcement hooks from the plugin (`hooks/hooks.json`). Other agents
read hooks from their own config, so this script registers the same Node guards there, each
called with `--host <agent>` so it reads and answers in that agent's own hook format.

The guards are first copied to a stable folder, `~/.apex/hooks/` (no version in the path), and
every registered command points there. Plugin updates install into a new versioned cache
folder, so pointing at the plugin itself would leave hooks on old code; re-running this script
after an update refreshes the copy in place and changes no config.

`--scope user` (default) writes each agent's user-level config, so nothing lands in any repo:

| Host          | User file (`--scope user`)        | Repo file (`--scope repo`)  | Events                                              |
| ------------- | --------------------------------- | --------------------------- | --------------------------------------------------- |
| `codex`       | `$CODEX_HOME/hooks.json`          | `.codex/hooks.json`         | PreToolUse, PostToolUse, Stop                       |
| `copilot`     | `~/.copilot/hooks/apex.json`      | `.github/hooks/apex.json`   | preToolUse, postToolUse, agentStop                  |
| `cursor`      | `~/.cursor/hooks.json`            | `.cursor/hooks.json`        | beforeShellExecution, preToolUse, postToolUse, stop |
| `gemini`      | `~/.gemini/settings.json`         | `.gemini/settings.json`     | BeforeTool, AfterTool, AfterAgent                   |
| `antigravity` | (none documented; repo only)      | `.agents/hooks.json`        | PreToolUse, Stop                                    |

Existing hooks in those files are kept; earlier Apex entries (including old ones that point at a
versioned plugin folder) are replaced, so re-running is safe. Install in one scope only, or the
guards run twice.

Usage:
    python install_hooks.py --host all                    # user scope, every agent but antigravity
    python install_hooks.py --host antigravity --scope repo --repo .
    python install_hooks.py --host all --uninstall        # also removes ~/.apex/hooks/
    python install_hooks.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = PLUGIN_ROOT / "hooks"
SCRIPTS = ("pre-tool-guard.mjs", "post-edit-lean-guard.mjs", "stop-ledger-audit.mjs")
HOSTS = ("codex", "copilot", "cursor", "gemini", "antigravity")
USER_SCOPE_HOSTS = ("codex", "copilot", "cursor", "gemini")


def stable_dir(home: Path) -> Path:
    """Where the guards are copied: no plugin version in the path, so configs survive updates."""
    return home / ".apex" / "hooks"


def stage_hooks(home: Path) -> Path:
    """Copy the guard scripts and `core/` into the stable folder, swapping the old copy out whole."""
    dest = stable_dir(home)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fresh = dest.parent / "hooks.new"
    old = dest.parent / "hooks.old"
    for d in (fresh, old):
        if d.exists():
            shutil.rmtree(d)
    (fresh / "core").mkdir(parents=True)
    for script in SCRIPTS:
        shutil.copy2(HOOKS_DIR / script, fresh / script)
    for module in sorted((HOOKS_DIR / "core").glob("*.mjs")):
        shutil.copy2(module, fresh / "core" / module.name)
    version = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8")).get("version", "unknown")
    (fresh / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    (fresh / "README.md").write_text(
        "Copied by Apex scripts/install_hooks.py. Do not edit: re-run the installer after updating Apex.\n", encoding="utf-8"
    )
    if dest.exists():
        dest.rename(old)
    fresh.rename(dest)
    if old.exists():
        shutil.rmtree(old)
    return dest


def command(script: str, host: str, home: Path) -> str:
    return f'node "{(stable_dir(home) / script).as_posix()}" --host {host}'


def is_apex_entry(entry: Any) -> bool:
    text = json.dumps(entry)
    return any(f"/hooks/{s}" in text for s in SCRIPTS) and "--host" in text


def apex_hooks(host: str, home: Path) -> Dict[str, List[Dict[str, Any]]]:
    pre, post, stop = (command(s, host, home) for s in SCRIPTS)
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


def config_path(host: str, scope: str, repo: Path, home: Path) -> Optional[Path]:
    """The config file to write, or None when the host has no file for that scope."""
    if scope == "repo":
        rel = {"codex": ".codex/hooks.json", "copilot": ".github/hooks/apex.json", "cursor": ".cursor/hooks.json",
               "gemini": ".gemini/settings.json", "antigravity": ".agents/hooks.json"}[host]
        return repo / rel
    if host == "codex":
        codex_home = os.environ.get("CODEX_HOME")
        return (Path(codex_home) if codex_home and home == Path.home() else home / ".codex") / "hooks.json"
    if host == "copilot":
        return home / ".copilot" / "hooks" / "apex.json"
    if host == "cursor":
        return home / ".cursor" / "hooks.json"
    if host == "gemini":
        return home / ".gemini" / "settings.json"
    return None


def target(host: str, home: Path) -> Callable[[Dict[str, Any], bool], Dict[str, Any]]:
    ours = apex_hooks(host, home)
    if host == "codex":
        return lambda d, rm: {**d, "hooks": merge_events(d.get("hooks", {}), ours, rm)}
    if host == "copilot":
        return lambda d, rm: {} if rm else {"version": 1, "hooks": ours}
    if host == "cursor":
        return lambda d, rm: {**d, "version": d.get("version", 1), "hooks": merge_events(d.get("hooks", {}), ours, rm)}
    if host == "gemini":
        return lambda d, rm: {**d, "hooks": merge_events(d.get("hooks", {}), ours, rm)}
    if host == "antigravity":
        def apply(d: Dict[str, Any], rm: bool) -> Dict[str, Any]:
            out = {k: v for k, v in d.items() if k != "apex"}
            if not rm:
                out["apex"] = ours
            return out
        return apply
    raise ValueError(f"unknown host {host!r}")


def install(repo: Path, host: str, uninstall: bool = False, dry_run: bool = False, scope: str = "user", home: Optional[Path] = None) -> str:
    home = home or Path.home()
    path = config_path(host, scope, repo, home)
    if path is None:
        return f"skipped {host}: no documented user-level hook file; run it with --scope repo --repo <path>"
    apply = target(host, home)
    rel = str(path)
    if uninstall and not path.exists():
        return f"nothing to remove in {rel}"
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


def run(hosts: Tuple[str, ...], scope: str, repo: Path, home: Path, uninstall: bool = False, dry_run: bool = False) -> List[str]:
    lines: List[str] = []
    if not uninstall and not dry_run:
        lines.append(f"copied guards to {stage_hooks(home)}")
    for host in hosts:
        if scope == "user" and host == "antigravity" and len(hosts) > 1:
            lines.append("skipped antigravity: no documented user-level hook file; add it per repo with --host antigravity --scope repo --repo <path>")
            continue
        lines.append(install(repo, host, uninstall=uninstall, dry_run=dry_run, scope=scope, home=home))
    if uninstall and not dry_run and scope == "user" and set(hosts) >= set(USER_SCOPE_HOSTS) and stable_dir(home).exists():
        shutil.rmtree(stable_dir(home))
        lines.append(f"removed {stable_dir(home)}")
    return lines


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="apex_hooks_") as tmp:
        home, repo = Path(tmp) / "home", Path(tmp) / "repo"
        home.mkdir()
        repo.mkdir()
        user_hook = {"matcher": "write_file", "hooks": [{"name": "fmt", "type": "command", "command": "prettier"}]}
        (home / ".gemini").mkdir()
        (home / ".gemini" / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": {"AfterTool": [user_hook]}}))
        stale = {"type": "command", "command": 'node "/Users/x/.claude/plugins/cache/m/apex/1.4.6/hooks/pre-tool-guard.mjs" --host codex'}
        (home / ".codex").mkdir()
        (home / ".codex" / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [stale]}]}}))

        for _ in range(2):
            out = run(HOSTS, "user", repo, home)
        assert any("skipped antigravity" in line for line in out), "antigravity has no user-level file"
        staged = stable_dir(home)
        for rel in (*SCRIPTS, "core/checks.mjs", "core/host.mjs", "core/kube.mjs", "core/surgical.mjs", "VERSION"):
            assert (staged / rel).is_file(), f"missing staged {rel}"
        assert not (staged.parent / "hooks.new").exists() and not (staged.parent / "hooks.old").exists()
        assert list(repo.iterdir()) == [], "user scope writes nothing into the repo"

        gem = json.loads((home / ".gemini" / "settings.json").read_text())
        assert gem["theme"] == "dark", "unrelated settings must survive"
        assert gem["hooks"]["AfterTool"][0] == user_hook and len(gem["hooks"]["AfterTool"]) == 2, "user hook kept, Apex added once"
        codex_text = (home / ".codex" / "hooks.json").read_text()
        codex = json.loads(codex_text)
        assert len(codex["hooks"]["PreToolUse"]) == 1 and "--host codex" in codex_text, "the stale versioned entry is replaced, not duplicated"
        assert "/cache/" not in codex_text and "1.4.6" not in codex_text
        for rel in (".codex/hooks.json", ".copilot/hooks/apex.json", ".cursor/hooks.json", ".gemini/settings.json"):
            text = (home / rel).read_text()
            assert staged.as_posix() in text and str(PLUGIN_ROOT.as_posix()) not in text, f"{rel} must point at the stable copy"
        cursor = json.loads((home / ".cursor" / "hooks.json").read_text())
        assert cursor["version"] == 1 and set(cursor["hooks"]) == {"beforeShellExecution", "preToolUse", "postToolUse", "stop"}
        assert json.loads((home / ".copilot" / "hooks" / "apex.json").read_text())["hooks"]["agentStop"]

        assert "wrote" in install(repo, "antigravity", scope="repo", home=home)
        assert staged.as_posix() in (repo / ".agents" / "hooks.json").read_text()

        run(HOSTS, "user", repo, home, uninstall=True)
        gem = json.loads((home / ".gemini" / "settings.json").read_text())
        assert gem["hooks"] == {"AfterTool": [user_hook]}, "uninstall removes only Apex entries"
        assert not (home / ".copilot" / "hooks" / "apex.json").exists()
        assert not staged.exists(), "a full user uninstall removes the stable copy"
        assert "nothing to remove" in install(repo, "cursor", uninstall=True, scope="user", home=Path(tmp) / "empty-home")
        install(repo, "antigravity", uninstall=True, scope="repo", home=home)
        assert "apex" not in json.loads((repo / ".agents" / "hooks.json").read_text())
    print("PASS  install_hooks.py self-test (stable ~/.apex/hooks copy, user scope for 4 hosts, repo scope for antigravity, stale versioned entries replaced, user hooks preserved, clean uninstall)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Register Apex enforcement hooks for non-Claude coding agents")
    parser.add_argument("--host", choices=HOSTS + ("all",), help="Agent to install for, or all")
    parser.add_argument("--scope", choices=("user", "repo"), default="user", help="user: each agent's user-level config (default); repo: config files inside --repo")
    parser.add_argument("--repo", default=".", help="Repository root for --scope repo (default: current directory)")
    parser.add_argument("--uninstall", action="store_true", help="Remove Apex entries instead of adding them")
    parser.add_argument("--dry-run", action="store_true", help="Print the resulting config without writing")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        sys.exit(_run_self_test())
    if not args.host:
        parser.error("Provide --host <agent|all> or --self-test")
    hosts = HOSTS if args.host == "all" else (args.host,)
    for line in run(hosts, args.scope, Path(args.repo).resolve(), Path.home(), uninstall=args.uninstall, dry_run=args.dry_run):
        print(line)
    if not args.uninstall and not args.dry_run:
        print("Re-run after updating Apex to refresh ~/.apex/hooks. Codex: open /hooks once to review the new hooks. Cursor: reload the window.")


if __name__ == "__main__":
    main()
