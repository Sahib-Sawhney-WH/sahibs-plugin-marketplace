# CLAUDE.md - Microsoft Dataverse & Power Platform Master Plugin (`v2.2.0`)

Follow the routing table and engineering invariants in [`AGENTS.md`](./AGENTS.md) and [`rules/AGENTS.md`](./rules/AGENTS.md).

- **22 Live MCP Tools**: Configured in [`.mcp.json`](./.mcp.json) (`mcp/dataverse_server.py`, persistent `${CLAUDE_PLUGIN_DATA}/.venv` launcher), supporting dual `mcp` SDK v1 & v2 compatibility, auto-connect from `DATAVERSE_URL` with strict official Dataverse host allowlisting and repoint protection, keyless `DefaultAzureCredential`, safe `DATAVERSE_READ_ONLY=true` default (`DATAVERSE_READ_ONLY=false` for writes), MCP `ToolAnnotations`, OData, FetchXML, read-only SQL, Upsert, `$batch` changesets, Associate/Disassociate, Custom Actions, Solutions, and File columns.
- **12 Slash Commands**: `/dataverse:setup`, `/dataverse:status`, `/dataverse:query`, `/dataverse:schema`, `/dataverse:import`, `/dataverse:export`, `/dataverse:generate-client`, `/dataverse:scaffold-app`, `/dataverse:plugin`, `/dataverse:pcf`, `/dataverse:solution`, `/dataverse:audit`.
- **Real-Time Guardrail Hook**: `hooks/hooks.json` (`post-edit-guardrail.mjs`) validates Dataverse Python/C#/TS files and `Solution.xml` / `ControlManifest.Input.xml` immediately after `Write`/`Edit`/`MultiEdit`.
