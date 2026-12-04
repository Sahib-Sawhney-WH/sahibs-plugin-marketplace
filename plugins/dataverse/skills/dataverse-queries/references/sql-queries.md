# Dataverse SQL Query Reference (`?sql=` Web API vs TDS Endpoint)

## 1. Web API Read-Only SQL (`GET /api/data/v9.2/<entityset>?sql=...`)

Ideal for quick `SELECT`, `WHERE`, `ORDER BY`, `TOP`, `DISTINCT`, and `GROUP BY` aggregations over HTTPS without opening port `1433`/`5558`:

```python
from azure.identity import DefaultAzureCredential
from PowerPlatform.Dataverse.client import DataverseClient

with DataverseClient("https://contoso.crm.dynamics.com", DefaultAzureCredential()) as client:
    # Or read directly as a pandas DataFrame via `client.dataframe.sql(...)`!
    df = client.dataframe.sql(
        "SELECT TOP 50 accountid, name, revenue "
        "FROM account "
        "WHERE statecode = 0 AND revenue > 100000 "
        "ORDER BY revenue DESC"
    )
```

### Supported Web API `?sql=` Clauses
- `SELECT [DISTINCT] [TOP N] col1, col2 AS alias FROM <logical_table>` (**never** `SELECT *`!)
- `WHERE` (`=`, `!=`, `>`, `>=`, `<`, `<=`, `AND`, `OR`, `IN (...)`, `IS NULL`, `IS NOT NULL`, `LIKE 'Prefix%'`, `BETWEEN`)
- Aggregates: `COUNT(*)`, `COUNT(DISTINCT col)`, `SUM(col)`, `AVG(col)`, `MIN(col)`, `MAX(col)` + `GROUP BY` + `HAVING`

### Web API `?sql=` Limitations
- **Read-only** (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `EXEC` are rejected)
- **Single-table only** (no `JOIN`s, CTEs, or subqueries - use OData `$expand`, FetchXML `<link-entity>`, or the TDS SQL Endpoint below when joining tables).

---

## 2. Dataverse TDS SQL Endpoint (`<org>.crm.dynamics.com,5558`)

When enabled in **Power Platform Admin Center -> Environment -> Settings -> Product -> Features -> Enable TDS endpoint**:
- Connects via SSMS, Azure Data Studio, Power BI (`Sql.Database`), or Python `pyodbc` + Entra access token (`SQL_COPT_SS_ACCESS_TOKEN`).
- Supports full read-only T-SQL **`INNER JOIN` / `LEFT JOIN`**, subqueries, CTEs (`WITH`), and window functions (`ROW_NUMBER() OVER (...)`) while honoring caller Dataverse Security Roles!
- *Note*: Elastic tables (`Cosmos DB`), Virtual tables, and binary File columns are excluded from the TDS endpoint.
