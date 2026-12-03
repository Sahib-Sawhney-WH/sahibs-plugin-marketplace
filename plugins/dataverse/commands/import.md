---
description: "Bulk import CSV or JSON data into Dataverse using Alternate Key Upsert or CreateMultiple batching with 429 Retry-After protection"
argument-hint: "<table_name> <file_path>"
---

# `/dataverse:import` - High-Throughput Idempotent Data Import

Import CSV or JSON records safely into a Dataverse table (`skills/dataverse-sdk/references/crud-examples.md`).

## Workflow
1. **Inspect Target Schema**: Call `dataverse_get_table_info` to check required columns, data types, navigation properties for `@odata.bind`, and available **Alternate Keys**.
2. **Preview Column Mapping & Mode**:
   - Show proposed CSV/JSON -> Dataverse logical column mapping and ask user to confirm before writing.
   - Prefer **idempotent `dataverse_upsert_record`** when an Alternate Key exists; otherwise batch in chunks of 100–250 rows via **`dataverse_create_records` (`CreateMultiple`)**.
3. **Execute & Summarize**: Import batches while honoring Service Protection limits (`429 Retry-After`), then report created/updated counts and any failed row diagnostics.
