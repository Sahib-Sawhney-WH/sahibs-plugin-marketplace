# CLAUDE.md — Microsoft Dataverse & Power Platform Master Plugin

Follow the routing table and engineering invariants in [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **22 Live MCP Tools**: Configured in [`.mcp.json`](./.mcp.json) (`mcp/dataverse_server.py`), supporting auto-connect from `DATAVERSE_URL`, keyless `DefaultAzureCredential`, `DATAVERSE_READ_ONLY=true` audit mode, OData, FetchXML, read-only SQL, Upsert, `$batch` changesets, Associate/Disassociate, Custom Actions, Solutions, and File columns.
- **12 Slash Commands**: `/dataverse:setup`, `/dataverse:status`, `/dataverse:query`, `/dataverse:schema`, `/dataverse:import`, `/dataverse:export`, `/dataverse:generate-client`, `/dataverse:scaffold-app`, `/dataverse:plugin`, `/dataverse:pcf`, `/dataverse:solution`, `/dataverse:audit`.
- **Real-Time Guardrail Hook**: `hooks/hooks.json` (`post-edit-guardrail.mjs`) validates Dataverse Python/C#/TS files and `Solution.xml` / `ControlManifest.Input.xml` immediately after `Write`/`Edit`/`MultiEdit`.
