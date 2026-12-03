---
name: k8s-external-secrets-and-certs
description: "Sync cloud secrets into Kubernetes via External Secrets Operator (ExternalSecret & ClusterSecretStore) with Workload Identity and automate TLS rotation with Cert-Manager v1."
---

# External Secrets Operator & Cert-Manager TLS Automation

Keep Kubernetes Git repositories 100% free of base64 `Secret` manifests while rotating cloud secrets and TLS certificates automatically.

---

## Production `ExternalSecret` Blueprint (`KPLAT-ESO-001`)

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: orders-db-credentials
  namespace: orders
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: cloud-vault
    kind: ClusterSecretStore
  target:
    name: orders-db-secret
    creationPolicy: Owner
  data:
    - secretKey: connection-string
      remoteRef:
        key: orders-postgres-conn
```
