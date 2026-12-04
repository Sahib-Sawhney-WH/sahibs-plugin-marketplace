# Cloud IaC Plugin Compatibility (`v1.0.1`)

Targets **Azure Bicep (`0.29+` + `.bicepparam` + Azure Verified Modules)**, **OpenTofu (`>= 1.8.0`; `>= 1.11.0` for `ephemeral` & write-only attributes)**, and **Terraform (`>= 1.9.0`; `>= 1.11.0` for `_wo` write-only attributes & GA S3 `use_lockfile`)** across **Azure, AWS, and Google Cloud**.

| Tooling | Recommended Baseline | Avoid |
| :--- | :--- | :--- |
| **Azure Bicep** | Bicep CLI `>= 0.29`, `.bicepparam`, AVM (`br/public:avm/...`), `@secure()` | Legacy ARM JSON templates, un-grouped Private Endpoints (`IAC-NET-001`) |
| **OpenTofu / Terraform** | `>= 1.11.0` (`ephemeral` + `_wo` secrets, S3 `use_lockfile = true`), `moved`/`import`/`removed`/`check` (`>= 1.8`/`1.9`) | `local-exec` provisioners, manual `state rm`, unpinned providers |
| **CI/CD Auth** | OIDC Workload Identity Federation pinned to `repo:<org>/<repo>:environment:<env>` | Long-lived static cloud keys, wildcard `repo:<org>/*` OIDC subjects |
