# TypeScript / Node.js Dapr Building Blocks Reference (`@dapr/dapr 3.19.0+`)

## 1. Setup

Requires Node.js `22+` (LTS). Install `@dapr/dapr` (`3.19.0+`) and `express` (`@types/express`):

```bash
npm install @dapr/dapr@^3.19.0 express
npm install -D typescript @types/node @types/express tsx
```

---

## 2. Express + `DaprServer` + `DaprClient` Sharing One Port

Pass your Express `app` into `new DaprServer({ serverHttp: app })` so Dapr callbacks (Pub/Sub, Input Bindings, Service Invocation) and custom REST endpoints share the same `appPort`. Omit `daprHost`/`daprPort` when running under `dapr run` so the SDK automatically reads `DAPR_HTTP_PORT` and `DAPR_GRPC_PORT`:

```typescript
import express from "express";
import { CommunicationProtocolEnum, DaprClient, DaprServer, HttpMethod } from "@dapr/dapr";
import { DaprPubSubStatusEnum } from "@dapr/dapr/types/pubsub/DaprPubSubStatus.enum";

const APP_PORT = process.env.APP_PORT ?? "3000";
const STORE_NAME = "statestore";
const PUBSUB_NAME = "pubsub";

const expressApp = express();
expressApp.use(express.json({ type: ["application/json", "application/*+json"] }));

const client = new DaprClient({
  communicationProtocol: CommunicationProtocolEnum.HTTP,
});

const server = new DaprServer({
  serverPort: APP_PORT,
  serverHttp: expressApp,
  communicationProtocol: CommunicationProtocolEnum.HTTP,
});

// --- Health Check ---
expressApp.get("/healthz", (_req, res) => res.json({ status: "ok" }));

// --- State Management + Pub/Sub Publish ---
expressApp.post("/orders", async (req, res) => {
  const order = req.body;
  await client.state.save(STORE_NAME, [
    { key: `order:${order.orderId}`, value: order },
  ]);
  await client.pubsub.publish(PUBSUB_NAME, "orders", order);
  res.status(201).json({ status: "created", orderId: order.orderId });
});

expressApp.get("/orders/:id", async (req, res) => {
  const data = await client.state.get(STORE_NAME, `order:${req.params.id}`);
  if (!data) return res.status(404).json({ error: "Not found" });
  return res.json(data);
});

// --- Service Invocation (Note: HttpMethod is the 3rd argument!) ---
expressApp.post("/orders/:id/price", async (req, res) => {
  const quote = await client.invoker.invoke(
    "pricing-service",
    "calculate-total",
    HttpMethod.POST,
    req.body,
  );
  res.json(quote);
});

// --- Output Binding + Secret Read ---
async function sendReceiptWithSecret(orderId: string) {
  const secretMap = await client.secret.get("localsecretstore", "PAYMENT_API_KEY");
  const apiKey = secretMap["PAYMENT_API_KEY"];
  await client.binding.send("receipt-webhook", "create", { orderId }, { Authorization: `Bearer ${apiKey}` });
}

// --- Jobs API (@dapr/dapr 3.19.0+) ---
// Dynamic per-entity job names use an Express route at POST /job/:name
// (server.jobs.listen(exactName, cb) matches fixed job names only).
expressApp.post("/orders/:id/followup", async (req, res) => {
  await client.jobs.schedule(`followup-${req.params.id}`, {
    dueTime: "5m",
    data: { orderId: req.params.id },
    overwrite: true,
  });
  res.status(202).json({ scheduled: true });
});

expressApp.post("/job/:jobName", (req, res) => {
  console.log(`Triggered job ${req.params.jobName}`, req.body);
  res.status(200).json({ status: "ok" });
});

async function start() {
  // Programmatic Pub/Sub Subscription with explicit status return
  await server.pubsub.subscribe(PUBSUB_NAME, "orders", async (data: any) => {
    if (!data?.orderId) return DaprPubSubStatusEnum.DROP;
    console.log("Received order event:", data);
    return DaprPubSubStatusEnum.SUCCESS;
  });

  // Input Binding (e.g. bindings.cron)
  await server.binding.receive("cleanup-cron", async () => {
    console.log("Cron binding triggered");
  });

  await server.start();
  console.log(`Listening on port ${APP_PORT}`);
}

start().catch((err) => {
  console.error(err);
  process.exit(1);
});
```
