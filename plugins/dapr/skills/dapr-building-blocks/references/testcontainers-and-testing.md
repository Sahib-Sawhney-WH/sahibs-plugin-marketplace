# Dapr Unit & Testcontainers Integration Testing (Python, .NET, Java, TypeScript)

Production Dapr services use a two-tier testing pyramid:
1. **Fast Unit Tests (<1s, Zero Containers)**: Mock `DaprClient` and execute Workflow Activities and `@tool` functions as plain functions.
2. **Ephemeral Testcontainers Integration Tests (Zero Local Dapr CLI or K8s Required)**: Spin up real `daprd`, `placement`, `scheduler`, and Redis/PostgreSQL containers inside `dotnet test`, `mvn test`, `pytest`, or `vitest`.

---

## 1. Python (`pytest` Unit Mocks + `testcontainers` Integration)

### Fast Async `DaprClient` Unit Fixture (`conftest.py`)

Remember: async FastAPI routes import `from dapr.aio.clients import DaprClient` (never `dapr.clients.aio`), so the mock MUST support `async with DaprClient() as client:` (`__aenter__` / `__aexit__`)!

```python
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

@pytest.fixture
def mock_async_dapr():
    """Mock `dapr.aio.clients.DaprClient` async context manager."""
    client = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    with patch("app.main.DaprClient", return_value=cm):
        yield client

@pytest.mark.anyio
async def test_save_and_publish(mock_async_dapr):
    from app.main import create_order
    await create_order({"id": "ORD-1", "total": 42.0})
    mock_async_dapr.save_state.assert_awaited_once()
    mock_async_dapr.publish_event.assert_awaited_once()
```

### Offline Workflow Replay & Determinism Harness (`pytest`, Zero Containers)

> [!TIP]
> In `dapr/python-sdk`, `@wfr.workflow` and `@wfr.activity` wrap functions in a zero-arg closure (`def innerfn(): return fn`). Calling `my_activity(ctx, inp)` directly in `pytest` raises `TypeError`! Always unwrap via `_unwrap_dapr_fn(...)` below, which works for both `@wfr.workflow`/`@wfr.activity` and undecorated `register_workflow` generators.

```python
from datetime import datetime, timezone
from typing import Any, Callable
import uuid


def _unwrap_dapr_fn(fn: Callable[..., Any]) -> Callable[..., Any]:
    if hasattr(fn, "__wrapped__"):
        return fn.__wrapped__
    if getattr(fn, "__code__", None) and fn.__code__.co_argcount == 0:
        inner = fn()
        if callable(inner):
            return inner
    return fn


class FakeWorkflowContext:
    """Deterministic replay recorder/verifier for Dapr Python workflow generators."""

    def __init__(self, instance_id: str = "wf-test-1", replaying: bool = False) -> None:
        self.instance_id = instance_id
        self.is_replaying = replaying
        self.current_utc_datetime = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self._guid_seq = 0
        self.commands: list[tuple[str, str, Any]] = []

    def new_guid(self) -> uuid.UUID:
        self._guid_seq += 1
        return uuid.uuid5(uuid.NAMESPACE_OID, f"{self.instance_id}:{self._guid_seq}")

    def call_activity(self, act: Any, *, input: Any = None, **_kwargs: Any) -> tuple[str, str, Any]:
        target = _unwrap_dapr_fn(act).__name__ if callable(act) else str(act)
        cmd = ("activity", target, input)
        self.commands.append(cmd)
        return cmd

    def create_timer(self, fire_at: Any) -> tuple[str, str, Any]:
        cmd = ("timer", "timer", str(fire_at))
        self.commands.append(cmd)
        return cmd

    def wait_for_external_event(self, name: str, timeout: Any = None) -> tuple[str, str, Any]:
        cmd = ("event", name, str(timeout))
        self.commands.append(cmd)
        return cmd


def assert_workflow_replay_deterministic(
    wf_fn: Callable[..., Any],
    wf_input: Any,
    stubs: dict[str, Any],
) -> Any:
    """Run workflow generator twice (initial execution + history replay) and assert identical step history."""
    raw_wf = _unwrap_dapr_fn(wf_fn)
    runs: list[tuple[list[tuple[str, str, Any]], Any]] = []
    for replaying in (False, True):
        ctx = FakeWorkflowContext(replaying=replaying)
        gen = raw_wf(ctx, wf_input)
        send_val: Any = None
        try:
            step = next(gen)
            while True:
                kind, name, payload = step
                send_val = stubs[name](payload) if callable(stubs.get(name)) else stubs.get(name)
                step = gen.send(send_val)
        except StopIteration as stop:
            runs.append((ctx.commands, stop.value))

    assert runs[0][0] == runs[1][0], f"Replay diverged!\nInitial: {runs[0][0]}\nReplay:  {runs[1][0]}"
    assert runs[0][1] == runs[1][1], f"Replay output diverged: {runs[0][1]} != {runs[1][1]}"
    return runs[1][1]
```

### Ephemeral Redis + `daprd` Container Integration (`testcontainers`)

```python
import json
import urllib.request
import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.network import Network
from testcontainers.core.waiting_utils import wait_for_logs

@pytest.fixture(scope="module")
def dapr_sidecar(tmp_path_factory):
    res_dir = tmp_path_factory.mktemp("resources")
    (res_dir / "statestore.yaml").write_text(
        """apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
spec:
  type: state.redis
  version: v1
  metadata:
    - name: redisHost
      value: redis:6379
""",
        encoding="utf-8",
    )
    with Network() as net:
        with (
            DockerContainer("redis:7-alpine")
            .with_network(net)
            .with_network_aliases("redis")
        ) as _redis:
            daprd = (
                DockerContainer("daprio/daprd:1.19.0")
                .with_network(net)
                .with_exposed_ports(3500)
                .with_volume_mapping(str(res_dir), "/resources", mode="ro")
                .with_command(
                    './daprd --app-id test-app --dapr-http-port 3500 --resources-path /resources'
                )
            )
            with daprd:
                wait_for_logs(daprd, "dapr initialized. Status: Running", timeout=30)
                port = daprd.get_exposed_port(3500)
                yield f"http://127.0.0.1:{port}"

def test_real_dapr_state_roundtrip(dapr_sidecar: str):
    payload = json.dumps([{"key": "order-1", "value": {"total": 99}}]).encode()
    req = urllib.request.Request(
        f"{dapr_sidecar}/v1.0/state/statestore",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        assert resp.status == 204
```

---

## 2. .NET (`Moq` Workflow Unit Tests + `Dapr.Testcontainers` `xUnit`)

### Unit-Testing `Workflow<TIn, TOut>` with `Mock<WorkflowContext>`
Mock abstract `WorkflowContext` (not `IWorkflowContext`), return `NullLogger<T>.Instance` from `CreateReplaySafeLogger<T>()`, and match `It.IsAny<WorkflowTaskOptions>()`:

```csharp
using Dapr.Workflow;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

public sealed class OrderWorkflowUnitTests
{
    [Fact]
    public async Task OrderWorkflow_CallsReserveAndCaptureInOrder()
    {
        var ctx = new Mock<WorkflowContext>();
        ctx.SetupGet(c => c.InstanceId).Returns("ord-100");
        ctx.Setup(c => c.CreateReplaySafeLogger<OrderWorkflow>()).Returns(NullLogger<OrderWorkflow>.Instance);
        ctx.Setup(c => c.CallActivityAsync<bool>(nameof(ReserveStockActivity), It.IsAny<object>(), It.IsAny<WorkflowTaskOptions>()))
           .ReturnsAsync(true);
        ctx.Setup(c => c.CallActivityAsync<string>(nameof(CapturePaymentActivity), It.IsAny<object>(), It.IsAny<WorkflowTaskOptions>()))
           .ReturnsAsync("tx-ord-100");

        var result = await new OrderWorkflow().RunAsync(ctx.Object, new OrderInput("ord-100", 2500));
        Assert.Equal("tx-ord-100", result);
    }
}
```

### Ephemeral Container Integration (`Testcontainers` + `xUnit`)

Install open-source `Dapr.Testcontainers` (or `Testcontainers.Redis` + `ContainerBuilder("daprio/daprd:1.19.0")`) to test real Dapr State, Pub/Sub, Actors, and Workflows in CI without `dapr init`:

```xml
<ItemGroup>
  <PackageReference Include="Dapr.Client" Version="1.19.1" />
  <PackageReference Include="Testcontainers" Version="4.*" />
  <PackageReference Include="Testcontainers.Redis" Version="4.*" />
  <PackageReference Include="xunit" Version="2.*" />
</ItemGroup>
```

```csharp
using Dapr.Client;
using DotNet.Testcontainers.Builders;
using DotNet.Testcontainers.Networks;
using Testcontainers.Redis;
using Xunit;

public sealed class DaprStateIntegrationTests : IAsyncLifetime
{
    private readonly INetwork _network = new NetworkBuilder().Build();
    private RedisContainer _redis = default!;
    private DotNet.Testcontainers.Containers.IContainer _daprd = default!;

    public async Task InitializeAsync()
    {
        await _network.CreateAsync();
        _redis = new RedisBuilder()
            .WithImage("redis:7-alpine")
            .WithNetwork(_network)
            .WithNetworkAliases("redis")
            .Build();
        await _redis.StartAsync();

        var componentYaml = """
            apiVersion: dapr.io/v1alpha1
            kind: Component
            metadata:
              name: statestore
            spec:
              type: state.redis
              version: v1
              metadata:
                - name: redisHost
                  value: redis:6379
            """;

        _daprd = new ContainerBuilder()
            .WithImage("daprio/daprd:1.19.0")
            .WithNetwork(_network)
            .WithPortBinding(3500, true)
            .WithPortBinding(50001, true)
            .WithResourceMapping(System.Text.Encoding.UTF8.GetBytes(componentYaml), "/resources/statestore.yaml")
            .WithCommand("./daprd", "--app-id", "dotnet-test", "--dapr-http-port", "3500", "--dapr-grpc-port", "50001", "--resources-path", "/resources")
            .WithWaitStrategy(Wait.ForUnixContainer().UntilHttpRequestIsSucceeded(r => r.ForPort(3500).ForPath("/v1.0/healthz/outbound")))
            .Build();
        await _daprd.StartAsync();
    }

    [Fact]
    public async Task SaveAndGetState_SucceedsAgainstRealDaprd()
    {
        using var client = new DaprClientBuilder()
            .UseHttpEndpoint($"http://127.0.0.1:{_daprd.GetMappedPublicPort(3500)}")
            .UseGrpcEndpoint($"http://127.0.0.1:{_daprd.GetMappedPublicPort(50001)}")
            .Build();

        await client.SaveStateAsync("statestore", "k1", new { Name = "Widget" });
        var item = await client.GetStateAsync<Dictionary<string, string>>("statestore", "k1");
        Assert.Equal("Widget", item["Name"]);
    }

    public async Task DisposeAsync()
    {
        await _daprd.DisposeAsync();
        await _redis.DisposeAsync();
        await _network.DisposeAsync();
    }
}
```

---

## 3. Java Spring Boot 4 (`dapr-spring-boot-4-starter-test`)

Dapr's official Java SDK ships a first-class Testcontainers `DaprContainer` with `@ServiceConnection` auto-wiring:

```java
import io.dapr.client.DaprClient;
import io.dapr.testcontainers.Component;
import io.dapr.testcontainers.DaprContainer;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import java.util.Collections;

@SpringBootTest
@Testcontainers
class OrderServiceDaprIT {

    @Container
    @ServiceConnection
    static final DaprContainer DAPR = new DaprContainer("daprio/daprd:1.19.0")
        .withAppName("orders-it")
        .withComponent(new Component(
            "statestore",
            "state.in-memory",
            "v1",
            Collections.singletonMap("actorStateStore", "true")));

    @Autowired
    private DaprClient daprClient;

    @Test
    void stateRoundTripWorks() {
        daprClient.saveState("statestore", "order-42", "paid").block();
        var state = daprClient.getState("statestore", "order-42", String.class).block();
        org.junit.jupiter.api.Assertions.assertEquals("paid", state.getValue());
    }
}
```
