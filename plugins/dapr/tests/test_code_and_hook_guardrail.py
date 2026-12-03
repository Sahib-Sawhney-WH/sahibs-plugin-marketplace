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
from dapr.clients.aio import DaprClient

async def save():
    async with DaprClient() as client:
        await client.save_state("statestore", "k", "v")
""",
            encoding="utf-8",
        )
        v = code_mod.DaprCodeValidator()
        assert v.validate_paths([f])
        assert v.findings == []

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
            '[project]\nname = "aria"\ndependencies = ["dapr==1.17.3", "dapr-ext-workflow==1.17.3"]\n',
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
