# Dapr 1.19+ Binary Store, Vector & Search Component Templates

All templates place `auth:` and `scopes:` at the **root** level (never inside `spec:`).

---

## 1. Binary Store (`binarystore.*`, Dapr 1.19+)

Used by `/v1.0-alpha1/binarystore/<name>/<key>`, Python `client.set_binary_file_alpha1`, `.NET` `Dapr.BinaryStore` / `.WithBinaryStorePayloads(...)`, and `@dapr/dapr` `3.19+`.

### Amazon S3 & S3-Compatible (MinIO / Cloudflare R2 / Ceph) - Keyless EKS Pod Identity / IRSA
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: blobstore
  namespace: production
spec:
  type: binarystore.aws.s3
  version: v1
  metadata:
    - name: bucket
      value: "orders-attachments-prod"
    - name: region
      value: "us-east-1"
    # Optional for MinIO / R2 / local S3-compatible endpoints:
    # - name: endpoint
    #   value: "http://minio.storage.svc.cluster.local:9000"
    # - name: forcePathStyle
    #   value: "true"
scopes:
  - orders-api
  - document-worker
```

### Azure Blob Storage (`binarystore.azure.blobstorage`) - Keyless Entra Workload Identity
*(Requires `Storage Blob Data Contributor` RBAC role on the Managed/Workload Identity. Also available: `binarystore.azure.datalake` for ADLS Gen2.)*
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: blobstore
  namespace: production
spec:
  type: binarystore.azure.blobstorage
  version: v1
  metadata:
    - name: accountName
      value: "contosoblobsprod"
    - name: containerName
      value: "workflow-payloads"
    - name: azureClientId
      value: "<USER_ASSIGNED_MI_CLIENT_ID>"
scopes:
  - orders-api
  - document-worker
```

### Google Cloud Storage (`binarystore.gcp.bucket`) - Keyless GKE Workload Identity
*(Requires `roles/storage.objectUser` on the bound GCP Service Account.)*
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: blobstore
  namespace: production
spec:
  type: binarystore.gcp.bucket
  version: v1
  metadata:
    - name: bucket
      value: "contoso-workflow-payloads"
scopes:
  - orders-api
  - document-worker
```

### Local / Unit-Test In-Memory Binary Store (`binarystore.in-memory`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: blobstore
spec:
  type: binarystore.in-memory
  version: v1
  metadata: []
```

---

## 2. Vector Store (`vector.meilisearch` & `vector.in-memory`, Dapr 1.19+)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: vectorstore
  namespace: production
spec:
  type: vector.meilisearch
  version: v1
  metadata:
    - name: host
      value: "http://meilisearch.search.svc.cluster.local:7700"
    - name: apiKey
      secretKeyRef:
        name: meilisearch-secrets
        key: master-key
auth:
  secretStore: kubernetes
scopes:
  - rag-service
```

---

## 3. Full-Text Search (`search.meilisearch` & `search.in-memory`, Dapr 1.19+)

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: searchstore
  namespace: production
spec:
  type: search.meilisearch
  version: v1
  metadata:
    - name: host
      value: "http://meilisearch.search.svc.cluster.local:7700"
    - name: apiKey
      secretKeyRef:
        name: meilisearch-secrets
        key: master-key
auth:
  secretStore: kubernetes
scopes:
  - search-api
```
