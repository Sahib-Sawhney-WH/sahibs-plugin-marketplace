# Dapr Conversation (LLM) & MCPServer Component Templates

Used by the Dapr Conversation API (`/v1.0-alpha2/conversation/<name>/converse`), Python `dapr-agents` (`DaprChatClient(component_name="llm-provider")`), and .NET `Dapr.AI` (`DaprChatClient`).

> [!TIP]
> **Provider Portability**: Keep `metadata.name: llm-provider` across environments and swap `spec.type` (Ollama locally -> OpenAI / Anthropic / Bedrock / Vertex / Azure OpenAI in production) with **zero application code changes**!

## 1. Local Ollama (`conversation.ollama` or OpenAI-compatible `conversation.openai`)

### Native Ollama Component
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
spec:
  type: conversation.ollama
  version: v1
  metadata:
    - name: model
      value: "qwen2.5:7b"
    - name: endpoint
      value: "http://localhost:11434"
    - name: cacheTTL
      value: "10m"
```

## 2. OpenAI (`conversation.openai`)

### Local Self-Hosted (`envRef` reads `OPENAI_API_KEY` from shell)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
spec:
  type: conversation.openai
  version: v1
  metadata:
    - name: key
      envRef: OPENAI_API_KEY
    - name: model
      value: "gpt-4o-mini"
```

### Production Kubernetes (`secretKeyRef`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
  namespace: production
spec:
  type: conversation.openai
  version: v1
  metadata:
    - name: key
      secretKeyRef:
        name: llm-secrets
        key: OPENAI_API_KEY
    - name: model
      value: "gpt-4o"
    - name: cacheTTL
      value: "15m"
auth:
  secretStore: kubernetes
scopes:
  - coordinator-agent
  - researcher-agent
```

## 3. Anthropic (`conversation.anthropic`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
  namespace: production
spec:
  type: conversation.anthropic
  version: v1
  metadata:
    - name: key
      secretKeyRef:
        name: llm-secrets
        key: ANTHROPIC_API_KEY
    - name: model
      value: "claude-sonnet-4-5"
auth:
  secretStore: kubernetes
```

## 4. Google AI / Gemini (`conversation.googleai`)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
  namespace: production
spec:
  type: conversation.googleai
  version: v1
  metadata:
    - name: key
      secretKeyRef:
        name: llm-secrets
        key: GOOGLE_API_KEY
    - name: model
      value: "gemini-2.5-pro"
auth:
  secretStore: kubernetes
```

## 5. Cloud-Native Keyless LLMs (Azure OpenAI & AWS Bedrock)

### Azure OpenAI (`conversation.azure.openai` / `conversation.openai` with Azure endpoint)
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
  namespace: production
spec:
  type: conversation.openai
  version: v1
  metadata:
    - name: endpoint
      value: "https://<resource>.openai.azure.com"
    - name: model
      value: "<deployment-name>"
    - name: azureClientId
      value: "<USER_ASSIGNED_MI_CLIENT_ID>"
```

### AWS Bedrock (`conversation.aws.bedrock`) - Keyless EKS Pod Identity / IRSA / ECS Task Role
```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: llm-provider
  namespace: production
spec:
  type: conversation.aws.bedrock
  version: v1
  metadata:
    - name: region
      value: us-east-1
    - name: model
      value: "anthropic.claude-3-5-sonnet-20241022-v2:0"
```

## 6. `MCPServer` Resource (`dapr.io/v1alpha1`, Dapr 1.18+)

Auto-discovered by `DurableAgent` in `dapr-agents`! Exactly **one** of `streamableHTTP`, `sse`, or `stdio` may be set under `spec.endpoint`.

### Streamable HTTP (Recommended for Remote / Cluster MCP Servers)
```yaml
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: internal-tools
  namespace: production
spec:
  catalog:
    displayName: Internal Operations Tools
    owner:
      team: platform
  endpoint:
    streamableHTTP:
      url: http://ops-mcp.production.svc.cluster.local:8080/mcp
      timeout: 30s
      auth:
        spiffe:
          jwt:
            header: Authorization
            headerValuePrefix: "Bearer "
            audience: "mcp://ops-mcp"
  middleware:
    beforeCallTool:
      - workflow:
          workflowName: redact_pii_workflow
        mutate: true
    afterCallTool:
      - workflow:
          workflowName: audit_log_workflow
scopes:
  - ops-agent
```

### Stdio (Local Dev Subprocess MCP Server)
```yaml
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: filesystem-tools
spec:
  endpoint:
    stdio:
      command: npx
      args: ["-y", "@modelcontextprotocol/server-filesystem", "./workspace"]
```
