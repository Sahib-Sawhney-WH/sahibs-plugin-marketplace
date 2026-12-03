---
name: iac-finops-and-tagging
description: "Enforce cloud cost-allocation tags, eliminate NAT Gateway and cross-AZ data-transfer leaks with free Gateway Endpoints, and right-size non-prod vs prod SKUs."
---

# Cloud FinOps, Cost-Allocation Tagging & Data-Transfer Guardrails

Catch silent $5,000/month cloud bill traps directly inside Infrastructure-as-Code reviews.

---

## Top 4 IaC FinOps Rules

1. **Free Gateway Endpoints Before NAT Gateways (AWS)**:
   - Always attach free `aws_vpc_endpoint` (`vpc_endpoint_type = "Gateway"`) for **S3** and **DynamoDB** to private route tables so container image pulls and S3 backups do not pay `$0.045/GB` through NAT Gateways.
2. **Mandatory Default Tags**:
   - Configure provider-level `default_tags` (AWS) or Bicep `var commonTags` with `environment`, `service`, `owner`, `cost_center`, and `managed_by = "iac"`.
3. **Explicit Log & Backup Retention TTLs**:
   - Never leave `aws_cloudwatch_log_group` `retention_in_days` unset (defaults to **never expire**!); set `30` days in prod and `7` days in dev.
4. **Environment-Parameterized SKUs**:
   - Parameterize HA multi-zone replicas (`ZoneRedundant` / `multi_az = true`) for `prod` while defaulting `dev` to burstable single-zone SKUs.
