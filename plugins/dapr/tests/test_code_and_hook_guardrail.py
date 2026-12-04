"""
End-to-End Tests for `validate_dapr_code.py` & `hooks/post-edit-guardrail.mjs`
==============================================================================
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CODE_VALIDATOR_PATH = PLUGIN_ROOT / "skills" / "dapr-review-and-validate" / "scripts" / "validate_dapr_code.py"
HOOK_SCRIPT_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"


def _load_code_validator():
    spec = importlib.util.spec_from_file_location("validate_dapr_code", CODE_VALIDATOR_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_dapr_code"] = mod
    spec.loader.exec_module(mod)
    return mod


code_mod = _load_code_validator()


class TestCodeValidatorRules:
    def test_catches_sync_dapr_client_in_async_with(self, temp_dir):
        f = temp_dir / "svc.py"
        f.write_text(
            """
from dapr.clients import DaprClient

async def save():
    async with DaprClient() as client:
        await client.save_state("statestore", "k", "v")
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([f])
        assert "DPY-001" in {x.code for x in v.findings}

    def test_allows_async_aio_dapr_client(self, temp_dir):
        f = temp_dir / "svc_ok.py"
        f.write_text(
            """
from dapr.aio.clients import DaprClient
from dapr.ext.workflow.aio import DaprWorkflowClient

wf_client = DaprWorkflowClient()

async def save():
    await wf_client.schedule_new_workflow(workflow="w", input={})
    async with DaprClient() as client:
        await client.save_state("statestore", "k", "v")
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert v.validate_paths([f])
        assert v.findings == []

    def test_catches_hallucinated_dapr_clients_aio_and_converse(self, temp_dir):
        f = temp_dir / "bad_async.py"
        f.write_text(
            """
from dapr.clients.aio import DaprClient

async def ask():
    async with DaprClient() as client:
        return await client.converse("llm", [])
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([f])
        codes = {x.code for x in v.findings}
        assert "DPY-002" in codes
        assert "DPY-003" in codes

    def test_catches_workflow_non_determinism_and_prefixed_job_route(self, temp_dir):
        f = temp_dir / "wf.py"
        f.write_text(
            """
from datetime import datetime
from fastapi import FastAPI
from dapr.ext.workflow import WorkflowRuntime

app = FastAPI()
wfr = WorkflowRuntime()

@app.post("/api/job/{name}")
async def bad_job(name: str):
    return {"ok": True}

@wfr.workflow(name="my_wf")
def my_wf(ctx, payload: dict):
    now = datetime.now()
    return {"now": str(now)}
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([f])
        codes = {x.code for x in v.findings}
        assert "DK8S-006" in codes
        assert "DWF-DET-001" in codes

    def test_catches_unregistered_subagent_tool(self, temp_dir):
        f = temp_dir / "agents.py"
        f.write_text(
            """
from dapr_agents import DurableAgent

specialist = DurableAgent(name="spec", role="Spec", instructions=["Help"])
coordinator = DurableAgent(name="coord", role="Lead", instructions=["Lead"], tools=[specialist])
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        v.validate_paths([f])
        assert "DAG-ORCH-006" in {x.code for x in v.findings}

    def test_version_pinned_dapr_117_allows_dapr_ext_workflow(self, temp_dir):
        legacy_dir = temp_dir / "pinned117"
        legacy_dir.mkdir()
        (legacy_dir / "pyproject.toml").write_text(
            '[project]\nname = "legacy-service"\ndependencies = ["dapr==1.17.3", "dapr-ext-workflow==1.17.3"]\n',
            encoding="utf-8",
        )
        v_ok = code_mod.DaprCodeValidator()
        assert v_ok.validate_paths([legacy_dir])
        assert "DPKG-001" not in {x.code for x in v_ok.findings}

        modern_dir = temp_dir / "modern119"
        modern_dir.mkdir()
        (modern_dir / "pyproject.toml").write_text(
            '[project]\nname = "modern"\ndependencies = ["dapr>=1.19.0", "dapr-ext-workflow>=1.17.0"]\n',
            encoding="utf-8",
        )
        v_bad = code_mod.DaprCodeValidator()
        assert not v_bad.validate_paths([modern_dir])
        assert "DPKG-001" in {x.code for x in v_bad.findings}

    def test_transitive_yield_from_and_unordered_set_in_workflow(self, temp_dir):
        wf_file = temp_dir / "complex_wf.py"
        wf_file.write_text(
            """
import uuid
from dapr.ext.workflow import WorkflowRuntime

wfr = WorkflowRuntime()

def _sub_steps(ctx):
    bad_id = uuid.uuid4()
    yield ctx.call_activity("step_a", input=str(bad_id))

@wfr.workflow(name="parent_wf")
def parent_wf(ctx, payload: dict):
    yield from _sub_steps(ctx)
    for item in {"alpha", "beta", "gamma"}:
        yield ctx.call_activity("process_item", input=item)
    return {"done": True}
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([wf_file])
        codes = {x.code for x in v.findings}
        assert "DWF-DET-001" in codes
        assert "DWF-DET-005" in codes

    def test_decorator_free_generator_and_cross_file_yield_from(self, temp_dir):
        pkg = temp_dir / "flows"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "helper.py").write_text(
            """
import random

def enrich_subflow(ctx, order_id: str):
    score = random.random()
    res = yield ctx.call_activity("enrich", input={"order_id": order_id, "score": score})
    return res
""",
            encoding="utf-8",
        )
        (pkg / "main_flow.py").write_text(
            """
from datetime import timedelta
from flows.helper import enrich_subflow

def order_orchestrator(ctx, payload: dict):
    approval = yield ctx.wait_for_external_event("approved")
    enriched = yield from enrich_subflow(ctx, payload["id"])
    while True:
        yield ctx.create_timer(timedelta(minutes=5))
    return {"approval": approval, "enriched": enriched}
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([pkg])
        codes = {x.code for x in v.findings}
        assert {"DWF-DET-001", "DWF-DET-006", "DWF-DET-007"} <= codes

    def test_dapr_agents_hooks_config_and_tool_docstring(self, temp_dir):
        f = temp_dir / "bad_agents.py"
        f.write_text(
            """
import uuid
from dapr_agents import DurableAgent, tool
from dapr_agents.hooks import Hooks, RequireApproval

@tool
def missing_doc(x: str) -> str:
    return x

def bad_before_tool(ctx):
    return uuid.uuid4()

def bad_before_llm(ctx):
    return RequireApproval(reason="wrong hook")

hooks = Hooks(before_tool_call=[bad_before_tool], before_llm_call=[bad_before_llm])
agent = DurableAgent(name="a", role="R", instructions=["x"], approval=True, hooks=hooks, tools=[missing_doc])
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([f])
        codes = {x.code for x in v.findings}
        assert {"DAG-HOOK-001", "DAG-HOOK-002", "DAG-CFG-001", "DAG-TOOL-002"} <= codes

    def test_dotnet_scoped_workflow_di_and_state_exists(self, temp_dir):
        cs = temp_dir / "OrderWorkflow.cs"
        cs.write_text(
            """
using Dapr.Workflow;

public sealed class StampActivity : WorkflowActivity<string, string>
{
    public override Task<string> RunAsync(WorkflowActivityContext context, string input) =>
        Task.FromResult(DateTime.UtcNow.ToString());
}

public sealed class OrderWorkflow(HttpClient http) : Workflow<string, string>
{
    public override async Task<string> RunAsync(WorkflowContext context, string input)
    {
        await Task.Delay(100);
        return input;
    }
}

public static class Api
{
    public static async Task GetStatus(DaprWorkflowClient client, WorkflowRuntimeOptions opts)
    {
        opts.MaxConcurrentActivities = 20;
        var state = await client.GetWorkflowStateAsync("abc");
        if (state is null) return;
    }
}
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert not v.validate_paths([cs])
        codes = {x.code for x in v.findings}
        assert {"DWF-CS-001", "DWF-CS-002", "DWF-MGT-001", "DWF-DET-002"} <= codes
        assert "DWF-DET-001" not in codes

    def test_call_agent_missing_app_id_and_roundrobin_enum(self, temp_dir):
        bad_py = temp_dir / "bad_wf_agent.py"
        bad_py.write_text(
            """
from dapr_agents import Agent, OrchestrationMode
from dapr_agents.workflow.utils.core import call_agent

mode = OrchestrationMode.ROUND_ROBIN

def orchestrate(ctx, prompt: str):
    res = yield call_agent(ctx, "Researcher", input={"task": prompt})
    return res
""",
            encoding="utf-8",
        )
        v_bad = code_mod.DaprCodeValidator()
        assert not v_bad.validate_paths([bad_py])
        bad_codes = [x.code for x in v_bad.findings]
        assert "DAG-WF-001" in bad_codes
        assert bad_codes.count("DAG-001") == 2

        good_py = temp_dir / "good_wf_agent.py"
        good_py.write_text(
            """
from strands import Agent
from dapr_agents import OrchestrationMode
from dapr_agents.workflow.utils.core import call_agent

mode = OrchestrationMode.ROUNDROBIN
strands_agent = Agent()

def orchestrate(ctx, prompt: str):
    res = yield call_agent(ctx, "Researcher", input={"task": prompt}, app_id="researcher-svc")
    return res
""",
            encoding="utf-8",
        )
        v_good = code_mod.DaprCodeValidator()
        assert v_good.validate_paths([good_py])
        assert v_good.findings == []

    def test_dotnet_binarystore_payloads_prefer_reference(self, temp_dir):
        bad_cs = temp_dir / "StartupBad.cs"
        bad_cs.write_text(
            'builder.Services.AddDaprWorkflow(o => {}).WithBinaryStorePayloads("blobstore");\n',
            encoding="utf-8",
        )
        v_bad = code_mod.DaprCodeValidator()
        v_bad.validate_paths([bad_cs])
        assert "DWF-CS-003" in {x.code for x in v_bad.findings}

        good_cs = temp_dir / "StartupGood.cs"
        good_cs.write_text(
            """
builder.Services.AddDaprWorkflow(o => {})
    .WithBinaryStorePayloads("blobstore", opts => {
        opts.WritePreference = PayloadWritePreference.PreferReference;
    });
""",
            encoding="utf-8",
        )
        v_good = code_mod.DaprCodeValidator()
        assert v_good.validate_paths([good_cs])
        assert v_good.findings == []

    def test_go_and_java_activity_scoping_and_package_json_durabletask(self, temp_dir):
        # Go file with BOTH Activity (calling time.Now/uuid.New -> allowed) and Workflow (clean -> allowed)
        go_clean = temp_dir / "order_wf.go"
        go_clean.write_text(
            """package main
import (
    "time"
    "github.com/google/uuid"
    "github.com/dapr/go-sdk/workflow"
)
func StampActivity(ctx workflow.ActivityContext) (string, error) {
    return time.Now().String() + uuid.New().String(), nil
}
func OrderWorkflow(ctx *workflow.WorkflowContext) (any, error) {
    var out string
    err := ctx.CallActivity(StampActivity).Await(&out)
    return out, err
}
""",
            encoding="utf-8",
        )
        v_go = code_mod.DaprCodeValidator()
        assert v_go.validate_paths([go_clean]) and v_go.findings == []

        # package.json combining @dapr/dapr 3.19.0 + retired @dapr/durabletask-js -> DPKG-001 CRITICAL
        pkg_json = temp_dir / "package.json"
        pkg_json.write_text(
            '{"dependencies": {"@dapr/dapr": "^3.19.0", "@dapr/durabletask-js": "^0.2.0"}}\n',
            encoding="utf-8",
        )
        v_pkg = code_mod.DaprCodeValidator()
        assert not v_pkg.validate_paths([pkg_json])
        assert "DPKG-001" in {f.code for f in v_pkg.findings}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook smoke test")
class TestPostEditGuardrailHook:
    def test_hook_emits_additional_context_on_bad_dapr_yaml(self, temp_dir):
        bad_yaml = temp_dir / "statestore.yaml"
        bad_yaml.write_text(
            """
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
spec:
  type: state.redis
  version: v1
  scopes:
    - orders-api
""",
            encoding="utf-8",
        )
        stdin_payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(bad_yaml)}})
        proc = subprocess.run(
            ["node", str(HOOK_SCRIPT_PATH)],
            input=stdin_payload,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "DCRD-001" in out["hookSpecificOutput"]["additionalContext"]

    def test_hook_is_silent_on_clean_non_dapr_file(self, temp_dir):
        readme = temp_dir / "notes.md"
        readme.write_text("# Hello world\n", encoding="utf-8")
        stdin_payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(readme)}})
        proc = subprocess.run(
            ["node", str(HOOK_SCRIPT_PATH)],
            input=stdin_payload,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        assert proc.stdout.strip() == ""
