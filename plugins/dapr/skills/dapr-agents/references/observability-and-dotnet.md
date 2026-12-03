# Open-Source Agent Observability & .NET Durable Agents

## 1. End-to-End Open-Source Observability (`dapr-agents`)

Combine **sidecar spans** (workflows, activities, state, pub/sub, conversation metrics) with **agent spans** (OpenInference LLM calls, token usage, tool executions):

1. **Sidecar `Configuration` (`resources/tracing.yaml`)**: Point at Zipkin (`http://localhost:9411/api/v2/spans`, included in `dapr init`) or an OTel Collector / Jaeger (`localhost:4317`, `protocol: grpc`).
2. **`DurableAgent` App Telemetry**: `AgentObservabilityConfig` is **off by default**. Both `enabled=True` AND `tracing_enabled=True` (plus a non-empty `endpoint` when using `ZIPKIN`, `OTLP_GRPC`, or `OTLP_HTTP` - omitting `endpoint` raises `ValueError` at startup!) are required:

```python
from dapr_agents.agents.configs import AgentObservabilityConfig, AgentTracingExporter

observability = AgentObservabilityConfig(
    enabled=True,
    tracing_enabled=True,
    logging_enabled=True,
    tracing_exporter=AgentTracingExporter.OTLP_GRPC,  # or AgentTracingExporter.ZIPKIN
    endpoint="http://localhost:4317",                  # or "http://localhost:9411" for ZIPKIN
    service_name="coordinator-agent",
)
```
Environment-variable equivalent (via `AgentObservabilityConfig.from_env()`):
```yaml
env:
  OTEL_SDK_DISABLED: "false"
  OTEL_TRACING_ENABLED: "true"
  OTEL_TRACES_EXPORTER: "otlp_grpc" # Valid values: otlp_grpc | otlp_http | zipkin | console (NOT bare "otlp"!)
  OTEL_EXPORTER_OTLP_ENDPOINT: "http://localhost:4317"
  OTEL_SERVICE_NAME: "coordinator-agent"
```
- **Inspecting Locally (100% Open Source)**:
  - `dapr dashboard` -> `http://localhost:8080` (components, sidecars, configurations, logs)
  - Zipkin UI -> `http://localhost:9411` (started automatically by `dapr init`)
  - Sidecar Prometheus metrics (`:9091/metrics`): `dapr_component_conversation_*`, `dapr_runtime_workflow_*`

---

## 2. Pure Open-Source Durable AI Agents in .NET (`Dapr.AI` + `Dapr.Workflow`)

`dapr-agents` is a Python-native framework. In .NET, build **100% Apache-2.0 open-source** durable AI agents - without any proprietary BUSL-1.1 wrapper - by pairing official `Dapr.AI` + `Dapr.AI.Microsoft.Extensions` (`IChatClient`) with `Dapr.Workflow` (`1.19.1+`):

```bash
dotnet add package Dapr.Workflow --version 1.19.1
dotnet add package Dapr.AI --version 1.19.1
dotnet add package Dapr.AI.Microsoft.Extensions --version 1.19.1
dotnet add package Microsoft.Extensions.AI
```

### Architecture Pattern (.NET 10)
- **LLM Calls & Tool Calls as Durable `WorkflowActivity` Steps**: Each LLM turn (`IChatClient` backed by Dapr's `llm-provider` Conversation component) and each tool invocation runs inside its own `WorkflowActivity<TIn, TOut>`, giving you identical crash-recovery, replay determinism, `IsPatched` versioning, and YAML-swappable LLM providers!

```csharp
using Dapr.AI.Conversation;
using Dapr.AI.Conversation.Extensions;
using Dapr.AI.Microsoft.Extensions;
using Dapr.Workflow;
using Microsoft.Extensions.AI;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddDaprConversationClient();
builder.Services.AddChatClient(sp =>
    new DaprChatClient(sp.GetRequiredService<DaprConversationClient>(), "llm-provider"));

builder.Services.AddDaprWorkflow(options =>
{
    options.RegisterWorkflow<ResearchAgentWorkflow>();
    options.RegisterActivity<CallLlmActivity>();
    options.RegisterActivity<FetchMetricsToolActivity>();
});

var app = builder.Build();

app.MapPost("/agent/run", async (AgentTaskRequest req, DaprWorkflowClient wfClient) =>
{
    var instanceId = await wfClient.ScheduleNewWorkflowAsync(nameof(ResearchAgentWorkflow), input: req);
    return Results.Accepted($"/agent/instances/{instanceId}", new { instanceId });
});

app.MapGet("/agent/instances/{instanceId}", async (string instanceId, DaprWorkflowClient wfClient, CancellationToken ct) =>
{
    var state = await wfClient.GetWorkflowStateAsync(instanceId, getInputsAndOutputs: true, ct);
    return state is null ? Results.NotFound() : Results.Ok(state);
});

app.Run();

public sealed record AgentTaskRequest(string Task, int MaxIterations = 8);
public sealed record LlmTurnInput(List<string> Transcript);
public sealed record LlmTurnOutput(string Text, string? ToolName, string? ToolArg);

public sealed class ResearchAgentWorkflow : Workflow<AgentTaskRequest, string>
{
    public override async Task<string> RunAsync(WorkflowContext context, AgentTaskRequest input)
    {
        var transcript = new List<string> { $"User: {input.Task}" };
        for (var step = 0; step < input.MaxIterations; step++)
        {
            var turn = await context.CallActivityAsync<LlmTurnOutput>(
                nameof(CallLlmActivity), new LlmTurnInput(transcript));

            if (turn.ToolName == "fetch_metrics" && turn.ToolArg is not null)
            {
                var toolResult = await context.CallActivityAsync<string>(
                    nameof(FetchMetricsToolActivity), turn.ToolArg);
                transcript.Add($"Tool(fetch_metrics): {toolResult}");
                continue;
            }
            return turn.Text;
        }
        return "Reached max_iterations bound.";
    }
}

public sealed class CallLlmActivity(IChatClient chatClient) : WorkflowActivity<LlmTurnInput, LlmTurnOutput>
{
    public override async Task<LlmTurnOutput> RunAsync(WorkflowActivityContext context, LlmTurnInput input)
    {
        var prompt = string.Join("\n", input.Transcript);
        var response = await chatClient.GetResponseAsync(prompt);
        return new LlmTurnOutput(response.Text ?? string.Empty, null, null);
    }
}

public sealed class FetchMetricsToolActivity : WorkflowActivity<string, string>
{
    public override Task<string> RunAsync(WorkflowActivityContext context, string serviceName) =>
        Task.FromResult($"{serviceName}: p99=42ms, error_rate=0.01%");
}
```
