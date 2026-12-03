---
name: dataverse-schema-design
description: "Designs Microsoft Dataverse data models including Standard, Activity, Virtual, and Cosmos DB-backed Elastic Tables, Alternate Keys, Polymorphic Lookups, Formula/Rollup columns, Modernized Business Units, and Security Roles."
---

# Microsoft Dataverse Schema & Security Modeling

## 1. Choosing the Right Dataverse Table Type

| Table Type | Backing Store | When to Use | Key Constraints |
| :--- | :--- | :--- | :--- |
| **Standard Table** (`UserOwned` / `OrganizationOwned`) | Azure SQL | Core business entities (`Account`, `Project`, `Invoice`, `Approval`) requiring full ACID transactions, Rollups, Hierarchy, and TDS SQL | Prefer `User/Team` ownership whenever row-level security applies; ownership type is **immutable** after creation! |
| **Activity Table** | Azure SQL (`ActivityPointer`) | Calls, emails, tasks, inspections, appointments appearing on unified Timeline with `Regarding` polymorphic lookup | Shares `activitypointer` storage; cannot convert standard table to activity later. |
| **Elastic Table** (`TableType = Elastic`) | Azure Cosmos DB | High-volume IoT/telemetry, audit logs, clickstreams, ephemeral events (millions+ of rows, `TTL` auto-expiry, tens of thousands of writes/sec) | Partitioned by `partitionid`; supports `CreateMultiple`/`UpdateMultiple`/`UpsertMultiple` & `contoso_ttl` auto-delete; no Rollup columns or TDS SQL joins. |
| **Virtual Table** | External REST / SQL / SharePoint / Cosmos / OData v4 | Surfacing external ERP/warehouse rows inside Model-Driven views & Lookups with **zero storage duplication** | Requires a custom C# `IPlugin` Data Provider (or Virtual Connector Provider) mapping external GUIDs/keys. |

---

## 2. Publisher Prefix & Naming Rules (`DSOL-002`)
1. **Never use `new_`**: Always create a dedicated Publisher with a 2–8 character lowercase prefix (`contoso_`) inside an Unmanaged Solution (`pac solution init --publisher-name Contoso --publisher-prefix contoso`).
2. **Singular SchemaNames**: Name tables in singular PascalCase (`contoso_Project`, `contoso_WorkOrder`); Dataverse pluralizes `EntitySetName` (`contoso_projects`, `contoso_workorders`).
3. **Define Alternate Keys Early**: For every entity synchronized with an external ERP/HR/CRM system, define an **Alternate Key** (e.g. `contoso_externalid`) so integrations can `Upsert` atomically without `SELECT`-before-`INSERT` race conditions.

---

## 3. Column & Relationship Best Practices
- **Global Choices (`OptionSet`)**: Reuse Global Choices across tables instead of local choices; assign explicit integer values prefixed by publisher option-value prefix (e.g., `725000001`).
- **Formula Columns (Power Fx) vs Calculated vs Rollup**:
  - Prefer **Power Fx Formula columns** for synchronous derived expressions (`Decimal`, `Text`, `Boolean`, `DateTime` across parent lookups).
  - Use **Rollup columns** for asynchronous scheduled child aggregations (`SUM`, `COUNT`, `MAX` over `1:N` children; default hourly recalculation or on-demand `CalculateRollupField` request).
- **Relationship Cascade Behaviors**: Explicitly review **Delete** (`RemoveLink` vs `Restrict` vs `Cascade All`) and **Assign / Share / Reparent** cascade rules on `1:N` relationships! Accidental `Parental` relationships re-share thousands of child rows whenever an Account owner changes, causing massive `PrincipalObjectAccess` (`POA`) table bloat!

---

## References
- [references/elastic-virtual-and-security.md](./references/elastic-virtual-and-security.md) - Elastic table `partitionid` & `TTL`, Virtual Table providers, Modernized Business Units, Column-Level Security, and `POA` performance
