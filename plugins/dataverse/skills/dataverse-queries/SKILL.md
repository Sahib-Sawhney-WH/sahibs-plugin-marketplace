---
name: dataverse-queries
description: "Constructs and optimizes Microsoft Dataverse queries across OData v4 ($select, $filter, $expand, formatted values, Change Tracking delta links), FetchXML (linked-entity outer joins & aggregations), and read-only SQL (?sql= & TDS endpoint)."
---

# Querying Microsoft Dataverse (OData v4, FetchXML, Delta Sync & SQL)

Choose the right query engine for your scenario:

| Mechanism | Best For | Key Capabilities & Limits |
| :--- | :--- | :--- |
| **OData v4 (`GET /<entityset>`)** | Everyday CRUD, REST APIs, single-hop `$expand`, incremental **Change Tracking** | Fast, standard JSON; max 5,000 rows/page (`@odata.nextLink`); `$expand` limited to 10–15 tables. |
| **FetchXML (`?fetchXml=...`)** | Complex **multi-hop `link-entity` joins**, **`left outer` ("not-in") queries**, grouped aggregations, Dynamics 365 Saved Views | Native Dataverse query engine; 50,000 default aggregate row limit (configurable via `AggregateQueryRecordLimit`). |
| **Web API SQL (`?sql=SELECT ...`)** | Quick ad-hoc `SELECT` / `GROUP BY` from Python or MCP without TDS firewall ports | Read-only subset of T-SQL; no `JOIN`s or subqueries (use FetchXML or TDS SQL Endpoint for `JOIN`s). |
| **TDS SQL Endpoint (`:5558`)** | SSMS, Azure Data Studio, Power BI DirectQuery, `pyodbc` read-only analytics with full SQL `JOIN`s | Read-only T-SQL over port `1433`/`5558` (must be enabled in Power Platform Admin Center; blocks Elastic/Virtual tables). |

---

## 1. High-Performance OData v4 Patterns

Always include **`$select`** (`DDV-ODATA-002`) and request formatted labels when displaying Choice/Lookup/Currency values:

```http
GET /api/data/v9.2/opportunities?$select=name,estimatedvalue,statuscode,_parentaccountid_value&$filter=statecode eq 0 and estimatedvalue gt 50000&$expand=parentaccountid($select=name,accountnumber)&$orderby=estimatedvalue desc HTTP/1.1
Prefer: odata.maxpagesize=500,odata.include-annotations="OData.Community.Display.V1.FormattedValue"
```

- **Lookup Filter Syntax**: Filter on the computed GUID field `_<lookup_logical_name>_value eq <guid>` (no quotes around GUIDs in OData v4!).
- **Choice / MultiSelect Choice**: Standard Choice uses `statuscode eq 1`; MultiSelect Choice uses `Microsoft.Dynamics.CRM.ContainValues(PropertyName='contoso_tags',PropertyValues=['100000001','100000002'])`.
- **Hierarchy Operators**: `Microsoft.Dynamics.CRM.Under(PropertyName='accountid',PropertyValue='<root-guid>')`.

---

## 2. Incremental Sync with Change Tracking (`Prefer: odata.track-changes`)

Never poll `modifiedon ge <timestamp>` for enterprise sync (misses hard deletes and suffers clock-skew gaps!). Enable **Track changes** on the table and use delta tokens:
1. Initial full sync with `Prefer: odata.track-changes` -> follow `@odata.nextLink` until the final page returns **`@odata.deltaLink`**.
2. Persist `@odata.deltaLink` durably; on the next sync cycle, `GET` the exact `@odata.deltaLink` URL to receive only upserted rows AND `@odata.context: ".../$metadata#accounts/$deletedEntity"` tombstones (`id` + `reason: 'deleted'`)!

---

## 3. FetchXML Outer Joins ("Accounts With Zero Active Opportunities")

```xml
<fetch top="100">
  <entity name="account">
    <attribute name="accountid" />
    <attribute name="name" />
    <link-entity name="opportunity" from="parentaccountid" to="accountid" link-type="outer" alias="opp">
      <filter>
        <condition attribute="statecode" operator="eq" value="0" />
      </filter>
    </link-entity>
    <filter type="and">
      <condition attribute="statecode" operator="eq" value="0" />
      <condition entityname="opp" attribute="opportunityid" operator="null" />
    </filter>
  </entity>
</fetch>
```

---

## References
- [references/odata-syntax.md](./references/odata-syntax.md) - Complete OData v4 operators, functions, escaping, and collection `$expand`
- [references/fetchxml-and-delta.md](./references/fetchxml-and-delta.md) - FetchXML aggregations, paging cookies, and Change Tracking delta sync
- [references/sql-queries.md](./references/sql-queries.md) - Web API `?sql=` vs TDS `:5558` T-SQL reference
