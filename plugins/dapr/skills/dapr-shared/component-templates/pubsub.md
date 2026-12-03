# Dapr Pub/Sub Broker & Subscription Templates

All templates use root-level `scopes:` and `auth:`.

## 1. Redis Streams (`pubsub.redis`)
Always bound stream growth in production with `maxLenApprox` or `streamTTL`. Avoid hardcoding a static `consumerID` across multiple distinct subscriber `app-id`s unless you use `{appID}` (default when omitted).
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.redis
  version: v1
  metadata:
    - name: redisHost
      value: redis-cluster.cache.internal:6379
    - name: redisPassword
      secretKeyRef:
        name: redis-credentials
        key: password
    - name: enableTLS
      value: "true"
    - name: maxLenApprox
      value: "50000"
    - name: processingTimeout
      value: "60s"
    - name: redeliverInterval
      value: "15s"
auth:
  secretStore: kubernetes
scopes:
  - orders-publisher
  - billing-subscriber
```

## 2. Apache Kafka (`pubsub.kafka`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.kafka
  version: v1
  metadata:
    - name: brokers
      value: "kafka-0.broker.internal:9092,kafka-1.broker.internal:9092"
    - name: authType
      value: "password"
    - name: saslMechanism
      value: "SCRAM-SHA-512"
    - name: saslUsername
      secretKeyRef:
        name: kafka-credentials
        key: username
    - name: saslPassword
      secretKeyRef:
        name: kafka-credentials
        key: password
    - name: maxMessageBytes
      value: "1048576"
auth:
  secretStore: kubernetes
scopes:
  - orders-publisher
  - billing-subscriber
```

## 3. RabbitMQ (`pubsub.rabbitmq`) & NATS JetStream (`pubsub.jetstream`)

### RabbitMQ
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.rabbitmq
  version: v1
  metadata:
    - name: connectionString
      secretKeyRef:
        name: rabbitmq-credentials
        key: uri # amqps://user:pass@host:5671/vhost
    - name: durable
      value: "true"
    - name: autoAck
      value: "false"
auth:
  secretStore: kubernetes
```

### NATS JetStream
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.jetstream
  version: v1
  metadata:
    - name: natsURL
      value: "nats://nats.messaging.svc.cluster.local:4222"
    - name: streamName
      value: "ORDERS"
    - name: subjects
      value: "orders.*"
```

## 4. Cloud-Native Managed Pub/Sub (Keyless IAM)

### Azure Service Bus Topics (`pubsub.azure.servicebus.topics`)
Requires *Azure Service Bus Data Sender* / *Data Receiver* RBAC roles.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.azure.servicebus.topics
  version: v1
  metadata:
    - name: namespaceName
      value: my-sb-namespace.servicebus.windows.net
    - name: azureClientId
      value: "<USER_ASSIGNED_MI_CLIENT_ID>" # Omit for System-Assigned MI on ACA
scopes:
  - orders-publisher
  - billing-subscriber
```

### AWS SNS + SQS (`pubsub.aws.snssqs`)
Uses EKS Pod Identity, IRSA, or ECS Task IAM Role automatically when `accessKey`/`secretKey` are omitted.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.aws.snssqs
  version: v1
  metadata:
    - name: region
      value: us-east-1
    - name: disableEntityManagement
      value: "false" # Set "true" in locked-down prod where Terraform/CDK pre-creates SNS topics & SQS queues
scopes:
  - orders-publisher
  - billing-subscriber
```

### Google Cloud Pub/Sub (`pubsub.gcp.pubsub`)
Uses GKE Workload Identity or Cloud Run service account automatically.
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: production
spec:
  type: pubsub.gcp.pubsub
  version: v1
  metadata:
    - name: projectId
      value: my-gcp-project
    - name: disableEntityManagement
      value: "false"
scopes:
  - orders-publisher
  - billing-subscriber
```

## 5. Declarative `Subscription` (`dapr.io/v2alpha1`)
Pair `deadLetterTopic` with an inbound `Resiliency` retry policy so transient errors retry before dead-lettering.
```yaml
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: orders-sub
  namespace: production
spec:
  pubsubname: pubsub
  topic: orders
  routes:
    rules:
      - match: 'event.type == "order.cancelled"'
        path: /events/orders/cancelled
      - match: 'int(event.data.amountCents) >= 50000'
        path: /events/orders/vip
    default: /events/orders/standard
  deadLetterTopic: orders-dlq
scopes:
  - billing-subscriber
```
