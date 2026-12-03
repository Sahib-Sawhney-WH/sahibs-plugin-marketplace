# Sahib's Plugin Marketplace

<div align="center">

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![GitHub stars](https://img.shields.io/github/stars/Sahib-Sawhney-WH/sahibs-plugin-marketplace?style=social)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace)
[![Plugins](https://img.shields.io/badge/plugins-3-blue)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace)

**Production-grade plugins for Claude Code, Antigravity, Cursor, Gemini CLI, Codex & Copilot**

Adaptive Engineering OS (`Apex`) | Open-Source CNCF Dapr & Dapr Agents | Microsoft Dataverse & Power Platform

[Get Started](#quick-start) · [Apex Plugin](#apex-plugin-primary-engineering-os) · [Dapr Plugin](#dapr-plugin) · [Dataverse Plugin](#dataverse-plugin) · [Contributing](#contributing)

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

### Apex Plugin (Primary Engineering OS)

**v1.1.0** | 3-Gear Spec Alignment + Opt-In Autopilot + Multi-Model Routing + Hard Runtime Proof + Anti-Slop Lean Code

Language-agnostic foundational workflow plugin synthesizing upfront **Socratic spec discovery** (so you never build the wrong thing, without slowing down small surgical fixes), **opt-in "Never Block on the Human" Autopilot** (`.apex/decisions.tsv`), **always-on or `on-demand` activation**, **role-based multi-model routing**, **proof-only adversarial interrogation**, **statechart invariant verification**, and **automated anti-slop guardrails**.

| Capability | Details |
|------------|---------|
| 3-Gear Autonomy & Activation | Default `adaptive` triage (`Surgical` `<30 LOC` fast-track / `Tactical` 3-line contract / `Architectural` Socratic spec gate), opt-in `/apex:autopilot` (`scout` + `spec-challenger` + `.apex/decisions.tsv` + 4 Hard Gates), and `--activation always\|on-demand` |
| Multi-Model & Arena | Cognitive role routing (`Scout` / `Builder` / `Judge`) via `/apex:setup` + parallel `/apex:arena` candidate bake-offs & grafting |
| Verification & Forensics | 4-stage scientific `/apex:debug`, proof-only `/apex:interrogate`, `/apex:statechart` invariants, 7-Question Benchmark Vetting, and `verify_evidence.py` (blocks vacuous `0 tests` runs) |
| Lean Code & Ratcheting | `lean_diff_check.py` + `deslopper` (`Subtract-Before-Add`, `MUST KILL` comment/workaround cleanup, prose `unslop`) + 4-level `/apex:codify` |
| Skills, Commands & Hooks | 10 skills + 17 `/apex:*` slash commands + 6 subagents + live `SessionStart` & `PostToolUse` hooks |

```bash
/plugin install apex
```

[View Apex Documentation →](plugins/apex/README.md)

---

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

| Apex (`v1.1.0`) | Dapr (`v3.2.0`) | Dataverse (`v2.0.0`) |
|-----------------|-----------------|----------------------|
| Socratic spec discovery, domain reframing & trade-off matrices | Polyglot microservices, HTTP middleware & Pub/Sub | Dynamics 365, Standard/Elastic/Virtual tables & Alternate Key sync |
| Opt-in `/apex:autopilot` (`.apex/decisions.tsv`) + `/apex:catchup` & `/apex:pause` | Deterministic Saga, HITL & Multi-App Dapr Workflows | Stateless C# `IPlugin` `.nupkg` packages, Custom APIs & Virtual PCF |
| Multi-model `Scout` / `Builder` / `Judge` & `/apex:arena` bake-offs | Durable multi-agent AI (`dapr-agents` 1.x, `ClaudeAgentExecutor` & MCP) | 22-tool Dataverse MCP server, Copilot Studio (`/api/mcp`) & Fabric Link |
| Proof-only `/apex:interrogate`, 7-Question Benchmark & `/apex:statechart` proof | Keyless K8s, ACA, AKS, EKS/ECS & Cloud Run + SRE alerts | `pac` CLI unpacked Solution ALM, Key Vault Env Vars & OIDC CI/CD |
| `/apex:unslop` diff shrinking & `/apex:codify` structural ratcheting | Live `PostToolUse` YAML/AST guardrails & SVG/PNG diagrams | Live `PostToolUse` OData, `IPlugin`, `Xrm.WebApi` & `Solution.xml` guardrails |

---

## Repository Structure

```text
sahibs-plugin-marketplace/
├── .claude-plugin/
│   └── marketplace.json        # Claude Code marketplace manifest (v2.1.0)
├── .cursor-plugin/
│   └── marketplace.json        # Cursor marketplace manifest (v2.1.0)
├── .github/
│   └── workflows/
│       └── ci.yml              # Cross-OS validation & Pytest CI pipeline
├── plugins/
│   ├── apex/                   # v1.1.0 Primary Adaptive Engineering OS Plugin
│   │   ├── skills/             # 10 cross-agent skills + log_decision, lean_diff_check, verify_evidence & validate_plan
│   │   ├── commands/           # 17 /apex:* slash commands (incl. autopilot, catchup, pause)
│   │   ├── agents/             # 6 specialized subagents (scout, spec-challenger, slice-builder, spec-auditor, adversarial-judge, deslopper)
│   │   ├── hooks/              # SessionStart bootstrap + PostToolUse real-time lean guardrail (always or on-demand)
│   │   ├── rules/              # Cross-agent rules (Antigravity, Cursor, Codex, Copilot, Gemini)
│   │   ├── scripts/            # Plugin validator & configure_models.py multi-model/autonomy router
│   │   └── tests/              # Pytest validation suite
│   ├── dapr/                   # v3.2.0 Open-Source Dapr & Dapr Agents Master Plugin
│   │   ├── skills/             # 10 cross-agent skills + YAML/AST validators & SVG/PNG diagram engine
│   │   ├── commands/           # 16 /dapr:* slash commands
│   │   ├── agents/             # 11 specialized subagents
│   │   ├── hooks/              # Real-time PostToolUse YAML & AST guardrail hook
│   │   ├── rules/              # Cross-agent rules
│   │   ├── scripts/            # Plugin validator, cloud auth checks & dependency analyzer
│   │   └── tests/              # 55-test Pytest validation suite
│   └── dataverse/              # v2.0.0 Microsoft Dataverse & Power Platform Master Plugin
│       ├── mcp/                # 22-tool resilient Web API v9.2 & SDK v1.x MCP server
│       ├── skills/             # 11 cross-agent skills + Code/IPlugin & Solution/PCF XML validators
│       ├── commands/           # 12 /dataverse:* slash commands
│       ├── agents/             # 6 specialized subagents
│       ├── hooks/              # Real-time PostToolUse OData/IPlugin/PCF/Solution XML guardrail
│       ├── rules/              # Cross-agent rules
│       ├── scripts/            # Plugin validator & Dataverse toolchain readiness checker
│       └── tests/              # 13-test Pytest validation suite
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
