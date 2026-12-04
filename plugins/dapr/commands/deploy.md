---
description: "Deploy Dapr applications to Kubernetes (Helm HA), Azure Container Apps, AKS, AWS EKS, AWS ECS Fargate, GCP GKE, Google Cloud Run, or Docker Compose"
---

# `/dapr:deploy` - Multi-Cloud & Kubernetes Dapr Deployment

Generate infrastructure, keyless IAM bindings, and deployment manifests - or run validated deployments - using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/SKILL.md`.

## Supported Targets

| Target | Platform Reference | Key Production Rules |
| :--- | :--- | :--- |
| `k8s` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/kubernetes-production.md` | Helm `dapr/dapr --version 1.19.0 --set global.ha.enabled=true` (3-replica Scheduler/Placement/Sentry/Operator), sidecar CPU/memory limits, `dapr.io/block-shutdown-duration`, KEDA, or Dapr Shared. |
| `aca` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/azure.md` | Managed Dapr on Azure Container Apps (`daprComponents` schema: `componentType`, `version`, `metadata`, `secrets`, `secretRef`, `scopes`; Managed Identity `azureClientId`; `minReplicas: 1` for Workflows/Actors/Jobs). |
| `aks` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/azure.md` | AKS Dapr cluster extension or Helm HA + Entra Workload Identity (`azure.workload.identity/use: "true"`). |
| `eks` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/aws.md` | Helm HA + EKS Pod Identity / IRSA (omit static AWS keys in component YAML). |
| `ecs` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/aws.md` | ECS Fargate Task Definition (`awsvpc` localhost sharing) + `daprd` sidecar with `--dapr-listen-addresses=127.0.0.1` + AWS Cloud Map. |
| `gke` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/gcp-and-compose.md` | Helm HA + GKE Workload Identity Federation (explicit sidecar CPU/memory limits required on GKE Autopilot). |
| `cloudrun` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/gcp-and-compose.md` | Multi-container Cloud Run v2 (`app` ingress + `daprd` sidecar with `--dapr-listen-addresses=127.0.0.1`, `--min-instances=1` for Workflows/Jobs). |
| `compose` | `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/gcp-and-compose.md` | Docker Compose `network_mode: "service:<app>"` sidecar pattern + `placement` & `scheduler`. |

## Pre-Deployment Validation

1. Validate manifests: `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" <manifests> --mode <k8s|aca|local>`
2. Check cloud CLI auth before executing live commands:
   - Azure: `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-azure-auth.py"`
   - AWS: `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-aws-auth.py"`
   - GCP: `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-gcp-auth.py"`

## Examples

```text
/dapr:deploy aca --rg rg-orders-prod --env env-orders
/dapr:deploy k8s --namespace orders
/dapr:deploy eks --cluster prod-eks
/dapr:deploy ecs
/dapr:deploy cloudrun --project my-gcp-project --region us-central1
```
