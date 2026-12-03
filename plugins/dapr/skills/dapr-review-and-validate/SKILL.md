---
name: dapr-review-and-validate
description: Audits and validates Dapr CRDs, Kubernetes workloads, dapr.yaml, Azure Container Apps components, durable workflows, pub/sub handlers, and Dapr Agents code for schema correctness, determinism, security, and resiliency, or generates clean Dapr manifests. Use when reviewing Dapr projects or validating YAML before deployment.
---

# Dapr Review, Audit & Schema Validator

Performs read-only static code/configuration reviews across Dapr projects AND provides automated Python CLI tools to validate or generate Dapr CRDs, Kubernetes manifests, `dapr.yaml` files, and Azure Container Apps Dapr components.

## Workflow

1. **Run Automated YAML / Manifest Validation First** — Whenever YAML manifests (`components/`, `resources/`, `dapr.yaml`, Kubernetes `Deployment`s, or ACA Dapr YAML/JSON) exist in scope, run [`scripts/validate_dapr.py`](./scripts/validate_dapr.py):
   ```bash
   # Auto-detects K8s vs local dapr.yaml vs ACA manifests across files or directories:
   python skills/dapr-review-and-validate/scripts/validate_dapr.py <file-or-directory> --mode auto

   # Force strict Kubernetes production checks (explicit namespace, secretKeyRef, scopes, sidecar limits):
   python skills/dapr-review-and-validate/scripts/validate_dapr.py ./k8s --mode k8s

   # Validate local dapr run setup (allows localhost empty passwords & envRef):
   python skills/dapr-review-and-validate/scripts/validate_dapr.py . --mode local

   # Run AST & polyglot application-code determinism / SDK / dependency validator:
   python skills/dapr-review-and-validate/scripts/validate_dapr_code.py .
   ```
2. **Load Targeted Code-Review Rule Checklists** — Based on what exists in the repository, read only the relevant checklist(s):
   - Workflows (`DWF-DET-*`, `DWF-ACT-*`, `DWF-MGT-*`) & Pub/Sub (`DPS-PUB-*`, `DPS-SUB-*`, `DPS-CFG-*`) -> [`references/workflow-and-pubsub-rules.md`](./references/workflow-and-pubsub-rules.md)
   - Dapr Agents (`DAG-TOOL-*`, `DAG-MEM-*`, `DAG-ORCH-*`, `DAG-OBS-*`, `DAG-HOOK-*`) -> [`references/agent-rules.md`](./references/agent-rules.md)
   - CRDs, Kubernetes, Cloud IAM, ACA, HTTP Middleware & Security (`DCRD-*`, `DK8S-*`, `DACA-*`, `DMW-*`, `DSEC-*`) -> [`references/k8s-cloud-security-rules.md`](./references/k8s-cloud-security-rules.md)
   - Runtime Error Codes (`ERR_*`, `DAPR_SCHEDULER_*`) -> [`../dapr-shared/error-codes.md`](../dapr-shared/error-codes.md)
3. **Emit Canonical Audit Report** — Format all findings strictly using [`../dapr-shared/review-report-format.md`](../dapr-shared/review-report-format.md). Write the severity sections first, count the bullets, and place exact counts in `Found: <C> critical, <W> warnings, <S> suggestions, <V> to verify`. Never print credential values, and never modify user files unless explicitly asked to fix findings.

## Generating Clean Dapr Manifests (`scripts/generate_resource.py`)

When the user asks to generate a validated Dapr Component, Subscription, Resiliency policy, Configuration, `MCPServer`, `HTTPEndpoint`, or Azure Container Apps Dapr component:
```bash
python skills/dapr-review-and-validate/scripts/generate_resource.py \
  --kind statestore-postgres --name statestore --target k8s --namespace production --app-id orders-api --output ./k8s/statestore.yaml
```
*(Run `--list` to see all built-in templates across `--target k8s | local | aca`.)*
