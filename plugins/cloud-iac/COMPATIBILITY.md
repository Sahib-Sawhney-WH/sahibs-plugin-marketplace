# Cloud IaC Plugin Compatibility (`v1.1.0`)

Targets **Azure Bicep (`0.32+` / `0.29+` floor + `.bicepparam` + Azure Verified Modules `br/public:avm/*`)**, **OpenTofu (`>= 1.11.0` for `ephemeral`, `*_wo` write-only secrets & native state encryption; `>= 1.8.0` floor)**, and **Terraform (`>= 1.11.0` for `*_wo` write-only attributes & GA S3 `use_lockfile`; `>= 1.9.0` floor)** across **Azure (`azurerm ~> 4.18`, `azapi ~> 2.2`), AWS (`aws ~> 5.80`), and Google Cloud (`google ~> 6.18`)**.

| Tooling | Recommended Baseline | Avoid |
| :--- | :--- | :--- |
| **Azure Bicep** | Bicep CLI `>= 0.32`, `.bicepparam`, AVM (`br/public:avm/res/*`), `@secure()` | Legacy ARM JSON templates, un-grouped Private Endpoints (`IAC-NET-001`), `Owner` RBAC |
| **OpenTofu / Terraform** | `>= 1.11.0` (`ephemeral` + `*_wo` secrets, S3 `use_lockfile = true`, `.tftest.hcl` `mock_provider`) | `local-exec` provisioners, manual `state rm`, unpinned `terraform {}` (`IAC-TF-001`) |
| **CI/CD Governance & FinOps** | OIDC pinned to `repo:<org>/<repo>:environment:<env>` + `tflint`, `trivy`, `checkov`, `conftest`, `infracost diff` | Long-lived static cloud keys, wildcard `repo:<org>/*` OIDC subjects (`IAC-OIDC-001`) |
