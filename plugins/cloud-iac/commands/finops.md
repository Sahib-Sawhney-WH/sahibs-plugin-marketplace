---
description: "Audit cloud IaC for Infracost deltas, NAT Gateway data-transfer leaks, missing free Gateway Endpoints, tags, and log TTLs"
---

# `/cloud-iac:finops` - IaC Cost, Tagging & `infracost diff` Audit

Target directory: `$ARGUMENTS` (defaults to `.`).

## Procedural Checklist

1. **Load FinOps Guardrails & CI Reference**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-finops-and-tagging/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md`.
2. **Eliminate Avoidable Data-Transfer & Idle-Gateway Charges**:
   - Verify AWS VPCs attach free `s3` and `dynamodb` Gateway Endpoints (`vpc_endpoint_type = "Gateway"`) to private route tables so image pulls and backups bypass `$0.045/GB` NAT Gateway fees.
   - Verify GCP subnets enable `private_ip_google_access = true` and non-prod environments avoid multi-AZ NAT Gateways where single-AZ suffices.
3. **Audit Cost-Allocation Tags, Retention TTLs & Environment SKUs**:
   - Require `environment`, `service`, `owner`, `cost_center`, and `managed_by` across AWS `default_tags`, Azure `commonTags`, and GCP `common_labels`.
   - Enforce explicit `retention_in_days` on CloudWatch Log Groups / Log Analytics workspaces and lifecycle rules on object storage buckets.
   - Parameterize HA replicas (`multi_az`, `ZoneRedundant`, `REGIONAL`) and Premium tiers for `prod` while defaulting `dev` to burstable single-zone SKUs.
4. **Quantify Monthly Cost Impact & Validate**:
   - Run `infracost breakdown --path ${ARGUMENTS:-.}` (or wire `infracost diff --path=tfplan.json` in GitHub Actions) and run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" ${ARGUMENTS:-.}` before presenting ranked monthly `$` savings.
