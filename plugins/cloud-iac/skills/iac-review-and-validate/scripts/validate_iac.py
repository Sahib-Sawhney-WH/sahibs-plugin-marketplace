#!/usr/bin/env python3
"""
Cloud IaC Zero-Trust Security & Private Networking Validator (v1.0)
Zero-dependency static analyzer for Azure Bicep (`.bicep`, `.bicepparam`) and OpenTofu/Terraform (`.tf`).

Enforces:
  - IAC-SEC-001:  Sensitive Bicep `param` missing `@secure()` or hardcoded password/key literal
  - IAC-SEC-002:  Wildcard IAM (`Action = "*"` + `Resource = "*"`) or workload `Owner` role (`8e3af657-a8ff-443c-a75c-2fe8c4bcb635`)
  - IAC-SEC-003:  World-open (`0.0.0.0/0` or `*`) ingress on SSH/RDP/DB ports (`22`, `3389`, `5432`, `3306`, `6379`, `1433`)
  - IAC-NET-001:  Azure Private Endpoint (`Microsoft.Network/privateEndpoints` / `azurerm_private_endpoint`) missing `privateDnsZoneGroups` / `private_dns_zone_group`
  - IAC-NET-002:  PaaS data/secret store explicitly enabling public access (`publicNetworkAccess: 'Enabled'` / `publicly_accessible = true`)
  - IAC-OIDC-001: GitHub Actions OIDC trust condition matching wildcard `repo:<org>/*`
  - IAC-TF-001:   `terraform {}` block omitting `required_version` or resource invoking `provisioner "local-exec"`
  - IAC-DATA-001: Stateful DB / Key Vault explicitly disabling purge or deletion protection
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List

SKIP_DIRS = {".git", ".terraform", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
IAC_EXTS = {".bicep", ".bicepparam", ".tf"}
ADMIN_DB_PORTS = {"22", "3389", "5432", "3306", "6379", "1433"}
SENSITIVE_PARAM_RE = re.compile(
    r"^\s*param\s+([A-Za-z0-9_]*(?:Password|Secret|ApiKey|Token|ConnectionString|PrivateKey)[A-Za-z0-9_]*)\s+string\b",
    re.I,
)
AZURE_OWNER_GUID = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"


@dataclass
class IacFinding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


class CloudIacValidator:
    def __init__(self) -> None:
        self.findings: List[IacFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(IacFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in IAC_EXTS:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        # Directory-scoped Private DNS check across sibling files in same module folder
        by_dir: dict[Path, List[Path]] = {}
        for f in files:
            by_dir.setdefault(f.parent, []).append(f)

        for folder, folder_files in by_dir.items():
            combined = "\n".join(self._safe_read(x) for x in folder_files)
            for f in folder_files:
                self._validate_file(f, self._safe_read(f), combined)

        return not any(x.severity == "CRITICAL" for x in self.findings)

    @staticmethod
    def _safe_read(p: Path) -> str:
        try:
            return p.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return ""

    def _validate_file(self, filepath: Path, text: str, module_combined: str) -> None:
        ext = filepath.suffix.lower()
        lines = text.splitlines()

        if ext == ".bicep":
            self._check_bicep(filepath, lines, text, module_combined)
        elif ext == ".tf":
            self._check_terraform(filepath, lines, text, module_combined)

        # Shared OIDC wildcard check (IAC-OIDC-001)
        for idx, raw in enumerate(lines, start=1):
            clean = raw.split("//", 1)[0].split("#", 1)[0]
            if re.search(r"repo:[A-Za-z0-9_.-]+/\*(?:[\"'\s]|$)", clean):
                self.add(
                    "IAC-OIDC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "GitHub Actions OIDC subject matches wildcard `repo:<org>/*`",
                    "Allows any repository or workflow across the entire GitHub org to assume this cloud role.",
                    "Restrict `sub` to `repo:<org>/<repo>:environment:<env>` or `repo:<org>/<repo>:ref:refs/heads/main`.",
                )

    def _check_bicep(self, filepath: Path, lines: List[str], text: str, module_combined: str) -> None:
        for idx, raw in enumerate(lines, start=1):
            clean = raw.split("//", 1)[0]
            m_param = SENSITIVE_PARAM_RE.match(clean)
            if m_param:
                prev_window = "\n".join(lines[max(0, idx - 4) : idx - 1])
                if "@secure()" not in prev_window:
                    self.add(
                        "IAC-SEC-001",
                        "CRITICAL",
                        f"{filepath}:{idx}",
                        f"Sensitive Bicep parameter `{m_param.group(1)}` omits `@secure()` decorator",
                        "Unsecured Bicep string parameters are logged in plaintext inside ARM deployment history.",
                        f"Add `@secure()` immediately above `param {m_param.group(1)} string`.",
                    )
                if "=" in clean and "''" not in clean:
                    self.add(
                        "IAC-SEC-001",
                        "CRITICAL",
                        f"{filepath}:{idx}",
                        f"Sensitive Bicep parameter `{m_param.group(1)}` declares a default value",
                        "Default values on secret parameters risk committing credentials into source control.",
                        "Remove the default value and pass secrets at deploy time or via Key Vault references.",
                    )

            if AZURE_OWNER_GUID in clean.lower():
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Azure `Owner` role (`8e3af657-...`) assigned in Bicep",
                    "Grants full RBAC privilege escalation; workloads should receive scoped data/control roles only.",
                    "Assign a least-privilege built-in role (e.g., `Key Vault Secrets User`, `Storage Blob Data Contributor`).",
                )

            if re.search(r"publicNetworkAccess\s*:\s*'Enabled'", clean, re.I):
                self.add(
                    "IAC-NET-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`publicNetworkAccess: 'Enabled'` explicitly set on Azure resource",
                    "Exposes PaaS control/data planes to public internet endpoints instead of Private Link.",
                    "Set `publicNetworkAccess: 'Disabled'` in production and attach a Private Endpoint + Private DNS Zone.",
                )

            if re.search(r"enablePurgeProtection\s*:\s*false", clean, re.I):
                self.add(
                    "IAC-DATA-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`enablePurgeProtection: false` on Azure Key Vault",
                    "Allows immediate permanent destruction of encryption keys and secrets.",
                    "Set `enablePurgeProtection: true` on production Key Vaults.",
                )

        if "Microsoft.Network/privateEndpoints" in text and "privateDnsZoneGroups" not in module_combined:
            self.add(
                "IAC-NET-001",
                "CRITICAL",
                f"{filepath}:1",
                "Azure `Microsoft.Network/privateEndpoints` declared without `privateDnsZoneGroups` in module",
                "Without `privateDnsZoneGroups`, VNet workloads resolve the public FQDN to a blocked public IP and fail to connect.",
                "Add a `Microsoft.Network/privateEndpoints/privateDnsZoneGroups` child resource linked to the `privatelink.*` zone.",
            )

        self._check_world_open_ports_bicep(filepath, text)

    def _check_world_open_ports_bicep(self, filepath: Path, text: str) -> None:
        if "securityRules" not in text and "Microsoft.Network/networkSecurityGroups" not in text:
            return
        if re.search(r"sourceAddressPrefix\s*:\s*'(?:\*|0\.0\.0\.0/0|Internet)'", text, re.I):
            for port in ADMIN_DB_PORTS:
                if re.search(rf"destinationPortRange\s*:\s*'{port}'", text) or re.search(r"destinationPortRange\s*:\s*'\*'", text):
                    self.add(
                        "IAC-SEC-003",
                        "CRITICAL",
                        f"{filepath}:1",
                        f"NSG security rule exposes port `{port}` (or `*`) to `0.0.0.0/0` / `*`",
                        "Exposes administrative or database ports directly to internet brute-force and exploit traffic.",
                        "Restrict `sourceAddressPrefix` to private VNet CIDRs or use Azure Bastion.",
                    )
                    break

    def _check_terraform(self, filepath: Path, lines: List[str], text: str, module_combined: str) -> None:
        if re.search(r"\bterraform\s*\{", text) and "required_version" not in module_combined:
            self.add(
                "IAC-TF-001",
                "WARNING",
                f"{filepath}:1",
                "`terraform {}` block omits `required_version` constraint",
                "Unpinned CLI versions risk state format drift across developer laptops and CI runners.",
                "Add `required_version = \">= 1.8.0\"` inside `terraform {}`.",
            )

        for idx, raw in enumerate(lines, start=1):
            clean = raw.split("#", 1)[0].split("//", 1)[0]
            if re.search(r'provisioner\s+"local-exec"', clean):
                self.add(
                    "IAC-TF-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`provisioner \"local-exec\"` used in Terraform/OpenTofu",
                    "Imperative shell provisioners are non-idempotent, invisible to `plan`, and depend on runner binaries.",
                    "Replace `local-exec` with declarative provider resources or CI workflow steps.",
                )
            if re.search(r"\b(?:password|master_password|api_key|secret_key)\s*=\s*\"(?!\$\{)[^\"]+\"", clean, re.I):
                self.add(
                    "IAC-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Hardcoded secret literal assigned in `.tf` configuration",
                    "Commits plaintext credentials to Git and persists them in Terraform state.",
                    "Use `sensitive = true` / `ephemeral = true` variables or `manage_master_user_password = true`.",
                )
            if re.search(r"publicly_accessible\s*=\s*true", clean):
                self.add(
                    "IAC-NET-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`publicly_accessible = true` enabled on database resource",
                    "Assigns a public IP to a managed database instance.",
                    "Set `publicly_accessible = false` and place the instance in private subnets.",
                )
            if re.search(r"deletion_protection\s*=\s*false", clean):
                self.add(
                    "IAC-DATA-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`deletion_protection = false` on stateful resource",
                    "Allows accidental `destroy` of production data.",
                    "Set `deletion_protection = true` in production.",
                )

        # Wildcard IAM check (IAC-SEC-002)
        if re.search(r'(?:actions|Action)\s*[:=]\s*\[?\s*"\*"', text) and re.search(r'(?:resources|Resource)\s*[:=]\s*\[?\s*"\*"', text):
            self.add(
                "IAC-SEC-002",
                "CRITICAL",
                f"{filepath}:1",
                "Wildcard IAM policy grants `Action = \"*\"` on `Resource = \"*\"`",
                "Grants unrestricted administrative privileges across all cloud services.",
                "Scope IAM actions and resource ARNs to explicit least-privilege permissions.",
            )

        if 'resource "azurerm_private_endpoint"' in text and "private_dns_zone_group" not in module_combined:
            self.add(
                "IAC-NET-001",
                "CRITICAL",
                f"{filepath}:1",
                "`azurerm_private_endpoint` declared without `private_dns_zone_group` block",
                "Private Endpoint FQDNs will resolve to public IPs instead of private VNet IPs.",
                "Add a `private_dns_zone_group` block inside `azurerm_private_endpoint`.",
            )

        # World-open security group check (IAC-SEC-003)
        if "0.0.0.0/0" in text and any(tok in text for tok in ("aws_security_group", "aws_vpc_security_group_ingress_rule", "google_compute_firewall")):
            for port in ADMIN_DB_PORTS:
                if re.search(rf"\b(?:from_port|to_port|ports)\b[^\n]*\b{port}\b", text):
                    self.add(
                        "IAC-SEC-003",
                        "CRITICAL",
                        f"{filepath}:1",
                        f"Firewall / Security Group rule exposes port `{port}` to `0.0.0.0/0`",
                        "Exposes SSH/RDP/database port to the public internet.",
                        "Restrict `cidr_blocks` to private VPC CIDRs or use AWS SSM Session Manager / GCP IAP.",
                    )
                    break


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        good_dir = root / "good"
        good_dir.mkdir()
        (good_dir / "main.bicep").write_text(
            """
@secure()
param dbPassword string
resource pe 'Microsoft.Network/privateEndpoints@2023-11-01' = { name: 'pe' }
resource dns 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2023-11-01' = { parent: pe, name: 'default' }
""",
            encoding="utf-8",
        )
        v_good = CloudIacValidator()
        assert v_good.validate_paths([good_dir]) and v_good.findings == [], f"Unexpected: {v_good.findings}"

        bad_dir = root / "bad"
        bad_dir.mkdir()
        (bad_dir / "bad.bicep").write_text(
            """
param sqlAdminPassword string = 'SuperSecret123!'
resource ra 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid('x')
  properties: { roleDefinitionId: '8e3af657-a8ff-443c-a75c-2fe8c4bcb635' }
}
resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'kv'
  properties: { publicNetworkAccess: 'Enabled', enablePurgeProtection: false }
}
resource pe 'Microsoft.Network/privateEndpoints@2023-11-01' = { name: 'orphan-pe' }
""",
            encoding="utf-8",
        )
        (bad_dir / "bad.tf").write_text(
            """
terraform {}
resource "aws_db_instance" "db" {
  password = "hardcoded-password"
  publicly_accessible = true
  deletion_protection = false
  provisioner "local-exec" { command = "echo hi" }
}
resource "aws_security_group" "sg" {
  ingress {
    from_port = 22
    to_port = 22
    cidr_blocks = ["0.0.0.0/0"]
  }
}
data "aws_iam_policy_document" "bad" {
  statement {
    actions = ["*"]
    resources = ["*"]
    condition {
      test = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = ["repo:my-org/*"]
    }
  }
}
""",
            encoding="utf-8",
        )
        v_bad = CloudIacValidator()
        assert not v_bad.validate_paths([bad_dir])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "IAC-SEC-001",
            "IAC-SEC-002",
            "IAC-SEC-003",
            "IAC-NET-001",
            "IAC-NET-002",
            "IAC-OIDC-001",
            "IAC-TF-001",
            "IAC-DATA-001",
        ):
            assert expected in codes, f"Missing {expected} in {codes}"

    print("PASS  validate_iac.py self-test (Bicep, OpenTofu/Terraform, Private DNS, OIDC & port security checks verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Bicep, OpenTofu & Terraform configurations.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = CloudIacValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# Cloud IaC Security & Networking Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
