---
description: "Scaffold a production FastAPI microservice, DataFrame/Delta ETL pipeline, .NET ServiceClient worker, C# IPlugin package, or Virtual PCF control"
argument-hint: "[project_name]"
---

# `/dataverse:scaffold-app` - Production Project Scaffolder

Scaffold a clean, keyless-auth Dataverse project following `"${CLAUDE_PLUGIN_ROOT}/rules/AGENTS.md"`:

## Supported Templates
1. **Python FastAPI Service (`AsyncDataverseClient` v1.2+)**: Lifespan connection pool, `DefaultAzureCredential`, Pydantic v2 DTOs, explicit `$select`, `429 Retry-After` middleware, and `pytest` unit test harness (load `dataverse-python-apps`).
2. **Python Change Tracking Delta / DataFrame ETL**: Incremental `Prefer: odata.track-changes` `@odata.deltaLink` cursor sync + `UpsertMultiple` (load `dataverse-queries`).
3. **.NET 8/9 Worker or Web API (`ServiceClient` + `AzAuth`)**: Singleton `ServiceClient`, `Clone()` concurrency scaled by `RecommendedDegreesOfParallelism` (`x-ms-dop-hint`), and `pac modelbuilder` script (load `dataverse-sdk`).
4. **C# Dependent Assembly Plug-in Package (`.nupkg`)**: Stateless `IPlugin` + `pac plugin init` + Managed Identity FIC pattern (load `dataverse-plugins-and-custom-apis`).
5. **Virtual React + Fluent UI v9 PCF Control**: `pac pcf init --framework react` with host `<platform-library>` sharing (load `dataverse-pcf-and-client-scripts`).
