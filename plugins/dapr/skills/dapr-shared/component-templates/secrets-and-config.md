# Dapr Secret Stores & Configuration Stores

## 1. Local Development Secret Stores (`dapr run` Only)

### Environment Variables (`secretstores.local.env`)
Reads from the environment of the `daprd` process. Never deploy to production Kubernetes.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: localsecretstore
spec:
  type: secretstores.local.env
  version: v1
  metadata: []
```

### Local JSON File (`secretstores.local.file`)
Ensure `secrets.json` is listed in `.gitignore`.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: localsecretstore
spec:
  type: secretstores.local.file
  version: v1
  metadata:
    - name: secretsFile
      value: ./secrets.json
    - name: nestedSeparator
      value: ":"
```

## 2. Production Secret Stores

### Kubernetes Secrets (`secretstores.kubernetes`)
Built-in to Kubernetes mode; explicit Component needed only if customizing or running outside K8s with kubeconfig. Restrict access per app using `Configuration.spec.secrets.scopes`.

### Azure Key Vault (`secretstores.azure.keyvault`) - Workload / Managed Identity
Requires *Key Vault Secrets User* RBAC role.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: keyvault
  namespace: production
spec:
  type: secretstores.azure.keyvault
  version: v1
  metadata:
    - name: vaultName
      value: my-prod-keyvault
    - name: azureClientId
      value: "<USER_ASSIGNED_MI_CLIENT_ID>"
scopes:
  - orders-service
```

### AWS Secrets Manager (`secretstores.aws.secretmanager`) - EKS Pod Identity / IRSA / ECS Role
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: aws-secrets
  namespace: production
spec:
  type: secretstores.aws.secretmanager
  version: v1
  metadata:
    - name: region
      value: us-east-1
scopes:
  - orders-service
```

### Google Cloud Secret Manager (`secretstores.gcp.secretmanager`) - GKE Workload Identity
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: gcp-secrets
  namespace: production
spec:
  type: secretstores.gcp.secretmanager
  version: v1
  metadata:
    - name: project_id
      value: my-gcp-project
scopes:
  - orders-service
```

### HashiCorp Vault (`secretstores.hashicorp.vault`) - Kubernetes Auth
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: vault
  namespace: production
spec:
  type: secretstores.hashicorp.vault
  version: v1
  metadata:
    - name: vaultAddr
      value: https://vault.security.svc.cluster.local:8200
    - name: vaultKVUsePrefix
      value: "true"
    - name: vaultKVPrefix
      value: "dapr"
    - name: enginePath
      value: "secret"
```

## 3. Configuration Stores (`configuration.*`)
Used by the Dapr Configuration API (`/v1.0/configuration/...`) and `dapr-agents` live persona hot-reload (`RuntimeSubscriptionConfig`).

### Redis Configuration Store (`configuration.redis`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: runtime-config
spec:
  type: configuration.redis
  version: v1
  metadata:
    - name: redisHost
      value: localhost:6379
    - name: redisPassword
      value: ""
```

### PostgreSQL Configuration Store (`configuration.postgres`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: runtime-config
  namespace: production
spec:
  type: configuration.postgres
  version: v1
  metadata:
    - name: connectionString
      secretKeyRef:
        name: postgres-credentials
        key: connection-string
    - name: table
      value: app_config
auth:
  secretStore: kubernetes
```

### Azure App Configuration (`configuration.azure.appconfig`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: runtime-config
  namespace: production
spec:
  type: configuration.azure.appconfig
  version: v1
  metadata:
    - name: host
      value: https://my-appconfig.azconfig.io
    - name: azureClientId
      value: "<USER_ASSIGNED_MI_CLIENT_ID>"
```
