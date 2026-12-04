---
description: "Stream, inspect, and diagnose Dapr application and daprd sidecar logs across Local, Kubernetes, Azure Container Apps, ECS, and Cloud Run"
---

# `/dapr:logs` - Dapr Sidecar & Application Log Diagnostics

Inspect application and `daprd` sidecar logs across environments and cross-reference `ERR_*` / `DAPR_SCHEDULER_*` codes against `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/error-codes.md`.

## Environment Commands

- **Local (`dapr.yaml` / `dapr run`)**:
  - Check `.dapr/logs/` or active `dapr list` instances, plus live metadata: `curl -s http://localhost:3500/v1.0/metadata`
- **Kubernetes (AKS / EKS / GKE)**:
  ```bash
  kubectl logs deploy/<app> -c daprd --tail=200
  kubectl logs deploy/<app> -c <app> --tail=200
  kubectl logs -n dapr-system -l app=dapr-scheduler --tail=100
  kubectl logs -n dapr-system -l app=dapr-placement-server --tail=100
  ```
- **Azure Container Apps**:
  ```bash
  az containerapp logs show --name <app> --resource-group <rg> --type system --tail 100
  az containerapp logs show --name <app> --resource-group <rg> --tail 100
  ```
- **AWS ECS / Google Cloud Run**:
  - CloudWatch log group `/ecs/<service>` (`daprd` container stream) or `gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="<app>"' --limit=100`.

## Automatic Diagnosis

Match any `ERR_*` or `DAPR_SCHEDULER_*` error code in the output against `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/error-codes.md` and provide the exact root cause and fix.

## Examples

```text
/dapr:logs orders-api --sidecar
/dapr:logs orders-api --k8s --namespace production
```
