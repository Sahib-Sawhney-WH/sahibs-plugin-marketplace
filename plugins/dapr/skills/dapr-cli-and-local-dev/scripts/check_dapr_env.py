#!/usr/bin/env python3
"""
Cross-platform Dapr Environment & Prerequisite Diagnostic Tool.
Works on Windows, macOS, and Linux with Python 3.9+ (stdlib only).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


def run_cmd(cmd: List[str], timeout: int = 8) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"{cmd[0]} not found on PATH"
    except subprocess.TimeoutExpired:
        return 124, "", f"{' '.join(cmd)} timed out after {timeout}s"
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def check_port_listening(host: str, port: int, timeout: float = 0.4) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def check_dapr_cli() -> Dict[str, Any]:
    dapr_bin = shutil.which("dapr")
    if not dapr_bin:
        return {"installed": False, "path": None, "cli_version": None, "runtime_version": None}

    rc, out, err = run_cmd(["dapr", "--version"])
    cli_ver = None
    rt_ver = None
    for line in (out + "\n" + err).splitlines():
        lower = line.lower()
        if "cli version" in lower:
            cli_ver = line.split(":", 1)[-1].strip()
        elif "runtime version" in lower:
            rt_ver = line.split(":", 1)[-1].strip()

    dapr_home = Path.home() / ".dapr"
    bin_dir = dapr_home / "bin"
    exe_suffix = ".exe" if os.name == "nt" else ""
    binaries = {
        name: (bin_dir / f"{name}{exe_suffix}").exists()
        for name in ("daprd", "placement", "scheduler", "dashboard")
    }
    return {
        "installed": rc == 0,
        "path": dapr_bin,
        "cli_version": cli_ver,
        "runtime_version": rt_ver,
        "dapr_home_exists": dapr_home.exists(),
        "binaries": binaries,
    }


def check_containers() -> Dict[str, Any]:
    for runtime in ("docker", "podman"):
        if not shutil.which(runtime):
            continue
        rc, out, _ = run_cmd([runtime, "ps", "--format", "{{.Names}}"])
        if rc == 0:
            names = [n.strip() for n in out.splitlines() if n.strip()]
            dapr_containers = [n for n in names if n.startswith("dapr_")]
            return {
                "runtime": runtime,
                "daemon_running": True,
                "dapr_containers": dapr_containers,
            }
    return {"runtime": None, "daemon_running": False, "dapr_containers": []}


def check_languages() -> Dict[str, Any]:
    langs: Dict[str, Any] = {}
    langs["python"] = platform.python_version()
    for tool, args in (
        ("uv", ["uv", "--version"]),
        ("dotnet", ["dotnet", "--version"]),
        ("node", ["node", "--version"]),
        ("go", ["go", "version"]),
        ("java", ["java", "-version"]),
        ("kubectl", ["kubectl", "version", "--client"]),
        ("helm", ["helm", "version", "--short"]),
    ):
        if shutil.which(tool):
            rc, out, err = run_cmd(args)
            first_line = (out or err).splitlines()[0] if (out or err) else "installed"
            langs[tool] = first_line if rc == 0 else f"error ({first_line})"
        else:
            langs[tool] = None
    return langs


def check_llm_keys() -> List[str]:
    present = []
    for var in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "AZURE_OPENAI_API_KEY",
        "AWS_REGION",
        "OLLAMA_ENDPOINT",
    ):
        if os.environ.get(var):
            present.append(var)
    if check_port_listening("127.0.0.1", 11434):
        present.append("ollama_local_11434")
    return present


def main() -> int:
    parser = argparse.ArgumentParser(description="Check local Dapr environment & prerequisites.")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--k8s", action="store_true", help="Also run `dapr status -k`")
    args = parser.parse_args()

    report: Dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "dapr": check_dapr_cli(),
        "containers": check_containers(),
        "ports_in_use": {
            "redis_6379": check_port_listening("127.0.0.1", 6379),
            "zipkin_9411": check_port_listening("127.0.0.1", 9411),
            "dapr_http_3500": check_port_listening("127.0.0.1", 3500),
            "dapr_grpc_50001": check_port_listening("127.0.0.1", 50001),
        },
        "toolchains": check_languages(),
        "llm_providers_detected": check_llm_keys(),
    }

    if report["dapr"]["installed"]:
        rc, out, _ = run_cmd(["dapr", "list", "-o", "json"])
        if rc == 0 and out:
            try:
                report["running_instances"] = json.loads(out)
            except json.JSONDecodeError:
                report["running_instances"] = out

    if args.k8s and report["dapr"]["installed"]:
        rc, out, err = run_cmd(["dapr", "status", "-k"], timeout=12)
        report["kubernetes_dapr_status"] = out if rc == 0 else f"Unavailable: {err or out}"

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    print("=== Dapr Environment Diagnostic ===")
    print(f"OS: {report['os']}")
    d = report["dapr"]
    if d["installed"]:
        print(f"[OK] Dapr CLI: {d['cli_version']} | Runtime: {d['runtime_version']} ({d['path']})")
        missing_bins = [k for k, v in d["binaries"].items() if not v]
        if missing_bins:
            print(f"[WARN] Uninitialized binaries in ~/.dapr/bin: {', '.join(missing_bins)} -> Run `dapr init` or `dapr init --slim`")
        else:
            print("[OK] Local Dapr binaries present (daprd, placement, scheduler, dashboard)")
    else:
        print("[MISSING] Dapr CLI not found on PATH -> See references/installation-and-slim-mode.md")

    c = report["containers"]
    if c["daemon_running"]:
        print(f"[OK] Container runtime: {c['runtime']} | Dapr containers: {', '.join(c['dapr_containers']) or 'none running'}")
    else:
        print("[INFO] No running Docker/Podman daemon detected (use Docker/Podman for `dapr init`, or `dapr init --slim` without containers)")

    print("\nToolchains:")
    for name, val in report["toolchains"].items():
        status = val if val else "not installed"
        print(f"  - {name}: {status}")

    print(f"\nLLM Providers/Keys Set (names only): {', '.join(report['llm_providers_detected']) or 'none detected'}")
    if "kubernetes_dapr_status" in report:
        print(f"\nKubernetes Dapr Status:\n{report['kubernetes_dapr_status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
