# Sahib's Plugin Marketplace

<div align="center">

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![GitHub stars](https://img.shields.io/github/stars/Sahib-Sawhney-WH/sahibs-plugin-marketplace?style=social)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace)
[![Plugins](https://img.shields.io/badge/plugins-3-blue)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace)

**Plugins for Claude Code, Antigravity, Cursor, Gemini CLI, Codex & Copilot**

Apex (Specs, Multi-Model Routing & Lean Code) | CNCF Dapr & Dapr Agents | Microsoft Dataverse & Power Platform

[Get Started](#quick-start) · [Apex Plugin](#apex-plugin) · [Dapr Plugin](#dapr-plugin) · [Dataverse Plugin](#dataverse-plugin) · [Contributing](#contributing)

</div>

---

## Quick Start

```bash
# Claude Code Marketplace
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install apex dapr dataverse

# Universal Skills CLI (Claude Code, Antigravity, Cursor, Codex, Copilot, Windsurf, Cline, OpenCode)
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/apex
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dapr
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dataverse
```

---

## Plugins

### Apex Plugin

**v1.2.0** | Scales spec and verification rigor to task size, with multi-model routing, anti-slop code checks, and an opt-in autopilot that logs every decision.

| Capability | Details |
|------------|---------|
| Task-Sized Alignment | `Surgical` (`<30 LOC`) edits directly, `Tactical` (`2-6` files) states a 3-line contract, and `Architectural` aligns on a short spec before coding |
| Opt-In Autopilot | `/apex:autopilot` runs end-to-end without blocking on Q&A, records choices in `.apex/decisions.tsv`, and pauses only on destructive, security, shared-deploy, or dead-end gates |
| Multi-Model & Arena | Routes fast `Scout`, scoped `Builder`, and deep-reasoning `Judge` subagents via `/apex:setup`, plus parallel `/apex:arena` comparisons |
| Verification & Lean Code | Root-cause `/apex:debug`, proof-only `/apex:interrogate`, `/apex:statechart` checks, `verify_evidence.py`, and `lean_diff_check.py` |
| Footprint | 10 skills + 21 `/apex:*` commands + 6 subagents + Node hooks (`always` by default, or `on-demand` per repo) |

```bash
/plugin install apex
```

[View Apex Documentation ->](plugins/apex/README.md)

---

<table>
<tr>
<td width="50%" valign="top">

### Dapr Plugin
**v3.4.0** | 100% Open-Source CNCF Dapr (`v1.19+`) & Dapr Agents (`v1.x`)

Plan, build, upgrade, migrate, validate, diagram, and deploy polyglot microservices, deterministic multi-app workflows, and durable AI agents with live compiler-style guardrails and zero vendor lock-in.

| Capability | Details |
|------------|---------|
| Languages & Testing | Python, .NET, TypeScript, Go, Java + Testcontainers (`DaprHarnessBuilder`, `@Testcontainers`) |
| Building Blocks & AI | All Dapr 1.19+ APIs (`BinaryStore`, `Vector`, `Search`, `DurableRAGPipeline`) + `dapr-agents` 1.x + MCP |
| Cloud Planning & SRE | Multi-Cloud Solution Planner (`ACA`/`AKS`, `EKS`/`ECS`, `GKE`/`Cloud Run`) + 1.19 Upgrade Scanner + SRE Alerts |
| Skills, Guardrails & Diagrams | 11 skills + YAML & AST code validators + live `PostToolUse` hook + SVG/PNG diagram engine |
| Commands & Subagents | 20 `/dapr:*` slash commands + 11 expert subagents |

```bash
/plugin install dapr
```

[View Documentation ->](plugins/dapr/README.md)

</td>
<td width="50%" valign="top">

### Dataverse Plugin
**v2.0.1** | Microsoft Dataverse (`v9.2`), Dynamics 365 & Power Platform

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

[View Documentation ->](plugins/dataverse/README.md)

</td>
</tr>
</table>

---

## Use Cases

| Apex (`v1.2.0`) | Dapr (`v3.4.0`) | Dataverse (`v2.0.1`) |
|-----------------|-----------------|----------------------|
| Short specs and trade-off comparisons before multi-file changes | Polyglot microservices, HTTP middleware & Pub/Sub | Dynamics 365, Standard/Elastic/Virtual tables & Alternate Key sync |
| Opt-in `/apex:autopilot` (`.apex/decisions.tsv`) + `/apex:catchup` & `/apex:pause` | Deterministic Saga, HITL & Multi-App Dapr Workflows | Stateless C# `IPlugin` `.nupkg` packages, Custom APIs & Virtual PCF |
| Multi-model `Scout` / `Builder` / `Judge` routing & `/apex:arena` comparisons | Durable multi-agent AI (`dapr-agents` 1.x, `ClaudeAgentExecutor` & MCP) | 22-tool Dataverse MCP server, Copilot Studio (`/api/mcp`) & Fabric Link |
| Proof-only `/apex:interrogate`, benchmark checks & `/apex:statechart` verification | Keyless K8s, ACA, AKS, EKS/ECS & Cloud Run + SRE alerts | `pac` CLI unpacked Solution ALM, Key Vault Env Vars & OIDC CI/CD |
| `/apex:unslop` diff cleanup & `/apex:codify` structural fixes | Live `PostToolUse` YAML/AST guardrails & SVG/PNG diagrams | Live `PostToolUse` OData, `IPlugin`, `Xrm.WebApi` & `Solution.xml` guardrails |

---

## Repository Structure

```text
sahibs-plugin-marketplace/
├── .claude-plugin/
│   └── marketplace.json        # Claude Code marketplace manifest (v2.4.0)
├── .cursor-plugin/
│   └── marketplace.json        # Cursor marketplace manifest (v2.4.0)
├── .github/
│   └── workflows/
│       └── ci.yml              # Cross-OS validation & Pytest CI pipeline
├── plugins/
│   ├── apex/                   # v1.2.0 Adaptive Spec, Verification & Lean Code Plugin
│   │   ├── skills/             # 10 cross-agent skills + log_decision, lean_diff_check, verify_evidence & validate_plan
│   │   ├── commands/           # 21 /apex:* slash commands (incl. autopilot, ship, teach, sharpen, reflect)
│   │   ├── agents/             # 6 subagents (scout, spec-challenger, slice-builder, spec-auditor, adversarial-judge, deslopper)
│   │   ├── hooks/              # Pure-Node SessionStart + PostToolUse hooks (always or on-demand)
│   │   ├── rules/              # Cross-agent rules (Antigravity, Cursor, Codex, Copilot, Gemini)
│   │   ├── scripts/            # Plugin validator & configure_models.py router
│   │   └── tests/              # 12-test Pytest validation suite
│   ├── dapr/                   # v3.4.0 Open-Source Dapr & Dapr Agents Master Plugin
│   │   ├── skills/             # 11 cross-agent skills + Multi-Cloud Solution Planner, YAML/Helm/AST validators & SVG/PNG engine
│   │   ├── commands/           # 20 /dapr:* slash commands (incl. /dapr:plan, /dapr:upgrade, /dapr:mcp, /dapr:observability)
│   │   ├── agents/             # 11 specialized subagents
│   │   ├── hooks/              # Real-time PostToolUse YAML & AST guardrail hook
│   │   ├── rules/              # Cross-agent rules
│   │   ├── scripts/            # Plugin validator, 1.19 upgrade scanner, cloud auth checks & dependency analyzer
│   │   └── tests/              # 77-test Pytest validation suite
│   └── dataverse/              # v2.0.1 Microsoft Dataverse & Power Platform Master Plugin
│       ├── mcp/                # 22-tool resilient Web API v9.2 & SDK v1.x MCP server
│       ├── skills/             # 11 cross-agent skills + Code/IPlugin & Solution/PCF XML validators
│       ├── commands/           # 12 /dataverse:* slash commands
│       ├── agents/             # 6 specialized subagents
│       ├── hooks/              # Real-time PostToolUse OData/IPlugin/PCF/Solution XML guardrail
│       ├── rules/              # Cross-agent rules
│       ├── scripts/            # Plugin validator & Dataverse toolchain readiness checker
│       └── tests/              # 14-test Pytest validation suite
├── LICENSE
└── README.md
```

---

## Contributing

1. Fork the repository
2. Create or update your plugin in `plugins/your-plugin-name/`
3. Update `.claude-plugin/marketplace.json` and `.cursor-plugin/marketplace.json`
4. Run all plugin `validate-plugin.mjs` scripts and `pytest` suites
5. Submit a pull request

See [plugins/apex/CONTRIBUTING.md](plugins/apex/CONTRIBUTING.md) and [plugins/dapr/CONTRIBUTING.md](plugins/dapr/CONTRIBUTING.md) for authoring standards.

---

## Support

- **Issues**: [GitHub Issues](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/issues)
- **Contact**: sahibsawhneyprofessional@gmail.com

---

<div align="center">

**Sahib Sawhney** · MIT License

</div>
