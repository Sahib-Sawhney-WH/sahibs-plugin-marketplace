# W3C Context Propagation Across Threads, Async Tasks & Message Brokers

Broken context propagation splits a single user transaction into disconnected orphan traces and strips `trace_id` from worker logs.

## 1. Configuring Composite Propagators (`tracecontext` + `baggage`)

Ensure every service configures `W3C TraceContext` + `W3C Baggage` (`OTEL_PROPAGATORS=tracecontext,baggage`).

## 2. Python `ThreadPoolExecutor` Context Loss Fix

Python `contextvars` copy automatically into `asyncio.create_task(...)` and `asyncio.to_thread(...)` (`Python 3.9+`), **but** manual `ThreadPoolExecutor.submit(...)` calls created outside the active context or long-lived worker queues require explicit `contextvars.copy_context()`:

```python
import contextvars
from concurrent.futures import ThreadPoolExecutor

pool = ThreadPoolExecutor(max_workers=8)


def submit_with_otel_context(fn, *args, **kwargs):
    ctx = contextvars.copy_context()
    return pool.submit(ctx.run, fn, *args, **kwargs)
```

## 3. Injecting & Extracting `traceparent` Over Kafka / SQS / PubSub Envelopes

When a broker or custom job queue does not auto-propagate HTTP headers, inject W3C headers into message metadata on publish and extract before starting the `CONSUMER` span:

```python
from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind

tracer = trace.get_tracer(__name__)


def build_outbound_headers() -> dict[str, str]:
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier


async def handle_message(payload: dict, headers: dict[str, str]) -> None:
    parent_ctx = propagate.extract(headers)
    with tracer.start_as_current_span(
        "orders.created process",
        context=parent_ctx,
        kind=SpanKind.CONSUMER,
        attributes={
            "messaging.system": "kafka",
            "messaging.destination.name": "orders.created",
            "messaging.operation.type": "process",
        },
    ):
        await process_order(payload)
```
