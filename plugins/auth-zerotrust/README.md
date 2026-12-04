# Auth Zero-Trust - OAuth 2.1, Entra ID, OBO & Fine-Grained AuthZ Plugin (`v1.0.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Zero-Trust Identity & Fine-Grained Authorization** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Covers **OAuth 2.1 + PKCE (`S256`)**, **OIDC**, **Microsoft Entra ID v2.0 & On-Behalf-Of (`OBO`)**, **Workload Identity / SPIFFE**, **Passkeys (`WebAuthn`)**, and **Fine-Grained ReBAC/ABAC (`OpenFGA`, `SpiceDB`, `OPA Rego v1`, `Cedar`)** - protected by live `PostToolUse` security guardrails.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install auth-zerotrust@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/auth-zerotrust
```

---

## What's Inside (`v1.0.1`)

- **8 Modular Skills**: `auth-oauth21-and-oidc`, `auth-entra-id-and-obo`, `auth-workload-and-mtls`, `auth-rebac-openfga-and-spicedb`, `auth-abac-opa-and-cedar`, `auth-passkeys-and-session-hygiene`, `auth-review-and-validate`, and `auth-zerotrust-shared`.
- **10 Slash Commands**: `/auth-zerotrust:oauth`, `/auth-zerotrust:entra`, `/auth-zerotrust:openfga`, `/auth-zerotrust:policy`, `/auth-zerotrust:workload`, `/auth-zerotrust:passkeys`, `/auth-zerotrust:audit`, `/auth-zerotrust:jwt-check`, `/auth-zerotrust:bff`, `/auth-zerotrust:multitenant`.
- **5 Specialized Subagents**: `oauth-oidc-architect`, `entra-obo-specialist`, `rebac-openfga-modeler`, `policy-engine-author`, `auth-security-auditor`.
