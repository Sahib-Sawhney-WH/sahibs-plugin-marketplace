# Sahib's Plugin Marketplace

<div align="center">

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![GitHub stars](https://img.shields.io/github/stars/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace?style=social)](https://github.com/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace)
[![Plugins](https://img.shields.io/badge/plugins-2-blue)](https://github.com/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace)

**Production-grade plugins for Claude Code, Antigravity, Cursor, Gemini CLI, Codex & Copilot**

Open-Source CNCF Dapr & Dapr Agents | Microsoft Ecosystem | Multi-Cloud | Durable Workflows

[Get Started](#quick-start) · [Dapr Plugin](#dapr-plugin) · [Dataverse Plugin](#dataverse-plugin) · [Contributing](#contributing)

</div>

---

## Quick Start

```bash
# Claude Code Marketplace
/plugin marketplace add Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace
/plugin menu

# Universal Skills CLI (Claude Code, Antigravity, Cursor, Codex, Copilot, Windsurf, Cline, OpenCode)
npx skills add Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/plugins/dapr
npx skills add Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/plugins/dataverse
```

---

## Plugins

<table>
<tr>
<td width="50%" valign="top">

### Dapr Plugin
**v3.2.0** | 100% Open-Source CNCF Dapr (`v1.19+`) & Dapr Agents (`v1.x`)

Build, migrate, validate, diagram, and deploy polyglot microservices, deterministic multi-app workflows, and durable AI agents with live compiler-style guardrails and zero vendor lock-in.

| Capability | Details |
|------------|---------|
| Languages & Testing | Python, .NET, TypeScript, Go, Java + Testcontainers |
| Building Blocks & AI | All Dapr 1.19+ APIs + `dapr-agents` 1.x (`ClaudeAgentExecutor` & Deep Agents) + MCP |
| Cloud, SRE & Containers | K8s (Helm HA), Azure ACA/AKS, AWS EKS/ECS, GCP GKE/Cloud Run + OTel/PromQL SRE Alerts |
| Skills, Guardrails & Diagrams | 10 skills + YAML & AST code validators + live `PostToolUse` hook + SVG/PNG diagram engine |
| Commands & Subagents | 16 `/dapr:*` slash commands + 11 expert subagents |

```bash
/plugin install dapr
```

[View Documentation →](plugins/dapr/README.md)

</td>
<td width="50%" valign="top">

### Dataverse Plugin
**v2.0.0** | Microsoft Dataverse (`v9.2`), Dynamics 365 & Power Platform

Query, model, build, package, and audit enterprise Dataverse solutions across Python, .NET, C# `IPlugin`, PCF React controls, and `pac` CLI with a 22-tool MCP server and live guardrails.

| Capability | Details |
|------------|---------|
| MCP Server | 22 non-blocking tools (`WhoAmI`, OData, FetchXML, SQL, Upsert, `$batch`, Actions, Files + `ReadOnly` mode) |
| Languages & UI | Python (`v1.x` sync/async + DataFrames), .NET (`ServiceClient`), C# `IPlugin`, Virtual PCF & `Xrm.WebApi` |
| Enterprise & AI | Keyless Managed Identity (`AzAuth` & `pac managed-identity`), Elastic Tables, Fabric Link & `/api/mcp` |
| Skills & Guardrails | 11 skills + Code/OData/IPlugin & Solution/PCF XML validators + live `PostToolUse` hook |
| Commands & Subagents | 12 `/dataverse:*` slash commands + 6 expert subagents |

```bash
/plugin install dataverse
```

[View Documentation →](plugins/dataverse/README.md)

</td>
</tr>
</table>

---

## Use Cases

| Dapr (`v3.2.0`) | Dataverse (`v2.0.0`) |
|-----------------|----------------------|
| Polyglot microservices, HTTP middleware & event-driven Pub/Sub | Dynamics 365, Standard/Elastic/Virtual tables & Alternate Key sync |
| Deterministic Saga, HITL & Multi-Application Dapr Workflows | Stateless C# `IPlugin` `.nupkg` packages, Custom APIs & Virtual PCF controls |
| Durable multi-agent AI systems (`dapr-agents` 1.x, `ClaudeAgentExecutor` & MCP) | 22-tool Dataverse MCP server, Copilot Studio (`/api/mcp`) & Fabric Link |
| Keyless Kubernetes, Azure Container Apps, EKS/ECS & Cloud Run deployments + SRE alerts | `pac` CLI unpacked Solution ALM, Key Vault Env Vars & Federated OIDC CI/CD |
| Live `PostToolUse` YAML/AST guardrails & `docs.dapr.io` SVG/PNG architecture diagrams | Live `PostToolUse` OData, `IPlugin`, `Xrm.WebApi`, PCF & `Solution.xml` guardrails |

---

## Installation

```bash
# Install both plugins in Claude Code
/plugin install dapr dataverse

# Or install individually
/plugin install dapr
/plugin install dataverse

# Update to latest versions
/plugin marketplace update
```

---

## Repository Structure

```text
sahibs-claude-plugin-marketplace/
├── .claude-plugin/
│   └── marketplace.json        # Claude Code marketplace manifest (v1.4.0)
├── .cursor-plugin/
│   └── marketplace.json        # Cursor marketplace manifest (v1.4.0)
├── .github/
│   └── workflows/
│       └── ci.yml              # Cross-OS validation & Pytest CI pipeline
├── plugins/
│   ├── dapr/                   # v3.2.0 Open-Source Dapr & Dapr Agents Master Plugin
│   │   ├── skills/             # 10 cross-agent skills + YAML/AST validators & SVG/PNG diagram engine
│   │   ├── commands/           # 16 /dapr:* slash commands
│   │   ├── agents/             # 11 specialized subagents
│   │   ├── hooks/              # Real-time PostToolUse YAML & AST guardrail hook
│   │   ├── rules/              # Cross-agent rules (Antigravity, Cursor, Codex, Copilot, Gemini)
│   │   ├── scripts/            # Plugin validator, cloud auth checks & dependency analyzer
│   │   └── tests/              # 55-test Pytest validation suite
│   └── dataverse/              # v2.0.0 Microsoft Dataverse & Power Platform Master Plugin
│       ├── mcp/                # 22-tool resilient Web API v9.2 & SDK v1.x MCP server
│       ├── skills/             # 11 cross-agent skills + Code/IPlugin & Solution/PCF XML validators
│       ├── commands/           # 12 /dataverse:* slash commands
│       ├── agents/             # 6 specialized subagents
│       ├── hooks/              # Real-time PostToolUse OData/IPlugin/PCF/Solution XML guardrail
│       ├── rules/              # Cross-agent rules (Antigravity, Cursor, Codex, Copilot, Gemini)
│       ├── scripts/            # Plugin validator & Dataverse toolchain readiness checker
│       └── tests/              # Pytest validation suite
├── LICENSE
└── README.md
```

---

## Contributing

1. Fork the repository
2. Create or update your plugin in `plugins/your-plugin-name/`
3. Add `.claude-plugin/plugin.json` manifest
4. Update root `.claude-plugin/marketplace.json` and `.cursor-plugin/marketplace.json`
5. Run `node plugins/dapr/scripts/validate-plugin.mjs` and `python -m pytest plugins/dapr/tests`
6. Submit a pull request

See [CONTRIBUTING.md](plugins/dapr/CONTRIBUTING.md) for detailed guidelines.

---

## Support

- **Issues**: [GitHub Issues](https://github.com/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/issues)
- **Contact**: sahibsawhneyprofessional@gmail.com

---

<div align="center">

**Sahib Sawhney** · MIT License

</div>
