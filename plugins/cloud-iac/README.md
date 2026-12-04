# Cloud IaC - Zero-Trust Bicep, OpenTofu/Terraform & Private Networking Plugin (`v1.1.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Zero-Trust Azure Bicep (AVM), OpenTofu (`1.11+`) & Terraform (`1.11+`)** plugin across **Azure, AWS, and Google Cloud** for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Eliminates first-deploy cloud networking, security, and cost failures: Private Endpoints missing `privateDnsZoneGroups`, hallucinated `privatelink.*` DNS zones, overlapping subnet CIDRs, un-secured secret parameters/variables, `jsonencode({...})` wildcard IAM, `Owner`/`roles/owner` over-privilege, wildcard `repo:org/*` OIDC federation, `0.0.0.0/0` admin/DB exposure, NAT Gateway cost leaks, and destructive state refactors.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install cloud-iac@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/cloud-iac
```

---

## What's Inside (`v1.1.0`)

- **9 Modular Skills**: `iac-azure-bicep-and-avm`, `iac-opentofu-and-terraform`, `iac-private-networking-and-dns`, `iac-iam-and-oidc-cicd`, `iac-state-and-cicd-governance`, `iac-state-refactoring-and-drift`, `iac-finops-and-tagging`, `iac-review-and-validate`, and `cloud-iac-shared`.
- **Rich Multi-Cloud References**: CLI/provider version matrix (`1.11+` `ephemeral`, `*_wo` write-only secrets, OpenTofu state encryption, `avm/*`), forbidden IaC anti-patterns, complete GCP Workload Identity + Private Service Connect + Cloud Run/GKE blueprint, `.tftest.hcl` `mock_provider` unit suites, and GitHub Actions OIDC (`tflint` + `trivy config` + `checkov` + `conftest` + `infracost diff`) pipeline.
- **10 Procedural Slash Commands**: `/cloud-iac:init`, `/cloud-iac:network`, `/cloud-iac:bicep`, `/cloud-iac:tofu`, `/cloud-iac:oidc`, `/cloud-iac:refactor`, `/cloud-iac:audit`, `/cloud-iac:finops`, `/cloud-iac:dns-debug`, `/cloud-iac:import`.
- **5 Specialized Subagents**: `bicep-avm-architect`, `tofu-terraform-engineer`, `private-network-planner`, `iam-oidc-auditor`, `finops-iac-reviewer`.
- **Zero-FP CLI Tools & Live Guardrail Hook**: `plan_private_network.py`, `validate_iac.py`, and `hooks/post-edit-guardrail.mjs`.
