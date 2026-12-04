---
description: "Plan a cloud-specific or multi-cloud Dapr 1.19+ architecture across Azure, AWS, GCP, Kubernetes, or local dev with tailored components, keyless IAM, and enterprise integrations"
---

# `/dapr:plan` - Multi-Cloud Solution & Integration Planner

Generate a tailored Dapr 1.19+ and `dapr-agents` 1.x solution architecture using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-solution-planner/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/dapr-solution-planner/scripts/plan_dapr_solution.py`.

## Workflow

1. **Extract Requirements** from `$ARGUMENTS` (asking briefly only if cloud or core workload is ambiguous):
   - **Target Cloud**: `azure-aca`, `azure-aks`, `aws-eks`, `aws-ecs`, `gcp-gke`, `gcp-cloud-run`, `k8s`, `multi-cloud`, or `local`.
   - **Workloads & Integrations**: `api`, `pubsub`, `workflow`, `actors`, `agents`, `rag`, `blobs`, `jobs`, `webhooks`, `cdc`.
   - **Constraints**: `--portable` (open-source protocol portability across clouds), `--scale-to-zero`, existing DB/broker constraints.
2. **Run the Solution Planner Engine**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-solution-planner/scripts/plan_dapr_solution.py" \
     --cloud <target-cloud> \
     --workloads <csv-workloads>
   ```
   Pass `--emit-dir ./resources` when the user wants starter Dapr component & `Configuration` YAMLs generated and validated via `validate_dapr.py`.
3. **Deliver Actionable Architecture**:
   - Present the **Component & Managed Cloud Resource Matrix** + **Keyless IAM Roles** (`${CLAUDE_PLUGIN_ROOT}/skills/dapr-solution-planner/references/cloud-resource-matrix.md`).
   - Highlight any **Compute / State Compatibility Guardrails** (e.g., `minReplicas >= 1` for Workflows/Actors on ACA, GKE + Cloud SQL/AlloyDB instead of Firestore for Workflows on GCP, `binarystore.*` for >1 MiB blobs).
   - Map external SaaS (`HTTPEndpoint`), inbound webhooks, CDC (`Debezium` / `Drasi`), and ingress gateway patterns (`${CLAUDE_PLUGIN_ROOT}/skills/dapr-solution-planner/references/enterprise-integrations-and-topologies.md`).

## Examples

```text
/dapr:plan --cloud aws-eks --workloads api,pubsub,workflow,agents,blobs
/dapr:plan multi-cloud portable order saga + RAG agents across AKS and EKS
/dapr:plan azure-aca event-driven webhook processor with Service Bus and Cosmos DB
```
