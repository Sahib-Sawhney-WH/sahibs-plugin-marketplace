---
description: "Configure keyless GitHub Actions or Azure DevOps OIDC Workload Identity Federation to Azure, AWS, or GCP with strict subject pinning"
---

# `/cloud-iac:oidc` - Keyless OIDC CI/CD Federation & Plan/Apply Split

Target CI platform, repository, and cloud provider: `$ARGUMENTS`.

## Procedural Checklist

1. **Load OIDC Federation & Governance Blueprints**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-iam-and-oidc-cicd/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md`.
2. **Create Separate Read-Only `plan` and Environment-Gated `apply` Identities**:
   - Never share a single admin role across untrusted pull requests and `main` branch deployments, and never create static `aws_iam_access_key`, `AZURE_CREDENTIALS` client secrets, or `google_service_account_key` resources.
3. **Pin Exact `aud` and `sub` Trust Conditions (`IAC-OIDC-001`)**:
   - Forbid wildcard `repo:<org>/*` conditions completely.
   - **PR `plan` Identity**: Scope `sub` to `repo:<org>/<repo>:pull_request` (or read-only `plan` environment) with read/plan-only permissions.
   - **Production `apply` Identity**: Scope `sub` to `repo:<org>/<repo>:environment:production` backed by GitHub Environment required reviewers, granting least-privilege resource permissions (never `Owner`, `Contributor`, `roles/owner`, or `Action = "*"` + `Resource = "*"`).
4. **Scaffold CI Workflow & Validate Trust Policies**:
   - Emit `.github/workflows/iac-governance.yml` with `permissions: { id-token: write, contents: read, pull-requests: write }`, scanner/Infracost gates, and run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .` to confirm `0` `IAC-OIDC-001` or `IAC-SEC-002` findings.
