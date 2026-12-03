# Kubernetes Production Deployment Guide (Helm HA, Pod Annotations, Scaling & Agents)

Verified against `dapr/dapr` `charts/dapr/values.yaml` (v1.19+).

## 1. Control Plane Installation via Official Helm Chart (High Availability)

Always install Dapr into `dapr-system` via Helm in production (use `dapr init -k` for dev/test clusters only):

```bash
helm repo add dapr https://dapr.github.io/helm-charts/
helm repo update

helm upgrade --install dapr dapr/dapr \
  --version=1.19.1 \
  --namespace dapr-system \
  --create-namespace \
  --set global.ha.enabled=true \
  --set global.ha.replicaCount=3 \
  --set global.ha.disruption.maximumUnavailable="25%" \
  --set global.mtls.enabled=true \
  --set global.mtls.workloadCertTTL=24h \
  --set global.mtls.allowedClockSkew=15m \
  --set global.logAsJson=true \
  --set global.prometheus.enabled=true \
  --wait
```

### Control Plane Services & Dapr 1.19 Scheduler Placement Option
- `dapr-operator` (3 replicas in HA): Watches `Component`, `Configuration`, `Subscription`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, `WorkflowAccessPolicy` (hot-reload GA in 1.18+).
- `dapr-sidecar-injector` (3 replicas in HA): Mutating admission webhook injecting `daprd` into pods with `dapr.io/enabled: "true"`.
- `dapr-sentry` (3 replicas in HA): SPIFFE CA issuing short-lived mTLS workload certificates.
- `dapr-scheduler` (3 replicas StatefulSet with embedded etcd; **use fast SSD StorageClass** via `dapr_scheduler.cluster.storageClassName` in high-throughput Workflow/Jobs clusters!).
- `dapr-placement` (3 replicas StatefulSet): Actor hash ring. *(In Dapr 1.19+, once **all** sidecars run 1.19+, you can optionally set `global.scheduler.placement.enabled=true` to serve actor placement directly from `dapr-scheduler` and eliminate the separate `dapr-placement` StatefulSet!)*

Verify control plane health:
```bash
dapr status -k
kubectl get pods -n dapr-system
```

---

## 2. Production Workload `Deployment` Annotations

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders-api
  namespace: production
spec:
  replicas: 3
  selector:
    matchLabels:
      app: orders-api
  template:
    metadata:
      labels:
        app: orders-api
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "orders-api"
        dapr.io/app-port: "8080"
        dapr.io/app-protocol: "http"                  # "http", "grpc", "h2c", "https", "grpcs"
        dapr.io/config: "zero-trust-config"           # References kind: Configuration in same namespace
        dapr.io/log-level: "info"
        dapr.io/log-as-json: "true"
        # Sidecar CPU & Memory Sizing (REQUIRED for HPA stability & GKE Autopilot!)
        dapr.io/sidecar-cpu-request: "100m"
        dapr.io/sidecar-memory-request: "128Mi"
        dapr.io/sidecar-cpu-limit: "500m"
        dapr.io/sidecar-memory-limit: "512Mi"
        # Zero-Downtime Rolling Shutdown (drains inbound pub/sub & invoke before daprd exits!)
        dapr.io/block-shutdown-duration: "20s"
        dapr.io/graceful-shutdown-seconds: "10"
        # Optional Sidecar API Token Auth
        dapr.io/api-token-secret: "orders-dapr-token"
    spec:
      serviceAccountName: orders-api-sa               # Dedicated SA per app (for IRSA / Workload Identity!)
      terminationGracePeriodSeconds: 45               # Must exceed block-shutdown + graceful-shutdown!
      containers:
        - name: orders-api
          image: ghcr.io/org/orders-api:1.2.0
          ports:
            - containerPort: 8080
          env:
            - name: DAPR_API_TOKEN
              valueFrom:
                secretKeyRef:
                  name: orders-dapr-token
                  key: token
          readinessProbe:
            httpGet:
              path: /healthz
              port: 8080
            initialDelaySeconds: 3
            periodSeconds: 5
          resources:
            requests:
              cpu: "250m"
              memory: "256Mi"
            limits:
              cpu: "1000m"
              memory: "512Mi"
```

> [!TIP]
> **Ultra-Low Latency IPC**: On Linux pods where TCP loopback overhead matters, add `dapr.io/unix-domain-socket-path: "/tmp/dapr-socket"` so the app and `daprd` communicate over a shared Unix Domain Socket instead of loopback TCP.

---

## 3. Sidecar vs Dapr Shared (`dapr-shared` DaemonSet/Deployment Mode)

- **Standard Per-Pod Sidecar (Default & Recommended)**: Strongest isolation, per-pod mTLS SPIFFE identity, full Actors/Workflows/Streaming support.
- **Dapr Shared (Helm chart `dapr-shared`)**: Runs shared `daprd` DaemonSet (per-node) or Deployment (per-cluster) for dense, ephemeral, or CronJob/serverless pods where per-pod sidecar memory overhead is undesirable. Trade-off: shared identity boundary and unsuitable for stateful Virtual Actors.

---

## 4. Deploying Multi-Agent `dapr-agents` Systems to Kubernetes

Derived from `dapr/dapr-agents/examples/04-multi-agent-workflow-k8s`:
1. Deploy one `Deployment` per agent (`coordinator`, `specialist-a`, `specialist-b`), each with `dapr.io/enabled: "true"`, unique `dapr.io/app-id`, and `dapr.io/app-port` matching `runner.serve(agent, port=...)`.
2. Deploy shared `Component` CRDs in the **same Kubernetes namespace**:
   - `agent-workflow` (`state.postgresql` v2 or `state.redis` with `actorStateStore: "true"`)
   - `agent-registry` (`state.postgresql` or `state.redis` with **`keyPrefix: none`** and `actorStateStore: "false"`)
   - `agent-pubsub` (`pubsub.redis`, `pubsub.kafka`, etc.)
   - `llm-provider` (`conversation.*` using `secretKeyRef`—never `envRef`, which is disabled in Kubernetes!)
3. Expose only the Coordinator via a Kubernetes `Service` / `Ingress` / `Gateway`; specialists communicate internally via Dapr child workflows and `agent-pubsub` over mTLS!

---

## 5. Autoscaling with KEDA

Combine Dapr Pub/Sub with [KEDA](https://keda.sh) `ScaledObject` targeting the underlying broker queue/topic lag (Kafka consumer group lag, Azure Service Bus queue length, AWS SQS queue length, Redis stream pending entries). For `DurableAgent` / Workflow workers with heavy CPU/LLM activities, enable `Configuration.spec.workflow.activityDispatchMode: pull` so newly scaled replicas pull queued activities immediately!
