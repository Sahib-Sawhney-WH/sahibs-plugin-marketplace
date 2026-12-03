---
description: "Generate GitHub Actions or Azure DevOps CI/CD pipelines with Dapr CRD validation, OIDC keyless cloud auth, and multi-cloud deployment"
---

# `/dapr:cicd` - Dapr CI/CD Pipeline Generator

Generate production CI/CD workflows (GitHub Actions or Azure DevOps) with automated Dapr manifest validation and keyless OIDC cloud deployments.

## Pipeline Stages Generated

1. **CI Stage (Build, Test & Dapr Manifest Gate)**:
   - Language lint, typecheck, and unit tests (`pytest`, `dotnet test`, `npm test`, `go test ./...`, or `mvn test`).
   - **Dapr Schema & Security Gate**: runs `validate_dapr.py` across `./k8s`, `./aca`, or `./resources` (`--mode k8s` / `--mode aca`) to block plaintext secrets (`DSEC-001`), nested `spec.scopes` (`DCRD-001`), disabled mTLS (`DSEC-002`), and broken ACA components (`DACA-001/002`).
   - Container image build, non-root check, and push to GHCR / ACR / ECR / Artifact Registry.
2. **CD Stage (Keyless OIDC Cloud Deployment)**:
   - Uses federated OIDC (`azure/login@v2`, `aws-actions/configure-aws-credentials@v4`, `google-github-actions/auth@v2`) - never long-lived cloud secrets!
   - Deploys Dapr components/CRDs before rolling out application revisions (`aca`, `aks`, `eks`, `ecs`, `gke`, `cloudrun`, or Helm).
   - Runs post-deploy health & sidecar readiness verification.

## Examples

```text
/dapr:cicd github --target aca
/dapr:cicd github --target eks
/dapr:cicd github --target cloudrun
/dapr:cicd azure-devops --target aks
```
