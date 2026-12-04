---
name: otel-sdk-instrumentation
description: "Initialize OpenTelemetry TracerProvider, MeterProvider, and LoggerProvider across Python, .NET, TypeScript, Go, and Java with BatchSpanProcessor, W3C tracecontext/baggage propagation, and graceful SIGTERM shutdown."
---

# OpenTelemetry SDK Initialization & Context Propagation

Wire deterministic, low-overhead OpenTelemetry tracing, metrics, and logs without per-request memory leaks, dropped shutdown batches, or broken async context propagation.

## References
- **Async `contextvars`, thread pools & queue header propagation**: [propagation-and-context.md](./references/propagation-and-context.md)
- **Stable `SemConv v1.29+` attribute names**: [semconv-v1-29-and-genai.md](../otel-shared/references/semconv-v1-29-and-genai.md)
- **SDK v1/v2 stability matrix & forbidden APIs/attributes**: [semconv-version-matrix-and-forbidden-attributes.md](../otel-shared/references/semconv-version-matrix-and-forbidden-attributes.md)
- **Zero-code K8s Operator `Instrumentation` & Declarative SDK YAML**: [operator-autoinstrumentation-logs-sampling-and-ebpf.md](../otel-collector-and-pipelines/references/operator-autoinstrumentation-logs-sampling-and-ebpf.md)

---

## Core SDK Setup Checklist

1. **Unified `Resource` Identity**:
   - Always define `service.name`, `service.version`, `service.namespace`, and `deployment.environment.name` (`SemConv v1.29+`, not legacy `deployment.environment`).
2. **Singleton Providers + `BatchSpanProcessor` (`OTEL-001`, `OTEL-002`)**:
   - Create `TracerProvider`, `MeterProvider`, and `LoggerProvider` **once** during process startup.
   - Always pair `OTLPSpanExporter` with `BatchSpanProcessor` (`max_queue_size=2048`, `schedule_delay_millis=5000`, `max_export_batch_size=512`). Reserve `SimpleSpanProcessor` strictly for in-memory unit tests (`InMemorySpanExporter`).
3. **Export via Local Collector (`localhost:4317` / `otel-collector:4317`)**:
   - Point apps at a local DaemonSet or cluster OTel Collector via OTLP gRPC (`:4317`) or OTLP HTTP/protobuf (`:4318`) rather than hardcoding vendor exporters inside application code.
4. **Mandatory Graceful `shutdown()` (`OTEL-005`)**:
   - Call `tracer_provider.shutdown()`, `meter_provider.shutdown()`, and `logger_provider.shutdown()` inside FastAPI `lifespan` teardown, `atexit`, `.NET IHost` disposal, or Node `SIGTERM` handlers so crash/rollout telemetry flushes before pod exit.

---

## Production Python Lifespan Setup (FastAPI / Worker)

```python
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def init_telemetry(service_name: str, version: str = "1.0.0") -> tuple[TracerProvider, MeterProvider]:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    resource = Resource.create({
        "service.name": service_name,
        "service.version": version,
        "deployment.environment.name": os.getenv("DEPLOYMENT_ENV", "production"),
    })

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
    )
    trace.set_tracer_provider(tracer_provider)

    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=endpoint),
        export_interval_millis=15_000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)
    return tracer_provider, meter_provider


@asynccontextmanager
async def lifespan(app: FastAPI):
    tp, mp = init_telemetry("orders-api")
    try:
        yield
    finally:
        tp.shutdown()
        mp.shutdown()
```

## Production .NET `AddOpenTelemetry()` Setup

```csharp
using OpenTelemetry.Metrics;
using OpenTelemetry.Resources;
using OpenTelemetry.Trace;

builder.Services.AddOpenTelemetry()
    .ConfigureResource(r => r
        .AddService(serviceName: "orders-api", serviceVersion: "1.0.0")
        .AddAttributes(new Dictionary<string, object>
        {
            ["deployment.environment.name"] = builder.Environment.EnvironmentName.ToLowerInvariant(),
        }))
    .WithTracing(t => t
        .AddAspNetCoreInstrumentation(o => o.RecordException = true)
        .AddHttpClientInstrumentation()
        .AddOtlpExporter())
    .WithMetrics(m => m
        .AddAspNetCoreInstrumentation()
        .AddHttpClientInstrumentation()
        .AddRuntimeInstrumentation()
        .AddOtlpExporter());
```
