---
description: "Scaffold or upgrade Power Apps Component Framework (PCF) Virtual React + Fluent UI v9 controls and TypeScript Xrm.WebApi form scripts"
argument-hint: "[control_or_form_name]"
---

# `/dataverse:pcf` - Virtual PCF Controls & Model-Driven TypeScript

Build modern PCF controls or Unified Interface TypeScript form/command scripts (load the `dataverse-pcf-and-client-scripts` skill).

## Workflow
1. **Virtual PCF Controls**: Generate `pac pcf init --namespace <Prefix> --name <Control> --template field|dataset --framework react` with `control-type="virtual"` and `<platform-library name="React" version="16.14.0" />` + `Fluent` `9.46.2` in `ControlManifest.Input.xml`.
2. **Model-Driven Client Scripts**: Author `@types/xrm` TypeScript modules using `executionContext.getFormContext()`, async `Xrm.WebApi` with explicit `$select`, and `eventArgs.preventDefaultOnError()` (never `Xrm.Page` or sync XHR!).
3. **Verify**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/dataverse-review-and-validate/scripts/validate_dataverse_xml.py"` on `ControlManifest.Input.xml` and `python "${CLAUDE_PLUGIN_ROOT}/skills/dataverse-review-and-validate/scripts/validate_dataverse_code.py"` on `.ts`/`.tsx` files.
