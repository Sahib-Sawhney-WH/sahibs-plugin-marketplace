#!/usr/bin/env python3
"""
Dataverse Local Environment & Toolchain Readiness Checker (`check-dataverse-env.py`)
====================================================================================
Checks Python version, `PowerPlatform-Dataverse-Client` / `azure-identity` / `mcp` packages,
Power Platform CLI (`pac`), Azure CLI (`az`), .NET SDK (`dotnet`), and Node.js (`node`) for PCF.
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
from typing import Any, Dict


def _pkg_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _cmd_version(cmd: list[str]) -> str | None:
    if not shutil.which(cmd[0]):
        return None
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6, check=False)
        if proc.returncode != 0:
            return None
        out = (proc.stdout or proc.stderr or "").strip().splitlines()
        return out[0].strip() if out else "installed"
    except Exception:  # noqa: BLE001
        return None


def collect_status() -> Dict[str, Any]:
    dv_url = os.environ.get("DATAVERSE_URL", "").strip()
    return {
        "python": sys.version.split()[0],
        "packages": {
            "PowerPlatform-Dataverse-Client": _pkg_version("PowerPlatform-Dataverse-Client"),
            "azure-identity": _pkg_version("azure-identity"),
            "mcp": _pkg_version("mcp"),
            "requests": _pkg_version("requests"),
        },
        "cli_tools": {
            "pac": _cmd_version(["pac", "help"]),
            "az": _cmd_version(["az", "--version"]),
            "dotnet": _cmd_version(["dotnet", "--version"]),
            "node": _cmd_version(["node", "--version"]),
        },
        "environment": {
            "DATAVERSE_URL_configured": bool(dv_url),
            "DATAVERSE_AUTH_METHOD": os.environ.get("DATAVERSE_AUTH_METHOD", "default"),
            "DATAVERSE_READ_ONLY": os.environ.get("DATAVERSE_READ_ONLY", "false"),
        },
    }


def main() -> None:
    as_json = "--json" in sys.argv
    status = collect_status()
    if as_json:
        print(json.dumps(status, indent=2))
        return

    print("# Microsoft Dataverse Toolchain & Environment Status\n")
    print(f"- Python: `{status['python']}`")
    for pkg, ver in status["packages"].items():
        print(f"- Package `{pkg}`: `{ver or 'NOT INSTALLED'}`")
    for tool, ver in status["cli_tools"].items():
        print(f"- CLI `{tool}`: `{ver or 'not found on PATH'}`")
    print(f"- `DATAVERSE_URL` set: `{status['environment']['DATAVERSE_URL_configured']}`")
    print(f"- `DATAVERSE_AUTH_METHOD`: `{status['environment']['DATAVERSE_AUTH_METHOD']}`")
    print(f"- `DATAVERSE_READ_ONLY`: `{status['environment']['DATAVERSE_READ_ONLY']}`")


if __name__ == "__main__":
    main()
