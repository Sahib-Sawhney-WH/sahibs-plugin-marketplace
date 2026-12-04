# Sahib's Plugin Marketplace

<div align="center">

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![GitHub stars](https://img.shields.io/github/stars/Sahib-Sawhney-WH/sahibs-plugin-marketplace?style=social)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace)
[![Plugins](https://img.shields.io/badge/plugins-9-blue)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace)

**Nine Production Engineering Plugins for Claude Code, Antigravity, Cursor, Gemini CLI, Codex & Copilot**

Apex · CNCF Dapr & Dapr Agents · Microsoft Dataverse · OpenTelemetry & Logging · MCP Forge · Cloud IaC · K8s Platform · Auth Zero-Trust · GraphQL Bridge

</div>

---

## Quick Start

```bash
# Claude Code Marketplace (install only the plugins your project uses to keep prompt context lean)
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install apex@sahibs-plugin-marketplace dapr@sahibs-plugin-marketplace

# Or install additional domain plugins as needed:
# /plugin install dataverse@sahibs-plugin-marketplace otel@sahibs-plugin-marketplace mcp-forge@sahibs-plugin-marketplace
# /plugin install cloud-iac@sahibs-plugin-marketplace k8s-platform@sahibs-plugin-marketplace auth-zerotrust@sahibs-plugin-marketplace graphql-bridge@sahibs-plugin-marketplace

# Universal Skills CLI (Claude Code, Antigravity, Cursor, Codex, Copilot, Windsurf, Cline, OpenCode)
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/apex
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dapr
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dataverse
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/otel
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/mcp-forge
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/cloud-iac
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/k8s-platform
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/auth-zerotrust
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/graphql-bridge
```

> **Context Budget Tip**: Each plugin keeps its visible skill metadata compact (`< 3,000` chars per plugin), and detailed reference docs load progressively on demand. Even so, enable only the plugins relevant to each repository (for example `apex` + `dapr` + `otel`) rather than all 9 simultaneously so your coding agent's system prompt stays maximally focused.

---

## Plugin Catalog (`v2.11.2`)

| Plugin | Version | Focus & Guardrails | Footprint | Docs |
| :--- | :--- | :--- | :--- | :--- |
| **`apex`** | `v1.3.2` | Adaptive spec rigor, output-volume subagent routing (`investigator` + parallel-safe joins), opt-in `/apex:autopilot`, reachability-classified review & code/test-bloat checks | 10 skills · 21 commands · 7 agents · Node hooks | [README](plugins/apex/README.md) |
| **`dapr`** | `v3.4.1` | 100% open-source CNCF Dapr (`v1.19+`) & `dapr-agents` (`v1.x`), multi-cloud solution planner, 1.19 upgrade scanner, BinaryStore/Vector/RAG & SVG/PNG diagrams | 11 skills · 20 commands · 11 agents · AST/YAML hooks | [README](plugins/dapr/README.md) |
| **`dataverse`** | `v2.1.1` | Microsoft Dataverse (`v9.2`), Dynamics 365 & Power Platform across Python (`v1.0 GA`), .NET `IPlugin`, PCF Virtual React, `pac` CLI ALM & hardened 22-tool MCP server | 11 skills · 12 commands · 6 agents · MCP + XML/AST hooks | [README](plugins/dataverse/README.md) |
| **`otel`** | `v1.0.1` | OpenTelemetry (`SemConv v1.29+` & `GenAI` `gen_ai.provider.name`), polyglot structured JSON logging (`structlog`, `[LoggerMessage]`, `pino`, `slog`), PII redaction, Collector & burn-rate SLOs | 9 skills · 12 commands · 6 agents · Code/Collector hooks | [README](plugins/otel/README.md) |
| **`mcp-forge`** | `v1.0.2` | Production MCP (`2025-11-25` Streamable HTTP & `stdio`), OAuth 2.1 (`RFC 9728`/`8707`/CIMD), anti-confused-deputy, Skills-over-MCP & live `stdio` conformance/token probe | 8 skills · 10 commands · 5 agents · Probe CLI + hooks | [README](plugins/mcp-forge/README.md) |
| **`cloud-iac`** | `v1.0.1` | Zero-trust Azure Bicep (AVM), OpenTofu `1.11+` & Terraform `1.11+`, collision-free VNet/VPC CIDR & `privatelink.*` DNS planner, OIDC subject pinning & `moved`/`import` refactors | 8 skills · 10 commands · 5 agents · Network CLI + hooks | [README](plugins/cloud-iac/README.md) |
| **`k8s-platform`** | `v1.0.1` | Kubernetes Gateway API `v1` (`Ingress` converter CLI), Argo CD `ApplicationSet`s, KEDA, Karpenter `v1`, External Secrets `v1`, Restricted Pod Security & drain-safe PDBs | 8 skills · 10 commands · 5 agents · Multi-CRD hooks | [README](plugins/k8s-platform/README.md) |
| **`auth-zerotrust`** | `v1.0.2` | OAuth 2.1 + PKCE (`S256`), OIDC, Entra ID v2.0 & cached OBO, Workload Identity, Passkeys (`__Host-` cookies) & Fine-Grained AuthZ (`OpenFGA`, `SpiceDB`, `OPA 1.0+`, `Cedar`) | 8 skills · 10 commands · 5 agents · Auth/Policy hooks | [README](plugins/auth-zerotrust/README.md) |
| **`graphql-bridge`** | `v1.0.3` | GraphQL Protocol Translation (`Dapr`, `@connect v0.4` REST/OData, `Cosmo` gRPC), Semantic Anti-Corruption Layers (`ACL`), Federation v2.14+, `DataLoader` `N+1` guardrails & SHA-256 `i18n` Localization | 9 skills · 10 commands · 5 agents · Planner CLI + hooks | [README](plugins/graphql-bridge/README.md) |

---

## Repository Structure

```text
sahibs-plugin-marketplace/
├── .claude-plugin/marketplace.json   # Claude Code marketplace manifest (v2.11.2)
├── .cursor-plugin/marketplace.json   # Cursor marketplace manifest (v2.11.2)
├── .github/workflows/ci.yml          # Cross-OS validation, CLI self-tests & Pytest CI pipeline
├── plugins/
│   ├── apex/                         # v1.3.2 Adaptive Spec, Thin-Orchestrator Subagents & Lean Code/Tests
│   ├── dapr/                         # v3.4.1 CNCF Dapr (1.19+) & Dapr Agents (1.x)
│   ├── dataverse/                    # v2.1.1 Microsoft Dataverse, D365 & 22-Tool MCP Server
│   ├── otel/                         # v1.0.1 OpenTelemetry, Structured Logging & Burn-Rate SRE
│   ├── mcp-forge/                    # v1.0.2 MCP 2025-11-25 Security, Skills & Live Probe
│   ├── cloud-iac/                    # v1.0.1 Zero-Trust Bicep, OpenTofu/Terraform & Private DNS
│   ├── k8s-platform/                 # v1.0.1 Gateway API v1, Argo CD, KEDA, Karpenter & Kyverno
│   ├── auth-zerotrust/               # v1.0.2 OAuth 2.1, Entra ID OBO, OpenFGA, OPA & Cedar
│   └── graphql-bridge/               # v1.0.3 Protocol Translation, Semantic ACL, Dapr BFF & i18n
├── LICENSE
└── README.md
```

---

## Contributing

1. Fork the repository
2. Create or update your plugin under `plugins/<plugin-name>/`
3. Update `.claude-plugin/marketplace.json` and `.cursor-plugin/marketplace.json`
4. Run all `validate-plugin.mjs` scripts, `--self-test` CLIs, and `pytest` suites
5. Submit a pull request

---

## Support

- **Issues**: [GitHub Issues](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/issues)
- **Contact**: sahibsawhneyprofessional@gmail.com

---

<div align="center">

**Sahib Sawhney** · MIT License

</div>
