---
name: auth-workload-and-mtls
description: "Eliminate static service-to-service API keys using Kubernetes projected ServiceAccount TokenRequests, Cloud Workload Identity Federation, and SPIFFE/SPIRE X.509/JWT-SVIDs."
---

# Keyless Service-to-Service Auth: Workload Identity & SPIFFE

Replace shared static `X-API-Key` secrets between internal microservices with short-lived cryptographic workload identities.

---

## Bounded Kubernetes Projected ServiceAccount Token

```yaml
volumes:
  - name: api-sa-token
    projected:
      sources:
        - serviceAccountToken:
            path: token
            expirationSeconds: 600
            audience: api://billing-internal
```

Validate exact `aud == "api://billing-internal"` and `sub == "system:serviceaccount:orders:orders-sa"` on the receiving service (or enforce SPIFFE ID `spiffe://prod.cluster.local/ns/orders/sa/orders-sa` via mTLS).
