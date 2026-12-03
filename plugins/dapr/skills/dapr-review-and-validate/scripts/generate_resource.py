#!/usr/bin/env python3
"""
Clean Open-Source Dapr Resource Generator (v2.0)
Generates schema-verified Dapr resources with proper root-level `scopes:` and `auth:`
for `--target k8s | local | aca`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict


def render_template(
    kind: str,
    name: str,
    target: str,
    namespace: str,
    app_id: str,
    secret_name: str,
    host: str,
) -> str:
    ns_line = f"\n  namespace: {namespace}" if target == "k8s" else ""
    scopes_block = f"\nscopes:\n  - {app_id}" if app_id else ""
    auth_block = "\nauth:\n  secretStore: kubernetes" if target == "k8s" else ""

    if target == "aca":
        if kind == "statestore-cosmos":
            return f"""componentType: state.azure.cosmosdb
version: v1
ignoreErrors: false
initTimeout: 15s
metadata:
  - name: url
    value: "{host or 'https://<cosmos-account>.documents.azure.com:443/'}"
  - name: database
    value: "daprdb"
  - name: collection
    value: "state"
  - name: actorStateStore
    value: "true"
scopes:
  - {app_id}
"""
        if kind == "pubsub-servicebus":
            return f"""componentType: pubsub.azure.servicebus.topics
version: v1
ignoreErrors: false
initTimeout: 15s
metadata:
  - name: namespaceName
    value: "{host or '<sb-namespace>.servicebus.windows.net'}"
scopes:
  - {app_id}
"""
        raise ValueError(f"`--target aca` supports `statestore-cosmos` and `pubsub-servicebus` (got `{kind}`).")

    templates: Dict[str, str] = {
        "statestore-postgres": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: state.postgresql
  version: v2
  metadata:
    - name: connectionString
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: connection-string" if target == "k8s" else "envRef: POSTGRES_CONNECTION_STRING"}
    - name: actorStateStore
      value: "true"{auth_block}{scopes_block}
""",
        "statestore-redis": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: "{host or ('redis-master:6379' if target == 'k8s' else 'localhost:6379')}"
    - name: redisPassword
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: redis-password\n    - name: enableTLS\n      value: \"true\"" if target == "k8s" else 'value: ""'}
    - name: actorStateStore
      value: "true"{auth_block}{scopes_block}
""",
        "agent-registry-redis": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name or 'agent-registry'}{ns_line}
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: "{host or ('redis-master:6379' if target == 'k8s' else 'localhost:6379')}"
    - name: redisPassword
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: redis-password\n    - name: enableTLS\n      value: \"true\"" if target == "k8s" else 'value: ""'}
    - name: keyPrefix
      value: none
    - name: actorStateStore
      value: "false"{auth_block}{scopes_block}
""",
        "pubsub-kafka": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: pubsub.kafka
  version: v1
  metadata:
    - name: brokers
      value: "{host or 'kafka:9092'}"
    - name: authType
      value: "{'password' if target == 'k8s' else 'none'}"{f'''
    - name: saslUsername
      secretKeyRef:
        name: {secret_name}
        key: username
    - name: saslPassword
      secretKeyRef:
        name: {secret_name}
        key: password''' if target == 'k8s' else ''}{auth_block}{scopes_block}
""",
        "pubsub-redis": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: pubsub.redis
  version: v1
  metadata:
    - name: redisHost
      value: "{host or ('redis-master:6379' if target == 'k8s' else 'localhost:6379')}"
    - name: redisPassword
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: redis-password\n    - name: enableTLS\n      value: \"true\"" if target == "k8s" else 'value: ""'}
    - name: maxLenApprox
      value: "50000"{auth_block}{scopes_block}
""",
        "conversation-openai": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name or 'llm-provider'}{ns_line}
spec:
  type: conversation.openai
  version: v1
  metadata:
    - name: key
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: OPENAI_API_KEY" if target == "k8s" else "envRef: OPENAI_API_KEY"}
    - name: model
      value: "gpt-4o-mini"{auth_block}{scopes_block}
""",
        "subscription": f"""apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: {name}{ns_line}
spec:
  pubsubname: pubsub
  topic: events
  routes:
    default: /events/handler
  deadLetterTopic: events-dlq{scopes_block}
""",
        "resiliency": f"""apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: {name}{ns_line}
spec:
  policies:
    timeouts:
      general: 5s
    retries:
      inboundRetry:
        policy: exponential
        duration: 1s
        maxInterval: 15s
        maxRetries: 5
  targets:
    components:
      pubsub:
        inbound:
          timeout: general
          retry: inboundRetry{scopes_block}
""",
        "configuration": f"""apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: {name}{ns_line}
spec:
  tracing:
    samplingRate: "{'0.1' if target == 'k8s' else '1'}"
    {"otel:\n      endpointAddress: \"otel-collector.observability.svc.cluster.local:4317\"\n      isSecure: false\n      protocol: grpc" if target == "k8s" else "zipkin:\n      endpointAddress: \"http://localhost:9411/api/v2/spans\""}
  metrics:
    enabled: true
  workflow:
    stateRetentionPolicy:
      completed: 72h
      failed: 168h
""",
        "mcpserver": f"""apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: {name}{ns_line}
spec:
  endpoint:
    streamableHTTP:
      url: "{host or 'http://localhost:8081/mcp'}"
      timeout: 30s{scopes_block}
""",
        "httpendpoint": f"""apiVersion: dapr.io/v1alpha1
kind: HTTPEndpoint
metadata:
  name: {name}{ns_line}
spec:
  baseUrl: "{host or 'https://api.example.com'}"{auth_block}{scopes_block}
""",
        "binarystore-s3": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: binarystore.aws.s3
  version: v1
  metadata:
    - name: bucket
      value: "{host or 'app-blobs'}"
    - name: region
      value: "us-east-1"{scopes_block}
""",
        "binarystore-blob": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: binarystore.azure.blobstorage
  version: v1
  metadata:
    - name: accountName
      value: "{host or 'mystorageaccount'}"
    - name: containerName
      value: "blobs"{scopes_block}
""",
        "binarystore-gcs": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: binarystore.gcp.bucket
  version: v1
  metadata:
    - name: bucket
      value: "{host or 'app-blobs'}"{scopes_block}
""",
        "vector-meilisearch": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: vector.meilisearch
  version: v1
  metadata:
    - name: host
      value: "{host or 'http://meilisearch:7700'}"
    - name: apiKey
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: MEILI_MASTER_KEY" if target == "k8s" else "envRef: MEILI_MASTER_KEY"}{auth_block}{scopes_block}
""",
        "search-meilisearch": f"""apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: {name}{ns_line}
spec:
  type: search.meilisearch
  version: v1
  metadata:
    - name: host
      value: "{host or 'http://meilisearch:7700'}"
    - name: apiKey
      {"secretKeyRef:\n        name: " + secret_name + "\n        key: MEILI_MASTER_KEY" if target == "k8s" else "envRef: MEILI_MASTER_KEY"}{auth_block}{scopes_block}
""",
    }

    if kind not in templates:
        raise ValueError(f"Unknown `--kind {kind}`. Use `--list` to view available templates.")
    return templates[kind]


AVAILABLE_KINDS = (
    "statestore-postgres",
    "statestore-redis",
    "agent-registry-redis",
    "statestore-cosmos (aca)",
    "pubsub-kafka",
    "pubsub-redis",
    "pubsub-servicebus (aca)",
    "conversation-openai",
    "binarystore-s3",
    "binarystore-blob",
    "binarystore-gcs",
    "vector-meilisearch",
    "search-meilisearch",
    "subscription",
    "resiliency",
    "configuration",
    "mcpserver",
    "httpendpoint",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate schema-valid Dapr YAML manifests.")
    parser.add_argument("--list", action="store_true", help="List available template kinds")
    parser.add_argument("--kind", help="Resource template kind")
    parser.add_argument("--name", default="dapr-resource", help="Resource metadata.name")
    parser.add_argument("--target", choices=["k8s", "local", "aca"], default="k8s", help="Deployment target")
    parser.add_argument("--namespace", default="production", help="Kubernetes namespace (for --target k8s)")
    parser.add_argument("--app-id", default="my-service", help="Dapr app-id for root scopes")
    parser.add_argument("--secret-name", help="Secret name for secretKeyRef")
    parser.add_argument("--host", default="", help="Broker/DB/URL host override")
    parser.add_argument("--output", help="Output file path (prints to stdout if omitted)")
    args = parser.parse_args()

    if args.list:
        print("Available `--kind` templates:")
        for k in AVAILABLE_KINDS:
            print(f"  - {k}")
        return 0

    if not args.kind:
        parser.error("`--kind` is required unless `--list` is specified.")

    secret = args.secret_name or f"{args.name}-secrets"
    try:
        rendered = render_template(args.kind, args.name, args.target, args.namespace, args.app_id, secret, args.host)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Generated {args.kind} ({args.target}) -> {out_path}")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
