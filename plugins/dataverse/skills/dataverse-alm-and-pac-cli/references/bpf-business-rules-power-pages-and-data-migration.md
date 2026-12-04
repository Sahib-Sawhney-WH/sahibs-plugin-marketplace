# Business Process Flows, Business Rules, Power Pages & Reference Data ALM

## 1. Business Process Flows (BPF) Entity Model & Stage Transitions

Every activated **Business Process Flow** (`workflow` with `category = 4`) provisions its own **backing custom Dataverse table** (for example `contoso_dealapprovalbpf`, primary key `businessprocessflowinstanceid`) that tracks per-record stage progression independently of the target table.

### Key Backing-Table Columns
- `_bpf_<primaryentity>id_value`: Lookup binding the BPF instance to the target record (e.g. `_bpf_opportunityid_value`).
- `_activestageid_value`: Lookup to `processstage` (`processstages`) indicating the current stage.
- `traversedpath`: Comma-delimited ordered list of visited `processstageid` GUIDs (required for UI chevron rendering).
- `statecode` / `statuscode`: `0 / 1` (`Active`), `1 / 2` (`Finished`), `1 / 3` (`Aborted`).

### Advancing a BPF Stage via Web API (`v9.2`)
```http
# 1. Locate the active BPF instance for an Opportunity
GET /api/data/v9.2/contoso_dealapprovalbpfs?$select=businessprocessflowinstanceid,traversedpath,_activestageid_value&$filter=_bpf_opportunityid_value eq 11111111-1111-1111-1111-111111111111 and statecode eq 0

# 2. Move to the next stage AND append the new stage GUID to traversedpath
PATCH /api/data/v9.2/contoso_dealapprovalbpfs(22222222-2222-2222-2222-222222222222)
Content-Type: application/json
If-Match: *

{
  "activestageid@odata.bind": "/processstages(33333333-3333-3333-3333-333333333333)",
  "traversedpath": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa,33333333-3333-3333-3333-333333333333"
}
```
> **BPF ALM & Security Gotcha**: Because each BPF is a real Dataverse table, custom **Security Roles MUST grant `Read`, `Create`, `Write`, and `AppendTo` privileges on the BPF table itself**, and both the BPF definition, its backing table, and the updated Security Role must ship in the solution (otherwise users hit `0x80040220` `prvReadcontoso_dealapprovalbpf` in QA/Prod).

---

## 2. Business Rules Scope Gotchas & Execution Boundaries

| Business Rule Scope | Runs In Model-Driven Forms? | Runs on Web API / SDK / Power Automate / Bulk Import? | UI-Only Actions (`Show/Hide`, `Set Focus`, `Lock/Unlock`)? |
| :--- | :--- | :--- | :--- |
| **Specific Form** | Yes (that single form only) | **No** (client JS only!) | Yes |
| **All Forms** | Yes (all model-driven forms) | **No** (client JS only!) | Yes |
| **Entity (`Table`)** | Yes (both form JS & server) | **Yes** (synchronous server pipeline) | **No** (`Set Field Value`, `Set Business Required`, `Set Default`, `Show Error Message` only) |

### Production Gotchas
1. **Form-Scope Security Blind Spot**: Never enforce data integrity or compliance rules with `All Forms` scope - Web API callers, Python/.NET integrations, Canvas Apps, and Excel imports bypass form scripts completely! Use **Entity (`Table`) scope** or a synchronous `PreValidation`/`PreOperation` C# `IPlugin`.
2. **Missing Form Controls**: Form-scoped Business Rules silently fail to evaluate if any referenced column is absent from the form XML (add required hidden columns to the form or switch to Entity scope).
3. **Execution Order**: On Model-Driven forms, system Business Rules execute *before* custom `OnLoad`/`OnChange` TypeScript handlers; avoid competing writes to the same attribute across Business Rules and `Xrm` scripts.

---

## 3. Power Pages Web API (`/_api/`) & Table Permissions Security

Power Pages authenticates external portal visitors as Dataverse **`contact`** rows (not `systemuser` Security Roles) and enforces a strict **default-deny** security model across three mandatory layers:

1. **Table Permissions (`adx_entitypermission`) + Web Roles**:
   - Scope every permission explicitly: `Global`, `Contact` (records linked directly to signed-in `contact`), `Account` (records linked to signed-in contact's `parentcustomerid`), `Parent` (chained child records such as `Order -> Order Line`), or `Self` (the user's own `contact` row).
   - Bind permissions to `Authenticated Users` or custom **Web Roles**; never attach `Write`/`Delete` or PII `Read` permissions to `Anonymous Users`.
2. **Explicit Site Settings Allowlist**:
   - `Webapi/<logical_table>/enabled` = `true`
   - `Webapi/<logical_table>/fields` = `contoso_name,contoso_status,createdon` (explicit comma-separated allowlist; only use `*` in non-sensitive sandboxes).
3. **Anti-CSRF Token (`__RequestVerificationToken`)**:
   - Portal `/_api/<entityset>` calls require the portal anti-forgery token retrieved via `window.shell.getTokenDeferred()` on `POST`, `PATCH`, and `DELETE`.

### Power Pages Solution-Aware CLI (`Enhanced Data Model`)
```bash
# Download Power Pages site metadata into source control (Enhanced Data Model = modelVersion 2)
pac pages download --path ./powerpages/contoso-portal --webSiteId <website-guid> --modelVersion 2

# Upload via Deployment Profile (dev / qa / prod) in CI/CD
pac pages upload --path ./powerpages/contoso-portal --modelVersion 2 --deploymentProfile prod
```

---

## 4. Schema-Driven Reference Data ALM (`pac data export` / `pac data import`)

Lookup/configuration reference rows (for example `contoso_country`, `contoso_taxschedule`, `contoso_slapolicy`) do not belong in Solutions, yet naive CSV imports generate **new random GUIDs** per environment - breaking hard-referenced GUIDs in views, workflows, and portals!

Use **Configuration Migration (`CMT`)** via `pac data` to preserve deterministic primary key GUIDs across Dev, QA, UAT, and Production:

```bash
# 1. After authoring data_schema.xml (withcmt / pac tool cmt), export reference rows from Dev:
pac data export --schemaFile ./config/reference-data-schema.xml --dataFile ./out/refdata.zip --overwrite

# 2. Unpack data.xml + data_schema.xml into Git if desired, then import idempotently into QA/Prod:
pac data import --data ./out/refdata.zip --environment https://contoso-prod.crm.dynamics.com
```

### Reference Data Best Practices
- **Preserve Primary IDs & Upsert Keys**: By default, `pac data import` matches by primary GUID (and configurable `<entities><entity ...>` uniqueness fields in `data_schema.xml`) so re-running in CI/CD updates existing rows in place instead of duplicating records.
- **Suppress Plug-in Side Effects During Seed**: Add `disableplugins="true"` on `<entity>` nodes in `data_schema.xml` when seeding historical/reference rows that should not fire outbound notification plug-ins (requires `prvBypassCustomPlugins` / System Administrator on the deployment Service Principal).
- **Pipeline Ordering**: Run `pac solution import --stage-and-upgrade true --activate-plugins true` **first** so new tables/columns exist, then run `pac data import` as the post-solution seed step.
