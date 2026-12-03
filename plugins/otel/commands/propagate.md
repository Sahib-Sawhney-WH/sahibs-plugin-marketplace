---
description: "Fix broken W3C tracecontext and baggage propagation across async tasks, thread pools, HTTP/gRPC clients, and Kafka/SQS/PubSub queues"
---

# `/otel:propagate` - Trace & Log Context Propagation

Diagnose and repair disconnected orphan spans and missing `trace_id` fields in downstream workers using `skills/otel-sdk-instrumentation/references/propagation-and-context.md`:
1. Enable composite `tracecontext,baggage` propagators across all services.
2. Copy `contextvars.copy_context()` into custom `ThreadPoolExecutor` submissions in Python (`AsyncLocalStorage` in Node, `ExecutionContext` in .NET).
3. Inject and extract W3C `traceparent` headers across Kafka, SQS, Service Bus, and custom job envelopes.
