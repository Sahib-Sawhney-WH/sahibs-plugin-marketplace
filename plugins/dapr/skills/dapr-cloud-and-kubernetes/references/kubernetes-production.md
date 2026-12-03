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
  --set dapr_rbac.secretReader.enabled=false \
  --wait
```

### Control Plane Services, `dapr-scheduler` etcd/PVC Gotchas & OpenShift
- **Zero-Trust RBAC (`dapr_rbac.secretReader.enabled=false`)**: Upstream defaults `dapr_rbac.secretReader.enabled=true`, which binds `get` on all Secrets in `namespace: default` to the `default` ServiceAccount. Disable it in production (`--set dapr_rbac.secretReader.enabled=false`) and scope secrets explicitly per workload ServiceAccount.
- **Upgrade CRDs Before `helm upgrade`**: `helm upgrade` never updates existing CRDs (`charts/dapr/crds/*.yaml`). Always `kubectl apply -f` updated CRDs *before* `helm upgrade`, otherwise Kubernetes silently strips new fields (such as `WorkflowAccessPolicy.requires`)! Also note Dapr `1.18+` persists Ed25519 CA keys in `dapr-trust-bundle`, so never roll back directly below `1.17.7`.
- **PodDisruptionBudget Mutual Exclusion**: Because `global.ha.disruption.maximumUnavailable` defaults to `"25%"`, passing `--set global.ha.disruption.minimumAvailable=2` *also* requires `--set global.ha.disruption.maximumUnavailable=""` (otherwise Helm renders both `minAvailable` and `maxUnavailable` and Kubernetes rejects the PDB).
- `dapr-operator` (3 replicas in HA): Watches `Component`, `Configuration`, `Subscription`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, `WorkflowAccessPolicy` (hot-reload GA in 1.18+; enforces pod `dapr.io/config` match on `GetConfiguration` in 1.19+).
- `dapr-sidecar-injector` (3 replicas in HA): Mutating admission webhook injecting `daprd` into pods with `dapr.io/enabled: "true"`. *(Note: default `webhookFailurePolicy: Ignore` starts pods without `daprd` if the webhook is unreachable; if hardening to `Fail`, always exclude `dapr-system` and `kube-system` via `dapr_sidecar_injector.namespaceSelector` to avoid cluster cold-boot deadlocks.)*
- `dapr-sentry` (3 replicas in HA): SPIFFE CA issuing short-lived mTLS workload certificates.
- `dapr-scheduler` (always 3 replicas StatefulSet with embedded etcd, even when `global.ha.enabled=false`; **use fast SSD StorageClass** via `dapr_scheduler.cluster.storageClassName` and ensure `>=3` zones before setting `global.ha.podAntiAffinityPolicy=requiredDuringSchedulingIgnoredDuringExecution`):
  - **Immutable PVC Size & GitOps (`lookup`)**: `dapr_scheduler.cluster.storageSize` (`16Gi` default in 1.19+) lives inside immutable `StatefulSet.spec.volumeClaimTemplates`. In ArgoCD / Flux / `helm template` (where Helm `lookup` is disabled), upgrading a legacy `1Gi` cluster without pinning `dapr_scheduler.cluster.storageSize: 1Gi` fails sync!
  - **etcd Compaction & Space Quota**: Dapr 1.19 lowered `dapr_scheduler.etcdCompactionRetention` from `"1000000"` to `"10000"` (pass `--set dapr_scheduler.etcdCompactionRetention="10000"` explicitly if using `helm upgrade --reuse-values`), and cap `dapr_scheduler.etcdSpaceQuota` below PVC size (e.g. `"12Gi"` on a `16Gi` PVC; upstream defaults to `9.2E`).
  - **OpenShift SCC Compatibility**: Upstream sets `fsGroup: 65532` on **both** Scheduler AND Placement at different value paths! On OpenShift restricted SCCs, pass **both** `--set dapr_scheduler.securityContext.fsGroup=null` and `--set dapr_placement.fsGroup=null`.
- `dapr-placement` (3 replicas StatefulSet): Actor hash ring (set `dapr_placement.disseminateCoalesceWindow="150ms"` on 100+ replica clusters to coalesce HPA rollout storms). *(In Dapr 1.19+, once **all** sidecars run 1.19+, you can optionally set `global.scheduler.placement.enabled=true` to serve placement from `dapr-scheduler`; turn it `false` before downgrading to 1.18.)*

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

> [!IMPORTANT]
> **Three-Part Large Payload Sizing & Annotation Type Rules (`dapr.io/max-body-size`)**:
> 1. Use unified **`dapr.io/max-body-size: "16Mi"`** (or `"64Mi"`), NOT deprecated `dapr.io/http-max-request-size` (`DK8S-008`) or non-existent `dapr.io/grpc-max-request-size` (`DK8S-010`).
> 2. Measure real sidecar usage first (`kubectl top pod --containers`), set **`dapr.io/sidecar-cpu-request` + `sidecar-memory-request` from measured working set** (`DK8S-003`), and size **`dapr.io/sidecar-memory-limit` to `measured working set + >=3x-4x max-body-size`** (`>=512Mi` for `64Mi` bodies; a static `256Mi` limit OOMKills `daprd`, `DK8S-007`). Note that if *any* of the 4 `dapr.io/sidecar-*` resource annotations fails `ParseQuantity`, `dapr-sidecar-injector` silently drops **all four**! Omit `sidecar-cpu-limit` unless required by cluster policy to avoid CFS gRPC throttling.
> 3. Raise the **4 MiB gRPC message cap** on your language SDK (`DaprClient(max_grpc_message_length=...)` / `WorkflowRuntime(max_grpc_message_length=...)` / `DAPR_GRPC_MAX_INBOUND_MESSAGE_SIZE_BYTES` in Python; `.WithGrpcMessageSizeLimits(...)` or `.WithBinaryStorePayloads(...)` in .NET) whenever payloads exceed `4 MiB`.
> 4. **Unit Traps (`DK8S-011`) & Batch Jobs (`DK8S-012`)**: `dapr.io/graceful-shutdown-seconds` takes a **bare integer** (`"10"` - `"10s"` is silently ignored!), whereas `dapr.io/block-shutdown-duration` takes a **Go duration** (`"20s"` - `"20"` crashes `daprd`!). On batch `Job`/`CronJob` workloads (Dapr 1.18+, K8s 1.29+), add `dapr.io/enable-native-sidecar: "true"` so `daprd` exits automatically when the job finishes.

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
   - `llm-provider` (`conversation.*` using `secretKeyRef` - never `envRef`, which is disabled in Kubernetes!)
3. Expose only the Coordinator via a Kubernetes `Service` / `Ingress` / `Gateway`; specialists communicate internally via Dapr child workflows and `agent-pubsub` over mTLS!

---

## 5. Autoscaling with KEDA

Combine Dapr Pub/Sub with [KEDA](https://keda.sh) `ScaledObject` targeting the underlying broker queue/topic lag (Kafka consumer group lag, Azure Service Bus queue length, AWS SQS queue length, Redis stream pending entries). For `DurableAgent` / Workflow workers with heavy CPU/LLM activities, enable `Configuration.spec.workflow.dispatchMode: pull` (with both `maxConcurrentWorkflowInvocations` and `maxConcurrentActivityInvocations` > 0) or per-activity `activityConcurrencyLimits[].dispatchMode: pull` so newly scaled replicas pull queued work immediately!
