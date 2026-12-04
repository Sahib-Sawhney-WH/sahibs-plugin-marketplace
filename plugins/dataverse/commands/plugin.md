---
description: "Author, package, or review stateless C# IPlugin classes, NuGet Plug-in Packages (.nupkg), Custom APIs, and Managed Identity FIC auth"
argument-hint: "[entity_and_stage_or_custom_api]"
---

# `/dataverse:plugin` - Server-Side C# `IPlugin` & Custom API Builder

Build or refactor server-side Dataverse plug-ins and Custom APIs (`skills/dataverse-plugins-and-custom-apis/SKILL.md`).

## Guardrails Enforced
1. **Stateless Singleton (`DDV-PLG-001`)**: `private readonly` constructor config fields only - zero mutable instance fields!
2. **Stage Discipline (`DDV-PLG-002`)**: Mutate `Target` directly in Stage 20 `PreOperation` (never call `service.Update(target)` in `PreOperation`); set explicit **Filtering Attributes** and check `context.Depth` in `PostOperation`.
3. **Query & Sandbox Safety (`DDV-ODATA-002`, `DDV-PLG-003`)**: Explicit `new ColumnSet(...)` (never `ColumnSet(true)`), `<=15s` outbound timeouts, `IManagedIdentityService` (`pac managed-identity`) instead of hardcoded secrets, and `InvalidPluginExecutionException` for user-facing validation errors.
4. **Verify**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/dataverse-review-and-validate/scripts/validate_dataverse_code.py" <path>` on generated `.cs` files.
