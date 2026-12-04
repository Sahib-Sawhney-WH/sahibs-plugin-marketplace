---
description: "Generate and validate Dapr CRDs (Component, Subscription v2alpha1, Configuration, Resiliency, HTTPEndpoint, MCPServer, WorkflowAccessPolicy) or Azure Container Apps components"
---

# `/dapr:component` - Dapr Resource & Component Generator

Generate schema-verified Dapr 1.19+ resources for Local, Kubernetes, Azure Container Apps, AWS, or GCP using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/crd-schemas.md`, `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/component-templates/`, and `${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/generate_resource.py`.

## Workflow

1. **Select Resource & Target Platform**:
   - **CRDs**: `Component` (State, Pub/Sub, SecretStore, ConfigurationStore, Conversation AI, Lock, Crypto, Bindings, Middleware, Pluggable), `Subscription` (`dapr.io/v2alpha1`), `Configuration`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, `WorkflowAccessPolicy`.
   - **Target**: `local` (`envRef` / localhost), `k8s` (explicit `namespace`, `secretKeyRef` or Workload Identity/IRSA, root `scopes:` & `auth:`), or `aca` (Azure Container Apps `componentType`, `version`, `metadata`, `secrets`, `secretRef`, `scopes`).
2. **Enforce Upstream Schema Rules**:
   - `scopes:` MUST sit at the **root** document level on `Component`, `Subscription`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, and `WorkflowAccessPolicy` - never nested inside `spec:`. Root `auth:` (`auth.secretStore`) sits at root on `Component` and `HTTPEndpoint`.
   - `Configuration` does NOT support `scopes:` (bind via `dapr.io/config`).
   - Prefer `state.postgresql` **`version: v2`**, `Subscription` **`dapr.io/v2alpha1`**, `rawPayload: "true"` (never `isRawPayload`), and `keyPrefix: none` on `agent-registry`.
3. **Generate & Validate**:
   - Use `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/generate_resource.py" --list` when matching a built-in template, or author from `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/component-templates/*.md`.
   - Always run `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" <generated-file>` before finishing.

## Examples

```text
/dapr:component statestore postgres --target k8s --app-id orders-api
/dapr:component pubsub servicebus --target aca --app-id orders-api
/dapr:component conversation openai --target local
/dapr:component mcp-server github-tools --target k8s
```
