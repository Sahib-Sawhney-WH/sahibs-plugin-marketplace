# Keyless OIDC GitHub Actions & Deployment Settings Reference

## 1. Deployment Settings JSON Schema (`prod.deploymentsettings.json`)

```json
{
  "EnvironmentVariables": [
    {
      "SchemaName": "contoso_ErpBaseUrl",
      "Value": "https://erp.contoso.com"
    },
    {
      "SchemaName": "contoso_ErpApiKeySecret",
      "Value": "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-prod/providers/Microsoft.KeyVault/vaults/kv-contoso-prod/secrets/erp-api-key"
    }
  ],
  "ConnectionReferences": [
    {
      "LogicalName": "contoso_sharedcommondataserviceforapps_01",
      "ConnectionId": "#{PROD_DATAVERSE_CONNECTION_ID}#",
      "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_commondataserviceforapps"
    }
  ]
}
```
> **Security Note (`DSOL-003`)**: Dataverse `Secret` environment variables (`type = 100000005`) store the **Azure Key Vault resource path** (above), never the raw secret string! Grant the **`Dataverse`** first-party service principal (`00000007-0000-0000-c000-000000000000`) `Key Vault Secrets User` RBAC on the Key Vault.

---

## 2. GitHub Actions Managed Solution Release Pipeline (Federated OIDC - Zero Secrets!)

```yaml
name: Deploy Managed Solution to Production

on:
  workflow_dispatch:

permissions:
  id-token: write
  contents: read

jobs:
  pack-and-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-dotnet@v4
        with:
          dotnet-version: "8.0.x"

      - name: Install Power Platform CLI
        run: dotnet tool install --global Microsoft.PowerApps.CLI.Tool

      - name: Validate Unpacked Solution XML & Deployment Settings
        run: python plugins/dataverse/skills/dataverse-review-and-validate/scripts/validate_dataverse_xml.py ./src/ContosoCore

      - name: Pack Managed Solution
        run: |
          ~/.dotnet/tools/pac solution pack \
            --zipfile ./out/ContosoCore_managed.zip \
            --folder ./src/ContosoCore \
            --packagetype Managed

      - name: Azure Login via Federated OIDC
        uses: azure/login@v2
        with:
          client-id: ${{ vars.AZURE_CLIENT_ID }}
          tenant-id: ${{ vars.AZURE_TENANT_ID }}
          allow-no-subscriptions: true

      - name: Import Managed Solution via Federated Credentials
        uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          environment-url: ${{ vars.PROD_DATAVERSE_URL }}
          app-id: ${{ vars.AZURE_CLIENT_ID }}
          tenant-id: ${{ vars.AZURE_TENANT_ID }}
          use-oidc: true
          solution-file: ./out/ContosoCore_managed.zip
          deployment-settings-file: ./config/prod.deploymentsettings.json
          stage-and-upgrade: true
          activate-plugins: true
```
