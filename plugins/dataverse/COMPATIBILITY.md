# Microsoft Dataverse Plugin Compatibility (`v2.2.0`)

Targets **Microsoft Dataverse (`Web API v9.2`)**, **Dynamics 365 Customer Engagement**, and **Microsoft Power Platform** across Python, .NET, TypeScript/JavaScript, Power Pages, and `pac` CLI.

---

## 1. SDK & Tooling Version Matrix

| Ecosystem | Recommended Package / Tool | Avoid / Legacy |
| :--- | :--- | :--- |
| **Python (`>=3.10`)** | `PowerPlatform-Dataverse-Client>=1.2.0,<2.0.0` (`v1.2.0` GA `1.x` line: `DataverseClient` & `AsyncDataverseClient` `[async]` extra) + `azure-identity>=1.19.0` | Unpinned `>=0.1.0b1` with removed flat methods (`client.query_sql`, `client.list_tables`, `client.get`) on v1.x |
| **.NET (`net8.0`-`net10.0`)** | `Microsoft.PowerPlatform.Dataverse.Client>=1.2.x` + `Microsoft.PowerPlatform.Dataverse.Client.AzAuth>=1.1.35` + `pac modelbuilder` | Legacy `Microsoft.CrmSdk.XrmTooling.CoreAssembly` (`CrmServiceClient`), WCF `Organization.svc`, or `CrmSvcUtil.exe` |
| **C# Server Plug-ins** | `Microsoft.CrmSdk.CoreAssemblies` packaged as NuGet **Dependent Assembly `.nupkg`** (`pac plugin init`, `net462` sandbox) + `pac managed-identity` FIC | Unsupported ILMerge assemblies, mutable `IPlugin` instance fields, or secrets in unsecure config |
| **PCF & Client Scripts** | Virtual PCF (`control-type="virtual"`, host `React` `16.14.0` + `Fluent` `9.46.2`) & `@types/xrm` (`executionContext.getFormContext()`, `Xrm.WebApi`) | Bundled multi-MB Standard React controls, removed `Xrm.Page`, or synchronous `XMLHttpRequest` |
| **ALM, Portals & Data** | `pac` CLI (`pac solution`, `pac data export/import`, `pac pages` Enhanced Data Model) + `microsoft/powerplatform-actions` (`use-oidc: true`) | Manual unmanaged ZIP imports in production, `new_` prefixes, or random-GUID CSV reference imports |
| **Model Context Protocol** | Local 22-tool `mcp/dataverse_server.py` (`mcp>=1.8.0,<3.0.0` dual SDK v1 & v2 support, safe `DATAVERSE_READ_ONLY=true` default, `${CLAUDE_PLUGIN_DATA}/.venv` persistence, `ToolAnnotations`) AND/OR official remote `https://<org>.crm.dynamics.com/api/mcp` | Blocking synchronous HTTP on the `asyncio` MCP loop or unpinned off-host session repointing |

---

## 2. Coding Agent Compatibility

| Agent / IDE | Discovery Mechanism Included |
| :--- | :--- |
| **Claude Code** | `.claude-plugin/plugin.json` + root `.claude-plugin/marketplace.json`, `.mcp.json` (22 tools, `${CLAUDE_PLUGIN_DATA}/.venv`), 12 `/dataverse:*` `commands/`, 6 `agents/`, 11 `skills/`, `hooks/hooks.json` (`PostToolUse` guardrail), `CLAUDE.md` |
| **Google Antigravity** | `plugin.json`, `rules/AGENTS.md`, `skills/*/SKILL.md` |
| **Cursor** | `.cursor-plugin/plugin.json` + root `.cursor-plugin/marketplace.json`, `.cursor/rules/dataverse-guidelines.mdc`, `skills/*/SKILL.md` |
| **Gemini CLI** | `gemini-extension.json`, `GEMINI.md`, `skills/*/SKILL.md` |
| **OpenAI Codex CLI** | `AGENTS.md`, `skills/*/SKILL.md`, `skills/dataverse-shared/agents/openai.yaml` |
| **GitHub Copilot** | `.github/copilot-instructions.md`, `skills/*/SKILL.md` |
| **Windsurf / Cline / OpenCode / `npx skills`** | `AGENTS.md` + `agentskills.io`-compliant `skills/*/SKILL.md` |
