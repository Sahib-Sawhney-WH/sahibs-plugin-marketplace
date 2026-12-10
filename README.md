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

## Plugin Catalog (`v2.13.1`)

| Plugin | Version | Focus & Guardrails | Footprint | Docs |
| :--- | :--- | :--- | :--- | :--- |
| **`apex`** | `v1.5.1` | Adaptive spec rigor, payoff-based `apex:*` delegation (short work built inline with one independent audit; long, parallel, or risky plans to per-task subagents via fail-closed `task_brief.py` waves & wave-join commits), opt-in `/apex:autopilot`, reachability-classified review & code/test-bloat checks | 10 skills · 21 commands · 7 agents · Node hooks | [README](plugins/apex/README.md) |
| **`dapr`** | `v3.4.2` | 100% open-source CNCF Dapr (`v1.18`-`v1.19+`) & `dapr-agents` (`v1.x`), multi-cloud solution planner, 1.19 upgrade & dependency scanners, BinaryStore/Vector/RAG & SVG/PNG diagrams | 11 skills · 20 commands · 11 agents · AST/YAML hooks | [README](plugins/dapr/README.md) |
| **`dataverse`** | `v2.2.0` | Microsoft Dataverse (`v9.2`), Dynamics 365 & Power Platform across Python (`v1.2+ GA`), .NET `IPlugin`, PCF Virtual React, Power Pages, `pac` ALM & read-only-by-default 22-tool MCP server (`mcp` v1 & v2) | 11 skills · 12 commands · 6 agents · MCP + XML/AST hooks | [README](plugins/dataverse/README.md) |
| **`otel`** | `v1.1.0` | OpenTelemetry (`SemConv v1.29+` & `GenAI`), polyglot structured logging, Operator `Instrumentation`, Collector `azureauth`/`filelog`/tail-sampling, eBPF & burn-rate SLOs | 9 skills · 12 commands · 6 agents · Code/Collector hooks | [README](plugins/otel/README.md) |
| **`mcp-forge`** | `v1.1.0` | Production MCP (`2026-07-28` stateless & `2025-11-25` Streamable HTTP / `stdio`; Python SDK `v2` `MCPServer`, TS, C#, Go), OAuth 2.1, anti-rebinding SSRF & live `stdio`/HTTP probe | 8 skills · 10 commands · 5 agents · Probe CLI + hooks | [README](plugins/mcp-forge/README.md) |
| **`cloud-iac`** | `v1.1.0` | Zero-trust Azure Bicep (AVM), OpenTofu `1.11+` & Terraform `1.11+` across Azure/AWS/GCP, VNet/VPC CIDR & `privatelink.*` DNS planner, `.tftest.hcl` & scanner/Infracost CI | 9 skills · 10 commands · 5 agents · Network CLI + hooks | [README](plugins/cloud-iac/README.md) |
| **`k8s-platform`** | `v1.1.0` | Kubernetes Gateway API `v1.5+` (`ReferenceGrant v1`, GAMMA mesh & Ingress converter), Argo CD, KEDA, Karpenter `v1`, External Secrets `v1`, `ValidatingAdmissionPolicy` & Kyverno `ValidatingPolicy` (CEL) | 8 skills · 10 commands · 5 agents · Multi-CRD hooks | [README](plugins/k8s-platform/README.md) |
| **`auth-zerotrust`** | `v1.1.0` | OAuth 2.1 + PKCE, OIDC (`Entra ID v2.0` & OBO, Auth0, Okta, Keycloak, Cognito), `DPoP`, Workload Identity, Passkeys, Postgres `RLS` & Fine-Grained AuthZ (`OpenFGA`, `SpiceDB`, `OPA`, `Cedar`) | 8 skills · 10 commands · 5 agents · Auth/Policy hooks | [README](plugins/auth-zerotrust/README.md) |
| **`graphql-bridge`** | `v1.1.0` | GraphQL Protocol Translation (`Dapr`, `@connect v0.4` REST/OData, `Cosmo` gRPC), Semantic `ACL`, Federation `v2.14+` & Hot Chocolate Fusion `16` (`.far`), Strawberry/Pothos/`gqlgen` & `i18n` | 9 skills · 10 commands · 5 agents · Planner CLI + hooks | [README](plugins/graphql-bridge/README.md) |

---

## Repository Structure

```text
sahibs-plugin-marketplace/
├── .claude-plugin/marketplace.json   # Claude Code marketplace manifest (v2.13.1)
├── .cursor-plugin/marketplace.json   # Cursor marketplace manifest (v2.13.1)
├── .github/workflows/ci.yml          # Cross-OS validation, CLI self-tests & Pytest CI pipeline
├── plugins/
│   ├── apex/                         # v1.5.1 Adaptive Spec, Payoff-Based Delegation & Lean Code/Tests
│   ├── dapr/                         # v3.4.2 CNCF Dapr (1.18-1.19+) & Dapr Agents (1.x)
│   ├── dataverse/                    # v2.2.0 Microsoft Dataverse, D365 & 22-Tool MCP Server (v1/v2)
│   ├── otel/                         # v1.1.0 OpenTelemetry, Structured Logging, Operator & Burn-Rate SRE
│   ├── mcp-forge/                    # v1.1.0 MCP 2026-07-28 & SDK v2 Security, Polyglot & HTTP/stdio Probe
│   ├── cloud-iac/                    # v1.1.0 Zero-Trust Bicep, OpenTofu/Terraform, GCP & Private DNS
│   ├── k8s-platform/                 # v1.1.0 Gateway API v1.5, GAMMA Mesh, Karpenter & CEL Admission
│   ├── auth-zerotrust/               # v1.1.0 OAuth 2.1, Multi-IdP, OBO, Passkeys, RLS, OpenFGA & Cedar
│   └── graphql-bridge/               # v1.1.0 Protocol Translation, Semantic ACL, Fusion 16, Dapr & i18n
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
