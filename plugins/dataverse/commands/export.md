---
description: "Export Dataverse records via OData, FetchXML, or SQL to CSV or JSON with explicit column projection and pagination"
argument-hint: "<table_name> [output_file]"
---

# `/dataverse:export` - Paginated Dataverse Data Export

Export filtered Dataverse data to CSV or JSON (`skills/dataverse-queries/SKILL.md`).

## Workflow
1. **Inspect Columns**: Call `dataverse_get_table_info` and confirm explicit `$select` columns (always include the primary ID column; avoid `SELECT *`), `$filter`, and row cap.
2. **Fetch Paginated Dataset**: Execute `dataverse_query` (or `dataverse_query_fetchxml` / `dataverse_query_sql`) with `include_formatted_values=True` if human-readable Choice/Lookup labels are needed.
3. **Write File & Report**: Save UTF-8 CSV or JSON to the requested output path and report row count and file size.
