#!/usr/bin/env python3
"""
Dapr 1.15-1.18 -> 1.19+ Upgrade Readiness Scanner (v3.4)
Scans polyglot repositories (Python, .NET, Java, TypeScript, Go, Kubernetes, Helm, Compose)
for Dapr 1.19 breaking changes, SDK package renames, deprecated flags, and cluster upgrade hazards,
and emits a step-by-step zero-downtime upgrade & rollback runbook.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "bin", "obj", "dist", "build", "target"}
SCAN_EXTENSIONS = {
    ".py",
    ".cs",
    ".csproj",
    ".java",
    ".xml",
    ".gradle",
    ".kts",
    ".ts",
    ".js",
    ".go",
    ".mod",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
    ".json",
    ".env",
}


@dataclass
class UpgradeFinding:
    code: str
    severity: str  # ACTION_REQUIRED | RECOMMENDED | ADVISORY
    location: str
    summary: str
    fix: str


RETIRED_PY_PKGS = (
    ("dapr-ext-workflow", "dapr[workflow]>=1.19.0"),
    ("dapr-ext-fastapi", "dapr[fastapi]>=1.19.0"),
    ("dapr-ext-grpc", "dapr[grpc]>=1.19.0"),
    ("dapr-ext-langgraph", "dapr[langgraph]>=1.19.0"),
    ("dapr-ext-strands", "dapr[strands]>=1.19.0"),
    ("flask-dapr", "dapr[flask]>=1.19.0"),
)


class DaprUpgradeScanner:
    def __init__(self) -> None:
        self.findings: List[UpgradeFinding] = []

    def add(self, code: str, severity: str, location: str, summary: str, fix: str) -> None:
        self.findings.append(UpgradeFinding(code, severity, location, summary, fix))

    def scan_paths(self, paths: Iterable[Path]) -> List[UpgradeFinding]:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in SCAN_EXTENSIONS or item.name in {"Dockerfile", "Makefile"}:
                            files.append(item)
        for f in files:
            if f.name == "check_upgrade_readiness.py":
                continue
            self._scan_file(f)
        return self.findings

    def _scan_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        name_low = filepath.name.lower()
        suffix = filepath.suffix.lower()
        lines = text.splitlines()

        # 1. Python packaging (`pyproject.toml` / `requirements*.txt`)
        if name_low == "pyproject.toml" or (name_low.startswith("requirements") and suffix == ".txt"):
            for idx, raw in enumerate(lines, start=1):
                clean = raw.split("#", 1)[0]
                for pkg, extra in RETIRED_PY_PKGS:
                    if re.search(rf"\b{re.escape(pkg)}\b", clean):
                        self.add(
                            "UPG-PY-001",
                            "ACTION_REQUIRED",
                            f"{filepath}:{idx}",
                            f"Standalone `{pkg}` package retired in Dapr 1.19",
                            f"Uninstall `{pkg}`, replace with `\"{extra}\"`, and run `pip install --force-reinstall --no-deps dapr` so shared `dapr/ext/*` files stay intact.",
                        )

        # 2. Python source breaking changes & deprecations
        if suffix == ".py":
            for idx, raw in enumerate(lines, start=1):
                clean = raw.split("#", 1)[0]
                if re.search(r"\b(?:from|import)\s+flask_dapr\b", clean):
                    self.add("UPG-PY-002", "RECOMMENDED", f"{filepath}:{idx}", "`flask_dapr` import shim deprecated in 1.19 (removed in 1.22)", "Import from `dapr.ext.flask` instead.")
                if "reuse_id_policy" in clean:
                    self.add("UPG-PY-002", "RECOMMENDED", f"{filepath}:{idx}", "`reuse_id_policy` on `schedule_new_workflow` is a deprecated no-op in 1.19", "Remove `reuse_id_policy=...` (completed IDs are reusable by default).")
                if re.search(r"\bwait_for_workflow_(?:start|completion)\s*\(", clean) and "timeout_in_seconds" not in clean:
                    self.add(
                        "UPG-PY-002",
                        "RECOMMENDED",
                        f"{filepath}:{idx}",
                        "`wait_for_workflow_start`/`completion` without explicit `timeout_in_seconds`",
                        "In Dapr 1.19 Python SDK, `DAPR_API_TIMEOUT_SECONDS` no longer bounds workflow waits; pass `timeout_in_seconds=...` explicitly.",
                    )

        # 3. Java / Maven / Gradle Spring Boot 4 artifact rename in 1.19
        if name_low == "pom.xml" or suffix in {".gradle", ".kts", ".java"}:
            for idx, raw in enumerate(lines, start=1):
                for old_art, new_art in (
                    ("dapr-spring-boot-4-starter-test", "dapr-spring-boot-starter-test"),
                    ("dapr-spring-boot-4-starter", "dapr-spring-boot-starter"),
                    ("dapr-spring-boot-4-autoconfigure", "dapr-spring-boot-autoconfigure"),
                    ("dapr-spring-6-data", "dapr-spring-data"),
                    ("io.dapr.spring6.data", "io.dapr.spring.data"),
                ):
                    if old_art in raw:
                        self.add(
                            "UPG-JAVA-001",
                            "ACTION_REQUIRED",
                            f"{filepath}:{idx}",
                            f"Removed Dapr 1.19 Java artifact/package `{old_art}`",
                            f"Rename `{old_art}` to `{new_art}` (and ensure Spring Boot 4.0+ when upgrading to Dapr Java SDK 1.19).",
                        )

        # 4. .NET `.csproj` target framework & SDK version checks
        if suffix == ".csproj":
            for idx, raw in enumerate(lines, start=1):
                m_ver = re.search(r'Include="Dapr\.[^"]+"\s+Version="1\.(1[0-8])\.', raw)
                if m_ver:
                    self.add("UPG-NET-001", "RECOMMENDED", f"{filepath}:{idx}", f"Dapr .NET SDK pinned to `1.{m_ver.group(1)}.x`", "Upgrade `Dapr.*` NuGet packages to `1.19.1+` alongside runtime upgrade.")
                if re.search(r"<TargetFramework>net[89]\.0</TargetFramework>", raw):
                    self.add("UPG-NET-002", "ADVISORY", f"{filepath}:{idx}", "Project targets `net8.0` / `net9.0` (supported in Dapr 1.19, dropped in Dapr 1.20)", "Plan upgrade to `net10.0` before adopting Dapr 1.20.")

        # 4b. JavaScript/TypeScript `package.json` `@dapr/durabletask-js` removal in `@dapr/dapr` 3.19
        if name_low == "package.json":
            for idx, raw in enumerate(lines, start=1):
                if "@dapr/durabletask-js" in raw:
                    self.add(
                        "UPG-JS-001",
                        "ACTION_REQUIRED",
                        f"{filepath}:{idx}",
                        "`@dapr/durabletask-js` dependency removed in `@dapr/dapr` 3.19+",
                        "Remove `@dapr/durabletask-js` and upgrade `@dapr/dapr` to `>=3.19.0` (which ships a built-in native workflow engine).",
                    )

        # 5. Cross-file runtime/endpoint/YAML upgrade checks (ignoring commented lines)
        for idx, raw in enumerate(lines, start=1):
            if suffix in {".yaml", ".yml", ".toml", ".env", ".txt", ".py"} or filepath.name in {"Dockerfile", "Makefile"}:
                clean_line = raw.split("#", 1)[0]
            elif suffix in {".cs", ".java", ".ts", ".js", ".go", ".gradle", ".kts"}:
                clean_line = re.sub(r"(?<!:)//.*", "", raw)
            else:
                clean_line = raw
            if not clean_line.strip():
                continue

            if re.search(r"DAPR_GRPC_ENDPOINT\s*[:=]\s*[\"']?https?://", clean_line):
                self.add("UPG-CFG-001", "RECOMMENDED", f"{filepath}:{idx}", "`DAPR_GRPC_ENDPOINT` uses legacy `http://` or `https://` scheme", "Use `host:port?tls=true` or `host:port?tls=false` in Dapr 1.19+.")
            if re.search(r"unix://[A-Za-z0-9_.-]", clean_line):
                self.add("UPG-CFG-001", "ACTION_REQUIRED", f"{filepath}:{idx}", "Relative `unix://` socket URI with authority fails fast in Dapr 1.19 (`ValueError`)", "Use an absolute path with 3 slashes, e.g. `unix:///tmp/dapr.sock`.")
            if "/v1.0-alpha1/jobs" in clean_line:
                self.add("UPG-JOBS-001", "RECOMMENDED", f"{filepath}:{idx}", "Alpha `/v1.0-alpha1/jobs` endpoint used", "Switch to stable `/v1.0/jobs/{name}` (GA in Dapr 1.18+).")
            if re.search(r"CRON_TZ=\S+\s+@every\b", clean_line):
                self.add("UPG-JOBS-001", "ACTION_REQUIRED", f"{filepath}:{idx}", "`CRON_TZ=` combined with `@every` schedule is rejected in Dapr 1.18.3+/1.19", "Remove `CRON_TZ=...` prefix from `@every` interval schedules.")
            if re.search(r"(?:ghcr\.io/dapr|daprio)/(?:daprd|dapr|operator|placement|sentry|scheduler):1\.(1[0-8])\.", clean_line):
                self.add("UPG-K8S-001", "RECOMMENDED", f"{filepath}:{idx}", "Container image pinned to pre-1.19 `daprio/*` or `ghcr.io/dapr/*` tag", "Update image tag to `1.19.1` (or matching 1.19.x release).")
            if suffix in {".yaml", ".yml"}:
                if "dapr.io/http-max-request-size" in clean_line:
                    self.add("UPG-K8S-001", "RECOMMENDED", f"{filepath}:{idx}", "Deprecated `dapr.io/http-max-request-size` annotation", "Migrate to `dapr.io/max-body-size: \"<N>Mi\"`.")
                if "activityDispatchMode" in clean_line:
                    self.add("UPG-K8S-001", "ACTION_REQUIRED", f"{filepath}:{idx}", "Obsolete `activityDispatchMode` in `Configuration`", "Use `spec.workflow.dispatchMode` or `activityConcurrencyLimits[].dispatchMode`.")


CLUSTER_RUNBOOK = """## Zero-Downtime Dapr 1.19 Kubernetes Upgrade & Rollback Runbook

1. **Apply Updated CRDs BEFORE `helm upgrade`** (`helm upgrade` skips CRDs; `MCPServer` and `WorkflowAccessPolicy` arrived in Dapr `1.18+` and expanded in `1.19`, so omitting this strips `1.19` schema additions such as `Configuration` workflow latency buckets and updated `WorkflowAccessPolicy.requires` / `MCPServer` fields):
   ```bash
   kubectl apply -f https://raw.githubusercontent.com/dapr/dapr/v1.19.0/charts/dapr/crds/configuration.yaml
   kubectl apply -f https://raw.githubusercontent.com/dapr/dapr/v1.19.0/charts/dapr/crds/workflowaccesspolicy.yaml
   kubectl apply -f https://raw.githubusercontent.com/dapr/dapr/v1.19.0/charts/dapr/crds/mcpservers.yaml
   ```
2. **Upgrade Control Plane (Pin `etcdCompactionRetention="10000"` if using `--reuse-values`)**:
   ```bash
   helm repo update
   helm upgrade dapr dapr/dapr --version 1.19.1 --namespace dapr-system \\
     --set global.ha.enabled=true \\
     --set dapr_scheduler.etcdCompactionRetention="10000" \\
     --set dapr_rbac.secretReader.enabled=false --wait
   dapr status -k
   ```
3. **Verify `dapr.io/config` Annotations Before Rolling Sidecars (`#10890`)**:
   - Dapr 1.18.9+ / 1.19 `dapr-operator` rejects `GetConfiguration` (`PermissionDenied`) if a pod lacks matching `dapr.io/config`.
4. **Rolling Restart Workload Deployments**:
   ```bash
   kubectl rollout restart deployment -n <workload-namespace>
   ```
5. **Safe Rollback Floor (`>= 1.17.7` or `1.18.x` ONLY)**:
   - Never roll back directly from `1.18`/`1.19` to `<= 1.17.6` (`dapr-sentry` crash-loops on `ed25519.PrivateKey` in `dapr-trust-bundle`). If `global.scheduler.placement.enabled=true` was enabled, set it `false` and wait for `dapr-placement-server` before downgrading to `1.18.x`.
"""


def format_report(findings: List[UpgradeFinding], targets: List[str]) -> str:
    req = [f for f in findings if f.severity == "ACTION_REQUIRED"]
    rec = [f for f in findings if f.severity == "RECOMMENDED"]
    adv = [f for f in findings if f.severity == "ADVISORY"]
    lines = [
        "# Dapr 1.19+ Upgrade Readiness Report",
        "",
        f"Target: {', '.join(targets)}",
        f"Summary: {len(req)} action-required, {len(rec)} recommended, {len(adv)} advisory",
        "",
    ]
    for title, bucket in (("Action Required Before 1.19 Upgrade", req), ("Recommended Updates", rec), ("Forward-Compatibility Advisories", adv)):
        if not bucket:
            continue
        lines.append(f"## {title}")
        for f in bucket:
            lines.append(f"- [{f.code}] `{f.location}` - {f.summary}")
            lines.append(f"  Fix: {f.fix}")
        lines.append("")
    lines.append(CLUSTER_RUNBOOK)
    return "\n".join(lines)


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "requirements.txt").write_text("dapr==1.17.3\ndapr-ext-workflow==1.17.3\nflask-dapr==1.17.0\n", encoding="utf-8")
        (root / "app.py").write_text(
            "import flask_dapr\nclient.schedule_new_workflow(wf, reuse_id_policy='Ignore')\nclient.wait_for_workflow_completion('id1')\n",
            encoding="utf-8",
        )
        (root / "pom.xml").write_text("<artifactId>dapr-spring-boot-4-starter-test</artifactId>\n", encoding="utf-8")
        (root / "package.json").write_text('{"dependencies": {"@dapr/durabletask-js": "^0.2.0"}}\n', encoding="utf-8")
        (root / "Svc.csproj").write_text('<Project><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup><ItemGroup><PackageReference Include="Dapr.Client" Version="1.17.0" /></ItemGroup></Project>\n', encoding="utf-8")
        (root / "deploy.yaml").write_text(
            "env: DAPR_GRPC_ENDPOINT=https://dapr.internal:443\nsock: unix://dapr.sock\nsched: CRON_TZ=UTC @every 5m\nimage: daprio/daprd:1.17.3\n",
            encoding="utf-8",
        )

        scanner = DaprUpgradeScanner()
        findings = scanner.scan_paths([root])
        codes = {f.code for f in findings}
        for expected in ("UPG-PY-001", "UPG-PY-002", "UPG-JAVA-001", "UPG-JS-001", "UPG-NET-001", "UPG-NET-002", "UPG-CFG-001", "UPG-JOBS-001", "UPG-K8S-001"):
            assert expected in codes, f"Missing {expected} in {codes}"

    print("PASS  check_upgrade_readiness.py self-test (Python, Java, .NET, Jobs, gRPC endpoint & K8s 1.19 upgrade checks succeeded)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan a Dapr codebase for Dapr 1.19+ upgrade readiness and breaking changes.")
    parser.add_argument("paths", nargs="*", default=["."], help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    scanner = DaprUpgradeScanner()
    findings = scanner.scan_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"findings": [asdict(f) for f in findings]}, indent=2))
    else:
        print(format_report(findings, args.paths))
    return 1 if any(f.severity == "ACTION_REQUIRED" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
