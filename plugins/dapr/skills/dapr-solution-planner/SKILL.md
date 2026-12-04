---
name: dapr-solution-planner
description: Plans multi-cloud and hybrid Dapr 1.19+ architectures across Azure, AWS, GCP, Kubernetes, and local dev. Maps workload requirements to managed cloud services, exact Dapr components, keyless IAM roles, compute trade-offs, and enterprise SaaS or CDC integrations.
---

# Dapr Multi-Cloud Solution & Integration Planner (v1.19+)

Designs complete, zero-lock-in Dapr 1.19+ and `dapr-agents` 1.x solution architectures tailored to a team's workload asks, target cloud(s), portability goals, and enterprise integrations.

## Execution Workflow

1. **Gather Workload & Cloud Inputs** (infer from prompt or ask concisely):
   - **Capabilities Needed**: `api` (sync RPC / gateways), `pubsub` (async events / streaming), `workflow` (durable sagas / HITL), `actors` (per-entity state / turn-taking), `agents` (`DurableAgent` / multi-agent / MCP), `rag` (`vector.*` / `search.*` / `dapr[rag]`), `blobs` (>1 MiB files / `binarystore.*`), `jobs` (distributed schedules), `webhooks` (external SaaS APIs), `cdc` (Debezium / CNCF Drasi).
   - **Target Platform**: `azure-aca` (Azure Container Apps), `azure-aks` (AKS), `aws-eks` (EKS), `aws-ecs` (ECS Fargate), `gcp-gke` (GKE Standard/Autopilot), `gcp-cloud-run` (Cloud Run), `k8s` (self-managed / OpenShift), `multi-cloud` (portable across >=2 clouds), or `local` (`dapr.yaml`).
   - **Constraints**: Scale-to-zero desires, multi-cloud portability (`--portable`), compliance/zero-trust mTLS, and existing databases/brokers.
2. **Generate Tailored Blueprint via CLI Planner**:
   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/plan_dapr_solution.py" \
     --cloud aws-eks \
     --workloads api,pubsub,workflow,agents,blobs \
     --portable
   ```
   Pass `--emit-dir ./resources` to scaffold starter Dapr YAMLs for the recommended components, then validate with `python "${CLAUDE_SKILL_DIR}/../dapr-review-and-validate/scripts/validate_dapr.py" ./resources`.
3. **Load Reference Matrices as Needed**:
   - Cloud-by-cloud managed resource -> Dapr `Component` mapping, State Store capability matrix (Actors / Outbox / Query / ETag), Compute trade-offs, and Keyless IAM roles -> [`references/cloud-resource-matrix.md`](./references/cloud-resource-matrix.md)
   - End-to-end solution blueprints, SaaS `HTTPEndpoint` + inbound webhook patterns, Kafka/Debezium CDC, CNCF Drasi change-driven agents, and API Gateway integration -> [`references/enterprise-integrations-and-topologies.md`](./references/enterprise-integrations-and-topologies.md)
4. **Render Architecture Diagram** (optional): Pair with [`../dapr-diagrams/SKILL.md`](../dapr-diagrams/SKILL.md) to render an official `docs.dapr.io` SVG/PNG or Mermaid diagram of the planned topology.

## Non-Negotiable Solution Planning Guardrails

- **State Store Capability Fit**: Workflows and Virtual Actors require a transactional actor-capable store (`actorStateStore: "true"`). On GCP, **never** pick `state.gcp.firestore` for Workflows/Actors (lacks actor transaction support) - use **Cloud SQL / AlloyDB (`state.postgresql` v2)** or **Memorystore (`state.redis` / `state.valkey`)**!
- **Scale-to-Zero vs Durable Timers**: Never combine `minReplicas: 0` (ACA) or request-only scale-to-zero (Cloud Run Services) with Dapr **Workflows, Virtual Actors, Jobs, or Streaming Pub/Sub** - suspended sidecars miss scheduler reminders and stream heartbeats. Keep `minReplicas >= 1` on ACA or use GKE / Cloud Run Worker Pools.
- **Large Payloads (>1 MiB)**: Keep workflow history and pub/sub events small (<64 KB). Offload documents, audio, and images to Dapr 1.19 **`binarystore.*`** (`aws.s3`, `azure.blobstorage`, `gcp.bucket`) and pass object keys (or `.WithBinaryStorePayloads(...)` in .NET).
- **100% Keyless Cloud Auth**: Always plan Azure Workload/Managed Identity (`azureClientId`), AWS EKS Pod Identity / IRSA / ECS Task Role, or GCP Workload Identity - zero static connection strings or API keys in production manifests.
