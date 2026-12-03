---
description: "Manage Power Platform ALM with pac CLI (solution init, export, unpack, pack, import, check, Deployment Settings JSON & OIDC CI/CD)"
argument-hint: "[init|unpack|pack|settings|cicd]"
---

# `/dataverse:solution` — Enterprise Power Platform ALM & CI/CD

Automate Dataverse solution packaging, source control unpacking, and keyless OIDC deployments (`skills/dataverse-alm-and-pac-cli/SKILL.md`).

## Capabilities
1. **Solution Source Control**: Initialize custom publisher solutions (never `new_`), export Both (`Unmanaged` + `Managed`), and unpack cleanly via `pac solution unpack --packagetype Both --allowDelete true`.
2. **Deployment Settings JSON**: Generate and validate `deploymentsettings.json` mapping **Connection References** and **Azure Key Vault-backed Secret Environment Variables** (zero plaintext secrets in Git!).
3. **CI/CD Pipelines**: Generate GitHub Actions (`microsoft/powerplatform-actions` with `use-oidc: true`) or Azure DevOps pipelines with `validate_dataverse_xml.py` + `pac solution check` quality gates and `--stage-and-upgrade`.
