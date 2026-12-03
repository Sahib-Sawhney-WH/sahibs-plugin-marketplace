---
description: "Build, optimize, and execute Dataverse OData v4, FetchXML, or read-only SQL queries with explicit $select and formatted values"
argument-hint: "<natural_language_or_table_query>"
---

# `/dataverse:query` — Smart OData, FetchXML & SQL Query Runner

Translate natural language or structured filters into an optimized Dataverse query (`skills/dataverse-queries/SKILL.md`).

## Workflow
1. **Inspect Schema First**: Call `dataverse_get_table_info` on target table(s) to confirm exact lowercase logical column names, lookup `_<field>_value` filter names, and navigation properties.
2. **Choose Optimal Query Engine**:
   - Standard single-table / 1-hop `$expand` -> `dataverse_query` (always pass explicit `select=[...]` and `include_formatted_values=True`!).
   - Multi-hop joins, `outer` ("not-in") joins, or grouped sums/counts -> `dataverse_query_fetchxml`.
   - Ad-hoc `SELECT TOP N` / `GROUP BY` -> `dataverse_query_sql`.
3. **Execute & Present**: Run the query and render a clean Markdown table plus the reusable OData / FetchXML / Python snippet.
