---
description: "Replace static internal API keys with Kubernetes projected ServiceAccount TokenRequests, Workload Identity, or SPIFFE SVIDs"
---

# `/auth-zerotrust:workload` - Keyless Service-to-Service Workload Auth

Configure short-lived projected ServiceAccount tokens (`audience` + `expirationSeconds <= 600`), Cloud Workload Identity, or SPIFFE mTLS using `skills/auth-workload-and-mtls/SKILL.md`.
