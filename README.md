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

# Universal Skills CLI (Claude Code, Antigravity, Cursor, Codex, Copilot, Windsurf, Cline)
npx skills add Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/plugins/dapr
```

---

## Plugins

<table>
<tr>
<td width="50%" valign="top">

### Dapr Plugin
**v3.1.0** | 100% Open-Source CNCF Dapr (`v1.19+`) & Dapr Agents (`v1.x`)

Build, migrate, validate, diagram, and deploy polyglot microservices, deterministic multi-app workflows, and durable AI agents with live compiler-style guardrails and zero vendor lock-in.

| Capability | Details |
|------------|---------|
| Languages | Python, .NET, TypeScript, Go, Java (+ Testcontainers) |
| Building Blocks & AI | All Dapr 1.19+ APIs + `dapr-agents` 1.x (`ClaudeAgentExecutor` & Deep Agents) + MCP |
| Cloud, SRE & Containers | K8s (Helm HA), Azure ACA/AKS, AWS EKS/ECS, GCP GKE/Cloud Run + OTel/PromQL SRE Alerts |
| Skills, Guardrails & Diagrams | 10 skills + YAML & AST code validators + live `PostToolUse` hook + SVG/PNG diagram engine |
| Commands & Agents | 16 `/dapr:*` slash commands + 11 expert subagents |

```bash
/plugin install dapr
```

[View Documentation →](plugins/dapr/README.md)

</td>
<td width="50%" valign="top">

### Dataverse Plugin
**v0.1.0** | Microsoft Power Platform

Full Dataverse integration with MCP server for direct data operations.

| Capability | Details |
|------------|---------|
| MCP Tools | 14 operations |
| Auth Methods | Browser, Device Code, Client Secret |
| Commands | 6 slash commands |
| Skills | 6 specialized guides |
| Agents | 2 expert assistants |

```bash
/plugin install dataverse
```

[View Documentation →](plugins/dataverse/README.md)

</td>
</tr>
</table>

---

## Use Cases

| Dapr (`v3.0.0`) | Dataverse (`v0.1.0`) |
|-----------------|----------------------|
| Polyglot microservices & event-driven Pub/Sub | CRM/ERP integrations |
| Deterministic Saga & HITL Dapr Workflows | Power Platform applications |
| Durable multi-agent AI systems (`dapr-agents` 1.x & MCP) | Data migration pipelines |
| Keyless Kubernetes, Azure Container Apps, EKS/ECS & Cloud Run deployments | Custom business portals |
| Static CRD/K8s/ACA security audits & SVG/PNG architecture diagrams | Reporting and analytics |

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
│   └── marketplace.json        # Claude Code marketplace manifest
├── .cursor-plugin/
│   └── marketplace.json        # Cursor marketplace manifest
├── plugins/
│   ├── dapr/                   # v3.0.0 Open-Source Dapr & Dapr Agents Master Plugin
│   │   ├── skills/             # 10 cross-agent skills + validator & SVG/PNG diagram engine
│   │   ├── commands/           # 16 /dapr:* slash commands
│   │   ├── agents/             # 11 specialized subagents
│   │   ├── rules/              # Cross-agent rules (Antigravity, Cursor, Codex, Copilot, Gemini)
│   │   ├── scripts/            # Plugin validator, cloud auth checks & dependency analyzer
│   │   └── tests/              # Pytest validation suite
│   └── dataverse/              # v0.1.0 Microsoft Dataverse Plugin
│       ├── mcp/                # Python MCP server
│       ├── agents/             # 2 agents
│       ├── commands/           # 6 commands
│       └── skills/             # 6 skills
├── LICENSE
└── README.md
```

---

## Contributing

1. Fork the repository
2. Create or update your plugin in `plugins/your-plugin-name/`
3. Add `.claude-plugin/plugin.json` manifest
4. Update root `marketplace.json`
5. Submit a pull request

See [CONTRIBUTING.md](plugins/dapr/CONTRIBUTING.md) for detailed guidelines.

---

## Support

- **Issues**: [GitHub Issues](https://github.com/Sahib-Sawhney-WH/sahibs-claude-plugin-marketplace/issues)
- **Contact**: sahibsawhneyprofessional@gmail.com

---

<div align="center">

**Sahib Sawhney** · MIT License

</div>
