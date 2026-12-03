---
name: dapr-review-and-validate
description: Audits and validates Dapr CRDs, Kubernetes workloads, dapr.yaml, Azure Container Apps components, durable workflows, pub/sub handlers, and Dapr Agents code for schema correctness, determinism, security, and resiliency, or generates clean Dapr manifests. Use when reviewing Dapr projects or validating YAML before deployment.
---

# Dapr Review, Audit & Schema Validator

Performs read-only static code/configuration reviews across Dapr projects AND provides automated Python CLI tools to validate or generate Dapr CRDs, Kubernetes manifests, `dapr.yaml` files, and Azure Container Apps Dapr components.

## Workflow

0. **Establish Repo Context, Live Deployment Scope & Pinned Versions First** - Before raising version or architecture findings, inspect build manifests (`pyproject.toml`, `requirements*.txt`, `*.csproj`, `package.json`, `go.mod`, `pom.xml`) and deployment pipelines (`charts/`, `k8s/`, `infra/`, `.github/workflows/`):
   - **Pinned Version Floor**: Check whether the project targets Dapr `1.19+` or is intentionally pinned to `1.15`-`1.18` (e.g., matching an AKS `Microsoft.Dapr` extension `1.17.x-msft` or managed ACA runtime), and check its pinned `dapr-agents` version:
     - **Dapr runtime floors**: `dapr.io/max-body-size` (`1.15+`), `Configuration.spec.workflow.stateRetentionPolicy` (`1.17+`, supported on `1.17.3` / `1.17.x-msft`), stable `/v1.0/jobs` (`1.18+`; `1.15-1.17` uses `/v1.0-alpha1/jobs`), and `dapr[workflow]` / `MCPServer` / `WorkflowAccessPolicy` / `is_patched` (`1.19+`). Do **not** flag `dapr==1.17.x` + `dapr-ext-workflow==1.17.x` as retired on `<1.19` pins.
     - **`dapr-agents` floors**: `DurableAgent` + `AgentRunner` (`>=1.0.0`), `Hooks` + `RequireApproval` (`>=1.0.3`), `MCPServer` auto-discovery (`>=1.0.4`), `dapr-agents[drasi]` + streaming (`>=1.0.6`), `ClaudeAgentExecutor` (`>=1.0.7`, `>=1.0.9` for session resume fix), `summarize_on_completion` + named workflow versions (`>=1.1.0`).
   - **Live vs Unused Manifests**: Trace which manifests CI/CD actually deploys (Helm templates, Kustomize overlays, Bicep) vs local-only (`dapr/components/`, `docker-compose.yml`) or unreferenced legacy files; validate local files with `--mode local` and pass `--exclude <dir>` for dead/undeployed folders.
   - **Agent Hosting Mode**: Check whether `DurableAgent` runs via native `AgentRunner` workflow orchestration (`DAG-ORCH-*`, `DAG-HOOK-*`, `DAG-MEM-*` apply) or is invoked inside a custom parent Dapr Workflow activity (`registry=None` / custom state store, where native `AgentRunner` workflow/registry rules do not apply).
   - **Pod Network Isolation**: When `daprd` listens strictly on loopback (`127.0.0.1` / Unix Domain Socket) inside a single-tenant pod protected by Kubernetes `NetworkPolicy`, treat `DAPR_API_TOKEN` as optional defense-in-depth (`suggestion`), not a critical vulnerability.
1. **Run Automated YAML / Manifest & Code Validation** - Whenever YAML manifests (`components/`, `resources/`, `dapr.yaml`, Helm charts, Kubernetes `Deployment`s, or ACA Dapr YAML/JSON) or application code exist in scope, run [`scripts/validate_dapr.py`](./scripts/validate_dapr.py) and [`scripts/validate_dapr_code.py`](./scripts/validate_dapr_code.py):
   ```bash
   # Auto-detects K8s vs local dapr.yaml vs Helm templates vs ACA manifests (scoped per folder/namespace):
   python skills/dapr-review-and-validate/scripts/validate_dapr.py <file-or-directory> --mode auto

   # Force strict Kubernetes production checks (or pipe rendered Helm templates via '-' stdin!):
   python skills/dapr-review-and-validate/scripts/validate_dapr.py ./k8s --mode k8s
   helm template ./chart | python skills/dapr-review-and-validate/scripts/validate_dapr.py - --mode k8s

   # Validate local dapr run setup (allows localhost/Compose empty passwords & envRef):
   python skills/dapr-review-and-validate/scripts/validate_dapr.py . --mode local

   # Run version-aware AST & polyglot application-code determinism / SDK / dependency validator:
   python skills/dapr-review-and-validate/scripts/validate_dapr_code.py .
   ```
2. **Load Targeted Code-Review Rule Checklists** - Based on what exists in the repository, read only the relevant checklist(s):
   - Workflows (`DWF-DET-*`, `DWF-ACT-*`, `DWF-MGT-*`) & Pub/Sub (`DPS-PUB-*`, `DPS-SUB-*`, `DPS-CFG-*`) -> [`references/workflow-and-pubsub-rules.md`](./references/workflow-and-pubsub-rules.md)
   - Dapr Agents (`DAG-TOOL-*`, `DAG-MEM-*`, `DAG-ORCH-*`, `DAG-OBS-*`, `DAG-HOOK-*`) -> [`references/agent-rules.md`](./references/agent-rules.md)
   - CRDs, Kubernetes, Cloud IAM, ACA, HTTP Middleware & Security (`DCRD-*`, `DK8S-*`, `DACA-*`, `DMW-*`, `DSEC-*`) -> [`references/k8s-cloud-security-rules.md`](./references/k8s-cloud-security-rules.md)
   - Runtime Error Codes (`ERR_*`, `DAPR_SCHEDULER_*`) -> [`../dapr-shared/error-codes.md`](../dapr-shared/error-codes.md)
3. **Emit Canonical Audit Report** - Format all findings strictly using [`../dapr-shared/review-report-format.md`](../dapr-shared/review-report-format.md). Write the severity sections first, count the bullets, and place exact counts in `Found: <C> critical, <W> warnings, <S> suggestions, <V> to verify`. Never print credential values, and never modify user files unless explicitly asked to fix findings.

## Generating Clean Dapr Manifests (`scripts/generate_resource.py`)

When the user asks to generate a validated Dapr Component, Subscription, Resiliency policy, Configuration, `MCPServer`, `HTTPEndpoint`, or Azure Container Apps Dapr component:
```bash
python skills/dapr-review-and-validate/scripts/generate_resource.py \
  --kind statestore-postgres --name statestore --target k8s --namespace production --app-id orders-api --output ./k8s/statestore.yaml
```
*(Run `--list` to see all built-in templates across `--target k8s | local | aca`.)*
