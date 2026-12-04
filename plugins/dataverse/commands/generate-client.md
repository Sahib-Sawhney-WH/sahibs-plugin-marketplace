---
description: "Generate strongly-typed Python (Pydantic v2 + AsyncDataverseClient v1.2+), .NET (pac modelbuilder), or TypeScript Dataverse clients"
argument-hint: "<table_name> [--lang python|dotnet|ts]"
---

# `/dataverse:generate-client` - Typed Dataverse Client Generator

Generate strongly-typed models and repository clients from live Dataverse metadata or schema definitions (load the `dataverse-sdk` skill).

## Workflow
1. **Fetch Metadata**: Call `dataverse_get_table_info` to inspect `LogicalName`, `SchemaName`, `EntitySetName`, `PrimaryIdAttribute`, `Attributes`, and `Keys` (Alternate Keys).
2. **Generate Idiomatic Client**:
   - **Python (default)**: Generate Pydantic v2 models + async/sync repository targeting `PowerPlatform-Dataverse-Client>=1.2.0` (`AsyncDataverseClient` / `DataverseClient` `client.records` namespace, explicit `select=[...]`, and `@odata.bind` helpers).
   - **.NET**: Run or emit `pac modelbuilder build --entitynamesfilter <table>` + `ServiceClient` repository (`Microsoft.PowerPlatform.Dataverse.Client.AzAuth`).
   - **TypeScript**: Emit interfaces + `DataverseRestClient` (`@azure/identity` with root `https://<org>.crm.dynamics.com/.default` scope) or `@types/xrm` form models.
