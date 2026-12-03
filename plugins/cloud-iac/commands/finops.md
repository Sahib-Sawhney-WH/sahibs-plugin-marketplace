---
description: "Audit cloud IaC for NAT Gateway data-transfer leaks, missing free Gateway Endpoints, un-tagged resources, and unbounded log retention"
---

# `/cloud-iac:finops` - IaC Cost & Tagging Optimization

Apply cost guardrails from `skills/iac-finops-and-tagging/SKILL.md`: add free S3/DynamoDB Gateway Endpoints, enforce `default_tags` / `commonTags`, set explicit log retention TTLs, and parameterize dev vs prod SKUs.
