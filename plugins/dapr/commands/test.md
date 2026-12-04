---
description: "Scaffold and run unit, Testcontainers integration, workflow determinism, and manifest validation tests for Dapr applications"
---

# `/dapr:test` - Dapr Test Runner & Scaffolding

Scaffold or execute fast unit tests, Testcontainers / Dapr sidecar integration tests, workflow replay tests, and static manifest checks.

## Test Layers

1. **Manifest, Code & Security Gate (Always Fast, Zero Containers)**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" . --mode auto
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr_code.py" .
   ```
2. **Unit & Offline Workflow Replay Tests (Mocked Dapr SDK / Activities / Tools)**:
   - **Python**: Mock `dapr.aio.clients.DaprClient` with `unittest.mock.AsyncMock` (`__aenter__` returning mock client); unwrap `@wfr.activity` zero-arg wrappers via `my_activity()(mock_ctx, inp)` (or `my_activity.__wrapped__(mock_ctx, inp)`); run the offline generator replay harness (`ReplaySimulator`) to assert workflow determinism across replays; mock `DaprChatClient` for deterministic `DurableAgent` tests.
   - **.NET**: Inject `Mock<DaprClient>` (`Moq` / `NSubstitute`) via constructor DI; mock abstract `Mock<WorkflowContext>` (with `CreateReplaySafeLogger<T>()` and `It.IsAny<WorkflowTaskOptions>()`) to unit-test `Workflow<TIn, TOut>`, and unit-test `WorkflowActivity<TIn, TOut>` classes directly.
   - **TypeScript / Go / Java**: Inject interface wrappers around `DaprClient` (or Spring Boot `@MockitoBean DaprClient` / `DaprTestContainersConfig`).
3. **Integration Tests (Testcontainers / Sidecar)**:
   - Java: `io.dapr.spring:dapr-spring-boot-starter-test` (`@Testcontainers` `DaprContainer`).
   - .NET / Python / TS: Testcontainers Redis/Postgres + `dapr run` smoke test verifying `/v1.0/healthz/outbound`, state roundtrip, pub/sub delivery, and workflow completion.

## Examples

```text
/dapr:test
/dapr:test unit
/dapr:test integration
```
