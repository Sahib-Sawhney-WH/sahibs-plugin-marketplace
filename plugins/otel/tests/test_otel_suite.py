"""
End-to-End Pytest Suite for `plugins/otel` (`v1.1.0`)
=====================================================
Covers `validate_otel_code.py` (Python, TypeScript/Node.js, C#/.NET, Go, Java),
`validate_otel_config.py` (Collector pipelines, `azureauth` + `azuremonitor`, connectors, K8s CRDs),
`generate_slo_alerts.py`, and the live `hooks/post-edit-guardrail.mjs` PostToolUse hook.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CODE_VAL_PATH = PLUGIN_ROOT / "skills" / "otel-review-and-validate" / "scripts" / "validate_otel_code.py"
CFG_VAL_PATH = PLUGIN_ROOT / "skills" / "otel-review-and-validate" / "scripts" / "validate_otel_config.py"
SLO_GEN_PATH = PLUGIN_ROOT / "skills" / "otel-sre-slos-and-dashboards" / "scripts" / "generate_slo_alerts.py"
HOOK_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


code_mod = _load_mod("validate_otel_code", CODE_VAL_PATH)
cfg_mod = _load_mod("validate_otel_config", CFG_VAL_PATH)
slo_mod = _load_mod("generate_slo_alerts", SLO_GEN_PATH)


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestLoggingHygieneValidator:
    def test_clean_structlog_and_batch_otel_passes_zero_findings(self, temp_dir):
        svc = temp_dir / "clean_api.py"
        svc.write_text(
            """
import structlog
from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

log = structlog.get_logger(__name__)
meter = metrics.get_meter(__name__)
orders_counter = meter.create_counter("orders.completed")

def setup_telemetry():
    tp = TracerProvider(resource=Resource.create({"service.name": "api", "deployment.environment.name": "prod"}))
    tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return tp

def teardown_telemetry(tp: TracerProvider):
    tp.shutdown()

def handle_order(order_id: str, has_token: bool) -> dict:
    orders_counter.add(1, {"http.request.method": "POST", "http.route": "/orders/{id}"})
    try:
        log.info("order.accepted", order_id=order_id, has_token=has_token)
        return {"ok": True}
    except RuntimeError:
        log.exception("order.failed", order_id=order_id)
        return {"ok": False}
""",
            encoding="utf-8",
        )
        v = code_mod.OTelCodeValidator()
        assert v.validate_paths([svc])
        assert v.findings == []

    def test_catches_print_fstring_missing_exc_info_rethrow_swallow_and_secret(self, temp_dir):
        bad = temp_dir / "messy_worker.py"
        bad.write_text(
            """
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def run_job(items: list, client_secret: str):
    print("running job")
    logger.info(f"Secret is {client_secret}")
    for x in items:
        logger.info("working")
    try:
        a = items[0]
    except Exception:
        logger.error("lost traceback")
        return None
    try:
        b = items[1]
    except Exception:
        logger.exception("duplicate log and raise")
        raise
    try:
        c = items[2]
    except Exception:
        pass
    return a
""",
            encoding="utf-8",
        )
        v = code_mod.OTelCodeValidator()
        assert not v.validate_paths([bad])
        codes = {f.code for f in v.findings}
        assert {"OLOG-001", "OLOG-002", "OLOG-003", "OLOG-004", "OLOG-005", "OLOG-006", "OLOG-007", "OLOG-008"} <= codes

    def test_catches_healthz_spam_and_workflow_replay_logs(self, temp_dir):
        wf = temp_dir / "workflow_app.py"
        wf.write_text(
            """
import logging
logger = logging.getLogger(__name__)

@app.get("/healthz")
def healthz():
    logger.info("alive")
    return {"ok": True}

def order_workflow(ctx: DaprWorkflowContext, order_id: str):
    logger.info("workflow started")
    return order_id
""",
            encoding="utf-8",
        )
        v = code_mod.OTelCodeValidator()
        v.validate_paths([wf])
        codes = {f.code for f in v.findings}
        assert {"OLOG-007", "OLOG-009"} <= codes

    def test_catches_csharp_ca2254_and_ts_template_literals(self, temp_dir):
        cs = temp_dir / "OrdersController.cs"
        cs.write_text(
            """
public class OrdersController : ControllerBase {
    private readonly ILogger<OrdersController> _logger;
    public void Post(string id, string apiKey) {
        Console.WriteLine(id);
        _logger.LogWarning($"Failed {id} key={apiKey}");
    }
}
""",
            encoding="utf-8",
        )
        ts = temp_dir / "server.ts"
        ts.write_text(
            """
import { SimpleSpanProcessor } from "@opentelemetry/sdk-trace-base";
logger.info(`Order ${orderId} created`);
const proc = new SimpleSpanProcessor(new OTLPTraceExporter());
""",
            encoding="utf-8",
        )
        v = code_mod.OTelCodeValidator()
        assert not v.validate_paths([cs, ts])
        codes = {f.code for f in v.findings}
        assert {"OLOG-001", "OLOG-002", "OLOG-006", "OTEL-001", "OTEL-LOG-001", "OTEL-SDK-002"} <= codes

    def test_typescript_checks_sdk_handler_pii_logs_span_cardinality_and_zero_false_positives(self, temp_dir):
        clean_ts = temp_dir / "instrumentation.ts"
        clean_ts.write_text(
            """
import { NodeSDK } from "@opentelemetry/sdk-node";
import { BatchSpanProcessor } from "@opentelemetry/sdk-trace-base";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-grpc";
import { trace } from "@opentelemetry/api";
import pino from "pino";

const sdk = new NodeSDK({ spanProcessors: [new BatchSpanProcessor(new OTLPTraceExporter())] });
sdk.start();
const logger = pino();
const tracer = trace.getTracer("checkout");

export async function checkout(userId: string, inputTokens: number, hasToken: boolean, model: string) {
  // Commented bad pattern should never trigger: tracer.startSpan(`GET /users/${userId}`)
  tracer.startSpan(`chat ${model}`).end();
  return tracer.startActiveSpan("POST /checkout", async (span) => {
    span.setAttribute("user.id", userId);
    logger.info({ userId, inputTokens, hasToken }, "checkout.completed");
    span.end();
  });
}
""",
            encoding="utf-8",
        )
        unit_spec = temp_dir / "tracing.spec.ts"
        unit_spec.write_text(
            """
import { BasicTracerProvider, InMemorySpanExporter, SimpleSpanProcessor } from "@opentelemetry/sdk-trace-base";
const provider = new BasicTracerProvider({ spanProcessors: [new SimpleSpanProcessor(new InMemorySpanExporter())] });
""",
            encoding="utf-8",
        )
        v_clean = code_mod.OTelCodeValidator()
        assert v_clean.validate_paths([clean_ts, unit_spec])
        assert v_clean.findings == []

        bad_ts = temp_dir / "routes.ts"
        bad_ts.write_text(
            """
import { NodeSDK } from "@opentelemetry/sdk-node";
import { BasicTracerProvider, SimpleSpanProcessor, ConsoleSpanExporter } from "@opentelemetry/sdk-trace-base";
import { trace } from "@opentelemetry/api";

const prodProc = new SimpleSpanProcessor(new ConsoleSpanExporter());
const tracer = trace.getTracer("api");

app.get("/users/:id", (req, res) => {
  const sdk = new NodeSDK({});
  const tp = new BasicTracerProvider();
  console.log(`Incoming auth=${req.headers.authorization}`);
  return tracer.startActiveSpan(`GET /users/${req.params.id}`, (span) => {
    span.end();
  });
});
""",
            encoding="utf-8",
        )
        v_bad = code_mod.OTelCodeValidator()
        assert not v_bad.validate_paths([bad_ts])
        codes = [f.code for f in v_bad.findings]
        assert codes.count("OTEL-SDK-002") == 3  # prod SimpleSpanProcessor + NodeSDK + BasicTracerProvider
        assert "OTEL-LOG-002" in codes
        assert "OTEL-SPAN-001" in codes

    def test_csharp_checks_ilogger_interpolation_activity_cardinality_and_exception_status(self, temp_dir):
        clean_cs = temp_dir / "PaymentsService.cs"
        clean_cs.write_text(
            """
using System.Diagnostics;
using Microsoft.Extensions.Logging;

public partial class PaymentsService {
    private static readonly ActivitySource Source = new("Payments");
    private readonly ILogger<PaymentsService> _logger;

    [LoggerMessage(Level = LogLevel.Information, Message = "Charged order {OrderId}")]
    partial void LogCharged(string orderId);

    public int SafeParseOrZero(string raw) {
        try {
            return int.Parse(raw);
        } catch (FormatException) {
            return 0;
        }
    }

    public void Charge(string orderId, string secretName) {
        using var activity = Source.StartActivity("Payments.Charge", ActivityKind.Internal);
        activity?.SetTag("order.id", orderId);
        try {
            _logger.LogInformation("Charging {OrderId} using {SecretName}", orderId, secretName);
            LogCharged(orderId);
        } catch (Exception ex) {
            activity?.AddException(ex);
            activity?.SetStatus(ActivityStatusCode.Error, ex.Message);
            throw;
        }
    }
}
""",
            encoding="utf-8",
        )
        v_clean = code_mod.OTelCodeValidator()
        assert v_clean.validate_paths([clean_cs])
        assert v_clean.findings == []

        bad_cs = temp_dir / "BrokenService.cs"
        bad_cs.write_text(
            """
using System.Diagnostics;
using Microsoft.Extensions.Logging;

public class BrokenService {
    private static readonly ActivitySource ActivitySource = new("Users");
    private readonly ILogger<BrokenService> _logger;

    public void Handle(string userId, string orderId) {
        using var activity = ActivitySource.StartActivity($"User {userId}");
        _logger.LogInformation($"Order {orderId}");
        try {
            StepOne();
        } catch (Exception ex) {
            activity?.RecordException(ex);
        }
        try {
            StepTwo();
        } catch (Exception) {
        }
    }
}
""",
            encoding="utf-8",
        )
        v_bad = code_mod.OTelCodeValidator()
        assert not v_bad.validate_paths([bad_cs])
        codes = [f.code for f in v_bad.findings]
        assert "OTEL-LOG-001" in codes
        assert "OTEL-SPAN-001" in codes
        assert codes.count("OTEL-SPAN-002") == 2  # RecordException without Error + empty catch block

    def test_catches_per_request_provider_cardinality_retired_semconv_and_missing_shutdown(self, temp_dir):
        bad_otel = temp_dir / "telemetry_bug.py"
        bad_otel.write_text(
            """
from opentelemetry import metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

meter = metrics.get_meter(__name__)
http_counter = meter.create_counter("http.requests")

def handle_request(user_id: str):
    tp = TracerProvider(attributes={"http.method": "GET"})
    tp.add_span_processor(SimpleSpanProcessor(OTLPSpanExporter()))
    http_counter.add(1, {"user_id": user_id, "trace_id": "abc"})
""",
            encoding="utf-8",
        )
        v = code_mod.OTelCodeValidator()
        assert not v.validate_paths([bad_otel])
        codes = {f.code for f in v.findings}
        assert {"OTEL-001", "OTEL-002", "OTEL-003", "OTEL-004", "OTEL-005"} <= codes


class TestCollectorAndSloValidators:
    def test_collector_ordering_secrets_orphans_and_k8s_crd(self, temp_dir):
        crd = temp_dir / "otel-crd.yaml"
        crd.write_text(
            """
apiVersion: opentelemetry.io/v1beta1
kind: OpenTelemetryCollector
metadata:
  name: gateway
spec:
  config: |
    receivers:
      otlp: {}
      unused_receiver: {}
    processors:
      batch: {}
      tail_sampling: {}
    exporters:
      otlp/remote:
        endpoint: https://telemetry.example.com:4317
        headers:
          x-api-key: "plain-secret-value"
    service:
      pipelines:
        traces:
          receivers: [otlp]
          processors: [batch, tail_sampling]
          exporters: [otlp/remote, undeclared_exporter]
""",
            encoding="utf-8",
        )
        v = cfg_mod.OTelConfigValidator()
        assert not v.validate_paths([crd])
        codes = {f.code for f in v.findings}
        assert {"OCOL-001", "OCOL-002", "OCOL-003", "OCOL-004", "OCOL-005", "OCOL-006"} <= codes

    def test_azuremonitor_with_azureauth_extension_and_rejects_aad_auth(self, temp_dir):
        valid_azure = temp_dir / "azure-collector.yaml"
        valid_azure.write_text(
            """
extensions:
  azureauth:
    workload_identity: {}
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
processors:
  memory_limiter:
    check_interval: 1s
    limit_percentage: 75
  batch:
    timeout: 5s
exporters:
  azuremonitor:
    connection_string: ${env:APPLICATIONINSIGHTS_CONNECTION_STRING}
    auth:
      authenticator: azureauth
service:
  extensions: [azureauth]
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
    profiles:
      receivers: [otlp]
      processors: [memory_limiter]
      exporters: [azuremonitor]
""",
            encoding="utf-8",
        )
        v_ok = cfg_mod.OTelConfigValidator()
        assert v_ok.validate_paths([valid_azure])
        assert v_ok.findings == []

        bad_azure = temp_dir / "azure-bad.yaml"
        bad_azure.write_text(
            """
extensions:
  azureauth:
    workload_identity: {}
receivers:
  otlp: {}
processors:
  memory_limiter: {}
  batch: {}
exporters:
  azuremonitor:
    connection_string: "InstrumentationKey=00000000-1111-2222-3333-444444444444"
    aad_auth:
      type: workload_identity
    auth:
      authenticator: azureauth
service:
  extensions: []
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
""",
            encoding="utf-8",
        )
        v_bad = cfg_mod.OTelConfigValidator()
        assert not v_bad.validate_paths([bad_azure])
        msgs = " | ".join(f.message for f in v_bad.findings)
        codes = {f.code for f in v_bad.findings}
        assert {"OCOL-001", "OCOL-004"} <= codes
        assert "aad_auth" in msgs
        assert "service.extensions" in msgs

    @pytest.mark.parametrize("mtype", ["http", "grpc", "workflow", "genai"])
    def test_generated_slo_alerts_pass_config_validator(self, temp_dir, mtype):
        yaml_text = slo_mod.build_prometheus_rule_yaml("payments-api", slo_percent=99.95, metric_type=mtype)
        out = temp_dir / f"slo-{mtype}.yaml"
        out.write_text(yaml_text, encoding="utf-8")

        v = cfg_mod.OTelConfigValidator()
        assert v.validate_paths([out])
        assert v.findings == []


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook test")
class TestOtelPostToolUseHook:
    def test_hook_flags_bad_logging_ts_csharp_and_stays_silent_on_clean_files(self, temp_dir):
        bad_py = temp_dir / "svc.py"
        bad_py.write_text(
            "import logging\nlogger = logging.getLogger(__name__)\ndef f(api_key: str):\n    logger.info(f'k={api_key}')\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(bad_py)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        payload = json.loads(proc.stdout)
        ctx = payload["hookSpecificOutput"]["additionalContext"]
        assert "OLOG-002" in ctx and "OLOG-006" in ctx

        bad_ts = temp_dir / "handler.ts"
        bad_ts.write_text(
            "console.log(`Auth ${req.headers.authorization}`);\ntracer.startSpan(`GET /users/${userId}`);\n",
            encoding="utf-8",
        )
        proc_ts = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(bad_ts)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_ts.returncode == 0
        ctx_ts = json.loads(proc_ts.stdout)["hookSpecificOutput"]["additionalContext"]
        assert "OTEL-LOG-002" in ctx_ts and "OTEL-SPAN-001" in ctx_ts

        md = temp_dir / "README.md"
        md.write_text("# Clean docs\n", encoding="utf-8")
        proc_md = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(md)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_md.returncode == 0
        assert proc_md.stdout.strip() == ""

        math_js = temp_dir / "math_util.js"
        math_js.write_text("export const score = (x) => Math.log(x) + blog.slug.length;\n", encoding="utf-8")
        proc_js = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(math_js)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_js.returncode == 0
        assert proc_js.stdout.strip() == ""

    def test_genai_system_retired_and_connector_and_main_guard_regressions(self, temp_dir):
        svc = temp_dir / "main.py"
        svc.write_text(
            """
import logging
logger = logging.getLogger(__name__)

def route(items: list, secret_name: str):
    print("bad route print")
    logger.info("ok", extra={"secret_name": secret_name})
    for it in items:
        logger.info("item %s", it)
    span.set_attribute("gen_ai.system", "openai")

if __name__ == "__main__":
    print("cli entrypoint allowed")
""",
            encoding="utf-8",
        )
        v = code_mod.OTelCodeValidator()
        v.validate_paths([svc])
        codes = [f.code for f in v.findings]
        assert "OLOG-001" in codes
        assert "OLOG-007" in codes
        assert "OTEL-004" in codes
        assert "OLOG-006" not in codes

        bad_col = temp_dir / "col.yaml"
        bad_col.write_text(
            """
receivers:
  otlp: {}
processors:
  memory_limiter: {}
  batch: {}
connectors:
  spanmetrics: {}
exporters:
  logging: {}
service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [logging, spanmetrics]
""",
            encoding="utf-8",
        )
        vc = cfg_mod.OTelConfigValidator()
        assert not vc.validate_paths([bad_col])
        ccodes = {f.code for f in vc.findings}
        assert "OCOL-001" in ccodes and "OCOL-005" in ccodes
