---
description: "Scaffold and run unit, Testcontainers integration, workflow determinism, and manifest validation tests for Dapr applications"
---

# `/dapr:test` — Dapr Test Runner & Scaffolding

Scaffold or execute fast unit tests, Testcontainers / Dapr sidecar integration tests, workflow replay tests, and static manifest checks.

## Test Layers

1. **Manifest & Security Gate (Always Fast, Zero Containers)**:
   ```bash
   python skills/dapr-review-and-validate/scripts/validate_dapr.py . --mode auto
   ```
2. **Unit Tests (Mocked Dapr SDK / Activities / Tools)**:
   - **Python**: Mock `dapr.clients.aio.DaprClient` with `unittest.mock.AsyncMock` (`__aenter__` returning mock client); test `@wf_runtime.activity` functions and `@tool` functions directly in isolation; mock `DaprChatClient` for deterministic `DurableAgent` tests.
   - **.NET**: Inject `Mock<DaprClient>` (`Moq` / `NSubstitute`) via constructor DI; unit-test `WorkflowActivity<TIn, TOut>` classes directly.
   - **TypeScript / Go / Java**: Inject interface wrappers around `DaprClient` (or Spring Boot `@MockitoBean DaprClient` / `DaprTestContainersConfig`).
3. **Integration Tests (Testcontainers / Sidecar)**:
   - Java: `io.dapr:dapr-spring-boot-4-starter-test` (`@Testcontainers` `DaprContainer`).
   - .NET / Python / TS: Testcontainers Redis/Postgres + `dapr run` smoke test verifying `/v1.0/healthz/outbound`, state roundtrip, pub/sub delivery, and workflow completion.

## Examples

```text
/dapr:test
/dapr:test unit
/dapr:test integration
```
