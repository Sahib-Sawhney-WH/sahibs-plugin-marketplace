---
name: iac-state-and-cicd-governance
description: "Enforce IaC CI/CD governance, native terraform/tofu test (.tftest.hcl) mock_provider suites, tflint/Trivy/Checkov/Conftest/Infracost PR gates, and GCP Workload Identity + PSC blueprints."
---

# IaC State Governance, Native `.tftest.hcl` Suites & Multi-Scanner CI/CD

Automate end-to-end IaC delivery pipelines that pair encrypted, locked remote state with offline `.tftest.hcl` unit testing, policy-as-code plan gates, and PR FinOps cost diffs.

## References
- **GCP WIF + PSC + Cloud Run/GKE blueprint, `.tftest.hcl` `mock_provider` tests & GitHub Actions scanner/FinOps pipeline**: [gcp-testing-scanners-and-finops.md](./references/gcp-testing-scanners-and-finops.md)
- **CLI/provider version floors (`1.11+` `ephemeral` / `*_wo` / state encryption) & forbidden IaC patterns**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)
- **Private DNS Zone catalog & `IAC-*` static rule definitions**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)

---

## Core Governance Workflow

1. **Credential-Free Unit & Policy Testing (`tofu test` / `terraform test`)**:
   - Place `tests/*.tftest.hcl` files alongside every module using `mock_provider "<aws|azurerm|google>" {}` and `command = plan` assertions.
   - Assert security invariants (`deletion_protection == true`, `ipv4_enabled == false`, `publicly_accessible == false`), mandatory FinOps tags/labels, and negative `expect_failures = [var.<input>]` cases in `< 2` seconds offline.
2. **Layered Static & Plan-JSON Scanners**:
   - **Pre-Plan Static Gates**: Run `validate_iac.py`, `tofu fmt -check`, `tofu validate`, `tflint --recursive`, `trivy config --severity HIGH,CRITICAL`, and `checkov -d . --framework terraform,bicep`.
   - **Post-Plan OPA & FinOps Gates**: Render `tofu show -json tfplan.binary > tfplan.json`, block stateful `delete` actions via `conftest test tfplan.json`, and post monthly cost deltas with `infracost diff --path=tfplan.json`.
3. **Split OIDC Plan vs Gated Production Apply**:
   - Bind PR workflows to a read-only OIDC role (`repo:<org>/<repo>:pull_request`) and restrict `apply` to a protected `production` GitHub Environment (`repo:<org>/<repo>:environment:production`) with required human reviewers.
