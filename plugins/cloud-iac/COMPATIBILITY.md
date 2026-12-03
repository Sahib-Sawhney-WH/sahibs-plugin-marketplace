# Cloud IaC Plugin Compatibility (`v1.0.0`)

Targets **Azure Bicep (`0.29+` + `.bicepparam` + Azure Verified Modules)**, **OpenTofu (`>= 1.8.0`)**, and **Terraform (`>= 1.9.0`)** across **Azure, AWS, and Google Cloud**.

| Tooling | Recommended Baseline | Avoid |
| :--- | :--- | :--- |
| **Azure Bicep** | Bicep CLI `>= 0.29`, `.bicepparam`, AVM (`br/public:avm/...`), `@secure()` | Legacy ARM JSON templates, un-grouped Private Endpoints (`IAC-NET-001`) |
| **OpenTofu / Terraform** | `>= 1.8` / `>= 1.9`, `moved`/`import`/`removed` blocks, encrypted state lock | `local-exec` provisioners, manual `state rm`, unpinned providers |
| **CI/CD Auth** | OIDC Workload Identity Federation pinned to `repo:<org>/<repo>:environment:<env>` | Long-lived static cloud keys, wildcard `repo:<org>/*` OIDC subjects |
