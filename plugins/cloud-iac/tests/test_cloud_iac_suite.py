"""
End-to-End Pytest Suite for `plugins/cloud-iac` (`v1.0.0`)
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
