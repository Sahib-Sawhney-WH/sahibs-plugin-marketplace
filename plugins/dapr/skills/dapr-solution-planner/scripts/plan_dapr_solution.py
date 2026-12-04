#!/usr/bin/env python3
"""
Dapr Multi-Cloud Solution & Integration Planner (v3.4)
Maps workload asks (microservices, pubsub, workflows, actors, durable agents, RAG/vector,
large blobs, jobs, webhooks, CDC) and target clouds (Azure ACA/AKS, AWS EKS/ECS, GCP GKE/Cloud Run,
Kubernetes, Multi-Cloud, Local) to exact Dapr components, managed cloud services, keyless IAM roles,
architectural guardrails, and starter manifests.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence, Set

VALID_CLOUDS = (
    "azure-aca",
    "azure-aks",
    "aws-eks",
    "aws-ecs",
    "gcp-gke",
    "gcp-cloud-run",
    "k8s",
    "multi-cloud",
    "local",
)
VALID_WORKLOADS = (
    "api",
    "pubsub",
    "workflow",
    "actors",
    "agents",
    "rag",
    "blobs",
    "jobs",
    "webhooks",
    "cdc",
)
STATEFUL_TIMER_WORKLOADS = {"workflow", "actors", "agents", "jobs"}


@dataclass
class ComponentChoice:
    logical_name: str
    dapr_type: str
    version: str
    managed_service: str
    iam_role: str
    notes: str


@dataclass
class SolutionPlan:
    cloud: str
    portable: bool
    scale_to_zero: bool
    workloads: List[str]
    compute_summary: str
    guardrails: List[str] = field(default_factory=list)
    components: List[ComponentChoice] = field(default_factory=list)
    sidecar_profile: Dict[str, str] = field(default_factory=dict)


CLOUD_COMPUTE_SUMMARY: Dict[str, str] = {
    "azure-aca": "Azure Container Apps (managed Dapr extension; uses ARM/Bicep daprComponents schema, Managed Identity).",
    "azure-aks": "Azure Kubernetes Service + Helm dapr/dapr HA (full Dapr 1.19+ CRDs, Entra Workload Identity).",
    "aws-eks": "Amazon EKS + Helm dapr/dapr HA (full Dapr 1.19+ CRDs, EKS Pod Identity / IRSA).",
    "aws-ecs": "AWS ECS Fargate multi-container Task Definition (daprd sidecar on 127.0.0.1 + self-hosted Scheduler/Placement in VPC + IAM Task Role).",
    "gcp-gke": "Google Kubernetes Engine (Autopilot or Standard) + Helm dapr/dapr HA (full Dapr 1.19+ CRDs, GKE Workload Identity).",
    "gcp-cloud-run": "Google Cloud Run multi-container sidecar (daprd on 127.0.0.1 + Cloud Run Service Account; best for stateless HTTP/webhooks).",
    "k8s": "Self-managed Kubernetes / OpenShift + Helm dapr/dapr HA (pass fsGroup=null on Scheduler & Placement for OpenShift SCCs).",
    "multi-cloud": "Portable Kubernetes (AKS + EKS + GKE) with identical logical component names and Helm per-cloud environment overlays.",
    "local": "Local Dapr Multi-App Run (dapr.yaml + dapr init Redis/Scheduler/Zipkin or zero-Docker SQLite).",
}


def build_solution_plan(
    cloud: str,
    workloads: Sequence[str],
    portable: bool = False,
    scale_to_zero: bool = False,
) -> SolutionPlan:
    wset: Set[str] = {w.strip().lower() for w in workloads if w.strip()}
    if not wset:
        wset = {"api"}
    ordered_w = [w for w in VALID_WORKLOADS if w in wset]
    plan = SolutionPlan(
        cloud=cloud,
        portable=portable,
        scale_to_zero=scale_to_zero,
        workloads=ordered_w,
        compute_summary=CLOUD_COMPUTE_SUMMARY[cloud],
    )

    stateful_used = sorted(wset & STATEFUL_TIMER_WORKLOADS)
    if scale_to_zero and stateful_used:
        plan.guardrails.append(
            f"CRITICAL FIT WARNING: Scale-to-zero conflicts with {', '.join(stateful_used)}. "
            "Suspended sidecars cannot receive dapr-scheduler reminders or workflow/actor turns. "
            "Set minReplicas >= 1 (ACA) or deploy workers to Kubernetes / always-allocated worker pools."
        )
    if cloud == "gcp-cloud-run" and stateful_used:
        plan.guardrails.append(
            f"COMPUTE WARNING: Request-scoped Google Cloud Run Services throttle CPU between HTTP requests and break {', '.join(stateful_used)} gRPC streams. "
            "Move stateful Dapr Workflows/Agents/Actors to GKE Autopilot/Standard (or always-on Cloud Run Worker Pools with a reachable dapr-scheduler)."
        )
    if cloud == "azure-aca":
        plan.guardrails.append(
            "ACA SCHEMA NOTE: Azure Container Apps uses ARM/Bicep `daprComponents` (`componentType`, `secretRef`, `scopes`), NOT `apiVersion: dapr.io/v1alpha1` YAML."
        )
        if "agents" in wset or "workflow" in wset:
            plan.guardrails.append(
                "ACA VERSION NOTE: Verify the ACA managed Dapr runtime version before relying on Dapr 1.18+ CRDs (`MCPServer`, `WorkflowAccessPolicy`); choose AKS when full 1.18+/1.19+ CRD control is required."
            )
        if {"blobs", "rag"} & wset:
            plan.guardrails.append(
                "ACA 1.19 ALPHA COMPONENT NOTE: `binarystore.*`, `vector.*`, and `search.*` require Dapr 1.19+ and may not yet be enabled on ACA's managed Dapr extension; deploy to AKS or self-hosted sidecars if required immediately."
            )
    if cloud in {"gcp-gke", "gcp-cloud-run"} and ({"workflow", "actors", "agents"} & wset):
        plan.guardrails.append(
            "GCP STATE STORE RULE: Never use `state.gcp.firestore` for Workflows, Actors, or DurableAgent (Firestore lacks Dapr actor/transaction support). Use Cloud SQL / AlloyDB (`state.postgresql` v2) or Memorystore (`state.redis`)."
        )

    needs_actor_state = bool({"workflow", "actors", "agents"} & wset)
    needs_kv_state = needs_actor_state or bool({"api", "cdc"} & wset)
    needs_pubsub = bool({"pubsub", "agents", "cdc", "webhooks"} & wset)

    # 1. State Store (Actor/Workflow capable when needed)
    if needs_kv_state:
        store_name = "agent-workflow" if "agents" in wset else "statestore"
        if cloud == "local":
            plan.components.append(
                ComponentChoice(store_name, "state.sqlite", "v1", "Local SQLite WAL file (or state.redis)", "None (local file)", "Set actorStateStore: \"true\" when running Workflows/Actors/Agents.")
            )
        elif portable or cloud in {"k8s", "multi-cloud", "gcp-gke", "gcp-cloud-run"}:
            svc_map = {
                "azure-aca": ("Azure Database for PostgreSQL Flexible Server", "Entra Workload/Managed Identity DB user"),
                "azure-aks": ("Azure Database for PostgreSQL Flexible Server", "Entra Workload Identity DB user"),
                "aws-eks": ("Amazon Aurora PostgreSQL / RDS", "AWS RDS IAM Auth + EKS Pod Identity"),
                "aws-ecs": ("Amazon Aurora PostgreSQL / RDS", "AWS RDS IAM Auth + ECS Task Role"),
                "gcp-gke": ("Cloud SQL for PostgreSQL / AlloyDB", "roles/cloudsql.client + Cloud SQL IAM DB Auth"),
                "gcp-cloud-run": ("Cloud SQL for PostgreSQL", "roles/cloudsql.client"),
            }
            msvc, mrole = svc_map.get(cloud, ("Managed PostgreSQL 16+", "Workload Identity / secretKeyRef"))
            plan.components.append(
                ComponentChoice(store_name, "state.postgresql", "v2", msvc, mrole, "Supports actorStateStore, Transactions, ETags, State Query API, and Transactional Outbox.")
            )
        elif cloud in {"azure-aca", "azure-aks"}:
            plan.components.append(
                ComponentChoice(store_name, "state.azure.cosmosdb", "v1", "Azure Cosmos DB (NoSQL API)", "Cosmos DB Built-in Data Contributor (data-plane RBAC)", "Supports actorStateStore, Outbox, and Query API; set azureClientId for keyless auth.")
            )
        elif cloud in {"aws-eks", "aws-ecs"}:
            plan.components.append(
                ComponentChoice(store_name, "state.aws.dynamodb", "v1", "Amazon DynamoDB", "dynamodb:GetItem,PutItem,DeleteItem,Query,TransactWriteItems (Pod Identity / Task Role)", "Supports actorStateStore, Transactions, ETags, and TTL (use state.postgresql v2 if State Query API is needed).")
            )

    # 1b. Multi-Agent Registry Store
    if "agents" in wset:
        reg_type = "state.redis" if cloud == "local" else ("state.postgresql" if (portable or cloud.startswith("gcp") or cloud in {"k8s", "multi-cloud"}) else ("state.azure.cosmosdb" if cloud.startswith("azure") else "state.aws.dynamodb"))
        reg_ver = "v2" if reg_type == "state.postgresql" else "v1"
        plan.components.append(
            ComponentChoice("agent-registry", reg_type, reg_ver, "Shared multi-agent registry store", "Same keyless identity as primary state store", "MUST set metadata `keyPrefix: none` and `actorStateStore: \"false\"` so Coordinator and Specialists discover each other.")
        )

    # 2. Pub/Sub Broker
    if needs_pubsub:
        ps_name = "agent-pubsub" if ("agents" in wset and "pubsub" not in wset) else "pubsub"
        if cloud == "local":
            plan.components.append(ComponentChoice(ps_name, "pubsub.redis", "v1", "Local Dapr Redis container", "None (local)", "Pair Subscription v2alpha1 deadLetterTopic with Resiliency inbound retry."))
        elif portable or cloud in {"k8s", "multi-cloud"} or "cdc" in wset:
            msvc = {"aws-eks": "Amazon MSK (Kafka)", "aws-ecs": "Amazon MSK (Kafka)", "azure-aks": "Azure Event Hubs (Kafka endpoint) / Managed Kafka", "gcp-gke": "Google Cloud Managed Service for Apache Kafka"}.get(cloud, "Apache Kafka / Redpanda")
            plan.components.append(ComponentChoice(ps_name, "pubsub.kafka", "v1", msvc, "Workload Identity OIDC/IAM SASL or mTLS", "Supports high-throughput partitions, Debezium CDC, and Dapr 1.19 opt-in atomic transactions."))
        elif cloud in {"azure-aca", "azure-aks"}:
            plan.components.append(ComponentChoice(ps_name, "pubsub.azure.servicebus.topics", "v1", "Azure Service Bus Topics (Standard/Premium)", "Azure Service Bus Data Sender + Data Receiver", "Native DLQ, sessions, scheduled messages, and KEDA autoscaling."))
        elif cloud in {"aws-eks", "aws-ecs"}:
            plan.components.append(ComponentChoice(ps_name, "pubsub.aws.snssqs", "v1", "Amazon SNS + Amazon SQS", "sns:Publish + sqs:ReceiveMessage,DeleteMessage,SendMessage", "Durable topic fan-out to per-service SQS queues + DLQ."))
        elif cloud in {"gcp-gke", "gcp-cloud-run"}:
            plan.components.append(ComponentChoice(ps_name, "pubsub.gcp.pubsub", "v1", "Google Cloud Pub/Sub", "roles/pubsub.publisher + roles/pubsub.subscriber", "Global managed fan-out, ordering keys, and dead-letter topics."))

    # 3. Binary Store (Large Payloads >1 MiB)
    if "blobs" in wset:
        if cloud == "local":
            plan.components.append(ComponentChoice("blobstore", "binarystore.in-memory", "v1", "In-memory / MinIO S3 local blob store", "None", "Offload payloads >1 MiB outside workflow/state stores (/v1.0-alpha1/binarystore)."))
        elif portable or cloud in {"aws-eks", "aws-ecs", "k8s", "multi-cloud"}:
            plan.components.append(ComponentChoice("blobstore", "binarystore.aws.s3", "v1", "Amazon S3 (or S3-compatible MinIO / R2 / Ceph)", "s3:GetObject,PutObject,DeleteObject,ListBucket", "Dapr 1.19 streaming Binary Store; pairs with .NET WithBinaryStorePayloads."))
        elif cloud in {"azure-aca", "azure-aks"}:
            plan.components.append(ComponentChoice("blobstore", "binarystore.azure.blobstorage", "v1", "Azure Blob Storage", "Storage Blob Data Contributor", "Dapr 1.19 streaming Binary Store with Entra Workload Identity."))
        elif cloud in {"gcp-gke", "gcp-cloud-run"}:
            plan.components.append(ComponentChoice("blobstore", "binarystore.gcp.bucket", "v1", "Google Cloud Storage (GCS)", "roles/storage.objectUser", "Dapr 1.19 streaming Binary Store with GKE/Cloud Run Workload Identity."))

    # 4. Conversation AI (LLM) & MCP
    if "agents" in wset or "rag" in wset:
        if cloud == "local":
            plan.components.append(ComponentChoice("llm-provider", "conversation.ollama", "v1", "Local Ollama server (:11434)", "None", "Swap to cloud LLM in prod without changing DaprChatClient(\"llm-provider\") code."))
        elif cloud in {"azure-aca", "azure-aks"} and not portable:
            plan.components.append(ComponentChoice("llm-provider", "conversation.openai", "v1", "Azure OpenAI / Microsoft Foundry", "Cognitive Services OpenAI User", "Supports prompt cacheTTL, PII scrubbing, and tool calling via Conversation v1alpha2."))
        elif cloud in {"aws-eks", "aws-ecs"} and not portable:
            plan.components.append(ComponentChoice("llm-provider", "conversation.aws.bedrock", "v1", "Amazon Bedrock (Claude / Nova / Llama)", "bedrock:InvokeModel,InvokeModelWithResponseStream", "Keyless Pod Identity / Task Role LLM access via Conversation v1alpha2."))
        elif cloud in {"gcp-gke", "gcp-cloud-run"} and not portable:
            plan.components.append(ComponentChoice("llm-provider", "conversation.googleai", "v1", "Google Gemini / Vertex AI", "roles/aiplatform.user (or Secret Manager API key)", "Vendor-neutral LLM access via Conversation v1alpha2."))
        else:
            plan.components.append(ComponentChoice("llm-provider", "conversation.openai", "v1", "OpenAI / Anthropic (`conversation.anthropic`) / OpenAI-compatible gateway", "Secret Store secretKeyRef", "Keep metadata.name: llm-provider for zero-code provider switching."))

    # 5. Vector & Search (RAG)
    if "rag" in wset:
        plan.components.append(ComponentChoice("vectorstore", "vector.meilisearch", "v1", "Meilisearch (or pgvector via dapr[rag])", "Secret Store API key", "Dapr 1.19 Vector building block (/v1.0-alpha1/vector) + Search (`search.meilisearch`)."))

    # 6. Secret Store
    if cloud != "local":
        sec_map = {
            "azure-aca": ("secretstores.azure.keyvault", "Azure Key Vault", "Key Vault Secrets User"),
            "azure-aks": ("secretstores.azure.keyvault", "Azure Key Vault", "Key Vault Secrets User"),
            "aws-eks": ("secretstores.aws.secretmanager", "AWS Secrets Manager", "secretsmanager:GetSecretValue"),
            "aws-ecs": ("secretstores.aws.secretmanager", "AWS Secrets Manager", "secretsmanager:GetSecretValue"),
            "gcp-gke": ("secretstores.gcp.secretmanager", "GCP Secret Manager", "roles/secretmanager.secretAccessor"),
            "gcp-cloud-run": ("secretstores.gcp.secretmanager", "GCP Secret Manager", "roles/secretmanager.secretAccessor"),
        }
        stype, msvc, mrole = sec_map.get(cloud, ("secretstores.hashicorp.vault", "HashiCorp Vault / OpenBao (or K8s Secrets)", "Kubernetes Auth / AppRole"))
        if portable and cloud == "multi-cloud":
            stype, msvc, mrole = ("secretstores.hashicorp.vault", "HashiCorp Vault / OpenBao (or per-cloud KeyVault/SecretsManager overlay)", "OIDC / Workload Identity")
        plan.components.append(ComponentChoice("secretstore", stype, "v1", msvc, mrole, "Scope allowed secrets via Configuration.spec.secrets.scopes."))

    # 7. External Webhooks / SaaS HTTPEndpoint
    if "webhooks" in wset:
        plan.components.append(ComponentChoice("external-saas", "HTTPEndpoint (kind)", "v1alpha1", "Outbound SaaS REST API (Stripe/GitHub/Dataverse/ServiceNow)", "secretKeyRef header or mTLS clientTLS", "Invoke via /v1.0/invoke/external-saas/method/<path> with Resiliency circuit breakers."))

    # Sidecar sizing & runtime profile
    max_body = "16Mi" if "blobs" in wset else "4Mi"
    mem_req = "256Mi" if (needs_actor_state or "blobs" in wset) else "128Mi"
    mem_lim = "512Mi" if "blobs" in wset else "384Mi"
    plan.sidecar_profile = {
        "dapr.io/max-body-size": max_body,
        "dapr.io/sidecar-cpu-request": "100m",
        "dapr.io/sidecar-memory-request": mem_req,
        "dapr.io/sidecar-memory-limit": mem_lim,
        "dapr.io/block-shutdown-duration": "20s",
        "dapr.io/graceful-shutdown-seconds": "10",
    }
    if needs_actor_state:
        plan.sidecar_profile["workflow.dispatchMode"] = "pull (with maxConcurrentWorkflowInvocations & maxConcurrentActivityInvocations > 0)"
        plan.sidecar_profile["workflow.stateRetentionPolicy"] = "completed: 72h, failed: 168h, terminated: 24h"
    return plan


def emit_starter_manifests(plan: SolutionPlan, out_dir: Path, app_id: str, namespace: str) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    is_aca = plan.cloud == "azure-aca"
    is_k8s = plan.cloud in {"k8s", "azure-aks", "aws-eks", "gcp-gke", "multi-cloud"}

    for comp in plan.components:
        if comp.dapr_type.startswith("HTTPEndpoint"):
            if is_aca:
                continue
            ns_line = f"\n  namespace: {namespace}" if is_k8s else ""
            content = f"""apiVersion: dapr.io/v1alpha1
kind: HTTPEndpoint
metadata:
  name: {comp.logical_name}{ns_line}
spec:
  baseUrl: https://api.example.com
scopes:
  - {app_id}
"""
            p = out_dir / f"{comp.logical_name}.yaml"
            p.write_text(content, encoding="utf-8")
            written.append(p)
            continue

        meta_lines: List[str] = []
        if comp.logical_name == "agent-registry":
            meta_lines.extend(['    - name: keyPrefix\n      value: "none"', '    - name: actorStateStore\n      value: "false"'])
        elif comp.logical_name in {"statestore", "agent-workflow"} and any(w in plan.workloads for w in ("workflow", "actors", "agents")):
            meta_lines.append('    - name: actorStateStore\n      value: "true"')

        if comp.dapr_type == "state.sqlite":
            meta_lines.insert(0, '    - name: connectionString\n      value: "file:./.dapr-state.db"')
        elif comp.dapr_type == "state.redis":
            meta_lines.insert(0, '    - name: redisHost\n      value: "localhost:6379"')
        elif comp.dapr_type == "state.postgresql":
            if is_aca:
                meta_lines.insert(0, "    - name: connectionString\n      secretRef: pg-conn")
            elif plan.cloud != "local":
                meta_lines.insert(0, "    - name: connectionString\n      secretKeyRef:\n        name: app-secrets\n        key: pg-connection-string")
            else:
                meta_lines.insert(0, '    - name: connectionString\n      value: "host=localhost user=postgres password=postgres dbname=dapr port=5432 sslmode=disable"')
        elif comp.dapr_type == "state.azure.cosmosdb":
            meta_lines.insert(0, '    - name: url\n      value: "https://my-cosmos.documents.azure.com:443/"\n    - name: database\n      value: "daprdb"\n    - name: collection\n      value: "state"')
        elif comp.dapr_type == "state.aws.dynamodb":
            meta_lines.insert(0, '    - name: table\n      value: "dapr-state"\n    - name: region\n      value: "us-east-1"')
        elif comp.dapr_type == "pubsub.redis":
            meta_lines.insert(0, '    - name: redisHost\n      value: "localhost:6379"')
        elif comp.dapr_type == "pubsub.kafka":
            meta_lines.insert(0, '    - name: brokers\n      value: "kafka:9092"\n    - name: authType\n      value: "none"')
        elif comp.dapr_type == "pubsub.azure.servicebus.topics":
            meta_lines.insert(0, '    - name: namespaceName\n      value: "my-sb.servicebus.windows.net"')
        elif comp.dapr_type == "pubsub.aws.snssqs":
            meta_lines.insert(0, '    - name: region\n      value: "us-east-1"')
        elif comp.dapr_type == "pubsub.gcp.pubsub":
            meta_lines.insert(0, '    - name: projectId\n      value: "my-gcp-project"')
        elif comp.dapr_type == "binarystore.aws.s3":
            meta_lines.insert(0, '    - name: bucket\n      value: "app-blobs"\n    - name: region\n      value: "us-east-1"')
        elif comp.dapr_type == "binarystore.azure.blobstorage":
            meta_lines.insert(0, '    - name: accountName\n      value: "mystorageaccount"\n    - name: containerName\n      value: "blobs"')
        elif comp.dapr_type == "binarystore.gcp.bucket":
            meta_lines.insert(0, '    - name: bucket\n      value: "app-blobs"')
        elif comp.dapr_type == "vector.meilisearch":
            meta_lines.insert(0, '    - name: host\n      value: "http://meilisearch:7700"\n    - name: indexUid\n      value: "documents"')
        elif comp.dapr_type == "secretstores.azure.keyvault":
            meta_lines.insert(0, '    - name: vaultName\n      value: "my-keyvault"')
        elif comp.dapr_type == "secretstores.aws.secretmanager":
            meta_lines.insert(0, '    - name: region\n      value: "us-east-1"')
        elif comp.dapr_type == "secretstores.gcp.secretmanager":
            meta_lines.insert(0, '    - name: project_id\n      value: "my-gcp-project"')
        elif comp.dapr_type == "secretstores.hashicorp.vault":
            meta_lines.insert(0, '    - name: vaultAddr\n      value: "https://vault.internal:8200"')
        elif comp.dapr_type == "conversation.ollama":
            meta_lines.insert(0, '    - name: model\n      value: "qwen2.5:7b"\n    - name: endpoint\n      value: "http://localhost:11434"')
        elif comp.dapr_type.startswith("conversation."):
            meta_lines.insert(0, '    - name: model\n      value: "gpt-4o-mini"')

        meta_block = "\n".join(meta_lines) if meta_lines else "    []"
        if is_aca:
            secrets_hdr = "secrets:\n  - name: pg-conn\n    keyVaultUrl: https://my-kv.vault.azure.net/secrets/pg-conn\n    identity: system\n" if "secretRef: pg-conn" in meta_block else ""
            aca_meta = meta_block.replace("    - ", "  - ").replace("      ", "    ") if meta_lines else "  []"
            content = f"""componentType: {comp.dapr_type}
version: {comp.version}
{secrets_hdr}metadata:
{aca_meta}
scopes:
  - {app_id}
"""
            p = out_dir / f"{comp.logical_name}.aca.yaml"
        else:
            ns_line = f"\n  namespace: {namespace}" if is_k8s else ""
            sec_store = "kubernetes" if is_k8s else "secretstore"
            auth_block = f"\nauth:\n  secretStore: {sec_store}" if "secretKeyRef:" in meta_block else ""
            content = f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {comp.logical_name}{ns_line}
spec:
  type: {comp.dapr_type}
  version: {comp.version}
  metadata:
{meta_block}{auth_block}
scopes:
  - {app_id}
"""
            p = out_dir / f"{comp.logical_name}.yaml"
        p.write_text(content, encoding="utf-8")
        written.append(p)

    if not is_aca:
        ns_line = f"\n  namespace: {namespace}" if is_k8s else ""
        wf_block = ""
        if any(w in plan.workloads for w in ("workflow", "agents")):
            wf_block = """
  workflow:
    dispatchMode: pull
    maxConcurrentWorkflowInvocations: 50
    maxConcurrentActivityInvocations: 100
    stateRetentionPolicy:
      completed: 72h
      failed: 168h
      terminated: 24h"""
        cfg_path = out_dir / "configuration.yaml"
        cfg_path.write_text(
            f"""apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: {app_id}-config{ns_line}
spec:
  tracing:
    samplingRate: "{'0.1' if is_k8s else '1'}"
  metrics:
    enabled: true{wf_block}
""",
            encoding="utf-8",
        )
        written.append(cfg_path)
    return written


def format_markdown(plan: SolutionPlan, emitted: Sequence[Path] = ()) -> str:
    lines = [
        f"# Dapr Solution Architecture Plan (`{plan.cloud}`)",
        "",
        f"- **Workloads**: `{', '.join(plan.workloads)}`",
        f"- **Portability Mode**: `{'portable-cncf' if plan.portable else 'cloud-native-managed'}`",
        f"- **Compute Target**: {plan.compute_summary}",
        "",
    ]
    if plan.guardrails:
        lines.append("## Architectural Guardrails & Warnings")
        for g in plan.guardrails:
            lines.append(f"- {g}")
        lines.append("")

    lines.extend(
        [
            "## Recommended Dapr Components & Keyless Cloud Resources",
            "",
            "| Logical Name | Dapr Type | Managed Service | Keyless IAM / Auth | Operational Notes |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for c in plan.components:
        lines.append(f"| `{c.logical_name}` | `{c.dapr_type}` (`{c.version}`) | {c.managed_service} | {c.iam_role} | {c.notes} |")

    lines.extend(["", "## Sidecar & Runtime Profile", ""])
    for k, v in plan.sidecar_profile.items():
        lines.append(f"- `{k}`: `{v}`")

    if emitted:
        lines.extend(["", "## Emitted Starter Manifests", ""])
        for p in emitted:
            lines.append(f"- `{p}`")
    return "\n".join(lines) + "\n"


def run_self_test() -> int:
    import importlib.util
    import tempfile

    # 1. GCP Cloud Run + workflow/agents must warn about CPU throttling AND Firestore actor incompatibility
    gcp_plan = build_solution_plan("gcp-cloud-run", ["api", "workflow", "agents", "blobs"], scale_to_zero=True)
    assert len(gcp_plan.guardrails) >= 3
    assert any("state.postgresql" == c.dapr_type for c in gcp_plan.components)
    assert any("agent-registry" == c.logical_name for c in gcp_plan.components)
    assert any("binarystore.gcp.bucket" == c.dapr_type for c in gcp_plan.components)

    # 2. Emit manifests for AWS EKS, Azure ACA, and Multi-Cloud and verify every single one passes validate_dapr.py!
    val_path = Path(__file__).resolve().parents[2] / "dapr-review-and-validate" / "scripts" / "validate_dapr.py"
    spec = importlib.util.spec_from_file_location("validate_dapr", val_path)
    assert spec and spec.loader
    val_mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_dapr"] = val_mod
    spec.loader.exec_module(val_mod)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for cloud, mode in (("aws-eks", "k8s"), ("azure-aca", "aca"), ("multi-cloud", "k8s"), ("local", "local")):
            p = build_solution_plan(cloud, ["api", "pubsub", "workflow", "agents", "rag", "blobs", "webhooks"], portable=(cloud == "multi-cloud"))
            sub = root / cloud
            files = emit_starter_manifests(p, sub, app_id="orders-svc", namespace="production")
            assert files, f"Expected starter manifests for {cloud}"
            validator = val_mod.DaprProjectValidator(mode=mode)
            assert validator.validate_paths([sub]), f"Emitted manifests for {cloud} failed validation: {validator.findings}"

    print("PASS  plan_dapr_solution.py self-test (AWS, Azure ACA, GCP, Multi-Cloud & Local plans + emitted manifests verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan multi-cloud Dapr 1.19+ architectures and emit starter manifests.")
    parser.add_argument("--cloud", choices=VALID_CLOUDS, default="k8s", help="Target cloud / compute platform")
    parser.add_argument("--workloads", default="api,pubsub,workflow", help=f"Comma-separated asks ({','.join(VALID_WORKLOADS)})")
    parser.add_argument("--portable", action="store_true", help="Prefer portable CNCF protocols (Postgres/Kafka/S3) across clouds")
    parser.add_argument("--scale-to-zero", action="store_true", help="Check compatibility with scale-to-zero compute")
    parser.add_argument("--app-id", default="app-service", help="Default app-id for emitted manifest scopes")
    parser.add_argument("--namespace", default="production", help="Kubernetes namespace for emitted manifests")
    parser.add_argument("--emit-dir", help="Optional directory to write starter Dapr YAML manifests")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--self-test", action="store_true", help="Run built-in planner unit & validator integration test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    raw_w = [w.strip().lower() for w in args.workloads.split(",") if w.strip()]
    unknown = [w for w in raw_w if w not in VALID_WORKLOADS]
    if unknown:
        print(f"Error: unknown workload(s): {', '.join(unknown)}. Valid: {', '.join(VALID_WORKLOADS)}", file=sys.stderr)
        return 1

    plan = build_solution_plan(args.cloud, raw_w, portable=args.portable, scale_to_zero=args.scale_to_zero)
    emitted: List[Path] = []
    if args.emit_dir:
        emitted = emit_starter_manifests(plan, Path(args.emit_dir), app_id=args.app_id, namespace=args.namespace)

    if args.json:
        payload = asdict(plan)
        payload["emitted_files"] = [str(p) for p in emitted]
        print(json.dumps(payload, indent=2))
    else:
        print(format_markdown(plan, emitted), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
