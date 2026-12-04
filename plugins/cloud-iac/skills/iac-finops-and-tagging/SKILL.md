---
name: iac-finops-and-tagging
description: "Enforce cloud cost-allocation tags, gate PR cost deltas with Infracost (infracost diff), eliminate NAT Gateway data-transfer leaks with free Gateway Endpoints, and right-size SKUs."
---

# Cloud FinOps, `infracost diff` PR Gates & Cost-Allocation Tagging

Catch silent $5,000/month cloud bill traps directly inside Infrastructure-as-Code pull requests before `apply`.

## References
- **GitHub Actions `infracost diff` PR workflow & `.tftest.hcl` label assertions**: [gcp-testing-scanners-and-finops.md](../iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md)
- **Provider version floors & forbidden IaC patterns**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)

---

## Top 5 IaC FinOps Guardrails

1. **Automated PR Cost Deltas (`infracost breakdown` & `infracost diff`)**:
   - Export plan JSON (`tofu show -json tfplan.binary > tfplan.json`) and run `infracost diff --path=tfplan.json` on every PR so engineers see monthly `$` impact for NAT Gateways, provisioned IOPS, multi-AZ replicas, and Enterprise SKUs before merge.
2. **Free Gateway Endpoints Before NAT Gateways (AWS & GCP)**:
   - Always attach free `aws_vpc_endpoint` (`vpc_endpoint_type = "Gateway"`) for **S3** and **DynamoDB** to private route tables (and enable free `private_ip_google_access = true` on GCP subnets) so container pulls and object backups bypass `$0.045/GB` NAT Gateway processing charges.
3. **Mandatory Default Tags & Labels**:
   - Configure provider-level `default_tags` (AWS), `var commonTags` (Bicep), or `local.common_labels` (GCP) enforcing `environment`, `service`, `owner`, `cost_center`, and `managed_by`.
4. **Explicit Log & Backup Retention TTLs**:
   - Never leave `aws_cloudwatch_log_group` `retention_in_days` or Azure Log Analytics retention unset (CloudWatch defaults to **never expire**); set `30`-`90` days in `prod` and `7` days in `dev`.
5. **Environment-Parameterized SKUs**:
   - Parameterize HA multi-zone replicas (`ZoneRedundant`, `multi_az = true`, `REGIONAL`) strictly for `prod` while defaulting `dev` to burstable single-zone SKUs, verified via `.tftest.hcl` `mock_provider` unit assertions.
