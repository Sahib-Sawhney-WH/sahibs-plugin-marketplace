---
description: "Scaffold zero-trust Azure Bicep or OpenTofu/Terraform (1.11+) workspace with encrypted state locking, .tftest.hcl tests, and CI gates"
---

# `/cloud-iac:init` - Scaffold Zero-Trust IaC Workspace

Workspace target & cloud stack: `$ARGUMENTS`.

## Procedural Checklist

1. **Select Stack & Load Reference Baselines**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md` and activate either `cloud-iac:iac-azure-bicep-and-avm` (`${CLAUDE_PLUGIN_ROOT}/skills/iac-azure-bicep-and-avm/SKILL.md`) or `cloud-iac:iac-opentofu-and-terraform` (`${CLAUDE_PLUGIN_ROOT}/skills/iac-opentofu-and-terraform/SKILL.md`).
2. **Plan Private VNet / VPC Subnets & DNS First**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-private-networking-and-dns/scripts/plan_private_network.py" --cloud <azure|aws|gcp> --cidr 10.40.0.0/16 --services <services>` to allocate non-overlapping compute and Private Endpoint subnets.
3. **Scaffold Modular Directory Structure & Encrypted State**:
   - **OpenTofu / Terraform (`>= 1.11.0`)**: Create `versions.tf` (pinned `required_version` + `~>` providers + encrypted remote backend with `use_lockfile = true` / `use_azuread_auth = true` / GCS KMS), `main.tf`, `variables.tf` (`sensitive = true` + `ephemeral = true` on secrets), `outputs.tf`, `envs/{dev,prod}.tfvars`, and `tests/unit.tftest.hcl` (`mock_provider`).
   - **Azure Bicep (`>= 0.32+`)**: Create `main.bicep` (pinned `br/public:avm/*` modules, `@secure()` credential params, `privateDnsZoneGroups`), `modules/`, and `envs/{dev,prod}.bicepparam`.
4. **Wire OIDC CI Governance & Run Initial Audit**:
   - Add `.github/workflows/iac-governance.yml` (OIDC read-only `plan` + `tflint`/`trivy`/`checkov`/`infracost diff` -> environment-gated `apply`) from `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md`.
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .` and confirm `PASSED` with `0` findings.
