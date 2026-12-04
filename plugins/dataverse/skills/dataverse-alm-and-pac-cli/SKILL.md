---
name: dataverse-alm-and-pac-cli
description: "Manages Microsoft Power Platform Application Lifecycle Management (ALM) with pac CLI (pac auth, pac solution init/clone/export/unpack/pack/import/check), Managed vs Unmanaged solutions, Environment Variables, Connection References, and OIDC CI/CD."
---

# Enterprise Dataverse ALM & Power Platform CLI (`pac`)

## 1. Golden ALM Rules
1. **Source of Truth = Unpacked Git Repository**: Develop in an isolated Dev environment inside an **Unmanaged** solution with a custom publisher prefix (`contoso_`, never `new_`), unpack to Git (`--packagetype Both`), and import **Managed** solutions (`_managed.zip`) into QA, UAT, and Production.
2. **Segmented Solutions**: Separate core data model (`ContosoCoreData`) from flows/apps (`ContosoAutomations`) when release cadences differ, and use `--stage-and-upgrade` (`ImportSolutionAsync`) so obsolete components are cleanly removed on upgrade.
3. **Zero Hardcoded Environment Config**: External URLs, Azure resource IDs, and Key Vault secret pointers go in **Environment Variables** (with `<defaultvalue>` omitted/sanitized for secrets!); Power Automate connector bindings go in **Connection References** injected at import time via `--settings-file`.

---

## 2. Essential `pac` CLI Workflow

```bash
# 1. Authenticate (Interactive for dev, Service Principal / Federated OIDC for CI)
pac auth create --environment https://contoso-dev.crm.dynamics.com

# 2. Initialize or clone solution into Git-friendly source layout
pac solution init --publisher-name Contoso --publisher-prefix contoso
# Or clone existing cloud solution directly as MSBuild .cdsproj:
pac solution clone --name ContosoCore --outputDirectory ./solutions/ContosoCore --packagetype Both

# 3. Export & Unpack latest changes from Dev into Git
pac solution export --name ContosoCore --path ./out/ContosoCore.zip --managed false
pac solution export --name ContosoCore --path ./out/ContosoCore_managed.zip --managed true
pac solution unpack --zipfile ./out/ContosoCore.zip --folder ./src/ContosoCore --packagetype Both --allowDelete true

# 4. Run static Power Apps Solution Checker + local XML validator
python "${CLAUDE_SKILL_DIR}/../dataverse-review-and-validate/scripts/validate_dataverse_xml.py" ./src/ContosoCore
pac solution check --path ./out/ContosoCore_managed.zip --geo UnitedStates

# 5. Generate & populate target Deployment Settings JSON (Connection References + Env Vars)
pac solution create-settings --solution-zip ./out/ContosoCore_managed.zip --settings-file ./config/prod.deploymentsettings.json

# 6. Import Managed Solution into Prod with Stage-for-Upgrade & Activate Plug-ins/Flows
pac solution import --path ./out/ContosoCore_managed.zip \
  --settings-file ./config/prod.deploymentsettings.json \
  --activate-plugins true \
  --force-overwrite false \
  --stage-and-upgrade true \
  --async true
```

---

## References
- [references/github-actions-and-azure-devops.md](./references/github-actions-and-azure-devops.md) - Keyless Federated OIDC GitHub Actions & Azure DevOps YAML pipelines (`microsoft/powerplatform-actions`) and Deployment Settings JSON schema
- [references/bpf-business-rules-power-pages-and-data-migration.md](./references/bpf-business-rules-power-pages-and-data-migration.md) - Business Process Flows stage-transition entity model, Business Rules scope gotchas, Power Pages Web API + Table Permissions security, and `pac data export/import` reference data ALM
