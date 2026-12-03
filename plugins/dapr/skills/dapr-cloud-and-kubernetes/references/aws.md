# Dapr on AWS (Amazon EKS & Amazon ECS on Fargate)

AWS supports Dapr both on **Amazon EKS** (full Kubernetes) and **serverless without Kubernetes** on **Amazon ECS Fargate** (multi-container task sidecar).

---

## Option 1: Amazon EKS (Recommended for Full Dapr Workflows, Agents & Actors)

### 1. Keyless AWS Authentication: EKS Pod Identity vs IRSA
Never store static `accessKey` / `secretKey` in Dapr `Component` YAMLs! When `accessKey` and `secretKey` are omitted, `daprd`'s AWS SDK credential chain automatically picks up pod-level credentials:

- **EKS Pod Identity (Recommended for new EKS clusters)**:
  1. Enable the `eks-pod-identity-agent` add-on on the cluster.
  2. Create a dedicated Kubernetes `ServiceAccount` per microservice (never share one ServiceAccount across all Dapr apps - `daprd` inherits the Pod's ServiceAccount permissions!).
  3. Create an IAM Role trusting `pods.eks.amazonaws.com` (`sts:AssumeRole`, `sts:TagSession`) with least-privilege policies (DynamoDB table ARN, SNS/SQS ARNs, Secrets Manager prefix ARN, or Bedrock `bedrock:InvokeModel`).
  4. Associate them:
     ```bash
     aws eks create-pod-identity-association \
       --cluster-name eks-prod \
       --namespace production \
       --service-account orders-api-sa \
       --role-arn arn:aws:iam::123456789012:role/orders-api-dapr-role
     ```
- **IRSA (IAM Roles for Service Accounts)**:
  Annotate `orders-api-sa` with `eks.amazonaws.com/role-arn: arn:aws:iam::123456789012:role/orders-api-irsa-role` restricted via `StringEquals` on `system:serviceaccount:production:orders-api-sa`.

### 2. Recommended AWS Backing Components for Dapr
- **State Store (Workflows/Actors capable)**: `state.aws.dynamodb` (`actorStateStore: "true"`) or Amazon RDS / Aurora PostgreSQL (`state.postgresql` v2).
- **Pub/Sub**: `pubsub.aws.snssqs` (set `disableEntityManagement: "true"` in locked-down prod where Terraform/CDK manages topics & queues) or Amazon MSK (`pubsub.kafka`).
- **Secrets**: `secretstores.aws.secretmanager` or `secretstores.aws.parameterstore`.
- **AI / Conversation (`dapr-agents`)**: `conversation.aws.bedrock` (keyless via Pod Identity!).

---

## Option 2: Amazon ECS on Fargate - Serverless Sidecar Pattern (No Kubernetes!)

In ECS Fargate (`awsvpc` network mode), containers inside the same **Task Definition** share `127.0.0.1`! Run your app container alongside a `daprd` sidecar container:

### Critical ECS Fargate Best Practices
1. **Use Task IAM Role (`taskRoleArn`) - NOT `executionRoleArn`**: Put DynamoDB / SNS / SQS / Secrets Manager / Bedrock permissions on `taskRoleArn`. `daprd` automatically uses the ECS Task Metadata credential endpoint!
2. **Bind `daprd` Strictly to Loopback (`127.0.0.1`)**: Pass `"--dapr-listen-addresses", "127.0.0.1"` so other tasks in the VPC cannot hit your sidecar's HTTP/gRPC ports (`3500` / `50001`).
3. **Startup Sequencing (`dependsOn` + HealthCheck)**: Add a container health check on `daprd` (`/v1.0/healthz` or `/v1.0/healthz/outbound`) and set `"dependsOn": [{"containerName": "daprd", "condition": "HEALTHY"}]` (or wait in code) so your app doesn't call Dapr before components initialize.
4. **Bake or Mount Component YAMLs**: Bake non-secret component YAMLs (which need zero secrets thanks to `taskRoleArn`!) into a tiny read-only volume/layer or EFS mount at `/components`.
5. **Service Discovery & Actors Caveat**: For State, Pub/Sub (`pubsub.aws.snssqs`), Secrets, Bindings, and Bedrock Conversation API, no control plane is needed - pass `"--placement-host-address", ""` and `"--scheduler-host-address", ""`! Only deploy standalone `placement` and `scheduler` ECS services (registered in AWS Cloud Map / Service Connect) if you require Virtual Actors, Workflows, or Jobs.

### ECS Fargate Task Definition Snippet (`task-def.json`)
```json
{
  "family": "orders-service",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "512",
  "memory": "1024",
  "executionRoleArn": "arn:aws:iam::123456789012:role/ecsTaskExecutionRole",
  "taskRoleArn": "arn:aws:iam::123456789012:role/ordersAppTaskRole",
  "containerDefinitions": [
    {
      "name": "orders-api",
      "image": "123456789012.dkr.ecr.us-east-1.amazonaws.com/orders-api:1.0.0",
      "essential": true,
      "portMappings": [{ "containerPort": 8080, "protocol": "tcp" }],
      "environment": [
        { "name": "DAPR_HTTP_PORT", "value": "3500" },
        { "name": "DAPR_GRPC_PORT", "value": "50001" }
      ],
      "dependsOn": [
        { "containerName": "daprd", "condition": "START" }
      ]
    },
    {
      "name": "daprd",
      "image": "ghcr.io/dapr/daprd:1.19.1",
      "essential": true,
      "command": [
        "./daprd",
        "--app-id", "orders-api",
        "--app-port", "8080",
        "--dapr-http-port", "3500",
        "--dapr-grpc-port", "50001",
        "--dapr-listen-addresses", "127.0.0.1",
        "--resources-path", "/components",
        "--log-as-json"
      ]
    }
  ]
}
```
