---
name: dapr-shared
description: Shared open-source Dapr 1.19+ version pins, CRD schemas, component templates, and review report formats referenced by the other dapr-* skills.
disable-model-invocation: true
user-invocable: false
---

# Dapr Shared Support Library

This support skill holds canonical version pins, Go-source-verified Dapr CRD schemas, local and multi-cloud component templates, and review report formatting shared across all `dapr-*` skills via `../dapr-shared/...` relative paths.

## Contents

- [`dapr-versions.md`](./dapr-versions.md) - Verified open-source Dapr 1.19+ and `dapr-agents` 1.x package versions and retired package rules.
- [`crd-schemas.md`](./crd-schemas.md) - Exact schemas for all 7 Dapr CRDs (`Component`, `Configuration`, `Subscription` v2alpha1, `Resiliency`, `HTTPEndpoint`, `MCPServer`, `WorkflowAccessPolicy`) plus Azure Container Apps `daprComponents`.
- [`review-report-format.md`](./review-report-format.md) - Canonical severity-graded audit report format.
- [`component-templates/statestores.md`](./component-templates/statestores.md) - Redis, PostgreSQL, SQLite, Cosmos DB, DynamoDB, Firestore.
- [`component-templates/pubsub.md`](./component-templates/pubsub.md) - Redis, Kafka, RabbitMQ, NATS, Azure Service Bus, AWS SNS/SQS, GCP Pub/Sub + `Subscription` v2alpha1.
- [`component-templates/secrets-and-config.md`](./component-templates/secrets-and-config.md) - Kubernetes, Vault, Azure Key Vault, AWS Secrets Manager, GCP Secret Manager, local env/file + Configuration stores.
- [`component-templates/conversation-and-mcp.md`](./component-templates/conversation-and-mcp.md) - OpenAI, Anthropic, Google AI, AWS Bedrock, Azure OpenAI, Mistral, Ollama + `MCPServer`.
- [`component-templates/data-search-and-blobs.md`](./component-templates/data-search-and-blobs.md) - Dapr 1.19+ `binarystore.*` (S3/MinIO, Azure Blob/ADLS, GCS, in-memory), `vector.meilisearch`, and `search.meilisearch`.
- [`component-templates/resiliency-and-security.md`](./component-templates/resiliency-and-security.md) - `Resiliency`, `Configuration` (mTLS, ACLs, OTel/Zipkin, Workflow concurrency & retention), `HTTPEndpoint`, `WorkflowAccessPolicy`.
- [`component-templates/middleware-and-bindings.md`](./component-templates/middleware-and-bindings.md) - `middleware.http.*` (OAuth2, OIDC/Bearer, OPA Rego, Rate Limit, Sentinel, RouterChecker, WASM) & pipeline ordering, common `bindings.*`, and pluggable gRPC component registration.
- [`error-codes.md`](./error-codes.md) - 85+ `daprd` runtime error codes across Workflows, Actors, State, Pub/Sub, Jobs/Scheduler, Secrets, Config, Crypto, Locks, Bindings, and Health.
