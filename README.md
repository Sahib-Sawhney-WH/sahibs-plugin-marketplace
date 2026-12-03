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
# Claude Code Marketplace
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install apex dapr dataverse otel mcp-forge cloud-iac k8s-platform auth-zerotrust graphql-bridge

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

---

## Plugin Catalog (`v2.9.0`)

| Plugin | Version | Focus & Guardrails | Footprint | Docs |
| :--- | :--- | :--- | :--- | :--- |
| **`apex`** | `v1.2.0` | Adaptive spec rigor, opt-in `/apex:autopilot`, multi-model `Scout`/`Builder`/`Judge` routing, proof-only verification & anti-slop checks | 10 skills · 21 commands · 6 agents · Node hooks | [README](plugins/apex/README.md) |
| **`dapr`** | `v3.4.0` | 100% open-source CNCF Dapr (`v1.19+`) & `dapr-agents` (`v1.x`), multi-cloud solution planner, 1.19 upgrade scanner, BinaryStore/Vector/RAG & SVG/PNG diagrams | 11 skills · 20 commands · 11 agents · AST/YAML hooks | [README](plugins/dapr/README.md) |
| **`dataverse`** | `v2.0.1` | Microsoft Dataverse (`v9.2`), Dynamics 365 & Power Platform across Python, .NET `IPlugin`, PCF Virtual React, `pac` CLI ALM & 22-tool resilient MCP server | 11 skills · 12 commands · 6 agents · MCP + XML/AST hooks | [README](plugins/dataverse/README.md) |
| **`otel`** | `v1.0.0` | OpenTelemetry (`SemConv v1.29+` & `GenAI`), polyglot structured JSON logging (`structlog`, `[LoggerMessage]`, `pino`, `slog`), PII redaction, Collector & burn-rate SLOs | 9 skills · 12 commands · 6 agents · Code/Collector hooks | [README](plugins/otel/README.md) |
| **`mcp-forge`** | `v1.0.0` | Production MCP (`2025-06-18+` Streamable HTTP & `stdio`), OAuth 2.1 (`RFC 9728`/`8707`), anti-confused-deputy, Skills-over-MCP & live `stdio` conformance/token probe | 8 skills · 10 commands · 5 agents · Probe CLI + hooks | [README](plugins/mcp-forge/README.md) |
| **`cloud-iac`** | `v1.0.0` | Zero-trust Azure Bicep (AVM), OpenTofu & Terraform, collision-free VNet/VPC CIDR & `privatelink.*` DNS planner, OIDC subject pinning & `moved`/`import` refactors | 8 skills · 10 commands · 5 agents · Network CLI + hooks | [README](plugins/cloud-iac/README.md) |
| **`k8s-platform`** | `v1.0.0` | Kubernetes Gateway API `v1` (`Ingress` converter CLI), Argo CD `ApplicationSet`s, KEDA, Karpenter `v1`, External Secrets, Restricted Pod Security & drain-safe PDBs | 8 skills · 10 commands · 5 agents · Multi-CRD hooks | [README](plugins/k8s-platform/README.md) |
| **`auth-zerotrust`** | `v1.0.0` | OAuth 2.1 + PKCE (`S256`), OIDC, Entra ID v2.0 & cached OBO, Workload Identity, Passkeys & Fine-Grained AuthZ (`OpenFGA`, `SpiceDB`, `OPA Rego v1`, `Cedar`) | 8 skills · 10 commands · 5 agents · Auth/Policy hooks | [README](plugins/auth-zerotrust/README.md) |
| **`graphql-bridge`** | `v1.0.0` | GraphQL Protocol Translation (`Dapr`, `@connect` REST, `Cosmo` gRPC, OData), Semantic Anti-Corruption Layers (`ACL`), Federation v2, `DataLoader` `N+1` guardrails & SHA-256 `i18n` Localization | 9 skills · 10 commands · 5 agents · Planner CLI + hooks | [README](plugins/graphql-bridge/README.md) |

---

## Repository Structure

```text
sahibs-plugin-marketplace/
├── .claude-plugin/marketplace.json   # Claude Code marketplace manifest (v2.9.0)
├── .cursor-plugin/marketplace.json   # Cursor marketplace manifest (v2.9.0)
├── .github/workflows/ci.yml          # Cross-OS validation, CLI self-tests & Pytest CI pipeline
├── plugins/
│   ├── apex/                         # v1.2.0 Adaptive Spec, Multi-Model Routing & Lean Code
│   ├── dapr/                         # v3.4.0 CNCF Dapr (1.19+) & Dapr Agents (1.x)
│   ├── dataverse/                    # v2.0.1 Microsoft Dataverse, D365 & 22-Tool MCP Server
│   ├── otel/                         # v1.0.0 OpenTelemetry, Structured Logging & Burn-Rate SRE
│   ├── mcp-forge/                    # v1.0.0 MCP 2025-06-18+ Security, Skills & Live Probe
│   ├── cloud-iac/                    # v1.0.0 Zero-Trust Bicep, OpenTofu/Terraform & Private DNS
│   ├── k8s-platform/                 # v1.0.0 Gateway API v1, Argo CD, KEDA, Karpenter & Kyverno
│   ├── auth-zerotrust/               # v1.0.0 OAuth 2.1, Entra ID OBO, OpenFGA, OPA & Cedar
│   └── graphql-bridge/               # v1.0.0 Protocol Translation, Semantic ACL, Dapr BFF & i18n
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
