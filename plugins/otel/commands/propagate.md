---
description: "Fix broken W3C tracecontext and baggage propagation across async tasks, thread pools, HTTP/gRPC clients, and Kafka/SQS/PubSub queues"
---

# `/otel:propagate` - Trace & Log Context Propagation

Diagnose and repair orphan spans, broken parent-child links, and missing worker `trace_id` logs using `${CLAUDE_PLUGIN_ROOT}/skills/otel-sdk-instrumentation/references/propagation-and-context.md`.

## Procedural Checklist
- [ ] **1. Standardize Composite Propagators**:
  - Configure `OTEL_PROPAGATORS=tracecontext,baggage` uniformly across every gateway, microservice, and worker runtime.
- [ ] **2. Instrument Outbound HTTP & gRPC Clients**:
  - Ensure `httpx`/`requests`/`aiohttp`, `HttpClient`, `fetch`/`undici`, `otelhttp`, and gRPC client interceptors automatically inject `traceparent` and `tracestate` headers.
- [ ] **3. Preserve Context Across Thread Pools & Async Boundaries**:
  - Wrap Python `ThreadPoolExecutor.submit` with `contextvars.copy_context().run`, keep Node.js `AsyncLocalStorageContextManager` enabled, and avoid `ExecutionContext.SuppressFlow()` leaks in .NET.
- [ ] **4. Bridge Async Message Brokers (`PRODUCER` -> `CONSUMER`)**:
  - Call `propagate.inject(headers)` when publishing Kafka, SQS, RabbitMQ, Service Bus, or Dapr Pub/Sub envelopes, and `propagate.extract(headers)` before starting the `SpanKind.CONSUMER` span (`messaging.destination.name`, `messaging.operation.type="process"`).
- [ ] **5. Verify Log Correlation & Span Hygiene**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <target>
  ```
