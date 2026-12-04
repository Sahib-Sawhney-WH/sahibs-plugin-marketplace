"""
End-to-End Pytest Suite for `plugins/cloud-iac` (`v1.1.0`)
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VAL_PATH = PLUGIN_ROOT / "skills" / "iac-review-and-validate" / "scripts" / "validate_iac.py"
NET_PATH = PLUGIN_ROOT / "skills" / "iac-private-networking-and-dns" / "scripts" / "plan_private_network.py"
HOOK_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"
SHARED_VER_REF = PLUGIN_ROOT / "skills" / "cloud-iac-shared" / "references" / "version-matrix-and-forbidden-patterns.md"
GOV_GCP_REF = PLUGIN_ROOT / "skills" / "iac-state-and-cicd-governance" / "references" / "gcp-testing-scanners-and-finops.md"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


val_mod = _load_mod("validate_iac", VAL_PATH)
net_mod = _load_mod("plan_private_network", NET_PATH)


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestCloudIacValidator:
    def test_secure_bicep_and_split_module_dns_pass(self, temp_dir):
        (temp_dir / "pe.bicep").write_text(
            "@secure()\nparam adminSecret string\nresource pe 'Microsoft.Network/privateEndpoints@2023-11-01' = { name: 'pe' }\n",
            encoding="utf-8",
        )
        (temp_dir / "dns.bicep").write_text(
            "resource g 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2023-11-01' = { name: 'pe/default' }\n",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        assert v.validate_paths([temp_dir])
        assert v.findings == []

        # Single-file validation (as invoked by PostToolUse hook) must also see sibling dns.bicep!
        v_single = val_mod.CloudIacValidator()
        assert v_single.validate_paths([temp_dir / "pe.bicep"])
        assert v_single.findings == []

    def test_principal_metadata_and_password_policy_params_produce_zero_false_positives(self, temp_dir):
        bicep = temp_dir / "identities.bicep"
        bicep.write_text(
            """
@secure()
@metadata({
  description: 'PostgreSQL administrator password'
})
param sqlAdminPassword string
param secretsOfficerPrincipalId string
param secretsOfficerRoleDefinitionId string = 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
param keyVaultSecretName string = 'orders-db-password'
param keyVaultSecretUri string = 'https://kv-prod.vault.azure.net/secrets/orders-db'
param externalSecretArn string = 'arn:aws:secretsmanager:us-east-1:123456789012:secret:orders'
param cmkKeyName string = 'cmk-orders-prod'
param passwordPolicyDays int = 90
""",
            encoding="utf-8",
        )
        tf = temp_dir / "variables.tf"
        tf.write_text(
            """
terraform {
  required_version = ">= 1.11.0"
}
variable "secrets_officer_principal_id" {
  type = string
}
variable "secret_arn" {
  type    = string
  default = "arn:aws:secretsmanager:us-east-1:123456789012:secret:orders"
}
variable "password_policy_days" {
  type    = number
  default = 90
}
variable "password_policy_max_age" {
  type    = string
  default = "90"
}
variable "password_min_length" {
  type    = number
  default = 16
}
variable "secret_rotation_days" {
  type    = number
  default = 30
}
variable "api_key" {
  type      = string
  default   = ""
  sensitive = true
}
variable "access_token" {
  type      = string
  default   = null
  sensitive = true
}
resource "azurerm_role_assignment" "blob_data" {
  role_definition_name = "Storage Blob Data Contributor"
}
""",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        assert v.validate_paths([temp_dir])
        assert v.findings == [], f"Expected 0 false positives, got: {v.findings}"

    def test_egress_0000_with_private_db_ingress_and_deny_scp_have_zero_false_positives(self, temp_dir):
        tf = temp_dir / "rds.tf"
        tf.write_text(
            """
terraform { required_version = ">= 1.11.0" }
resource "aws_security_group" "rds" {
  ingress {
    from_port = 5432
    to_port = 5432
    cidr_blocks = ["10.20.0.0/16"]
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
resource "aws_iam_policy" "json_deny_scp" {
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
        bp = temp_dir / "prod.bicepparam"
        bp.write_text("using './main.bicep'\nparam sqlPassword = 'PlaintextProdPassword!'\n", encoding="utf-8")

        v_ok = val_mod.CloudIacValidator()
        assert v_ok.validate_paths([tf]) and v_ok.findings == []

        v_bp = val_mod.CloudIacValidator()
        assert not v_bp.validate_paths([bp])
        assert "IAC-SEC-001" in {f.code for f in v_bp.findings}

    def test_catches_jsonencode_wildcard_iam(self, temp_dir):
        tf = temp_dir / "iam_jsonencode.tf"
        tf.write_text(
            """
terraform { required_version = ">= 1.11.0" }
resource "aws_iam_role_policy" "overpermissive" {
  name = "overpermissive"
  role = "app-role"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Deny"
        Action   = "organizations:*"
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["*"]
        Resource = "*"
      }
    ]
  })
}
""",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        assert not v.validate_paths([tf])
        assert any(f.code == "IAC-SEC-002" and f.severity == "CRITICAL" for f in v.findings)

    def test_catches_missing_required_version_in_terraform_block(self, temp_dir):
        tf = temp_dir / "versions.tf"
        tf.write_text(
            """
terraform {
  # required_version = ">= 1.11.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}
""",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        v.validate_paths([tf])
        assert any(f.code == "IAC-TF-001" and "required_version" in f.message for f in v.findings)

    def test_catches_secret_variable_default_and_missing_sensitive(self, temp_dir):
        tf = temp_dir / "secrets.tf"
        tf.write_text(
            """
terraform { required_version = ">= 1.11.0" }
variable "client_secret" {
  type    = string
  default = "SuperSecretDefault123!"
}
variable "private_key" {
  type = string
}
""",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        assert not v.validate_paths([tf])
        sec_findings = [f for f in v.findings if f.code == "IAC-SEC-001"]
        assert any(f.severity == "CRITICAL" and "client_secret" in f.message and "default" in f.message for f in sec_findings)
        assert any(f.severity == "WARNING" and "private_key" in f.message and "sensitive = true" in f.message for f in sec_findings)

    def test_catches_overprivileged_owner_contributor_and_gcp_basic_roles(self, temp_dir):
        tf = temp_dir / "rbac.tf"
        tf.write_text(
            """
terraform { required_version = ">= 1.11.0" }
resource "azurerm_role_assignment" "bad_owner" {
  scope                = "/subscriptions/00000000-0000-0000-0000-000000000000"
  role_definition_name = "Owner"
  principal_id         = "11111111-1111-1111-1111-111111111111"
}
resource "azurerm_role_assignment" "bad_contributor" {
  scope                = "/subscriptions/00000000-0000-0000-0000-000000000000"
  role_definition_name = "Contributor"
  principal_id         = "11111111-1111-1111-1111-111111111111"
}
resource "google_project_iam_member" "bad_gcp_owner" {
  project = "acme-prod"
  role    = "roles/owner"
  member  = "serviceAccount:app@acme-prod.iam.gserviceaccount.com"
}
resource "google_project_iam_binding" "bad_gcp_editor" {
  project = "acme-prod"
  role    = "roles/editor"
  members = ["serviceAccount:app@acme-prod.iam.gserviceaccount.com"]
}
""",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        assert not v.validate_paths([tf])
        sec2_msgs = [f.message for f in v.findings if f.code == "IAC-SEC-002" and f.severity == "CRITICAL"]
        assert len(sec2_msgs) == 4

    def test_catches_bicep_and_terraform_security_and_network_bugs(self, temp_dir):
        bicep = temp_dir / "broken.bicep"
        bicep.write_text(
            """
param dbPassword string
resource pe 'Microsoft.Network/privateEndpoints@2023-11-01' = { name: 'pe' }
resource nsg 'Microsoft.Network/networkSecurityGroups@2023-11-01' = {
  name: 'nsg'
  properties: {
    securityRules: [
      { properties: { sourceAddressPrefix: '0.0.0.0/0', destinationPortRange: '5432' } }
    ]
  }
}
""",
            encoding="utf-8",
        )
        tf = temp_dir / "broken.tf"
        tf.write_text(
            """
terraform {}
data "aws_iam_policy_document" "p" {
  statement {
    actions = ["*"]
    resources = ["*"]
    condition {
      test = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = ["repo:acme/*"]
    }
  }
}
""",
            encoding="utf-8",
        )
        v = val_mod.CloudIacValidator()
        assert not v.validate_paths([temp_dir])
        codes = {f.code for f in v.findings}
        assert {"IAC-SEC-001", "IAC-SEC-002", "IAC-SEC-003", "IAC-NET-001", "IAC-OIDC-001", "IAC-TF-001"} <= codes


class TestPrivateNetworkPlanner:
    @pytest.mark.parametrize("cloud", ["azure", "aws", "gcp"])
    def test_non_overlapping_subnets_across_clouds(self, cloud):
        plan = net_mod.build_network_plan(cloud, "10.80.0.0/16", ["keyvault", "postgres", "secretsmanager", "cloudsql"])
        assert len(plan.subnets) >= 3
        assert len(plan.endpoints) >= 1


class TestPluginReferencesAndAgents:
    def test_v110_reference_guides_and_agent_contracts_exist(self):
        assert SHARED_VER_REF.is_file()
        assert GOV_GCP_REF.is_file()
        ver_text = SHARED_VER_REF.read_text(encoding="utf-8")
        gov_text = GOV_GCP_REF.read_text(encoding="utf-8")
        assert "password_wo" in ver_text and "avm/res/" in ver_text
        assert "mock_provider" in gov_text and "infracost" in gov_text and "checkov" in gov_text

        for agent_md in sorted((PLUGIN_ROOT / "agents").glob("*.md")):
            txt = agent_md.read_text(encoding="utf-8")
            assert "Skill" in txt
            assert "effort:" in txt
            assert "${CLAUDE_PLUGIN_ROOT}" in txt


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook test")
class TestCloudIacHook:
    def test_hook_flags_missing_private_dns_group_on_bicep_edit(self, temp_dir):
        f = temp_dir / "storage.bicep"
        f.write_text("resource pe 'Microsoft.Network/privateEndpoints@2023-11-01' = { name: 'blob-pe' }\n", encoding="utf-8")
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(f)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "IAC-NET-001" in out["hookSpecificOutput"]["additionalContext"]

    def test_hook_stays_silent_on_secrets_officer_principal_id_and_flags_jsonencode_iam(self, temp_dir):
        ok_bicep = temp_dir / "rbac.bicep"
        ok_bicep.write_text(
            "param secretsOfficerPrincipalId string\nparam keyVaultSecretName string = 'kv-sec'\n",
            encoding="utf-8",
        )
        proc_ok = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(ok_bicep)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_ok.returncode == 0
        assert proc_ok.stdout.strip() == ""

        bad_tf = temp_dir / "bad_iam.tf"
        bad_tf.write_text(
            """
terraform {}
variable "api_key" {
  type    = string
  default = "sk-live-secret"
}
resource "azurerm_role_assignment" "owner" {
  role_definition_name = "Owner"
}
resource "aws_iam_role_policy" "wild" {
  policy = jsonencode({
    Statement = [{ Effect = "Allow", Action = "*", Resource = "*" }]
  })
}
""",
            encoding="utf-8",
        )
        proc_bad = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(bad_tf)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_bad.returncode == 0
        ctx = json.loads(proc_bad.stdout)["hookSpecificOutput"]["additionalContext"]
        assert "IAC-TF-001" in ctx
        assert "IAC-SEC-001" in ctx
        assert "IAC-SEC-002" in ctx
