# .NET Dapr Building Blocks Reference (`Dapr.* 1.19.1+`, .NET 8–10)

## 1. NuGet Packages

```bash
dotnet add package Dapr.Client --version 1.19.1
dotnet add package Dapr.AspNetCore --version 1.19.1
# Optional per capability:
dotnet add package Dapr.Messaging --version 1.19.1                 # Streaming Pub/Sub
dotnet add package Dapr.Jobs --version 1.19.1                      # Dapr Jobs API
dotnet add package Dapr.Actors.AspNetCore --version 1.19.1         # Virtual Actors
dotnet add package Dapr.AI --version 1.19.1                        # Conversation API
dotnet add package Dapr.AI.Microsoft.Extensions --version 1.19.1   # IChatClient adapter
```

---

## 2. Minimal API Microservice (State, Pub/Sub, Service Invocation, Secrets)

Register `DaprClient` as a singleton via `builder.Services.AddDaprClient()` - never instantiate `new DaprClientBuilder().Build()` per request!

```csharp
using Dapr;
using Dapr.Client;
using Microsoft.AspNetCore.Mvc;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddDaprClient();

var app = builder.Build();

// Required when receiving CloudEvents on HTTP pub/sub endpoints without rawPayload
app.UseCloudEvents();
// Required ONLY for programmatic [Topic] subscriptions (omit if using declarative Subscription YAML only)
app.MapSubscribeHandler();

app.MapGet("/healthz", () => Results.Ok(new { status = "ok" }));

// Save State + Publish Event
app.MapPost("/orders", async (OrderCreated order, DaprClient dapr, CancellationToken ct) =>
{
    await dapr.SaveStateAsync("statestore", $"order:{order.OrderId}", order, cancellationToken: ct);
    await dapr.PublishEventAsync("pubsub", "orders", order, cancellationToken: ct);
    return Results.Created($"/orders/{order.OrderId}", order);
});

// Get State with ETag
app.MapGet("/orders/{orderId}", async (string orderId, DaprClient dapr, CancellationToken ct) =>
{
    var (value, etag) = await dapr.GetStateAndETagAsync<OrderCreated>("statestore", $"order:{orderId}", cancellationToken: ct);
    return value is null ? Results.NotFound() : Results.Ok(new { data = value, etag });
});

// Service Invocation via DaprClient HttpClient
app.MapPost("/orders/{orderId}/quote", async (string orderId, OrderCreated order, CancellationToken ct) =>
{
    using var httpClient = DaprClient.CreateInvokeHttpClient(appId: "pricing-service");
    var response = await httpClient.PostAsJsonAsync("/quote", order, ct);
    response.EnsureSuccessStatusCode();
    return Results.Ok(await response.Content.ReadFromJsonAsync<QuoteResult>(cancellationToken: ct));
});

// Programmatic Pub/Sub Subscriber returning explicit status (SUCCESS / RETRY / DROP)
app.MapPost("/events/orders", [Topic("pubsub", "orders", "orders-dlq", false)] (
    OrderCreated order,
    ILogger<Program> logger) =>
{
    if (order.AmountCents <= 0)
    {
        logger.LogWarning("Dropping invalid order {OrderId}", order.OrderId);
        return Results.Json(new { status = "DROP" });
    }
    logger.LogInformation("Processed order {OrderId}", order.OrderId);
    return Results.Json(new { status = "SUCCESS" });
});

app.Run();

public sealed record OrderCreated(string OrderId, string CustomerId, int AmountCents);
public sealed record QuoteResult(string OrderId, int TotalCents);
```

---

## 3. Streaming Pub/Sub (`Dapr.Messaging`, No `appPort` Needed)

```csharp
using Dapr.Messaging.PublishSubscribe;
using Dapr.Messaging.PublishSubscribe.Extensions;

builder.Services.AddDaprPubSubClient();

// Inside a BackgroundService:
var options = new DaprSubscriptionOptions(new MessageHandlingPolicy(TimeSpan.FromSeconds(30), TopicResponseAction.Retry))
{
    DeadLetterTopic = "orders-dlq"
};

await using var subscription = await messagingClient.SubscribeAsync(
    pubsubName: "pubsub",
    topicName: "orders",
    options: options,
    messageHandler: async (TopicMessage message, CancellationToken ct) =>
    {
        var order = JsonSerializer.Deserialize<OrderCreated>(message.Data.Span);
        return order is null ? TopicResponseAction.Drop : TopicResponseAction.Success;
    },
    cancellationToken: stoppingToken);
```

---

## 4. Dapr Jobs API (`Dapr.Jobs`)

```csharp
using Dapr.Jobs;
using Dapr.Jobs.Extensions;
using Dapr.Jobs.Models;
using System.Text.Json;

builder.Services.AddDaprJobsClient();
var app = builder.Build();

// Registers POST /job/{jobName} handler
app.MapDaprScheduledJobHandler(async (string jobName, ReadOnlyMemory<byte> payload, ILogger<Program> logger, CancellationToken ct) =>
{
    logger.LogInformation("Triggered job {JobName}: {Payload}", jobName, Encoding.UTF8.GetString(payload.Span));
    await Task.CompletedTask;
});

app.MapPost("/jobs/schedule/{name}", async (string name, DaprJobsClient jobs, CancellationToken ct) =>
{
    await jobs.ScheduleJobAsync(
        jobName: name,
        schedule: DaprJobSchedule.FromDateTime(DateTimeOffset.UtcNow.AddMinutes(5)),
        payload: JsonSerializer.SerializeToUtf8Bytes(new { Action = "followup" }),
        overwrite: true,
        cancellationToken: ct);
    return Results.Accepted();
});
```

---

## 5. Open-Source AI Conversation (`Dapr.AI.Microsoft.Extensions` `IChatClient`)

100% Apache-2.0 open-source integration with `Microsoft.Extensions.AI` (`GetResponseAsync` supported; note `GetStreamingResponseAsync` is not yet implemented on `DaprChatClient`):
```csharp
using Dapr.AI.Conversation.Extensions;
using Dapr.AI.Microsoft.Extensions;

#pragma warning disable DAPR_CONVERSATION
builder.Services.AddDaprConversationClient();
builder.Services.AddDaprChatClient("llm-provider");
#pragma warning restore DAPR_CONVERSATION
```

*(Also available in `dotnet-sdk` `1.19+` / `net8.0`-`net10.0`: source-generated `[StateStore]` in `Dapr.StateManagement`, `Dapr.SecretsManagement`, `Dapr.BinaryStore` for large payload offloading, `Dapr.Search`, `Dapr.Vector`, `Dapr.AI.A2A`, AOT-ready `Dapr.Actors.Next`, and `Dapr.Testcontainers`.)*

---

## 6. Next-Gen Dapr 1.19+ `.NET` Packages & Roslyn Analyzers

| Package | Registration & Key Capabilities |
| :--- | :--- |
| **`Dapr.Actors.Next`** *(recommended for new actors; classic `Dapr.Actors` is now in maintenance mode)* | `builder.Services.AddDaprActors(...)` - 38x faster proxy creation, 99% fewer allocations, bidirectional gRPC streams, constructor DI, state schema migration, built-in state machines, and deterministic in-memory unit testing (requires Dapr `1.18+`). |
| **`Dapr.BinaryStore`** + Workflow Payload Offloading | `builder.Services.AddDaprBinaryStoreClient()` or `AddDaprWorkflow(...).WithBinaryStorePayloads(o => { o.StoreName = "blobstore"; o.WritePreference = PayloadWritePreference.PreferReference; })` (always set `PreferReference`!). |
| **`Dapr.Search` & `Dapr.Vector`** | `builder.Services.AddDaprSearchClient()` and `builder.Services.AddDaprVectorClient()` with Roslyn source generators for strongly typed indexes/collections. |
| **`Dapr.AI.A2A`** | `new DaprTaskStore(daprClient, "statestore")` (`ITaskStore`) - persists Agent-to-Agent (`A2A`) task state with strong consistency and `FirstWrite` ETag concurrency. |
| **`Dapr.Testcontainers` & `Dapr.Testcontainers.Xunit`** | `new DaprHarnessBuilder(componentsDir).WithOptions(...).WithEnvironment(...)` - spins up `daprd` + Placement + Scheduler containers cleanly in `xUnit` without `dapr init`. |

### Official Compile-Time Roslyn Analyzers (`dotnet add package ...`)
Add `Dapr.Workflow.Analyzers`, `Dapr.Actors.Analyzers`, `Dapr.Jobs.Analyzers`, and `Dapr.Messaging.Analyzers` to catch registration and determinism bugs at `dotnet build` time:
- **`DAPR1301` / `DAPR1302`**: Unregistered `Workflow` or `WorkflowActivity` class
- **`DAPR1303` / `DAPR1304`**: Input or output type mismatch on `CallActivityAsync` / `CallChildWorkflowAsync`
- **`DAPR1305`**: Constructor dependency injection on `Workflow<TIn, TOut>` (inject into `WorkflowActivity` instead!)
- **`DAPR1401`..`DAPR1404`**: Missing Actor timer callback method, missing DI registration, missing `UseJsonSerialization`, or missing `app.MapActorsHandlers()`
- **`DAPR1501`**: Missing `app.MapDaprScheduledJobHandler(...)` endpoint mapping
