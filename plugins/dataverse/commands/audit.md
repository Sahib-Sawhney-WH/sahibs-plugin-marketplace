---
description: "Audit Dataverse Python/C#/TS code, OData queries, C# IPlugin classes, PCF manifests, and Solution XML for bugs, throttling, and security leaks"
argument-hint: "[path]"
---

# `/dataverse:audit` - Full Dataverse Code, Plug-in & Solution Audit

Run automated static validators and expert code review across a Dataverse / Dynamics 365 / Power Platform codebase (load the `dataverse-review-and-validate` skill).

## Workflow
1. **Automated Static Scans**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/dataverse-review-and-validate/scripts/validate_dataverse_code.py" .
   python "${CLAUDE_PLUGIN_ROOT}/skills/dataverse-review-and-validate/scripts/validate_dataverse_xml.py" .
   ```
   Detects `AADSTS500011` OAuth scopes (`DDV-AUTH-001`), hardcoded secrets (`DDV-AUTH-002`), retired v0 SDK calls (`DDV-PY-001`), event-loop blocking (`DDV-PY-002`), invalid `_field_value@odata.bind` (`DDV-ODATA-001`), `ColumnSet(true)` / `SELECT *` (`DDV-ODATA-002`), singular Web API URLs (`DDV-ODATA-003`), stateful C# `IPlugin` fields (`DDV-PLG-001`), missing `context.Depth` guards (`DDV-PLG-002`), un-timed plug-in HTTP (`DDV-PLG-003`), `Xrm.Page` / sync XHR (`DDV-JS-001`), `new_` publisher prefixes (`DSOL-002`), committed secret env vars (`DSOL-003`), and virtual PCF manifest bugs (`DPCF-001..002`).
2. **Structured Report**: Emit findings in the canonical format (`"${CLAUDE_PLUGIN_ROOT}/skills/dataverse-shared/review-report-format.md"`) without exposing secret values. Only edit files if explicitly asked to fix findings.
