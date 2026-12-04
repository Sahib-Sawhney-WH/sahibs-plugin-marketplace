---
name: dapr-cloud-and-kubernetes
description: Deploys, secures, and scales open-source Dapr and Dapr Agents in production across Kubernetes, Azure Container Apps, AKS, AWS EKS, AWS ECS Fargate, Google Cloud GKE, Cloud Run, and VMs. Use when configuring Helm HA, pod annotations, Bicep/Terraform, workload identities, mTLS, or resiliency.
---

# Production Cloud & Kubernetes Deployment for Dapr (v1.19+)

Guides production deployment, zero-trust security, resiliency, autoscaling, and keyless cloud IAM across **Kubernetes** AND **serverless/container platforms without Kubernetes** (Azure Container Apps, AWS ECS Fargate, Google Cloud Run, Docker Compose, VMs).

## Platform Selection Matrix (Kubernetes vs Serverless Containers)

| Platform | Needs K8s? | Dapr Control Plane | Full Actors & Workflows? | Keyless Cloud IAM | Reference |
| :--- | :---: | :--- | :---: | :--- | :--- |
| **Self-Managed K8s / AKS / EKS / GKE** | Yes | Full Helm HA (`operator`, `sentry`, `injector`, `placement`, `scheduler`) | **Yes (100%)** | AKS Workload ID · EKS Pod ID/IRSA · GKE Workload ID | [`references/kubernetes-production.md`](./references/kubernetes-production.md) |
| **Azure Container Apps (ACA)** | **No** | Managed by Azure (`configuration.dapr`) | Partial (Check ACA runtime tier for newest alpha APIs; State, Pub/Sub, Invoke, Secrets, Bindings native) | System-Assigned or User-Assigned Managed Identity (`azureClientId`) | [`references/azure.md`](./references/azure.md) |
| **AWS ECS on Fargate** | **No** | Sidecar container in Task Definition (`--dapr-listen-addresses=127.0.0.1`) | Stateless APIs out-of-box; Actors/Workflows need self-hosted `placement` + `scheduler` ECS services | ECS Task IAM Role (automatic) | [`references/aws.md`](./references/aws.md) |
| **Google Cloud Run** | **No** | Multi-container sidecar (`daprd` alongside ingress container) | Best for stateless Pub/Sub, State, Secrets, Invoke (scale-to-zero pauses background workers unless `minScale >= 1` + external scheduler) | Cloud Run Service Identity | [`references/gcp-and-compose.md`](./references/gcp-and-compose.md) |
| **Docker Compose / Linux VMs** | **No** | Companion `daprd` containers or `systemd` units | **Yes** (when `placement` & `scheduler` run) | Cloud env / Vault / IAM instance role | [`references/gcp-and-compose.md`](./references/gcp-and-compose.md) |

## Workflow

1. **Identify Target Platform & Backing Services** - Load the matching reference file above, [`references/observability-sre-and-alerts.md`](./references/observability-sre-and-alerts.md) (for OpenTelemetry Collector, Prometheus `PodMonitor`, and `PrometheusRule` alerts), [`../dapr-shared/crd-schemas.md`](../dapr-shared/crd-schemas.md), and [`../dapr-shared/component-templates/`](../dapr-shared/component-templates/statestores.md).
2. **Apply the 8 Production Non-Negotiables**:
   1. **Explicit Namespace** (never `default` in Kubernetes) & **Root-Level `scopes:`** on every `Component`, `Subscription`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, and `WorkflowAccessPolicy`.
   2. **Zero Inline Credentials**: Use **Keyless Cloud Workload / Managed Identity** first, or `secretKeyRef` + `auth.secretStore` + `Configuration.spec.secrets.scopes`.
   3. **mTLS + Access Control**: Keep Sentry mTLS enabled (`global.mtls.enabled=true`), configure `AccessControl` (`defaultAction: deny`), and lock down unused sidecar building blocks via `Configuration.spec.api.allowed`.
   4. **Resiliency + Dead-Letter Queues**: Pair every `Subscription` `deadLetterTopic` with a bounded inbound `Resiliency` retry policy.
   5. **Sidecar Resource Requests/Limits & Graceful Shutdown**: Set `dapr.io/sidecar-cpu-request`, `sidecar-memory-request`, `sidecar-cpu-limit`, `sidecar-memory-limit`, `dapr.io/block-shutdown-duration`, and `dapr.io/graceful-shutdown-seconds`.
   6. **Startup Ordering**: Gate app startup on `GET http://127.0.0.1:3500/v1.0/healthz/outbound` (or SDK `client.wait()`).
   7. **Workflow Retention**: Set `Configuration.spec.workflow.stateRetentionPolicy` so completed workflow state purges automatically.
   8. **Validate Before Apply**: Run `python "${CLAUDE_SKILL_DIR}/../dapr-review-and-validate/scripts/validate_dapr.py" <manifests>` to catch schema and security errors pre-deploy.
