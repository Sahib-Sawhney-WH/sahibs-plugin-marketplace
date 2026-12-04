---
description: "Manage Power Platform ALM with pac CLI (solution init, export, unpack, pack, import, check, Deployment Settings JSON, reference data migration & OIDC CI/CD)"
argument-hint: "[init|unpack|pack|settings|data|cicd]"
---

# `/dataverse:solution` - Enterprise Power Platform ALM & CI/CD

Automate Dataverse solution packaging, source control unpacking, reference data migration, and keyless OIDC deployments (load the `dataverse-alm-and-pac-cli` skill).

## Capabilities
1. **Solution Source Control**: Initialize custom publisher solutions (never `new_`), export Both (`Unmanaged` + `Managed`), and unpack cleanly via `pac solution unpack --packagetype Both --allowDelete true`.
2. **Deployment Settings & Reference Data**: Generate and validate `deploymentsettings.json` mapping **Connection References** and **Azure Key Vault-backed Secret Environment Variables** (zero plaintext secrets in Git!), and export/import deterministic lookup configuration data via `pac data export` / `pac data import`.
3. **CI/CD Pipelines**: Generate GitHub Actions (`microsoft/powerplatform-actions` with `use-oidc: true`) or Azure DevOps pipelines with `python "${CLAUDE_PLUGIN_ROOT}/skills/dataverse-review-and-validate/scripts/validate_dataverse_xml.py"` + `pac solution check` quality gates and `--stage-and-upgrade`.
