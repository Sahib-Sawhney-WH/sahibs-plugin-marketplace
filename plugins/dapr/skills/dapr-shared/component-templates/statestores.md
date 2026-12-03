# Dapr State Store Component Templates

All templates place `auth:` and `scopes:` at the **root** level (never inside `spec:`).

> [!IMPORTANT]
> **Actors & Workflows Requirement**: Set `actorStateStore: "true"` on **at most one** state store per application. For multi-agent `agent-registry` stores in `dapr-agents`, set `keyPrefix: none` and `actorStateStore: "false"`.

## 1. Redis (`state.redis`) - Local Dev vs Production TLS

### Local Development (`dapr run`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: localhost:6379
    - name: redisPassword
      value: ""
    - name: actorStateStore
      value: "true"
```

### Production Kubernetes (TLS + `secretKeyRef`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: production
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: redis-cluster.cache.internal:6379
    - name: redisPassword
      secretKeyRef:
        name: redis-credentials
        key: password
    - name: enableTLS
      value: "true"
    - name: actorStateStore
      value: "true"
auth:
  secretStore: kubernetes
scopes:
  - orders-service
```

## 2. SQLite (`state.sqlite`) - Zero-Docker Local / Slim Mode
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
spec:
  type: state.sqlite
  version: v1
  metadata:
    - name: connectionString
      value: "file:./.dapr-state.db?_pragma=busy_timeout(5000)&_pragma=journal_mode(WAL)"
    - name: actorStateStore
      value: "true"
```

## 3. PostgreSQL (`state.postgresql` v2) - Recommended Production SQL Store
Supports transactions, ETags, State Query API, and Transactional Outbox.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: production
spec:
  type: state.postgresql
  version: v2
  metadata:
    - name: connectionString
      secretKeyRef:
        name: postgres-credentials
        key: connection-string # e.g., host=... user=... password=... dbname=... sslmode=require
    - name: actorStateStore
      value: "true"
    - name: cleanupInterval
      value: "1h"
auth:
  secretStore: kubernetes
scopes:
  - orders-service
```

## 4. Azure Cosmos DB (`state.azure.cosmosdb`) - Keyless Managed / Workload Identity
Requires *Cosmos DB Built-in Data Contributor* data-plane RBAC role on the app's Managed/Workload Identity.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: production
spec:
  type: state.azure.cosmosdb
  version: v1
  metadata:
    - name: url
      value: https://<account>.documents.azure.com:443/
    - name: database
      value: dapr-db
    - name: collection
      value: state
    - name: azureClientId
      value: "<USER_ASSIGNED_MI_CLIENT_ID>" # Omit when using System-Assigned MI on ACA
    - name: actorStateStore
      value: "true"
scopes:
  - orders-service
```

## 5. AWS DynamoDB (`state.aws.dynamodb`) - Keyless EKS Pod Identity / IRSA / ECS Task Role
Do **not** specify `accessKey` or `secretKey` in production - `daprd` inherits AWS IAM credentials from the Pod ServiceAccount or ECS Task Role automatically.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
  namespace: production
spec:
  type: state.aws.dynamodb
  version: v1
  metadata:
    - name: table
      value: dapr-state-production
    - name: region
      value: us-east-1
    - name: partitionKey
      value: key
    - name: actorStateStore
      value: "true"
scopes:
  - orders-service
```

## 6. Google Cloud Firestore (`state.gcp.firestore`) - Keyless GKE Workload Identity
*(Note: `state.gcp.firestore` v1 supports KV & ETags; for Actors/Workflows on GCP, prefer Cloud SQL PostgreSQL `state.postgresql` v2 or Memorystore Redis `state.redis` which support multi-item transactions.)*
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: kvstore
  namespace: production
spec:
  type: state.gcp.firestore
  version: v1
  metadata:
    - name: project_id
      value: my-gcp-project
    - name: entity_kind
      value: DaprState
scopes:
  - orders-service
```

## 7. Multi-Agent Shared Registry Store (`agent-registry` for `dapr-agents`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: agent-registry
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: localhost:6379
    - name: redisPassword
      value: ""
    - name: keyPrefix
      value: none             # CRITICAL: lets coordinator and specialist apps see the same registry keys!
    - name: actorStateStore
      value: "false"
```
