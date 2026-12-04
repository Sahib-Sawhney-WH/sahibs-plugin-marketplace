# Cloud IaC - Zero-Trust Bicep, OpenTofu/Terraform & Private Networking Plugin (`v1.0.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Zero-Trust Azure Bicep (AVM), OpenTofu & Terraform** plugin across **Azure, AWS, and Google Cloud** for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Eliminates first-deploy cloud networking and security failures: Private Endpoints missing `privateDnsZoneGroups`, hallucinated `privatelink.*` DNS zones, overlapping subnet CIDRs, un-decorated Bicep secrets, wildcard `repo:org/*` OIDC CI/CD federation, `0.0.0.0/0` admin/DB exposure, and destructive state refactors.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install cloud-iac@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/cloud-iac
```

---

## What's Inside (`v1.0.1`)

- **8 Modular Skills**: `iac-azure-bicep-and-avm`, `iac-opentofu-and-terraform`, `iac-private-networking-and-dns`, `iac-iam-and-oidc-cicd`, `iac-state-refactoring-and-drift`, `iac-finops-and-tagging`, `iac-review-and-validate`, and `cloud-iac-shared`.
- **10 Slash Commands**: `/cloud-iac:init`, `/cloud-iac:network`, `/cloud-iac:bicep`, `/cloud-iac:tofu`, `/cloud-iac:oidc`, `/cloud-iac:refactor`, `/cloud-iac:audit`, `/cloud-iac:finops`, `/cloud-iac:dns-debug`, `/cloud-iac:import`.
- **5 Specialized Subagents**: `bicep-avm-architect`, `tofu-terraform-engineer`, `private-network-planner`, `iam-oidc-auditor`, `finops-iac-reviewer`.
- **CLI Tools & Guardrail Hook**: `plan_private_network.py`, `validate_iac.py`, and `hooks/post-edit-guardrail.mjs`.
