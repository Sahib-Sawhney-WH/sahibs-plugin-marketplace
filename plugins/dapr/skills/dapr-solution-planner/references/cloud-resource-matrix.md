# Multi-Cloud Resource, Compute & Keyless IAM Matrix (Dapr 1.19+)

## 1. Cloud Managed Services -> Exact Dapr `Component` Types

Keep `metadata.name` identical across Local, Staging, and Production (`statestore`, `pubsub`, `blobstore`, `llm-provider`, `secretstore`) so **zero application code changes** when moving between clouds or local dev!

| Building Block | Local Dev (`dapr.yaml`) | Azure (ACA / AKS) | AWS (EKS / ECS Fargate) | GCP (GKE / Cloud Run) | Portable Multi-Cloud (Managed CNCF) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Workflow & Actor State** (`actorStateStore: "true"`) | `state.sqlite` or `state.redis` | `state.postgresql` (`v2`, Azure DB for PostgreSQL) or `state.azure.cosmosdb` (`v1`) | `state.postgresql` (`v2`, Aurora/RDS PostgreSQL) or `state.aws.dynamodb` (`v1`) | `state.postgresql` (`v2`, Cloud SQL / AlloyDB) or `state.redis` (Memorystore) | `state.postgresql` (`v2`) or `state.redis` / `state.valkey` |
| **General KV / Cache State** | `state.redis` | `state.azure.cosmosdb`, `state.postgresql` (`v2`), or `state.redis` (Azure Managed Redis) | `state.aws.dynamodb`, `state.postgresql` (`v2`), or `state.redis` (ElastiCache) | `state.gcp.firestore` *(KV only - NO Actors!)*, `state.postgresql` (`v2`), or `state.redis` | `state.postgresql` (`v2`), `state.redis`, `state.mongodb` |
| **Pub/Sub Messaging** | `pubsub.redis` | `pubsub.azure.servicebus.topics` (transactional/DLQ) or `pubsub.azure.eventhubs` (streaming) | `pubsub.aws.snssqs` (fan-out + SQS DLQ) or `pubsub.kafka` (Amazon MSK) | `pubsub.gcp.pubsub` | `pubsub.kafka` (1.19 atomic tx), `pubsub.jetstream`, `pubsub.rabbitmq` |
| **Large Files / Blobs** (`>1 MiB`, 1.19+) | `binarystore.in-memory` or MinIO `binarystore.aws.s3` | `binarystore.azure.blobstorage` or `binarystore.azure.datalake` | `binarystore.aws.s3` | `binarystore.gcp.bucket` | `binarystore.aws.s3` (S3-compatible: MinIO, Ceph, Cloudflare R2, OCI) |
| **Conversation AI (LLM)** | `conversation.ollama` | `conversation.openai` (Azure OpenAI / Foundry endpoint + Entra WI) | `conversation.aws.bedrock` (Pod Identity / IRSA) | `conversation.googleai` (Gemini / Vertex) | `conversation.openai`, `conversation.anthropic`, `conversation.mistral` |
| **Vector & Full-Text Search** (1.19+) | `vector.in-memory` / `search.in-memory` or `meilisearch` | `vector.meilisearch` / `search.meilisearch` or Azure PostgreSQL `pgvector` (`dapr[rag]`) | `vector.meilisearch` / `search.meilisearch` or Aurora `pgvector` | `vector.meilisearch` / `search.meilisearch` or AlloyDB/Cloud SQL `pgvector` | `vector.meilisearch` & `search.meilisearch` |
| **Secrets Management** | `secretstores.local.file` or `env` | `secretstores.azure.keyvault` | `secretstores.aws.secretmanager` or `parameterstore` | `secretstores.gcp.secretmanager` | `secretstores.hashicorp.vault` or `kubernetes` |
| **Dynamic Configuration** | `configuration.redis` | `configuration.azure.appconfig` or `configuration.postgres` | `configuration.postgres` or `configuration.redis` | `configuration.postgres` or `configuration.redis` | `configuration.postgres` or `configuration.redis` |
| **Distributed Lock** | `lock.redis` | `lock.redis` (Azure Managed Redis) | `lock.redis` (ElastiCache) | `lock.redis` (Memorystore) | `lock.redis` |
| **Cryptography** | `crypto.dapr.jwks` / local keys | `crypto.azure.keyvault` | `crypto.aws.kms` | `crypto.gcp.cloudkms` | `crypto.jwks` |

---

## 2. State Store Feature Compatibility Matrix (Avoid Production Traps!)

Before selecting a `state.*` component, verify it supports every Dapr API your services use:

| Component Type | Actors & Workflows (`actorStateStore`) | Multi-Key Transactions | Transactional Outbox | State Query API (`v1.0-alpha1/query`) | ETags (Optimistic Concurrency) | TTL (`ttlInSeconds`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`state.postgresql` (`version: v2`)** | **Yes** | **Yes** | **Yes** | **Yes** | **Yes** | **Yes** |
| **`state.redis` / `state.valkey`** | **Yes** | **Yes** | **Yes** | RediSearch only | **Yes** | **Yes** |
| **`state.azure.cosmosdb`** | **Yes** *(same partition)* | **Yes** *(same partition)* | **Yes** | **Yes** | **Yes** | **Yes** |
| **`state.aws.dynamodb`** | **Yes** | **Yes** | **Yes** | No | **Yes** | **Yes** *(enable table TTL attr)* |
| **`state.mongodb`** | **Yes** *(replica set)* | **Yes** *(replica set)* | **Yes** | **Yes** | **Yes** | **Yes** |
| **`state.sqlite`** *(single-node dev)* | **Yes** | **Yes** | **Yes** | No | **Yes** | **Yes** |
| **`state.gcp.firestore`** | **NO** | **NO** | **NO** | No | **Yes** | No |
| **`state.azure.blobstorage` / `aws.s3`** | **NO** | **NO** | **NO** | No | **Yes** | No |

> [!CAUTION]
> **Top 2 Cloud State Pitfalls**:
> 1. **GCP Firestore (`state.gcp.firestore`)**: Does **NOT** support transactions or `actorStateStore: "true"`. Always use **Cloud SQL / AlloyDB (`state.postgresql` v2)** or **Memorystore (`state.redis`)** for Dapr Workflows, `DurableAgent`, and Virtual Actors on GCP!
> 2. **Multi-Agent `agent-registry`**: Must use a store supporting cross-app shared keys with `- name: keyPrefix` / `value: none` (`state.postgresql` v2, `state.redis`, `state.azure.cosmosdb`, or `state.aws.dynamodb`).

---

## 3. Compute Platform Fit & Operational Trade-Offs

| Platform | Best For | Workflows / Actors / Jobs Support | Critical Production Constraints |
| :--- | :--- | :--- | :--- |
| **Kubernetes (AKS / EKS / GKE / OpenShift)** | Full-featured microservices, heavy Workflows, `dapr-agents`, `MCPServer` & `WorkflowAccessPolicy` (`1.18+`), `1.19+` features (`BinaryStore`, `Vector`, `Search`) | **100% Native** (`dapr-scheduler` HA + optional Scheduler Placement) | Install via Helm `global.ha.enabled=true`, `--set dapr_rbac.secretReader.enabled=false`, size sidecar memory `>= 4x max-body-size + working set`, use SSD StorageClass for `dapr-scheduler`. |
| **Azure Container Apps (ACA)** | Serverless ops-free microservices & event workers on Azure | **Supported** *(check ACA managed Dapr runtime version, typically `1.15-1.17`)* | Uses ARM/Bicep `daprComponents` schema (NOT `dapr.io/v1alpha1`!), **must set `minReplicas >= 1`** for Workflows, Actors, Jobs, or Streaming Pub/Sub! For newer Dapr `1.18+` CRDs (`MCPServer`, `WorkflowAccessPolicy`) and `1.19+` components (`BinaryStore`, `Vector`, `Search`), choose **AKS**. |
| **AWS ECS Fargate** | Teams standardized on ECS without Kubernetes | **Supported** *(requires self-hosted `dapr-scheduler` + `dapr-placement` tasks in VPC)* | Sidecar runs as an essential container in the Task Definition with `--dapr-listen-addresses=127.0.0.1` and IAM Task Role. |
| **Google Cloud Run** | Stateless HTTP APIs, outbound Dapr calls, webhook gateways | **Stateless / Worker Pool only** *(request-scoped Cloud Run Services throttle CPU between requests and break Workflow/Actor streams!)* | Use multi-container sidecar (`--dapr-listen-addresses=127.0.0.1`); for Workflows, `DurableAgent`, or Virtual Actors on GCP, deploy to **GKE Autopilot / Standard** (or always-allocated Cloud Run Worker Pools connected to `dapr-scheduler`). |

---

## 4. Keyless Cloud Identity Roles Quick Reference

| Cloud | Identity Mechanism | Managed Service -> Minimum Least-Privilege Role |
| :--- | :--- | :--- |
| **Azure** | **Workload Identity** (AKS ServiceAccount federated credential + `azureClientId`) or **Managed Identity** (ACA) | **Cosmos DB**: `Cosmos DB Built-in Data Contributor` (data-plane role!) · **Service Bus**: `Azure Service Bus Data Sender` / `Data Receiver` · **Event Hubs**: `Azure Event Hubs Data Sender` / `Data Receiver` · **Blob Storage**: `Storage Blob Data Contributor` · **Key Vault**: `Key Vault Secrets User` · **Azure OpenAI**: `Cognitive Services OpenAI User` |
| **AWS** | **EKS Pod Identity** (preferred on EKS 1.24+), **IRSA**, **ECS Task Role**, or **IAM Roles Anywhere** (`dapr.io/workload-key-algorithm: "ecdsa"`) | **DynamoDB**: `dynamodb:GetItem`, `PutItem`, `UpdateItem`, `DeleteItem`, `Query`, `TransactWriteItems` · **SNS/SQS**: `sns:Publish`, `sqs:ReceiveMessage`, `DeleteMessage`, `SendMessage`, `GetQueueAttributes` · **S3 (`binarystore.aws.s3`)**: `s3:GetObject`, `PutObject`, `DeleteObject`, `ListBucket` · **Secrets Manager**: `secretsmanager:GetSecretValue` · **Bedrock**: `bedrock:InvokeModel`, `InvokeModelWithResponseStream` |
| **GCP** | **GKE Workload Identity** (`iam.gke.io/gcp-service-account`) or **Cloud Run Service Account** | **Pub/Sub**: `roles/pubsub.publisher`, `roles/pubsub.subscriber` · **Cloud SQL**: `roles/cloudsql.client` + IAM DB auth · **GCS (`binarystore.gcp.bucket`)**: `roles/storage.objectUser` · **Secret Manager**: `roles/secretmanager.secretAccessor` · **Vertex AI**: `roles/aiplatform.user` |
