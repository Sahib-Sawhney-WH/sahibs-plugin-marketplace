# Microsoft Dataverse & Power Platform Master Plugin (`v2.1.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Production-grade Microsoft Dataverse (`Web API v9.2`), Dynamics 365, and Power Platform** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, GitHub Copilot, Windsurf, Cline, and OpenCode**.

Covers **22 resilient MCP tools** (auto-connect, keyless `DefaultAzureCredential`, `429 Retry-After` backoff, `DATAVERSE_READ_ONLY` audit mode), **Python (`PowerPlatform-Dataverse-Client` v1.x sync/async namespaces & DataFrames)**, **.NET (`ServiceClient`, `AzAuth` Managed Identity & `pac modelbuilder`)**, **Server-Side C# `IPlugin` & NuGet Plug-in Packages (`.nupkg` + `pac managed-identity` FIC)**, **PCF Virtual React + Fluent UI v9 Controls**, **Model-Driven TypeScript (`Xrm.WebApi`)**, **Power Platform CLI (`pac`) Enterprise ALM**, **Elastic Tables**, **Microsoft Fabric Link**, **Official Managed Dataverse MCP (`/api/mcp`) & Copilot Studio**, and **Real-Time `PostToolUse` Code & XML Guardrails**.

---

## Installation Across Coding Agents

### Claude Code (Marketplace)
```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install dataverse@sahibs-plugin-marketplace
```

### Universal Skills CLI (Claude Code, Cursor, Codex, Antigravity, Windsurf, Cline, Copilot, OpenCode)
```bash
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dataverse
```

### Cursor Marketplace / Gemini CLI
- **Cursor**: Add `Sahib-Sawhney-WH/sahibs-plugin-marketplace` via `.cursor-plugin/marketplace.json`.
- **Gemini CLI**: `gemini extensions install https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace --path plugins/dataverse`

### MCP Server Dependencies (Optional - Required Only for Live Environment Queries)
Create an isolated virtual environment inside the plugin's `mcp/` folder (note: `run-dataverse-mcp.mjs` intentionally ignores `.venv` folders inside open user repositories for security):
```bash
# macOS / Linux
python3 -m venv plugins/dataverse/mcp/.venv
plugins/dataverse/mcp/.venv/bin/pip install -r plugins/dataverse/mcp/requirements.txt

# Windows (PowerShell)
python -m venv plugins\dataverse\mcp\.venv
plugins\dataverse\mcp\.venv\Scripts\pip install -r plugins\dataverse\mcp\requirements.txt
```

---

## What's Inside (`v2.1.1`)

### 1. 22-Tool Resilient Dataverse MCP Server (`mcp/dataverse_server.py`)

| Category | Tools |
| :--- | :--- |
| **Auth & Diagnostics** | `dataverse_connect`, `dataverse_whoami` (live `UserId`, `OrganizationId`, `x-ms-dop-hint` & remaining 5-min quota) |
| **Metadata & ALM** | `dataverse_list_tables`, `dataverse_get_table_info` (columns + Alternate Keys), `dataverse_list_solutions`, `dataverse_create_table`, `dataverse_create_column` |
| **Query Engines** | `dataverse_query` (OData v4 + `@odata.nextLink` + formatted values), `dataverse_query_fetchxml` (outer joins & aggregations), `dataverse_query_sql` (validated read-only `SELECT`) |
| **CRUD, Bulk & Sync** | `dataverse_get_record`, `dataverse_create_record`, `dataverse_create_records` (`CreateMultiple`), `dataverse_update_record` (`If-Match: *`), `dataverse_upsert_record` (Alternate Keys), `dataverse_delete_record` |
| **Relationships, Batch & Actions** | `dataverse_associate` (`$ref`), `dataverse_disassociate` (`$ref`), `dataverse_execute_action` (bound/unbound Custom APIs), `dataverse_batch` (atomic ACID `$batch` changesets) |
| **File / Image Columns** | `dataverse_upload_file` (direct `<120MB` or chunked large files), `dataverse_download_file` |

### 2. 11 Modular Skills (`skills/`)

| Skill | Purpose |
| :--- | :--- |
| `dataverse-sdk` | Official Python SDK (`PowerPlatform-Dataverse-Client>=1.0.0` namespaces `records`, `query`, `tables`, `files`, `batch`, `dataframe`, `AsyncDataverseClient`) + `.NET` `ServiceClient` (`AzAuth` Managed Identity, `Clone()`, `pac modelbuilder`) + `429 Retry-After` & `x-ms-dop-hint` |
| `dataverse-queries` | OData v4 (`$select`, `$filter`, `$expand`, formatted values, Change Tracking `@odata.deltaLink`), FetchXML (outer joins, aggregations, paging cookies), and SQL (`?sql=` & TDS `:5558`) |
| `dataverse-schema-design` | Standard, Activity, Virtual & Cosmos DB **Elastic Tables** (`partitionid` + `TTL`), Alternate Keys, Global Choices, Formula/Rollup columns, Modernized Business Units, and `POA`-safe Security Roles |
| `dataverse-python-apps` | FastAPI `AsyncDataverseClient` lifespan services, pandas DataFrame analytics, idempotent `UpsertMultiple` ETL, and durable workflow activities |
| `dataverse-web-apps` | Polyglot Web API `v9.2` (`.NET`, TypeScript/Node.js `@azure/identity`), root OAuth scopes, OBO delegation, and Azure Service Bus / Event Grid webhooks |
| `dataverse-plugins-and-custom-apis` | Stateless C# `IPlugin` (`PreValidation`/`PreOperation`/`PostOperation`, `context.Depth` guards), Dependent Assembly `.nupkg` (`pac plugin init`), `pac managed-identity` FIC, and Custom APIs |
| `dataverse-alm-and-pac-cli` | `pac` CLI (`solution init/clone/export/unpack/pack/import/check`), Managed vs Unmanaged ALM, Key Vault Secret Environment Variables, Connection References, and Federated OIDC CI/CD |
| `dataverse-pcf-and-client-scripts` | Virtual PCF Controls (`React` `16.14.0` + `Fluent` `9.46.2` platform libraries), `ControlManifest.Input.xml`, and `@types/xrm` TypeScript `Xrm.WebApi` form/command handlers |
| `dataverse-power-platform` | Delegation-safe Canvas Power Fx, Power Automate filtered triggers & changesets, Power BI query folding, Microsoft Fabric Link, Copilot Studio, and Managed Dataverse MCP (`/api/mcp`) |
| `dataverse-review-and-validate` | Static audit (`DDV-*`, `DSOL-*`, `DPCF-*`) + automated Python CLI code (`validate_dataverse_code.py`) & XML/ALM (`validate_dataverse_xml.py`) validators |
| `dataverse-shared` | Shared version matrix, Service Protection API limits, Dataverse hex error catalog (`0x8004...`, `AADSTS500011`), and audit report template |

### 3. 12 Slash Commands (`commands/`)

`/dataverse:setup`, `/dataverse:status`, `/dataverse:query`, `/dataverse:schema`, `/dataverse:import`, `/dataverse:export`, `/dataverse:generate-client`, `/dataverse:scaffold-app`, `/dataverse:plugin`, `/dataverse:pcf`, `/dataverse:solution`, and `/dataverse:audit`.

### 4. 6 Expert Subagents (`agents/`)

`dataverse-assistant`, `dataverse-architect`, `plugin-developer`, `alm-specialist`, `pcf-and-frontend-expert`, and `integration-expert`.

### 5. Real-Time `PostToolUse` Guardrail Hook (`hooks/`)

`hooks/hooks.json` + `hooks/post-edit-guardrail.mjs` automatically validates edited Dataverse `.py`/`.cs`/`.ts`/`.js` files and `Solution.xml` / `ControlManifest.Input.xml` / deployment settings JSON in real time (`<5ms` fast exit on unrelated files).

---

## Verification & Self-Tests

```bash
node scripts/validate-plugin.mjs
python mcp/dataverse_server.py --self-test
python skills/dataverse-review-and-validate/scripts/validate_dataverse_code.py --self-test
python skills/dataverse-review-and-validate/scripts/validate_dataverse_xml.py --self-test
python -m pytest tests
```

See [COMPATIBILITY.md](./COMPATIBILITY.md) and [CONTRIBUTING.md](./CONTRIBUTING.md) for SDK matrices and contribution guidelines.
