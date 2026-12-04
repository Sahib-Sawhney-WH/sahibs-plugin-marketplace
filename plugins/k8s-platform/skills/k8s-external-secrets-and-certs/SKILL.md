---
name: k8s-external-secrets-and-certs
description: "Sync cloud secrets into Kubernetes via External Secrets Operator v1 (ExternalSecret & ClusterSecretStore) with Workload Identity and automate TLS rotation with Cert-Manager v1."
---

# External Secrets Operator (`v1`) & Cert-Manager (`v1`) TLS Automation

Keep Kubernetes Git repositories 100% free of base64 `Secret` manifests while rotating cloud secrets and TLS certificates automatically.

> **ESO `v0.17+` API Note**: External Secrets Operator `v0.17.0+` removed `external-secrets.io/v1beta1` in favor of **`external-secrets.io/v1`** for `ExternalSecret`, `SecretStore`, and `ClusterSecretStore` (`PushSecret` remains `external-secrets.io/v1alpha1`).

## References
- **Version matrix & `KPLAT-ESO-001`**: [version-matrix-and-forbidden-apis.md](../k8s-platform-shared/references/version-matrix-and-forbidden-apis.md)

---

## 1. Production `ExternalSecret` Blueprint (`KPLAT-ESO-001`)

```yaml
apiVersion: external-secrets.io/v1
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

## 2. Cert-Manager `v1` Automated Gateway TLS (`ClusterIssuer` + `Certificate`)

```yaml
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    privateKeySecretRef:
      name: letsencrypt-prod-account-key
    solvers:
      - http01:
          gatewayHTTPRoute:
            parentRefs:
              - name: platform-gateway
                namespace: infra-gateway
---
apiVersion: cert-manager.io/v1
kind: Certificate
metadata:
  name: orders-gateway-tls
  namespace: infra-gateway
spec:
  secretName: orders-gateway-tls
  duration: 2160h # 90d
  renewBefore: 720h # Rotate 30d before expiry
  privateKey:
    algorithm: ECDSA
    size: 256
    rotationPolicy: Always
  dnsNames:
    - api.example.com
  issuerRef:
    name: letsencrypt-prod
    kind: ClusterIssuer
```
