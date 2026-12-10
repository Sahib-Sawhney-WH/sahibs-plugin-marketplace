#!/usr/bin/env python3
"""
Apex Cross-Agent Hook Installer (`install_hooks.py`)
====================================================

Claude Code loads Apex's enforcement hooks from the plugin (`hooks/hooks.json`). Other agents
read hooks from their own config, so this script registers the same Node guards there, each
called with `--host <agent>` so it reads and answers in that agent's own hook format.

The guards are copied first, and every registered command points at the copy, never at the
plugin's versioned cache folder (which a plugin update replaces). Re-run after updating Apex
to refresh the copy. Scopes match Claude Code's plugin install scopes:

| Scope              | Who gets the guards                | Guards copied to   | Config written                           |
| ------------------ | ---------------------------------- | ------------------ | ---------------------------------------- |
| `user` (default)   | you, in every repo on this machine | `~/.apex/hooks/`   | each agent's user-level file             |
| `project`          | everyone who clones the repo       | `<repo>/.apex/hooks/` (commit it) | each agent's repo file (commit it) |
| `local`            | you, in this repo only             | `<repo>/.apex/hooks/` | each agent's repo file, listed in `.git/info/exclude` |

| Host          | User file                       | Repo file                 | Events                                              |
| ------------- | ------------------------------- | ------------------------- | --------------------------------------------------- |
| `codex`       | `$CODEX_HOME/hooks.json`        | `.codex/hooks.json`       | PreToolUse, PostToolUse, Stop                       |
| `copilot`     | `~/.copilot/hooks/apex.json`    | `.github/hooks/apex.json` | preToolUse, postToolUse, agentStop                  |
| `cursor`      | `~/.cursor/hooks.json`          | `.cursor/hooks.json`      | beforeShellExecution, preToolUse, postToolUse, stop |
| `gemini`      | `~/.gemini/settings.json`       | `.gemini/settings.json`   | BeforeTool, AfterTool, AfterAgent                   |
| `antigravity` | (none documented)               | `.agents/hooks.json`      | PreToolUse, Stop                                    |

Repo-scope commands find the repo the way each agent documents it: Codex from the git root
(it can start in a subfolder), Copilot with `cwd` relative to the repo root, Cursor from the
project root, Gemini from `$GEMINI_PROJECT_DIR`, Antigravity from the project root.

Existing hooks in those files are kept; earlier Apex entries (including ones that point at a
versioned plugin folder) are replaced, so re-running is safe. Pick one scope per repo, or the
guards run twice.

Usage:
    python install_hooks.py --host all                                 # user scope
    python install_hooks.py --host all --scope project --repo .        # then commit .apex/hooks/ and the configs
    python install_hooks.py --host cursor --scope local --repo .
    python install_hooks.py --host all --uninstall [--scope ...]       # --host all also removes the guard copy
    python install_hooks.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = PLUGIN_ROOT / "hooks"
SCRIPTS = ("pre-tool-guard.mjs", "post-edit-lean-guard.mjs", "stop-ledger-audit.mjs")
HOSTS = ("codex", "copilot", "cursor", "gemini", "antigravity")
SCOPES = ("user", "project", "local")
USER_SCOPE_HOSTS = ("codex", "copilot", "cursor", "gemini")
REPO_FILES = {
    "codex": ".codex/hooks.json",
    "copilot": ".github/hooks/apex.json",
    "cursor": ".cursor/hooks.json",
    "gemini": ".gemini/settings.json",
    "antigravity": ".agents/hooks.json",
}
REPO_HOOKS = ".apex/hooks"
EXCLUDE_MARK = "# apex install_hooks.py (local scope)"


def guard_dir(scope: str, repo: Path, home: Path) -> Path:
    """Where the guards are copied: no plugin version in the path, so configs survive updates."""
    return home / ".apex" / "hooks" if scope == "user" else repo / REPO_HOOKS


def stage_hooks(dest: Path, scope: str) -> Path:
    """Copy the guard scripts and `core/` into `dest`, swapping the old copy out whole."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fresh = dest.parent / f"{dest.name}.new"
    old = dest.parent / f"{dest.name}.old"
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
    note = "commit this folder with the agent configs" if scope == "project" else "do not edit"
    (fresh / "README.md").write_text(
        f"Apex guards copied by scripts/install_hooks.py ({scope} scope): {note}. Re-run the installer after updating Apex.\n",
        encoding="utf-8",
    )
    if dest.exists():
        dest.rename(old)
    fresh.rename(dest)
    if old.exists():
        shutil.rmtree(old)
    return dest


def command(script: str, host: str, scope: str, home: Path) -> str:
    if scope == "user":
        return f'node "{(home / ".apex" / "hooks" / script).as_posix()}" --host {host}'
    rel = f"{REPO_HOOKS}/{script}"
    if host == "codex":
        return f'node "$(git rev-parse --show-toplevel)/{rel}" --host codex'
    if host == "gemini":
        return f'node "$GEMINI_PROJECT_DIR/{rel}" --host gemini'
    return f"node {rel} --host {host}"


def is_apex_entry(entry: Any) -> bool:
    text = json.dumps(entry)
    return any(f"/hooks/{s}" in text for s in SCRIPTS) and "--host" in text


def apex_hooks(host: str, scope: str, home: Path) -> Dict[str, List[Dict[str, Any]]]:
    pre, post, stop = (command(s, host, scope, home) for s in SCRIPTS)
    if host == "codex":
        h = lambda c: {"type": "command", "command": c, "timeout": 10}
        return {
            "PreToolUse": [{"matcher": "^(Bash|apply_patch|Edit|Write)$", "hooks": [h(pre)]}],
            "PostToolUse": [{"matcher": "^(apply_patch|Edit|Write)$", "hooks": [h(post)]}],
            "Stop": [{"hooks": [h(stop)]}],
        }
    if host == "copilot":
        cwd = {} if scope == "user" else {"cwd": "."}
        h = lambda c: {"type": "command", "command": c, **cwd, "timeoutSec": 10}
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
    if scope != "user":
        return repo / REPO_FILES[host]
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


def target(host: str, scope: str, home: Path) -> Callable[[Dict[str, Any], bool], Dict[str, Any]]:
    ours = apex_hooks(host, scope, home)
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


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)


def git_dir(repo: Path) -> Optional[Path]:
    """The repo's .git directory (handles worktrees), or None outside a git repo."""
    try:
        proc = _git(repo, "rev-parse", "--absolute-git-dir")
    except FileNotFoundError:
        return None
    return Path(proc.stdout.strip()) if proc.returncode == 0 and proc.stdout.strip() else None


def is_tracked(repo: Path, rel: str) -> bool:
    return _git(repo, "ls-files", "--error-unmatch", "--", rel).returncode == 0


def is_ignored(repo: Path, rel: str) -> bool:
    return _git(repo, "check-ignore", "-q", "--no-index", "--", rel).returncode == 0


def update_exclude(repo: Path, rels: List[str], remove: bool) -> None:
    """Add or drop Apex's lines in .git/info/exclude, which ignores files without touching .gitignore."""
    gd = git_dir(repo)
    if gd is None:
        return
    path = gd / "info" / "exclude"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    wanted = [f"/{r}" for r in rels]
    if remove:
        managed = {f"/{r}" for r in (*REPO_FILES.values(), f"{REPO_HOOKS}/")}
        lines = [l for l in lines if l not in wanted]
        if not any(l in managed for l in lines):
            lines = [l for l in lines if l != EXCLUDE_MARK]
    else:
        if EXCLUDE_MARK not in lines:
            lines.append(EXCLUDE_MARK)
        lines += [w for w in wanted if w not in lines]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip("\n") + "\n" if lines else "", encoding="utf-8")


def install(repo: Path, host: str, uninstall: bool = False, dry_run: bool = False, scope: str = "user", home: Optional[Path] = None) -> str:
    home = home or Path.home()
    path = config_path(host, scope, repo, home)
    if path is None:
        return f"skipped {host}: no documented user-level hook file; install it per repo with --scope project or --scope local"
    rel = str(path)
    if scope == "local" and not uninstall and is_tracked(repo, REPO_FILES[host]):
        return f"skipped {host}: {REPO_FILES[host]} is committed, so a local-only entry would change a shared file; use --scope user or --scope project"
    if uninstall and not path.exists():
        return f"nothing to remove in {rel}"
    existing: Dict[str, Any] = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8") or "{}")
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{rel}: not valid JSON ({exc}); fix or move it, then re-run")
    result = target(host, scope, home)(existing, uninstall)
    if dry_run:
        return f"--- {rel}\n{json.dumps(result, indent=2)}"
    if uninstall and host == "copilot":
        path.unlink()
        return f"removed {rel}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return f"{'cleaned' if uninstall else 'wrote'} {rel}"


def run(hosts: Tuple[str, ...], scope: str, repo: Path, home: Path, uninstall: bool = False, dry_run: bool = False) -> List[str]:
    lines: List[str] = []
    if scope == "local" and git_dir(repo) is None:
        return [f"--scope local needs a git repo (it lists files in .git/info/exclude); {repo} is not one"]
    if scope == "user" and "antigravity" in hosts and len(hosts) > 1:
        lines.append("skipped antigravity: no documented user-level hook file; install it per repo with --host antigravity --scope project|local --repo <path>")
        hosts = tuple(h for h in hosts if h != "antigravity")
    dest = guard_dir(scope, repo, home)
    if not uninstall and not dry_run:
        lines.append(f"copied guards to {stage_hooks(dest, scope)}")
    results = [install(repo, host, uninstall=uninstall, dry_run=dry_run, scope=scope, home=home) for host in hosts]
    lines += results
    if dry_run:
        return lines
    if scope == "local":
        written = [REPO_FILES[h] for h, r in zip(hosts, results) if r.startswith(("wrote", "removed", "cleaned"))]
        update_exclude(repo, written + ([f"{REPO_HOOKS}/"] if not uninstall or set(hosts) == set(HOSTS) else []), remove=uninstall)
        if written:
            lines.append(f"{'removed' if uninstall else 'listed'} {', '.join(written + ([REPO_HOOKS + '/'] if not uninstall else []))} {'from' if uninstall else 'in'} .git/info/exclude")
    if scope == "project" and not uninstall and is_ignored(repo, f"{REPO_HOOKS}/{SCRIPTS[0]}"):
        lines.append(f"warning: {REPO_HOOKS}/ is git-ignored here, so teammates would get configs pointing at missing files. Add `!{REPO_HOOKS}/` to .gitignore or commit it with `git add -f {REPO_HOOKS}`.")
    full = set(hosts) >= (set(USER_SCOPE_HOSTS) if scope == "user" else set(HOSTS))
    if uninstall and full and dest.exists():
        shutil.rmtree(dest)
        lines.append(f"removed {dest}")
    return lines


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="apex_hooks_") as tmp:
        home, repo = Path(tmp) / "home", Path(tmp) / "repo"
        home.mkdir()
        repo.mkdir()

        # user scope
        user_hook = {"matcher": "write_file", "hooks": [{"name": "fmt", "type": "command", "command": "prettier"}]}
        (home / ".gemini").mkdir()
        (home / ".gemini" / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": {"AfterTool": [user_hook]}}))
        stale = {"type": "command", "command": 'node "/Users/x/.claude/plugins/cache/m/apex/1.4.6/hooks/pre-tool-guard.mjs" --host codex'}
        (home / ".codex").mkdir()
        (home / ".codex" / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [stale]}]}}))
        for _ in range(2):
            out = run(HOSTS, "user", repo, home)
        assert any("skipped antigravity" in line for line in out), "antigravity has no user-level file"
        staged = guard_dir("user", repo, home)
        for rel in (*SCRIPTS, "core/checks.mjs", "core/host.mjs", "core/kube.mjs", "core/surgical.mjs", "core/tamper.mjs", "VERSION"):
            assert (staged / rel).is_file(), f"missing staged {rel}"
        assert not (staged.parent / "hooks.new").exists() and not (staged.parent / "hooks.old").exists()
        assert list(repo.iterdir()) == [], "user scope writes nothing into the repo"
        gem = json.loads((home / ".gemini" / "settings.json").read_text())
        assert gem["theme"] == "dark" and gem["hooks"]["AfterTool"][0] == user_hook and len(gem["hooks"]["AfterTool"]) == 2
        codex_text = (home / ".codex" / "hooks.json").read_text()
        assert len(json.loads(codex_text)["hooks"]["PreToolUse"]) == 1 and "/cache/" not in codex_text, "stale versioned entry replaced"
        for rel in (".codex/hooks.json", ".copilot/hooks/apex.json", ".cursor/hooks.json", ".gemini/settings.json"):
            text = (home / rel).read_text()
            assert staged.as_posix() in text and PLUGIN_ROOT.as_posix() not in text, f"{rel} must point at the stable copy"
        run(HOSTS, "user", repo, home, uninstall=True)
        assert json.loads((home / ".gemini" / "settings.json").read_text())["hooks"] == {"AfterTool": [user_hook]}
        assert not (home / ".copilot" / "hooks" / "apex.json").exists() and not staged.exists()
        assert "nothing to remove" in install(repo, "cursor", uninstall=True, scope="user", home=Path(tmp) / "empty-home")

        # project scope: relative commands that work on any clone
        run(HOSTS, "project", repo, home)
        assert (repo / REPO_HOOKS / "core" / "checks.mjs").is_file() and "commit this folder" in (repo / REPO_HOOKS / "README.md").read_text()
        every = "".join((repo / rel).read_text() for rel in REPO_FILES.values())
        assert tmp not in every and str(home) not in every, "project configs hold no absolute paths"
        codex_cmd = json.loads((repo / ".codex/hooks.json").read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        assert codex_cmd == 'node "$(git rev-parse --show-toplevel)/.apex/hooks/pre-tool-guard.mjs" --host codex', codex_cmd
        assert "$GEMINI_PROJECT_DIR/.apex/hooks/" in (repo / ".gemini/settings.json").read_text()
        copilot = json.loads((repo / ".github/hooks/apex.json").read_text())["hooks"]["preToolUse"][0]
        assert copilot["cwd"] == "." and copilot["command"] == "node .apex/hooks/pre-tool-guard.mjs --host copilot"
        assert json.loads((repo / ".cursor/hooks.json").read_text())["hooks"]["stop"][0]["command"] == "node .apex/hooks/stop-ledger-audit.mjs --host cursor"
        run(HOSTS, "project", repo, home, uninstall=True)
        assert not (repo / REPO_HOOKS).exists() and not (repo / ".github/hooks/apex.json").exists()

        # local scope: repo files hidden through .git/info/exclude, never over a committed config
        if shutil.which("git"):
            local = Path(tmp) / "local"
            local.mkdir()
            _git(local, "init", "-q")
            (local / ".gemini").mkdir()
            (local / ".gemini/settings.json").write_text("{}")
            _git(local, "add", ".gemini/settings.json")
            out = run(HOSTS, "local", local, home)
            assert any(l.startswith("skipped gemini") and "committed" in l for l in out), "a committed config is left alone"
            assert (local / ".gemini/settings.json").read_text() == "{}"
            exclude = (local / ".git/info/exclude").read_text()
            for rel in (".codex/hooks.json", ".github/hooks/apex.json", ".cursor/hooks.json", ".agents/hooks.json", ".apex/hooks/"):
                assert f"/{rel}" in exclude, f"{rel} not excluded"
            assert "/.gemini/settings.json" not in exclude and EXCLUDE_MARK in exclude
            status = _git(local, "status", "--porcelain", "--untracked-files=all").stdout
            assert ".cursor" not in status and ".apex/hooks" not in status and ".codex" not in status, status
            run(HOSTS, "local", local, home)
            assert (local / ".git/info/exclude").read_text().count("/.cursor/hooks.json") == 1, "re-running does not duplicate lines"
            run(HOSTS, "local", local, home, uninstall=True)
            left = (local / ".git/info/exclude").read_text()
            assert "/.cursor/hooks.json" not in left and EXCLUDE_MARK not in left and not (local / REPO_HOOKS).exists()
            assert "needs a git repo" in run(HOSTS, "local", repo, home)[0]
    print("PASS  install_hooks.py self-test (user / project / local scopes, stable guard copy, relative repo commands, .git/info/exclude for local, committed configs untouched, stale versioned entries replaced, clean uninstall)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Register Apex enforcement hooks for non-Claude coding agents")
    parser.add_argument("--host", choices=HOSTS + ("all",), help="Agent to install for, or all")
    parser.add_argument(
        "--scope", choices=SCOPES, default="user",
        help="user: you, every repo (default); project: everyone who clones --repo (commit the files); local: you, --repo only",
    )
    parser.add_argument("--repo", default=".", help="Repository root for --scope project|local (default: current directory)")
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
        tail = {"user": "Re-run after updating Apex to refresh ~/.apex/hooks.",
                "project": "Commit .apex/hooks/ and the agent configs. Re-run and commit again after updating Apex.",
                "local": "Re-run after updating Apex."}[args.scope]
        print(f"{tail} Codex: open /hooks once to review the new hooks. Cursor: reload the window.")


if __name__ == "__main__":
    main()
