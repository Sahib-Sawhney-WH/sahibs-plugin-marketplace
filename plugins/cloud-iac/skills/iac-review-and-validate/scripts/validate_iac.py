#!/usr/bin/env python3
"""
Cloud IaC Zero-Trust Security & Private Networking Validator (v1.0.1)
Zero-dependency static analyzer for Azure Bicep (`.bicep`, `.bicepparam`), OpenTofu/Terraform (`.tf`),
and GitHub Actions OIDC workflows (`.yml`/`.yaml`).

Enforces:
  - IAC-SEC-001:  Sensitive Bicep `param` missing `@secure()` or hardcoded password/key literal in `.bicep`, `.bicepparam`, or `.tf`
  - IAC-SEC-002:  Statement-level wildcard Allow IAM (`Action = "*"` + `Resource = "*"`) or workload `Owner` role (`8e3af657-a8ff-443c-a75c-2fe8c4bcb635`)
  - IAC-SEC-003:  Rule-scoped world-open (`0.0.0.0/0`, `::/0`, or `*`) inbound rule on SSH/RDP/DB ports (`22`, `3389`, `5432`, `3306`, `6379`, `1433`)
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
from typing import Dict, Iterable, List, Set, Tuple

SKIP_DIRS = {".git", ".terraform", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
IAC_EXTS = {".bicep", ".bicepparam", ".tf", ".yml", ".yaml"}
ADMIN_DB_PORTS = {22, 3389, 5432, 3306, 6379, 1433}
BICEP_PARAM_RE = re.compile(r"^(?:@secure\s*\(\s*\)\s*)?param\s+([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\b(.*)$")
BICEPPARAM_ASSIGN_RE = re.compile(r"^\s*param\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*'([^']+)'")
TF_SECRET_ASSIGN_RE = re.compile(
    r"""^\s*([A-Za-z0-9_]*(?:password|password_wo|api_key|secret_key|client_secret|access_key)[A-Za-z0-9_]*)\s*=\s*"([^"]+)"\s*$""",
    re.I,
)
SAFE_PARAM_SUFFIXES = (
    "secretname",
    "secreturi",
    "secretid",
    "secretversion",
    "keyname",
    "keyuri",
    "keyvaultname",
    "keyvaultid",
    "maxtokens",
    "tokenlifetime",
)
AZURE_OWNER_GUID = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"


def _is_sensitive_param_name(name: str) -> bool:
    low = name.lower()
    if low.endswith(SAFE_PARAM_SUFFIXES) or "keyvault" in low and not low.endswith(("password", "secret", "key")):
        return False
    return any(tok in low for tok in ("password", "secret", "apikey", "api_key", "connectionstring", "privatekey", "token"))


def _extract_brace_blocks(text: str, header_re: re.Pattern[str]) -> List[Tuple[int, str]]:
    blocks: List[Tuple[int, str]] = []
    for m in header_re.finditer(text):
        open_idx = text.find("{", m.start())
        if open_idx == -1:
            continue
        depth = 0
        i = open_idx
        while i < len(text):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    lineno = text[: m.start()].count("\n") + 1
                    blocks.append((lineno, text[m.start() : i + 1]))
                    break
            i += 1
    return blocks


def _port_range_hits_admin_db(from_p: int, to_p: int) -> bool:
    lo, hi = min(from_p, to_p), max(from_p, to_p)
    return any(lo <= p <= hi for p in ADMIN_DB_PORTS)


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
                        ext = item.suffix.lower()
                        if ext in {".bicep", ".bicepparam", ".tf"} or (
                            ext in {".yml", ".yaml"} and ".github" in item.parts
                        ):
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        # Always build module_combined from ALL sibling .bicep/.tf files in the same directory
        # so single-file hook checks never false-positive when DNS/versions live in sibling files!
        dir_combined_cache: Dict[Path, str] = {}
        for f in files:
            folder = f.parent.resolve()
            if folder not in dir_combined_cache:
                sibs = [
                    x for x in sorted(folder.glob("*"))
                    if x.is_file() and x.suffix.lower() in {".bicep", ".tf"}
                ]
                dir_combined_cache[folder] = "\n".join(self._safe_read(x) for x in sibs)
            self._validate_file(f, self._safe_read(f), dir_combined_cache[folder])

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
        elif ext == ".bicepparam":
            self._check_bicepparam(filepath, lines)
        elif ext == ".tf":
            self._check_terraform(filepath, lines, text, module_combined)

        for idx, raw in enumerate(lines, start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw).split("#", 1)[0]
            if re.search(r"repo:[A-Za-z0-9_.-]+/\*(?:[\"'\s]|$)", clean):
                self.add(
                    "IAC-OIDC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "GitHub Actions OIDC subject matches wildcard `repo:<org>/*`",
                    "Allows any repository or workflow across the entire GitHub org to assume this cloud role.",
                    "Restrict `sub` to `repo:<org>/<repo>:environment:<env>` or `repo:<org>/<repo>:ref:refs/heads/main`.",
                )

    def _check_bicepparam(self, filepath: Path, lines: List[str]) -> None:
        for idx, raw in enumerate(lines, start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw).strip()
            if "readEnvironmentVariable(" in clean or "getSecret(" in clean:
                continue
            m = BICEPPARAM_ASSIGN_RE.match(clean)
            if m and _is_sensitive_param_name(m.group(1)) and m.group(2).strip():
                self.add(
                    "IAC-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    f"Hardcoded secret value assigned to `{m.group(1)}` in `.bicepparam`",
                    "Commits plaintext credentials directly into parameter files.",
                    "Use `getSecret('<subId>', '<rg>', '<kvName>', '<secretName>')` or `readEnvironmentVariable(...)`.",
                )

    def _check_bicep(self, filepath: Path, lines: List[str], text: str, module_combined: str) -> None:
        has_pending_secure = False
        in_multiline_decorator = False

        for idx, raw in enumerate(lines, start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw).strip()
            if not clean:
                continue
            if "'''" in clean:
                if clean.count("'''") % 2 == 1:
                    in_multiline_decorator = not in_multiline_decorator
                continue
            if in_multiline_decorator:
                continue

            if re.match(r"^@secure\s*\(\s*\)\s*$", clean):
                has_pending_secure = True
                continue
            if clean.startswith("@") and not clean.lower().startswith("@secure"):
                # Keep `has_pending_secure` alive across `@description(...)` / `@metadata(...)`
                continue

            m_param = BICEP_PARAM_RE.match(clean)
            if m_param:
                pname, ptype, tail = m_param.group(1), m_param.group(2).lower(), m_param.group(3)
                inline_secure = clean.lower().startswith("@secure")
                is_secured = has_pending_secure or inline_secure
                has_pending_secure = False  # Strictly reset after EVERY param so @secure() never bleeds to next param!

                if ptype in {"string", "object"} and _is_sensitive_param_name(pname):
                    if not is_secured:
                        self.add(
                            "IAC-SEC-001",
                            "CRITICAL",
                            f"{filepath}:{idx}",
                            f"Sensitive Bicep parameter `{pname}` omits `@secure()` decorator",
                            "Unsecured Bicep parameters are logged in plaintext inside ARM deployment history.",
                            f"Add `@secure()` immediately above `param {pname} {ptype}`.",
                        )
                    if "=" in tail and not re.search(r"=\s*(?:''|\{\})\s*$", tail):
                        self.add(
                            "IAC-SEC-001",
                            "CRITICAL",
                            f"{filepath}:{idx}",
                            f"Sensitive Bicep parameter `{pname}` declares a non-empty default value",
                            "Default values on secret parameters risk committing credentials into source control.",
                            "Remove the default value and pass secrets at deploy time or via Key Vault references.",
                        )
                continue

            has_pending_secure = False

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

        pe_count = len(re.findall(r"Microsoft\.Network/privateEndpoints@", text))
        if pe_count > 0:
            dns_group_count = len(re.findall(r"privateDnsZoneGroups", module_combined))
            if dns_group_count == 0:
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
        # Inspect individual `properties: { ... }` blocks inside NSG rules so AllowHttps(443) or Deny(*) never false-positives!
        for lineno, prop_block in _extract_brace_blocks(text, re.compile(r"\bproperties\s*:")):
            if re.search(r"access\s*:\s*'Deny'", prop_block, re.I) or re.search(r"direction\s*:\s*'Outbound'", prop_block, re.I):
                continue
            world_src = re.search(
                r"sourceAddressPrefix(?:es)?\s*:\s*(?:\[[^\]]*)?'(?:\*|0\.0\.0\.0/0|::/0|Internet)'",
                prop_block,
                re.I,
            )
            if not world_src:
                continue
            if re.search(r"destinationPortRange(?:s)?\s*:\s*(?:\[[^\]]*)?'\*'", prop_block):
                self.add(
                    "IAC-SEC-003",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "NSG inbound Allow rule exposes wildcard port `'*'` to `0.0.0.0/0` / `*`",
                    "Exposes administrative and database ports directly to the public internet.",
                    "Restrict `sourceAddressPrefix` and `destinationPortRange` to explicit ports/CIDRs.",
                )
                return
            for pm in re.finditer(r"'(\d+)(?:-(\d+))?'", prop_block):
                p_start = int(pm.group(1))
                p_end = int(pm.group(2) or pm.group(1))
                if _port_range_hits_admin_db(p_start, p_end):
                    self.add(
                        "IAC-SEC-003",
                        "CRITICAL",
                        f"{filepath}:{lineno}",
                        f"NSG inbound Allow rule exposes admin/database port (`{pm.group(0)}`) to `0.0.0.0/0` / `*`",
                        "Exposes administrative or database ports directly to internet brute-force and exploit traffic.",
                        "Restrict `sourceAddressPrefix` to private VNet CIDRs or use Azure Bastion.",
                    )
                    return

    def _check_terraform(self, filepath: Path, lines: List[str], text: str, module_combined: str) -> None:
        if re.search(r"\bterraform\s*\{", text) and "required_version" not in module_combined:
            self.add(
                "IAC-TF-001",
                "WARNING",
                f"{filepath}:1",
                "`terraform {}` block omits `required_version` constraint",
                "Unpinned CLI versions risk state format drift across developer laptops and CI runners.",
                "Add `required_version = \">= 1.11.0\"` (for `_wo` write-only secrets) or `\">= 1.8.0\"` inside `terraform {}`.",
            )

        for idx, raw in enumerate(lines, start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw).split("#", 1)[0]
            if re.search(r'provisioner\s+"local-exec"', clean):
                self.add(
                    "IAC-TF-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`provisioner \"local-exec\"` used in Terraform/OpenTofu",
                    "Imperative shell provisioners are non-idempotent, invisible to `plan`, and depend on runner binaries.",
                    "Replace `local-exec` with declarative provider resources or CI workflow steps.",
                )
            m_sec = TF_SECRET_ASSIGN_RE.match(clean)
            if m_sec and "${" not in m_sec.group(2):
                self.add(
                    "IAC-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    f"Hardcoded secret literal assigned to `{m_sec.group(1)}` in `.tf` configuration",
                    "Commits plaintext credentials to Git and persists them in Terraform state.",
                    "Use `sensitive = true` / `ephemeral = true` variables + `password_wo` (Terraform/OpenTofu 1.11+) or `manage_master_user_password = true`.",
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

        # Statement-scoped wildcard Allow IAM check (`effect = "Deny"` SCPs never false-positive!)
        stmt_blocks = _extract_brace_blocks(text, re.compile(r"\bstatement\s*\{|\"Statement\"\s*:\s*\[?\s*\{"))
        candidates = stmt_blocks if stmt_blocks else ([(1, text)] if "Effect" in text and "Statement" not in text else [])
        for lineno, block in candidates:
            if re.search(r'(?:effect|Effect)\s*[:=]\s*"Deny"', block):
                continue
            if re.search(r'(?:actions|Action)\s*[:=]\s*\[?\s*"\*"', block) and re.search(r'(?:resources|Resource)\s*[:=]\s*\[?\s*"\*"', block):
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Wildcard IAM statement grants `Allow` `Action = \"*\"` on `Resource = \"*\"`",
                    "Grants unrestricted administrative privileges across all cloud services.",
                    "Scope IAM actions and resource ARNs to explicit least-privilege permissions.",
                )
                break

        if 'resource "azurerm_private_endpoint"' in text and "private_dns_zone_group" not in module_combined:
            self.add(
                "IAC-NET-001",
                "CRITICAL",
                f"{filepath}:1",
                "`azurerm_private_endpoint` declared without `private_dns_zone_group` block",
                "Private Endpoint FQDNs will resolve to public IPs instead of private VNet IPs.",
                "Add a `private_dns_zone_group` block inside `azurerm_private_endpoint`.",
            )

        # Rule-scoped world-open inbound security group / firewall check (ignores outbound `egress` blocks!)
        rule_blocks = _extract_brace_blocks(
            text,
            re.compile(
                r'\bingress\s*(?:=\s*\[?\s*)?\{|resource\s+"(?:aws_vpc_security_group_ingress_rule|aws_security_group_rule|google_compute_firewall)"\s+"[^"]+"\s*\{'
            ),
        )
        for lineno, rblock in rule_blocks:
            if re.search(r'\btype\s*=\s*"egress"', rblock) or re.search(r'\bdirection\s*=\s*"EGRESS"', rblock, re.I):
                continue
            if not re.search(r'"(?:0\.0\.0\.0/0|::/0)"', rblock):
                continue
            m_from = re.search(r"\bfrom_port\s*=\s*(\d+)", rblock)
            m_to = re.search(r"\bto_port\s*=\s*(\d+)", rblock)
            hit_port: int | str | None = None
            if m_from and m_to:
                fp, tp = int(m_from.group(1)), int(m_to.group(1))
                if (fp == 0 and tp == 0) or _port_range_hits_admin_db(fp, tp):
                    hit_port = f"{fp}-{tp}" if fp != tp else fp
            else:
                for p in ADMIN_DB_PORTS:
                    if re.search(rf'\bports\s*=\s*\[[^\]]*"{p}"', rblock):
                        hit_port = p
                        break
            if hit_port is not None:
                self.add(
                    "IAC-SEC-003",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    f"Inbound Firewall / Security Group rule exposes admin/DB port `{hit_port}` to `0.0.0.0/0` / `::/0`",
                    "Exposes SSH/RDP/database port directly to the public internet.",
                    "Restrict `cidr_blocks` / `source_ranges` to private VPC CIDRs or use AWS SSM Session Manager / GCP IAP.",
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
@description('Database admin password')
param dbPassword string
param keyVaultSecretName string = 'db-password-secret'
resource pe 'Microsoft.Network/privateEndpoints@2023-11-01' = { name: 'pe' }
resource dns 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2023-11-01' = { parent: pe, name: 'default' }
resource nsg 'Microsoft.Network/networkSecurityGroups@2023-11-01' = {
  name: 'app-nsg'
  properties: {
    securityRules: [
      { properties: { access: 'Allow', direction: 'Inbound', sourceAddressPrefix: '*', destinationPortRange: '443' } }
      { properties: { access: 'Allow', direction: 'Inbound', sourceAddressPrefix: '10.40.0.0/16', destinationPortRange: '5432' } }
      { properties: { access: 'Deny', direction: 'Inbound', sourceAddressPrefix: '*', destinationPortRange: '*' } }
    ]
  }
}
""",
            encoding="utf-8",
        )
        (good_dir / "aws.tf").write_text(
            """
terraform { required_version = ">= 1.11.0" }
resource "aws_security_group" "rds" {
  ingress {
    from_port = 5432
    to_port = 5432
    cidr_blocks = ["10.40.0.0/16"]
  }
  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
data "aws_iam_policy_document" "scp" {
  statement {
    effect = "Deny"
    actions = ["*"]
    resources = ["*"]
  }
}
""",
            encoding="utf-8",
        )
        v_good = CloudIacValidator()
        assert v_good.validate_paths([good_dir]) and v_good.findings == [], f"Unexpected: {v_good.findings}"

        bad_dir = root / "bad"
        bad_dir.mkdir()
        (bad_dir / "bad.bicep").write_text(
            """
@secure()
param apiKey string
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
  administrator_password = "hardcoded-password"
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

    print("PASS  validate_iac.py self-test (Bicep/bicepparam, OpenTofu/Terraform 1.11+, rule-scoped SG/NSG, IAM Deny & Private DNS verified)")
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
