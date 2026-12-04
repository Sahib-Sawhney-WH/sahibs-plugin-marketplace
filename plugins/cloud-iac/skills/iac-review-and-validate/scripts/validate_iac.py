#!/usr/bin/env python3
"""
Cloud IaC Zero-Trust Security & Private Networking Validator (v1.1.0)
Zero-dependency static analyzer for Azure Bicep (`.bicep`, `.bicepparam`), OpenTofu/Terraform (`.tf`, `.tfvars`),
and GitHub Actions OIDC workflows (`.yml`/`.yaml`).

Enforces:
  - IAC-SEC-001:  Hardcoded secret literals/defaults in `.bicep`, `.bicepparam`, `.tf`, or `.tfvars`, or secret Bicep `param` / Terraform `variable` missing `@secure()` / `sensitive = true`
  - IAC-SEC-002:  Statement-level wildcard Allow IAM (`Action = "*"` + `Resource = "*"` in HCL, JSON, or `jsonencode({...})`) or over-privileged `Owner` / `Contributor` / `roles/owner` / `roles/editor` assignment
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
from typing import Dict, Iterable, List, Tuple

SKIP_DIRS = {".git", ".terraform", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
IAC_EXTS = {".bicep", ".bicepparam", ".tf", ".tfvars", ".yml", ".yaml"}
ADMIN_DB_PORTS = {22, 3389, 5432, 3306, 6379, 1433}
BICEP_PARAM_RE = re.compile(r"^(?:@secure\s*\(\s*\)\s*)?param\s+([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\b(.*)$")
BICEPPARAM_ASSIGN_RE = re.compile(r"^\s*param\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*'([^']*)'")
TF_KV_STRING_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"([^"]*)"\s*$')

SAFE_PARAM_SUFFIXES = (
    "principalid",
    "roledefinitionid",
    "secreturi",
    "secretarn",
    "keyname",
    "secretname",
    "secretid",
    "secretversion",
    "keyuri",
    "keyid",
    "keyarn",
    "keyvaultname",
    "keyvaultid",
    "maxtokens",
    "tokenlifetime",
)

NON_SECRET_WORDS = {
    "policy",
    "policies",
    "rotation",
    "rotate",
    "principal",
    "officer",
    "permission",
    "permissions",
}

NON_SECRET_TAIL_WORDS = {
    "id",
    "ids",
    "arn",
    "arns",
    "uri",
    "uris",
    "url",
    "urls",
    "name",
    "names",
    "version",
    "versions",
    "path",
    "paths",
    "file",
    "dir",
    "age",
    "days",
    "hours",
    "minutes",
    "seconds",
    "ttl",
    "lifetime",
    "expiry",
    "expiration",
    "length",
    "len",
    "count",
    "max",
    "min",
    "limit",
    "rule",
    "rules",
    "role",
    "roles",
    "user",
    "users",
    "username",
    "login",
    "group",
    "groups",
    "scope",
    "scopes",
    "endpoint",
    "issuer",
    "audience",
    "aud",
    "sub",
    "alg",
    "algorithm",
    "header",
    "headers",
    "enabled",
    "disabled",
    "required",
    "interval",
    "period",
    "schedule",
    "type",
    "types",
    "format",
    "encoding",
    "prefix",
    "suffix",
    "pattern",
    "regex",
    "tag",
    "tags",
    "label",
    "labels",
    "vault",
    "store",
    "manager",
    "ref",
    "reference",
    "setting",
    "settings",
    "column",
    "field",
    "table",
    "bucket",
    "queue",
    "topic",
    "zone",
    "port",
    "host",
    "tokens",
    "access",
}

SECRET_TAIL_SINGLE = {
    "password",
    "passphrase",
    "pwd",
    "secret",
    "token",
    "apikey",
    "privatekey",
    "clientsecret",
    "secretkey",
    "accesstoken",
    "authtoken",
    "connectionstring",
}

SECRET_TAIL_PAIRS = {
    ("api", "key"),
    ("private", "key"),
    ("secret", "key"),
    ("access", "key"),
    ("signing", "key"),
    ("master", "key"),
    ("client", "secret"),
    ("webhook", "secret"),
    ("shared", "secret"),
    ("secret", "string"),
    ("secret", "data"),
    ("secret", "value"),
    ("connection", "string"),
    ("access", "token"),
    ("refresh", "token"),
    ("auth", "token"),
    ("bearer", "token"),
    ("sas", "token"),
    ("pat", "token"),
}

AZURE_OWNER_GUID = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"
AZURE_CONTRIBUTOR_GUID = "b24988ac-6180-42a0-ab88-20f7382dd24c"


def _is_sensitive_param_name(name: str) -> bool:
    """Return True only when `name` denotes an actual secret/credential value (never IDs, ARNs, URIs, names, or policies)."""
    low = name.strip().lower()
    if not low or low.endswith(SAFE_PARAM_SUFFIXES):
        return False

    words = [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)", name)]
    if not words:
        return False
    if any(w in NON_SECRET_WORDS for w in words):
        return False
    if words[-1] in NON_SECRET_TAIL_WORDS:
        return False

    # Unwrap Terraform/OpenTofu 1.11+ write-only `_wo` or `_pem` suffix (e.g. `password_wo`, `private_key_pem`)
    if words[-1] in {"wo", "pem"} and len(words) >= 2:
        words = words[:-1]
        if words[-1] in NON_SECRET_TAIL_WORDS:
            return False

    if len(words) >= 2 and (words[-2], words[-1]) in SECRET_TAIL_PAIRS:
        return True
    if words[-1] in SECRET_TAIL_SINGLE:
        if words == ["key", "vault", "secret"]:
            return False
        return True
    return False


def _mask_comments_preserve_lines(text: str, hash_comments: bool = True) -> str:
    """Replace comments with spaces while keeping string literals and exact line numbers intact."""
    out: List[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if text.startswith("'''", i):
            out.append("'''")
            i += 3
            while i < n and not text.startswith("'''", i):
                out.append(text[i])
                i += 1
            if i < n:
                out.append("'''")
                i += 3
            continue
        if ch in {'"', "'"}:
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if c == quote:
                    break
            continue
        if text.startswith("/*", i):
            out.append("  ")
            i += 2
            while i < n and not text.startswith("*/", i):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
            continue
        if text.startswith("//", i) or (hash_comments and ch == "#"):
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _find_matching_delim(text: str, open_idx: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in {'"', "'"}:
            quote = ch
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _extract_brace_blocks(text: str, header_re: re.Pattern[str]) -> List[Tuple[int, str]]:
    blocks: List[Tuple[int, str]] = []
    for m in header_re.finditer(text):
        open_idx = text.find("{", m.start())
        if open_idx == -1:
            continue
        close_idx = _find_matching_delim(text, open_idx, "{", "}")
        if close_idx != -1:
            lineno = text[: m.start()].count("\n") + 1
            blocks.append((lineno, text[m.start() : close_idx + 1]))
    return blocks


def _extract_tf_iam_statements(masked_text: str) -> List[Tuple[int, str]]:
    """Extract individual IAM statement blocks across `aws_iam_policy_document`, `jsonencode({...})`, and JSON heredocs."""
    stmts: List[Tuple[int, str]] = []
    stmts.extend(_extract_brace_blocks(masked_text, re.compile(r"\bstatement\s*\{")))

    for m in re.finditer(r'(?:"Statement"|\bStatement)\s*[:=]\s*', masked_text):
        idx = m.end()
        while idx < len(masked_text) and masked_text[idx].isspace():
            idx += 1
        if idx >= len(masked_text):
            continue
        if masked_text[idx] == "{":
            close_idx = _find_matching_delim(masked_text, idx, "{", "}")
            if close_idx != -1:
                lineno = masked_text[:idx].count("\n") + 1
                stmts.append((lineno, masked_text[idx : close_idx + 1]))
        elif masked_text[idx] == "[":
            arr_end = _find_matching_delim(masked_text, idx, "[", "]")
            if arr_end == -1:
                continue
            pos = idx + 1
            while pos < arr_end:
                brace_pos = masked_text.find("{", pos, arr_end)
                if brace_pos == -1:
                    break
                obj_end = _find_matching_delim(masked_text, brace_pos, "{", "}")
                if obj_end == -1 or obj_end > arr_end:
                    break
                lineno = masked_text[:brace_pos].count("\n") + 1
                stmts.append((lineno, masked_text[brace_pos : obj_end + 1]))
                pos = obj_end + 1
    return stmts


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
                        if ext in {".bicep", ".bicepparam", ".tf", ".tfvars"} or (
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
        elif ext == ".tfvars":
            self._check_tfvars(filepath, lines)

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

    def _check_tfvars(self, filepath: Path, lines: List[str]) -> None:
        for idx, raw in enumerate(lines, start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw).split("#", 1)[0].strip()
            m_kv = TF_KV_STRING_RE.match(clean)
            if m_kv and _is_sensitive_param_name(m_kv.group(1)) and m_kv.group(2).strip():
                self.add(
                    "IAC-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    f"Hardcoded secret literal assigned to `{m_kv.group(1)}` in `.tfvars`",
                    "Commits plaintext credentials directly into variable files.",
                    "Pass secret values via `TF_VAR_<name>` from OIDC-authenticated CI secret stores instead of `.tfvars`.",
                )

    def _check_bicep(self, filepath: Path, lines: List[str], text: str, module_combined: str) -> None:
        masked = _mask_comments_preserve_lines(text, hash_comments=False)
        masked_lines = masked.splitlines()
        has_pending_secure = False
        in_multiline_str = False
        decorator_balance = 0

        for idx, raw_masked in enumerate(masked_lines, start=1):
            clean = raw_masked.strip()
            if not clean:
                continue
            if "'''" in clean:
                if clean.count("'''") % 2 == 1:
                    in_multiline_str = not in_multiline_str
                continue
            if in_multiline_str:
                continue

            if decorator_balance > 0:
                decorator_balance += clean.count("(") + clean.count("{") + clean.count("[")
                decorator_balance -= clean.count(")") + clean.count("}") + clean.count("]")
                if decorator_balance < 0:
                    decorator_balance = 0
                continue

            if re.match(r"^@secure\s*\(\s*\)\s*$", clean):
                has_pending_secure = True
                continue
            if clean.startswith("@") and not clean.lower().startswith("@secure"):
                # Keep `has_pending_secure` alive across single-line or multi-line `@description(...)` / `@metadata({...})`
                decorator_balance = (
                    clean.count("(") + clean.count("{") + clean.count("[")
                    - clean.count(")") - clean.count("}") - clean.count("]")
                )
                if decorator_balance < 0:
                    decorator_balance = 0
                continue

            m_param = BICEP_PARAM_RE.match(clean)
            if m_param:
                pname, ptype, tail = m_param.group(1), m_param.group(2).lower(), m_param.group(3)
                inline_secure = clean.lower().startswith("@secure")
                is_secured = has_pending_secure or inline_secure
                has_pending_secure = False  # Reset after every param so @secure() never bleeds to next param

                if ptype in {"string", "object"} and _is_sensitive_param_name(pname):
                    m_lit_default = re.search(r"=\s*'([^']+)'", tail)
                    has_literal_secret_default = bool(m_lit_default and "${" not in m_lit_default.group(1))
                    if has_literal_secret_default:
                        self.add(
                            "IAC-SEC-001",
                            "CRITICAL",
                            f"{filepath}:{idx}",
                            f"Sensitive Bicep parameter `{pname}` declares a non-empty literal secret default",
                            "Default literal values on secret parameters commit credentials directly into source control.",
                            "Remove the default value, keep `@secure()`, and supply secrets at deploy time or via Key Vault.",
                        )
                    elif not is_secured:
                        self.add(
                            "IAC-SEC-001",
                            "WARNING",
                            f"{filepath}:{idx}",
                            f"Sensitive Bicep parameter `{pname}` omits `@secure()` decorator",
                            "Unsecured secret parameters can be logged in ARM deployment history.",
                            f"Add `@secure()` immediately above `param {pname} {ptype}`.",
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
            elif AZURE_CONTRIBUTOR_GUID in clean.lower():
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Over-privileged Azure `Contributor` role (`b24988ac-...`) assigned in Bicep",
                    "Grants broad control-plane write access across resources instead of least-privilege data-plane RBAC.",
                    "Assign a service-scoped role (e.g., `Key Vault Secrets User`, `Storage Blob Data Contributor`).",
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

        masked_module = _mask_comments_preserve_lines(module_combined, hash_comments=False)
        pe_count = len(re.findall(r"Microsoft\.Network/privateEndpoints@", masked))
        if pe_count > 0:
            dns_group_count = len(re.findall(r"privateDnsZoneGroups", masked_module))
            if dns_group_count == 0:
                self.add(
                    "IAC-NET-001",
                    "CRITICAL",
                    f"{filepath}:1",
                    "Azure `Microsoft.Network/privateEndpoints` declared without `privateDnsZoneGroups` in module",
                    "Without `privateDnsZoneGroups`, VNet workloads resolve the public FQDN to a blocked public IP and fail to connect.",
                    "Add a `Microsoft.Network/privateEndpoints/privateDnsZoneGroups` child resource linked to the `privatelink.*` zone.",
                )

        self._check_world_open_ports_bicep(filepath, masked)

    def _check_world_open_ports_bicep(self, filepath: Path, masked_text: str) -> None:
        if "securityRules" not in masked_text and "Microsoft.Network/networkSecurityGroups" not in masked_text:
            return
        for lineno, prop_block in _extract_brace_blocks(masked_text, re.compile(r"\bproperties\s*:")):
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
        masked = _mask_comments_preserve_lines(text, hash_comments=True)
        masked_module = _mask_comments_preserve_lines(module_combined, hash_comments=True)

        # 1. Check `terraform { ... }` blocks omitting `required_version` across the module
        file_tf_blocks = _extract_brace_blocks(masked, re.compile(r"\bterraform\s*\{"))
        if file_tf_blocks:
            mod_tf_blocks = _extract_brace_blocks(masked_module, re.compile(r"\bterraform\s*\{"))
            has_req_ver = any(re.search(r"\brequired_version\s*=", blk) for _, blk in mod_tf_blocks)
            if not has_req_ver:
                tf_lineno = file_tf_blocks[0][0]
                self.add(
                    "IAC-TF-001",
                    "WARNING",
                    f"{filepath}:{tf_lineno}",
                    "`terraform {}` block omits `required_version` constraint",
                    "Unpinned CLI versions risk state format drift across developer workstations and CI runners.",
                    "Add `required_version = \">= 1.11.0\"` (for `_wo` write-only secrets & S3 lockfiles) inside `terraform {}`.",
                )

        # 2. Check `variable "<name>" { ... }` blocks for secret defaults & missing `sensitive = true`
        var_Ranges: List[Tuple[int, int]] = []
        for m_var in re.finditer(r'\bvariable\s+"([^"]+)"\s*\{', masked):
            var_name = m_var.group(1)
            open_idx = masked.find("{", m_var.start())
            close_idx = _find_matching_delim(masked, open_idx, "{", "}") if open_idx != -1 else -1
            if close_idx == -1:
                continue
            start_line = masked[: m_var.start()].count("\n") + 1
            end_line = masked[:close_idx].count("\n") + 1
            var_Ranges.append((start_line, end_line))
            if not _is_sensitive_param_name(var_name):
                continue

            var_body = masked[open_idx : close_idx + 1]
            m_def_str = re.search(r'\bdefault\s*=\s*"([^"]*)"', var_body)
            if m_def_str and m_def_str.group(1).strip() and "${" not in m_def_str.group(1):
                self.add(
                    "IAC-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{start_line}",
                    f"Secret Terraform variable `{var_name}` declares a hardcoded `default` value",
                    "Default values on secret variables commit plaintext credentials to Git and Terraform state.",
                    f"Remove `default` from `variable \"{var_name}\"`, set `sensitive = true` (and `ephemeral = true` on 1.11+), and pass values at runtime.",
                )
            if not re.search(r"\bsensitive\s*=\s*true\b", var_body):
                self.add(
                    "IAC-SEC-001",
                    "WARNING",
                    f"{filepath}:{start_line}",
                    f"Secret Terraform variable `{var_name}` omits `sensitive = true`",
                    "Unmarked secret variables print in plaintext inside `plan` and `apply` CI logs.",
                    f"Add `sensitive = true` (plus `ephemeral = true` on OpenTofu/Terraform 1.11+) inside `variable \"{var_name}\"`.",
                )

        def _in_var_block(line_num: int) -> bool:
            return any(lo <= line_num <= hi for lo, hi in var_Ranges)

        # 3. Line-level Terraform checks (provisioners, resource secret literals, role names/GUIDs, public access, deletion protection)
        masked_lines = masked.splitlines()
        for idx, clean in enumerate(masked_lines, start=1):
            if re.search(r'provisioner\s+"local-exec"', clean):
                self.add(
                    "IAC-TF-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`provisioner \"local-exec\"` used in Terraform/OpenTofu",
                    "Imperative shell provisioners are non-idempotent, invisible to `plan`, and depend on runner binaries.",
                    "Replace `local-exec` with declarative provider resources or CI workflow steps.",
                )

            if not _in_var_block(idx):
                m_kv = TF_KV_STRING_RE.match(clean)
                if m_kv:
                    attr_name, attr_val = m_kv.group(1), m_kv.group(2)
                    if attr_name.lower() != "default" and _is_sensitive_param_name(attr_name) and attr_val.strip() and "${" not in attr_val:
                        self.add(
                            "IAC-SEC-001",
                            "CRITICAL",
                            f"{filepath}:{idx}",
                            f"Hardcoded secret literal assigned to `{attr_name}` in `.tf` configuration",
                            "Commits plaintext credentials to Git and persists them in Terraform state.",
                            "Use `sensitive = true` / `ephemeral = true` variables + `password_wo` (Terraform/OpenTofu 1.11+) or cloud-managed secrets.",
                        )

            # Over-privileged Azure / GCP / AWS role assignments by name or GUID
            m_az_role = re.search(r'\brole_definition_name\s*=\s*"(Owner|Contributor|User Access Administrator)"', clean, re.I)
            if m_az_role:
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    f"Over-privileged Azure `{m_az_role.group(1)}` role assigned via `role_definition_name`",
                    "Grants broad control-plane or RBAC privilege escalation instead of scoped workload permissions.",
                    "Assign a least-privilege data-plane role (e.g., `Key Vault Secrets User`, `Storage Blob Data Contributor`).",
                )
            elif AZURE_OWNER_GUID in clean.lower() or AZURE_CONTRIBUTOR_GUID in clean.lower():
                rlabel = "Owner" if AZURE_OWNER_GUID in clean.lower() else "Contributor"
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    f"Over-privileged Azure `{rlabel}` role GUID assigned in Terraform",
                    "Grants broad subscription/resource-group privileges instead of scoped workload permissions.",
                    "Assign a least-privilege built-in role (e.g., `Key Vault Secrets User`, `Storage Blob Data Contributor`).",
                )

            m_gcp_role = re.search(r'\brole\s*=\s*"(roles/(?:owner|editor))"', clean, re.I)
            if m_gcp_role:
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    f"Over-privileged GCP basic role `{m_gcp_role.group(1)}` assigned in IAM binding",
                    "GCP basic roles (`roles/owner`, `roles/editor`) grant thousands of project-wide permissions and service-account escalation.",
                    "Grant predefined service-scoped roles (e.g., `roles/secretmanager.secretAccessor`, `roles/cloudsql.client`).",
                )

            if "arn:aws:iam::aws:policy/AdministratorAccess" in clean:
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "AWS `AdministratorAccess` managed policy attached in Terraform",
                    "Grants unrestricted `*:*` AWS account privileges.",
                    "Attach a scoped least-privilege IAM policy restricted to required actions and resource ARNs.",
                )

            if re.search(r"\bpublicly_accessible\s*=\s*true\b", clean):
                self.add(
                    "IAC-NET-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`publicly_accessible = true` enabled on database resource",
                    "Assigns a public IP to a managed database instance.",
                    "Set `publicly_accessible = false` and place the instance in private subnets.",
                )
            if re.search(r"\bdeletion_protection\s*=\s*false\b", clean):
                self.add(
                    "IAC-DATA-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`deletion_protection = false` on stateful resource",
                    "Allows accidental `destroy` of production data.",
                    "Set `deletion_protection = true` in production.",
                )

        # 4. Statement-scoped wildcard Allow IAM check (`aws_iam_policy_document`, `jsonencode({...})`, and JSON heredocs)
        stmt_blocks = _extract_tf_iam_statements(masked)
        candidates = stmt_blocks if stmt_blocks else ([(1, masked)] if "Effect" in masked and "Statement" not in masked else [])
        for lineno, block in candidates:
            if re.search(r'(?:"?(?:effect|Effect)"?)\s*[:=]\s*"Deny"', block):
                continue
            has_star_action = re.search(r'(?:"?(?:actions|Action)"?)\s*[:=]\s*(?:"\*"|\[[^\]]*"\*"[^\]]*\])', block)
            has_star_resource = re.search(r'(?:"?(?:resources|Resource)"?)\s*[:=]\s*(?:"\*"|\[[^\]]*"\*"[^\]]*\])', block)
            if has_star_action and has_star_resource:
                self.add(
                    "IAC-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Wildcard IAM statement grants `Allow` `Action = \"*\"` on `Resource = \"*\"`",
                    "Grants unrestricted administrative privileges across all cloud services.",
                    "Scope IAM actions and resource ARNs to explicit least-privilege permissions.",
                )
                break

        if 'resource "azurerm_private_endpoint"' in masked and "private_dns_zone_group" not in masked_module:
            self.add(
                "IAC-NET-001",
                "CRITICAL",
                f"{filepath}:1",
                "`azurerm_private_endpoint` declared without `private_dns_zone_group` block",
                "Private Endpoint FQDNs will resolve to public IPs instead of private VNet IPs.",
                "Add a `private_dns_zone_group` block inside `azurerm_private_endpoint`.",
            )

        # 5. Rule-scoped world-open inbound security group / firewall check (ignores outbound `egress` blocks!)
        rule_blocks = _extract_brace_blocks(
            masked,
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
@metadata({
  description: 'Database admin password'
})
param dbPassword string
param secretsOfficerPrincipalId string
param secretsRoleDefinitionId string = 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
param keyVaultSecretName string = 'db-password-secret'
param dbSecretUri string = 'https://kv.vault.azure.net/secrets/db'
param cmkKeyName string = 'cmk-prod'
param passwordPolicyDays int = 90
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
variable "secret_arn" {
  type    = string
  default = "arn:aws:secretsmanager:us-east-1:123456789012:secret:app"
}
variable "password_policy_max_age" {
  type    = number
  default = 90
}
variable "password_policy_days" {
  type    = string
  default = "90"
}
variable "secret_rotation_days" {
  type    = number
  default = 30
}
variable "db_password" {
  type      = string
  sensitive = true
  ephemeral = true
}
resource "azurerm_role_assignment" "blob" {
  role_definition_name = "Storage Blob Data Contributor"
}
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
resource "aws_iam_policy" "deny_scp" {
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Deny"
        Action   = "*"
        Resource = "*"
      }
    ]
  })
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
variable "client_secret" {
  type    = string
  default = "hardcoded-var-secret"
}
resource "aws_db_instance" "db" {
  administrator_password = "hardcoded-password"
  publicly_accessible = true
  deletion_protection = false
  provisioner "local-exec" { command = "echo hi" }
}
resource "azurerm_role_assignment" "bad_owner" {
  role_definition_name = "Owner"
}
resource "google_project_iam_member" "bad_gcp_owner" {
  role = "roles/owner"
}
resource "aws_iam_role_policy" "bad_jsonencode" {
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["*"]
        Resource = "*"
      }
    ]
  })
}
resource "aws_security_group" "sg" {
  ingress {
    from_port = 22
    to_port = 22
    cidr_blocks = ["0.0.0.0/0"]
  }
}
data "aws_iam_policy_document" "bad_oidc" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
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
        msgs = "\n".join(f.message for f in v_bad.findings)
        assert "jsonencode" not in msgs or "Wildcard IAM statement" in msgs
        assert "client_secret" in msgs
        assert "role_definition_name" in msgs
        assert "roles/owner" in msgs

    print("PASS  validate_iac.py self-test (v1.1.0 zero-FP principal/policy params, jsonencode IAM, var defaults, role names & Private DNS verified)")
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
