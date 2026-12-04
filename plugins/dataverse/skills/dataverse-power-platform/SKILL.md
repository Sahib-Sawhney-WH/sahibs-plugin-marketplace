---
name: dataverse-power-platform
description: "Integrates Microsoft Dataverse with Canvas Apps (delegation-safe Power Fx), Model-Driven Apps, Power Automate flows, Power BI query folding, Microsoft Fabric Link, Copilot Studio, and the official managed Dataverse MCP server (/api/mcp)."
---

# Power Platform, Microsoft Fabric Link, Copilot Studio & Managed MCP

## 1. Canvas Apps: Delegation-Safe Power Fx Rules

Canvas apps cap **non-delegable** operations at `500` (max `2,000`) rows, silently truncating results on large Dataverse tables!
- **Delegable Functions on Dataverse**: `Filter`, `Search`, `LookUp`, `Sort`, `SortByColumns`, plus server-side aggregates `Sum`, `Average`, `Min`, `Max`, `CountRows` (within Dataverse aggregate limits).
- **Delegable Operators**: `=`, `<>`, `<`, `<=`, `>`, `>=`, `And`, `Or`, `StartsWith`, `IsBlank`, `In`.
- **Avoid Non-Delegable Patterns**: Never wrap column names in Power Fx text/math transforms inside `Filter(...)` (e.g., `Filter(Accounts, Lower(Name) = "contoso")` breaks delegation!). Pre-compute normalized values in a **Formula / Calculated column** instead.
- **Explicit Column Selection**: Enable **Explicit column selection** in Canvas App settings so Power Apps automatically projects `$select` instead of fetching entire rows.

---

## 2. Power Automate Dataverse Connector Best Practices

1. **Always Filter Triggers at the Source**:
   - On `When a row is added, modified or deleted`, ALWAYS set **Select columns** (comma-separated logical names, e.g. `statuscode,estimatedvalue` - prevents infinite self-trigger loops!) AND **Filter rows** (OData filter, e.g. `statecode eq 0`).
2. **Use Connection References & Child Flows**:
   - Bind every step via a solution **Connection Reference** (never raw personal connections) and authenticate production flows with a **Service Principal Application User**.
3. **Changeset Scope for Atomic Writes**:
   - Wrap multi-row Power Automate Dataverse writes inside **Perform a changeset request** so partial failures roll back cleanly.

---

## 3. Analytics: Power BI Query Folding & Microsoft Fabric Link

- **Microsoft Fabric Link for Dataverse** (supersedes legacy Export to Data Lake): Zero-ETL shortcuts directly into **Microsoft Fabric OneLake** Delta Parquet tables - run Spark, SQL analytics endpoint, and Power BI **Direct Lake** without consuming Dataverse API request limits!
- **Power BI Connector**: When connecting directly via `CommonDataService.Database`, keep filtering (`Table.SelectRows`) and column projection (`Table.SelectColumns`) as the **very first Power Query M steps** so View Native Query confirms **Query Folding** is active.

---

## 4. Official Managed Dataverse MCP Server (`/api/mcp`) vs Local Python MCP

Microsoft provides a hosted remote MCP endpoint on every Dataverse environment (`https://<org>.crm.dynamics.com/api/mcp`) alongside this plugin's local 22-tool `mcp/dataverse_server.py`:
- **Remote Managed `/api/mcp`**: Built-in for **Copilot Studio**, VS Code GitHub Copilot, and Admin-allowlisted external MCP clients with centralized PPAC governance and user OAuth RLS.
- **Local `mcp/dataverse_server.py` (this plugin)**: Ideal when you need **keyless Managed Identity / Service Principal automation**, **`$batch` transactions**, **Alternate Key `Upsert`**, **FetchXML**, **`CreateMultiple`**, **file column streaming**, or **`DATAVERSE_READ_ONLY=true`** local guardrails.

---

## References
- [references/copilot-mcp-and-fabric.md](./references/copilot-mcp-and-fabric.md) - Configuring `/api/mcp` in Power Platform Admin Center, Copilot Studio autonomous Dataverse triggers, and Fabric Link setup
- [../dataverse-alm-and-pac-cli/references/bpf-business-rules-power-pages-and-data-migration.md](../dataverse-alm-and-pac-cli/references/bpf-business-rules-power-pages-and-data-migration.md) - Business Process Flows backing tables, Business Rules Form vs Entity scope, and Power Pages `/_api/` Table Permissions security
