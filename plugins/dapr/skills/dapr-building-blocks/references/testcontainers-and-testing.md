# Dapr Unit & Testcontainers Integration Testing (Python, .NET, Java, TypeScript)

Production Dapr services use a two-tier testing pyramid:
1. **Fast Unit Tests (<1s, Zero Containers)**: Mock `DaprClient` and execute Workflow Activities and `@tool` functions as plain functions.
2. **Ephemeral Testcontainers Integration Tests (Zero Local Dapr CLI or K8s Required)**: Spin up real `daprd`, `placement`, `scheduler`, and Redis/PostgreSQL containers inside `dotnet test`, `mvn test`, `pytest`, or `vitest`.

---

## 1. Python (`pytest` Unit Mocks + `testcontainers` Integration)

### Fast Async `DaprClient` Unit Fixture (`conftest.py`)

Remember: async FastAPI routes import `from dapr.clients.aio import DaprClient`, so the mock MUST support `async with DaprClient() as client:` (`__aenter__` / `__aexit__`)!

```python
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

@pytest.fixture
def mock_async_dapr():
    """Mock `dapr.clients.aio.DaprClient` async context manager."""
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

## 2. .NET (`Dapr.Testcontainers` + `xUnit`)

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
