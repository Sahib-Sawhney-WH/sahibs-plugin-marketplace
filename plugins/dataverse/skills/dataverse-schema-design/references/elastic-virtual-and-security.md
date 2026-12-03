# Elastic Tables, Virtual Tables & Enterprise Dataverse Security Architecture

## 1. Elastic Tables (Cosmos DB-Backed Scale & Auto-TTL)

Use Elastic Tables when ingesting >10M rows, bursts of >1,000 writes/sec, or records with automatic time-to-live (`TTL`) expiration:
- **Horizontal Partitioning (`partitionid`)**: Always populate `partitionid` (e.g., `tenant_id`, `device_id`, or `yyyy-mm`) on every write AND pass `partitionId` when retrieving/deleting single rows (`GET /api/data/v9.2/contoso_events(<guid>)?partitionId=tenant-a`) for single-partition point reads!
- **Per-Row Time-To-Live (`msft_datastate` / `TTLInSeconds`)**: Set `TTLInSeconds` on individual records (e.g., `2592000` for 30 days) so Azure Cosmos DB purges expired telemetry automatically with zero Bulk Delete API cost!
- **JSON Columns**: Elastic tables support unstructured JSON string columns with indexed path queries.

---

## 2. Enterprise Security Model & `PrincipalObjectAccess` (`POA`) Hygiene

1. **Ownership Choice**:
   - `OrganizationOwned`: Reference/lookup tables (`Country`, `TaxRate`, `ProductCategory`) visible identically across all authorized users.
   - `UserOwned` (`User or Team`): Transactional records (`Account`, `Case`, `Deal`) governed by Business Unit + Security Role depth (`User`, `Business Unit`, `Parent: Child Business Units`, `Organization`).
2. **Modernized Business Units (Matrix Data Access)**:
   - Enables a user in Business Unit A to hold a Security Role assigned directly in Business Unit B **without** moving the user's primary BU or abusing record sharing!
3. **Prefer Owner Teams / Entra Group Teams Over Record Sharing**:
   - Excessive individual record `GrantAccess` sharing explodes the `PrincipalObjectAccess` (`POA`) SQL table and slows every query join. Map **Microsoft Entra Security Groups** to **Dataverse Group Teams** instead!
4. **Column-Level Security Profiles**:
   - Enable **Column Security** on PII/compensation/SSN fields (`IsSecured = true`) and grant Read/Update/Create via explicit **Column Security Profiles** (masked columns support server-side masking rules!).
