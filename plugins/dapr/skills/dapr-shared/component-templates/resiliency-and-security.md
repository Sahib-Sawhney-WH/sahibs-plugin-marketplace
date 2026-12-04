# Resiliency, Tracing, Security & Distributed Lock / Crypto Templates

## 1. Tracing `Configuration` - Zipkin (Local `dapr init`) vs OTLP Collector (Jaeger / Grafana Tempo / Cloud)

### Local Zipkin (`dapr init` starts `dapr_zipkin` on `:9411`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: tracing
spec:
  tracing:
    samplingRate: "1"
    zipkin:
      endpointAddress: "http://localhost:9411/api/v2/spans"
  metrics:
    enabled: true
```

### OpenTelemetry OTLP gRPC (Jaeger / OTel Collector / Production)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: tracing
  namespace: production
spec:
  tracing:
    samplingRate: "0.1"
    otel:
      endpointAddress: "otel-collector.observability.svc.cluster.local:4317"
      isSecure: false
      protocol: grpc
  metrics:
    enabled: true
    recordErrorCodes: true
```

## 2. Zero-Trust Access Control & API Lockdown (`Configuration`)
Lock down which Dapr apps can invoke endpoints AND disable unused sidecar building blocks to shrink attack surface:
```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: zero-trust-config
  namespace: production
spec:
  mtls:
    enabled: true
    controlPlaneTrustDomain: "cluster.local"
    sentryAddress: "dapr-sentry.dapr-system.svc.cluster.local:443"
    workloadCertTTL: "24h"
    allowedClockSkew: "15m"
  accessControl:
    defaultAction: deny
    trustDomain: "prod"
    policies:
      - appId: api-gateway
        defaultAction: deny
        trustDomain: "prod"
        namespace: "production"
        operations:
          - name: /orders/*
            httpVerb: ["GET", "POST"]
            action: allow
  api:
    allowed:
      - name: state
        version: v1.0
        protocol: http
      - name: pubsub
        version: v1.0
        protocol: http
      - name: invoke
        version: v1.0
        protocol: http
  secrets:
    scopes:
      - storeName: kubernetes
        defaultAccess: deny
        allowedSecrets: ["orders-db-secret"]
```

## 3. Sidecar API Token Authentication (Kubernetes & Self-Hosted)

> [!CAUTION]
> Never invent `spec.authentication` inside `kind: Configuration` - that field does not exist in Dapr! Use Kubernetes secret annotations or `DAPR_API_TOKEN` / `APP_API_TOKEN` environment variables.

### Kubernetes Pod Annotations + App Container Env
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders-api
  namespace: production
spec:
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "orders-api"
        dapr.io/app-port: "8080"
        dapr.io/api-token-secret: "dapr-sidecar-token" # Secures app -> daprd calls
        dapr.io/app-token-secret: "app-callback-token" # Secures daprd -> app callbacks
    spec:
      containers:
        - name: orders-api
          image: ghcr.io/org/orders-api:1.0.0
          env:
            - name: DAPR_API_TOKEN # Read automatically by all official Dapr SDKs!
              valueFrom:
                secretKeyRef:
                  name: dapr-sidecar-token
                  key: token
```

## 4. Distributed Lock (`lock.redis`) & Cryptography (`crypto.jwks` / Cloud KMS)

### Redis Distributed Lock (`lock.redis`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: lockstore
spec:
  type: lock.redis
  version: v1
  metadata:
    - name: redisHost
      value: localhost:6379
    - name: redisPassword
      value: ""
```

### Cryptography Local Storage (`crypto.dapr.localstorage` - Dev Only; use Azure Key Vault / AWS KMS / Vault in Prod)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: cryptostore
spec:
  type: crypto.dapr.localstorage
  version: v1
  metadata:
    - name: path
      value: ./keys
```
