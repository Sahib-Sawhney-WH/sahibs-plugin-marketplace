---
name: dataverse-review-and-validate
description: "Audits and validates Microsoft Dataverse Python, C# (ServiceClient & IPlugin), TypeScript (Xrm.WebApi & PCF), OData queries, Solution.xml, Environment Variables, and Deployment Settings using automated CLI scripts."
---

# Dataverse Code, Plug-in, OData, PCF & Solution ALM Validator

Performs read-only static reviews across Microsoft Dataverse & Dynamics 365 projects AND provides automated Python CLI validators (`validate_dataverse_code.py` and `validate_dataverse_xml.py`).

## Workflow

0. **Establish Project Context & Pinned SDK Versions First**:
   - Inspect `pyproject.toml` / `requirements*.txt` (`PowerPlatform-Dataverse-Client` `>=1.0.0` GA namespaces vs intentionally pinned `<1.0` beta), `.csproj` (`net462` `IPlugin` assembly vs `net8.0+` `ServiceClient`), `ControlManifest.Input.xml` (`virtual` vs `standard` PCF), and unpacked `Solution.xml`.
1. **Run Automated Code & Solution XML Validators**:
   ```bash
   # Scan Python, C# (IPlugin & ServiceClient), OData, and JS/TS (Xrm.WebApi) files:
   python "${CLAUDE_SKILL_DIR}/scripts/validate_dataverse_code.py" .

   # Scan unpacked Solution.xml, Environment Variables, Deployment Settings JSON & PCF manifests:
   python "${CLAUDE_SKILL_DIR}/scripts/validate_dataverse_xml.py" .
   ```
2. **Load Targeted Audit Rules & Error Catalog**:
   - Consult [references/audit-rules.md](./references/audit-rules.md) (`DDV-AUTH-*`, `DDV-PY-*`, `DDV-ODATA-*`, `DDV-PLG-*`, `DDV-JS-*`, `DSOL-*`, `DPCF-*`), [../dataverse-sdk/references/sdk-v0-to-v1-migration-and-troubleshooting.md](../dataverse-sdk/references/sdk-v0-to-v1-migration-and-troubleshooting.md), and [../dataverse-shared/error-codes.md](../dataverse-shared/error-codes.md).
3. **Emit Canonical Report**:
   - Format findings strictly per [../dataverse-shared/review-report-format.md](../dataverse-shared/review-report-format.md). Never output secret values, and never modify files unless explicitly asked to fix findings.
