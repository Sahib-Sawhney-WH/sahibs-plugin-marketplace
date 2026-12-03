# Dapr on Google Cloud (GKE & Cloud Run) and Self-Hosted VMs

Google Cloud supports Dapr on **GKE (Standard & Autopilot)** for full Kubernetes capabilities and on **Google Cloud Run** using multi-container sidecars for serverless workloads.

---

## Option 1: Google Kubernetes Engine (GKE Standard & Autopilot)

### 1. Keyless GCP Authentication via Workload Identity Federation for GKE
Never mount GCP Service Account JSON key files into pods!
1. Create a Google IAM Service Account (`orders-gsa@<project>.iam.gserviceaccount.com`) and grant least-privilege roles (`roles/pubsub.publisher`, `roles/pubsub.subscriber`, `roles/datastore.user`, `roles/secretmanager.secretAccessor`, `roles/cloudsql.client`).
2. Bind the Kubernetes `ServiceAccount` (`orders-ksa` in namespace `production`) to the Google IAM SA:
   ```bash
   gcloud iam service-accounts add-iam-policy-binding orders-gsa@my-project.iam.gserviceaccount.com \
     --role roles/iam.workloadIdentityUser \
     --member "serviceAccount:my-project.svc.id.goog[production/orders-ksa]"

   kubectl annotate serviceaccount orders-ksa -n production \
     iam.gke.io/gcp-service-account=orders-gsa@my-project.iam.gserviceaccount.com
   ```
3. Set `serviceAccountName: orders-ksa` on your `Deployment` - both your app and the injected `daprd` sidecar automatically authenticate via the GKE metadata server!

### 2. GKE Autopilot Specifics
- GKE Autopilot enforces explicit CPU and memory requests on **every** container (including injected sidecars!). Always set `dapr.io/sidecar-cpu-request`, `dapr.io/sidecar-memory-request`, `dapr.io/sidecar-cpu-limit`, and `dapr.io/sidecar-memory-limit` annotations on pods.
- Ensure your GKE firewall / Private Cluster master-to-node rules allow webhook calls to `dapr-sidecar-injector` port `4000` (configured automatically by the official Dapr Helm chart in modern GKE versions).
- **State Store Note for Workflows/Actors on GCP**: `state.gcp.firestore` v1 does not implement multi-key actor transactions; use **Cloud SQL for PostgreSQL** (`state.postgresql` v2) or **Memorystore for Redis** (`state.redis`) as your `actorStateStore: "true"` component!

---

## Option 2: Google Cloud Run - Multi-Container Serverless Sidecar (No Kubernetes!)

Cloud Run natively supports multi-container services where an ingress app container and a `daprd` sidecar container share `localhost`!

### Cloud Run Multi-Container Best Practices & Constraints
1. **Startup Dependency**: Declare `run.googleapis.com/container-dependencies: '{"orders-api":["daprd"]}'` and configure a `startupProbe` on `daprd` hitting `GET /v1.0/healthz/outbound` on port `3500` so Cloud Run waits for Dapr components to initialize before routing traffic to `orders-api`!
2. **Scale-to-Zero vs Background Workloads**:
   - Stateless HTTP APIs + Cloud Pub/Sub Push/Output + Firestore + Secret Manager scale to zero (`minScale: "0"`) cleanly!
   - Do **not** use `minScale: "0"` for Dapr Workflows, Virtual Actors, Jobs, or streaming pull subscribers - Cloud Run throttles CPU to zero outside active HTTP requests unless CPU-always-allocated (`run.googleapis.com/cpu-throttling: "false"`) and `minScale: "1"` (plus external `placement`/`scheduler`) are configured. For heavy Workflow/Agent workloads on GCP, prefer **GKE Autopilot**.

### Cloud Run Service YAML (`cloudrun-dapr.yaml`)
Deploy with `gcloud run services replace cloudrun-dapr.yaml`:
```yaml
apiVersion: serving.knative.dev/v1
kind: Service
metadata:
  name: orders-api
  annotations:
    run.googleapis.com/launch-stage: GA
spec:
  template:
    metadata:
      annotations:
        run.googleapis.com/execution-environment: gen2
        run.googleapis.com/container-dependencies: '{"orders-api":["daprd"]}'
    spec:
      serviceAccountName: orders-gsa@my-project.iam.gserviceaccount.com
      containers:
        - name: orders-api
          image: us-central1-docker.pkg.dev/my-project/apps/orders-api:1.0.0
          ports:
            - containerPort: 8080
          env:
            - name: DAPR_HTTP_PORT
              value: "3500"
            - name: DAPR_GRPC_PORT
              value: "50001"
        - name: daprd
          image: ghcr.io/dapr/daprd:1.19.1
          args:
            - "./daprd"
            - "--app-id=orders-api"
            - "--app-port=8080"
            - "--dapr-http-port=3500"
            - "--dapr-grpc-port=50001"
            - "--dapr-listen-addresses=127.0.0.1"
            - "--resources-path=/components"
            - "--log-as-json"
          startupProbe:
            httpGet:
              path: /v1.0/healthz/outbound
              port: 3500
            periodSeconds: 2
            failureThreshold: 15
```

---

## Option 3: Bare-Metal / Linux VMs (`systemd` + `daprd`)

On EC2, Azure VMs, GCE, or edge Linux hosts without Kubernetes:
- Install `daprd` binary to `/usr/local/bin/daprd` and manage your app + `daprd` as paired `systemd` units (`PartOf=orders-api.service`, `After=orders-api.service`), binding `--dapr-listen-addresses=127.0.0.1`, setting `DAPR_API_TOKEN` via `EnvironmentFile=/etc/dapr/orders.env` (`0600`), and connecting to HashiCorp Vault or cloud instance IAM roles for secrets.
