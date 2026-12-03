# Dapr 1.19+ Binary Store, Vector, Search, Durable RAG & Databricks Lakeflow

Source-verified against upstream `dapr/dapr` `1.19`, `dapr/python-sdk`, and `dapr/dotnet-sdk`.

---

## 1. Binary Store Building Block (`binarystore.*`, Dapr 1.19+)

Stores and streams large files (`>1 MiB` PDFs, images, audio, ML artifacts, workflow payloads) across **Amazon S3 / S3-compatible MinIO / Cloudflare R2 (`binarystore.aws.s3`), Azure Blob (`binarystore.azure.blobstorage`), Azure Data Lake (`binarystore.azure.datalake`), GCS (`binarystore.gcp.bucket`), OCI (`binarystore.oci.objectstorage`), and `binarystore.in-memory`** through a single streaming API:
- **HTTP**: `PUT` / `POST` / `GET` / `DELETE` `/v1.0-alpha1/binarystore/{storeName}/{fileName}`
- **gRPC**: `SetBinaryFileAlpha1` (client stream), `GetBinaryFileAlpha1` (server stream), `DeleteBinaryFileAlpha1`

### Python Async Streaming Binary Store (`dapr.aio.clients.DaprClient`)
```python
import asyncio
from pathlib import Path
from dapr.aio.clients import DaprClient

async def upload_and_stream_back(local_pdf: Path) -> bytes:
    async with DaprClient() as client:
        with local_pdf.open("rb") as src:
            await client.set_binary_file_alpha1(
                "blobstore",
                f"documents/{local_pdf.name}",
                src,
                overwrite=True,
            )
        response = await client.get_binary_file_alpha1("blobstore", f"documents/{local_pdf.name}")
        chunks: list[bytes] = []
        async with response:
            async for chunk in response:
                chunks.append(chunk)
        return b"".join(chunks)
```

### .NET `Dapr.BinaryStore` + Automatic Workflow Large-Payload Offloading (`WithBinaryStorePayloads`)

> [!IMPORTANT]
> **Critical `.NET` Offloading Gotcha**: `BinaryStorePayloadOptions.WritePreference` defaults to `PayloadWritePreference.Preserve` (no automatic offloading!). You **MUST** set `WritePreference = PayloadWritePreference.PreferReference` on both worker and client to automatically replace large workflow/activity inputs & outputs with lightweight `PayloadReference` pointers (cutting 2 MB workflow latency by ~50% and allocations by ~66%!).

```csharp
using Dapr.BinaryStore.Extensions;
using Dapr.Workflow;
using Dapr.Workflow.Payloads;

builder.Services
    .AddDaprWorkflow(options =>
    {
        options.RegisterWorkflow<DocumentWorkflow>();
        options.RegisterActivity<ExtractEntitiesActivity>();
    })
    .WithBinaryStorePayloads(payloads =>
    {
        payloads.StoreName = "blobstore"; // Matches metadata.name of binarystore.* Component
        payloads.WritePreference = PayloadWritePreference.PreferReference;
    });
```

---

## 2. Vector (`vector.*`) & Full-Text Search (`search.*`) Building Blocks (Dapr 1.19+)

Unified sidecar APIs for dense vector similarity search (`vector.meilisearch`, `vector.in-memory`) and full-text document indexing (`search.meilisearch`, `search.in-memory`):
- **HTTP**: `/v1.0-alpha1/vector/{storeName}/...` and `/v1.0-alpha1/search/{storeName}/...`
- **First-class SDKs in 1.19**: `.NET` (`Dapr.Vector` -> `builder.Services.AddDaprVectorClient()`, `Dapr.Search` -> `builder.Services.AddDaprSearchClient()`, both with Roslyn source generators for typed collections/indexes!) and TypeScript (`@dapr/dapr >= 3.19.0`). Call `/v1.0-alpha1/{vector,search}/...` over HTTP/gRPC from Python, Go, or Java.

---

## 3. Python Durable RAG Ingestion & Query (`dapr[rag,...]`, Dapr 1.19+)

`DurableRAGPipeline` (`dapr/ext/rag`) runs crash-resumable, versioned document ingestion on Dapr Workflow (S3 or Azure Blob -> Unstructured/LangChain parsing -> chunking -> OpenAI/Azure OpenAI embeddings -> atomic version activation in `pgvector`, `Pinecone`, or `Azure AI Search`):

```bash
# Install core + only the adapters your cloud stack uses:
uv add "dapr[workflow,rag,rag-s3,rag-pgvector]>=1.19.0"
# Or Azure + Pinecone: uv add "dapr[workflow,rag,rag-azure,rag-pinecone]>=1.19.0"
```

```python
from dapr.ext.rag import (
    ActiveVersionResolver,
    DurableRAGPipeline,
    OpenAIEmbedder,
    PgVectorStore,
    S3Source,
    TextSplitter,
    UnstructuredParser,
)

# 1. Ingestion Worker + Trigger (IMPORTANT: trigger & worker MUST share the same Dapr --app-id!)
pipeline = DurableRAGPipeline(
    source=S3Source(bucket="company-kb", prefix="runbooks/"),
    parser=UnstructuredParser(),
    splitter=TextSplitter(chunk_size=1000, chunk_overlap=150),
    embedder=OpenAIEmbedder(model="text-embedding-3-small"),
    vector_store=PgVectorStore(connection_string="postgresql://...", collection="sre-runbooks"),
    state_store_name="statestore",
    pubsub_name="pubsub",
    pubsub_topic="index.version.activated",
)
# Worker process: pipeline.run_worker()
# Trigger run (immutable version tag - never equals currently active version):
instance_id = pipeline.start(version="2026-12-03", activate_when_complete=True)

# 2. Query Service (any microservice or @tool - no WorkflowRuntime needed!)
resolver = ActiveVersionResolver(
    pipeline_id=pipeline.pipeline_id,
    state_store_name="statestore",
    vector_store=PgVectorStore(connection_string="postgresql://...", collection="sre-runbooks"),
    embedder=OpenAIEmbedder(model="text-embedding-3-small"),
)
matches = resolver.query("How do we rotate Sentry mTLS certificates?", top_k=5)
```

---

## 4. Databricks Lakeflow -> Deterministic Dapr Workflows (`dapr[databricks]`)

Turn Spark Declarative Pipelines (`pyspark.pipelines`) streaming tables into idempotent Dapr Workflow executions with deterministic instance IDs (`<namespace>-<sink>-<generation>-<business_key>`):

```python
# uv add "dapr[databricks]>=1.19.0"
from pyspark import pipelines as dp
from dapr.ext.databricks import register_workflow_sink

register_workflow_sink(
    name="fraud_alerts_sink",
    workflow="investigate_fraud_workflow",
    id_field="transaction_id",        # Required business key for replay-safe dedup!
    namespace="payments",
    generation="v1",                  # Bump to 'v2' only to intentionally re-run on full refresh
    max_records_per_batch=1000,       # Always set on Databricks Serverless!
)

@dp.append_flow(target="fraud_alerts_sink", name="fraud_alerts_to_dapr")
def fraud_alerts_to_dapr():
    return spark.readStream.table("flagged_transactions")
```
