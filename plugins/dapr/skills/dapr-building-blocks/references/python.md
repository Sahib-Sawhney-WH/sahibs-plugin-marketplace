# Python Dapr Building Blocks Reference (`dapr>=1.19.0`)

## 1. Dependencies (`pyproject.toml` with `uv`)

> [!WARNING]
> Starting in Dapr 1.19, `dapr-ext-fastapi`, `dapr-ext-workflow`, `dapr-ext-grpc`, `dapr-ext-langgraph`, `dapr-ext-strands`, and `flask-dapr` are **retired**. Always install extras on `dapr` and quote brackets in shell commands:
> `uv add "dapr[fastapi]>=1.19.0" fastapi "uvicorn[standard]" pydantic httpx`
> *(If uninstalling old `dapr-ext-*` packages with `pip`, run `pip install --force-reinstall --no-deps dapr` afterwards so shared `dapr/ext/*` files are not missing.)*

---

## 2. Production FastAPI Microservice (Async `dapr.aio.clients.DaprClient`)

`from dapr.clients import DaprClient` is **synchronous** (and `dapr.clients.aio` does **not** exist!). In `async def` FastAPI routes, always use **`from dapr.aio.clients import DaprClient`** (pass `max_grpc_message_length=64 * 1024 * 1024` or set `DAPR_GRPC_MAX_INBOUND_MESSAGE_SIZE_BYTES` when raising `dapr.io/max-body-size` above `4Mi`):

```python
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from dapr.aio.clients import DaprClient
from dapr.clients.grpc._state import StateOptions, Concurrency, Consistency
from dapr.ext.fastapi import DaprApp
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

STORE_NAME = os.getenv("DAPR_STATE_STORE", "statestore")
PUBSUB_NAME = os.getenv("DAPR_PUBSUB_NAME", "pubsub")
DAPR_HTTP_PORT = os.getenv("DAPR_HTTP_PORT", "3500")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with DaprClient() as client:
        await client.wait(timeout_s=15)
        app.state.dapr = client
        yield


app = FastAPI(title="orders-service", lifespan=lifespan)
dapr_app = DaprApp(app)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


class OrderItem(BaseModel):
    order_id: str
    customer_id: str
    amount_cents: int


# --- State Management (Save with ETag support, Get, Delete) ---
@app.post("/orders", status_code=201)
async def create_order(order: OrderItem, request: Request) -> dict[str, Any]:
    client: DaprClient = request.app.state.dapr
    payload = order.model_dump_json()

    await client.save_state(
        store_name=STORE_NAME,
        key=f"order:{order.order_id}",
        value=payload,
        state_metadata={"contentType": "application/json"},
        options=StateOptions(
            concurrency=Concurrency.first_write,
            consistency=Consistency.strong,
        ),
    )

    # Publish CloudEvent via Pub/Sub
    await client.publish_event(
        pubsub_name=PUBSUB_NAME,
        topic_name="orders",
        data=payload,
        data_content_type="application/json",
    )
    return {"order_id": order.order_id, "status": "created"}


@app.get("/orders/{order_id}")
async def get_order(order_id: str, request: Request) -> dict[str, Any]:
    client: DaprClient = request.app.state.dapr
    resp = await client.get_state(store_name=STORE_NAME, key=f"order:{order_id}")
    if not resp.data:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"data": json.loads(resp.data), "etag": resp.etag}


# --- Service Invocation (HTTP via sidecar or gRPC invoke_method) ---
async def invoke_pricing_service(order: OrderItem) -> dict[str, Any]:
    # Using Dapr HTTP Service Invocation URL (auto-propagates mTLS, retries & tracing)
    url = f"http://127.0.0.1:{DAPR_HTTP_PORT}/v1.0/invoke/pricing-service/method/quote"
    headers = {}
    if token := os.getenv("DAPR_API_TOKEN"):
        headers["dapr-api-token"] = token
    async with httpx.AsyncClient(timeout=10.0) as http:
        res = await http.post(url, json=order.model_dump(), headers=headers)
        res.raise_for_status()
        return res.json()


# --- Secrets Management (Note: response attribute is .secret, NOT .data!) ---
async def get_api_secret(client: DaprClient, store: str, key: str) -> str:
    secret_resp = await client.get_secret(store_name=store, key=key)
    return secret_resp.secret[key]
```

---

## 3. Pub/Sub Subscriptions (Declarative, Programmatic & Streaming)

### Proper Handler Status Semantics (`SUCCESS` / `RETRY` / `DROP`)
Never return `SUCCESS` on transient infrastructure exceptions! Distinguish permanent schema/validation errors (`DROP` -> routed to `deadLetterTopic`) from transient errors (`RETRY`):

```python
from pydantic import ValidationError


# Option A: Declarative Subscription (pairs with kind: Subscription v2alpha1 YAML)
@app.post("/events/orders")
async def on_order_declarative(request: Request) -> dict[str, str]:
    envelope = await request.json()
    raw_data = envelope.get("data", envelope)  # Unwrap CloudEvent 1.0 envelope
    if isinstance(raw_data, str):
        raw_data = json.loads(raw_data)

    try:
        order = OrderItem.model_validate(raw_data)
    except ValidationError as exc:
        logger.error("Poison event %s: %s", envelope.get("id"), exc)
        return {"status": "DROP"}  # Permanent validation failure -> deadLetterTopic

    try:
        logger.info("Processing order %s", order.order_id)
        return {"status": "SUCCESS"}
    except Exception:
        logger.exception("Transient failure processing order %s", order.order_id)
        return {"status": "RETRY"}  # Transient outage -> Dapr Resiliency retries


# Option B: Programmatic Subscription via DaprApp
@dapr_app.subscribe(pubsub=PUBSUB_NAME, topic="orders", dead_letter_topic="orders-dlq")
async def on_order_programmatic(event_data: dict[str, Any]) -> dict[str, str]:
    payload = event_data.get("data", event_data)
    logger.info("Programmatic handler received: %s", payload)
    return {"status": "SUCCESS"}
```

### Option C: Streaming Subscription (No Inbound `appPort` Required!)
Supports **async** (`dapr.aio.clients.DaprClient`, recommended in asyncio services) and **sync** (`dapr.clients.DaprClient`) streaming (`StreamReconnectError` is raised in Dapr `1.19+` after 5 failed reconnects):
```python
import asyncio
from dapr.aio.clients import DaprClient
from dapr.clients.grpc._response import TopicEventResponse


async def handle_message(message) -> TopicEventResponse:
    try:
        data = message.data()
        logger.info("Streaming event received on %s: %s", message.topic(), data)
        return TopicEventResponse("success")
    except ValueError:
        return TopicEventResponse("drop")
    except Exception:
        return TopicEventResponse("retry")


async def run_async_subscriber(stop_event: asyncio.Event) -> None:
    async with DaprClient() as client:
        close_fn = await client.subscribe_with_handler(
            pubsub_name="pubsub",
            topic="orders",
            handler_fn=handle_message,
            dead_letter_topic="orders-dlq",
        )
        try:
            await stop_event.wait()
        finally:
            await close_fn()
```

---

## 4. Dapr Jobs API (Stable `/v1.0/jobs/{name}`)

> [!CAUTION]
> Dapr Scheduler calls **`POST /job/{job_name}`** at the **root** of your FastAPI `app`! Never mount `/job/{job_name}` inside an `APIRouter(prefix="/dapr")` or `prefix="/api"`.

```python
async def schedule_order_followup(job_name: str, due_time: str, payload: dict[str, Any]) -> None:
    """due_time accepts RFC3339 ('2026-12-03T12:00:00Z'), duration ('30s', '15m'), or schedule ('@every 5m')."""
    url = f"http://127.0.0.1:{DAPR_HTTP_PORT}/v1.0/jobs/{job_name}"
    async with httpx.AsyncClient(timeout=5.0) as http:
        res = await http.post(url, json={"dueTime": due_time, "data": payload, "overwrite": True})
        res.raise_for_status()


@app.post("/job/{job_name}")
async def on_scheduled_job(job_name: str, request: Request) -> dict[str, str]:
    job_payload = await request.json()
    logger.info("Triggered Dapr job %s with payload: %s", job_name, job_payload)
    return {"status": "ok"}
```

---

## 5. Virtual Actors with FastAPI `lifespan` (`DaprActor`)

Requires a state store with `actorStateStore: "true"`. Never call `ActorRuntimeConfig().register_actor(...)` (does not exist) or deprecated `@app.on_event("startup")` - register via `await actor.register_actor(...)` inside `lifespan`:

```python
from abc import abstractmethod
from datetime import timedelta
from contextlib import asynccontextmanager
from dapr.actor import Actor, ActorInterface, ActorProxy, ActorId, Remindable, actormethod
from dapr.ext.fastapi import DaprActor
from fastapi import FastAPI


class OrderActorInterface(ActorInterface):
    @abstractmethod
    @actormethod(name="GetStatus")
    async def get_status(self) -> dict: ...

    @abstractmethod
    @actormethod(name="SetStatus")
    async def set_status(self, data: dict) -> None: ...


class OrderActor(Actor, OrderActorInterface, Remindable):
    def __init__(self, ctx, actor_id):
        super().__init__(ctx, actor_id)

    async def _on_activate(self) -> None:
        has_val, _ = await self._state_manager.try_get_state("status")
        if not has_val:
            await self._state_manager.set_state("status", {"state": "initialized"})
            await self._state_manager.save_state()

    async def get_status(self) -> dict:
        return await self._state_manager.get_state("status")

    async def set_status(self, data: dict) -> None:
        await self._state_manager.set_state("status", data)
        await self._state_manager.save_state()
        await self.register_reminder(
            name="audit-check",
            state=b"{}",
            due_time=timedelta(minutes=5),
            period=timedelta(seconds=0),
        )

    async def receive_reminder(self, name: str, state: bytes, due_time: timedelta, period: timedelta, *args) -> None:
        logger.info("Actor %s received reminder %s", self.id.id, name)


actor_ext: DaprActor | None = None


@asynccontextmanager
async def actor_lifespan(app: FastAPI):
    await actor_ext.register_actor(OrderActor)
    yield


actor_app = FastAPI(lifespan=actor_lifespan)
actor_ext = DaprActor(actor_app)


# Calling an actor from any service:
async def call_order_actor(order_id: str) -> dict:
    proxy = ActorProxy.create("OrderActor", ActorId(order_id), OrderActorInterface)
    return await proxy.SetStatus({"state": "paid"})
```

---

## 6. Combining FastAPI + SQLModel/SQLAlchemy + Dapr Transactional Outbox

When storing relational domain rows in PostgreSQL via SQLModel/SQLAlchemy alongside Dapr events:
- For relational queries/joins, keep SQLModel `AsyncSession` (`postgresql+asyncpg://...`, `await session.exec(select(...))`).
- To guarantee atomic DB write + Pub/Sub publish without dual-write race conditions, configure Dapr's **Transactional Outbox** on `state.postgresql` (`outboxPublishPubsub: pubsub`, `outboxPublishTopic: orders`) and execute `client.execute_state_transaction(...)`, OR emit domain events into an outbox table processed by a Dapr worker.
