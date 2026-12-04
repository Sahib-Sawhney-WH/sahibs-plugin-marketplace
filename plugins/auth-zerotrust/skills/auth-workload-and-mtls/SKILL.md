---
name: auth-workload-and-mtls
description: "Eliminate static service-to-service API keys using Kubernetes projected ServiceAccount TokenRequests, Cloud Workload Identity Federation, and SPIFFE/SPIRE X.509/JWT-SVIDs."
---

# Keyless Service-to-Service Auth: Workload Identity & SPIFFE

Replace shared static `X-API-Key` headers and long-lived client secrets between microservices with short-lived cryptographic workload identities.

## References
- **Workload Identity client assertions in Entra OBO**: [obo-passkeys-and-postgres-rls-blueprints.md](../auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md)
- **Forbidden static-key & token lifetime anti-patterns**: [version-matrix-idp-comparison-and-forbidden-patterns.md](../auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md)

---

## 1. Bounded Kubernetes Projected ServiceAccount Token (`600 <= expirationSeconds <= 3600`)

Kubernetes `kube-apiserver` enforces **`600` seconds (10 minutes) as the strict minimum `expirationSeconds`** on projected `TokenRequest` volumes (values `< 600` are rejected or clamped; never specify `< 600` or `<= 600` as a range). Keep lifetimes short (`600 <= expirationSeconds <= 3600`, typically `600` or `900` seconds) and disable default ambient tokens (`automountServiceAccountToken: false`):

```yaml
spec:
  automountServiceAccountToken: false
  serviceAccountName: orders-sa
  containers:
    - name: orders-api
      volumeMounts:
        - name: api-sa-token
          mountPath: /var/run/secrets/tokens
          readOnly: true
  volumes:
    - name: api-sa-token
      projected:
        sources:
          - serviceAccountToken:
              path: billing-token
              expirationSeconds: 600 # Valid range: 600..3600 (600s = 10m K8s minimum; e.g. 600 or 900)
              audience: api://billing-internal
```

## 2. Dynamic Disk Reload, Cloud OIDC Federation & SPIFFE mTLS

1. **Reload Before Rotation**: Kubelet refreshes projected tokens automatically at ~80% of `expirationSeconds`; always re-read the token file periodically or via a callback (`client_assertion` callable) rather than caching a single string at startup.
2. **Cloud Workload Identity Federation**: Exchange projected OIDC tokens directly for short-lived cloud credentials via Azure Entra Federated Identity Credentials, AWS EKS Pod Identity / IRSA, or GCP Workload Identity Federation with zero stored secrets.
3. **Peer Verification**: On internal receiving services, validate exact `aud == "api://billing-internal"` and caller `sub == "system:serviceaccount:orders:orders-sa"`, or enforce mutual TLS with SPIFFE X.509-SVIDs (`spiffe://prod.cluster.local/ns/orders/sa/orders-sa`).
