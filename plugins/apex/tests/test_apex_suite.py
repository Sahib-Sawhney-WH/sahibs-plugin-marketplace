"""
End-to-End Tests for Apex CLI Tools & Lifecycle Hooks (`v1.0.0`)
================================================================
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
LEAN_PATH = PLUGIN_ROOT / "skills" / "apex-lean-and-unslop" / "scripts" / "lean_diff_check.py"
EVIDENCE_PATH = PLUGIN_ROOT / "skills" / "apex-verify-and-prove" / "scripts" / "verify_evidence.py"
PLAN_PATH = PLUGIN_ROOT / "skills" / "apex-spec-and-plan" / "scripts" / "validate_plan.py"
MODELS_PATH = PLUGIN_ROOT / "scripts" / "configure_models.py"
SESSION_HOOK = PLUGIN_ROOT / "hooks" / "session-bootstrap.mjs"
POST_EDIT_HOOK = PLUGIN_ROOT / "hooks" / "post-edit-lean-guard.mjs"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


lean_mod = _load_mod("lean_diff_check", LEAN_PATH)
evd_mod = _load_mod("verify_evidence", EVIDENCE_PATH)
plan_mod = _load_mod("validate_plan", PLAN_PATH)
models_mod = _load_mod("configure_models", MODELS_PATH)


class TestLeanDiffScanner:
    def test_clean_code_has_zero_findings(self, temp_dir):
        f = temp_dir / "clean.py"
        f.write_text(
            "def clamp(val: int, lo: int, hi: int) -> int:\n    return max(lo, min(hi, val))\n",
            encoding="utf-8",
        )
        s = lean_mod.LeanDiffScanner()
        assert s.scan_paths([f]) is True
        assert s.findings == []

    def test_catches_narration_truncation_swallowed_errors_and_debug_traps(self, temp_dir):
        py = temp_dir / "bad.py"
        py.write_text(
            """
# Step 1: check user input
def handler():
    breakpoint()
    try:
        # ... existing code ...
        return 1
    except Exception:
        pass
""",
            encoding="utf-8",
        )
        ts = temp_dir / "bad.ts"
        ts.write_text(
            """
export async function save() {
  debugger;
  try { await fetch("/save"); } catch (e) {}
}
""",
            encoding="utf-8",
        )
        s = lean_mod.LeanDiffScanner()
        assert s.scan_paths([py, ts]) is False
        codes = {x.code for x in s.findings}
        assert {"SLOP-001", "SLOP-002", "SLOP-003", "SLOP-004"}.issubset(codes)

    def test_flags_oversized_python_functions(self, temp_dir):
        big = temp_dir / "big.py"
        body = "\n".join(f"    x_{i} = {i}" for i in range(25))
        big.write_text(f"def giant():\n{body}\n    return x_0\n", encoding="utf-8")
        s = lean_mod.LeanDiffScanner(max_func_lines=20)
        s.scan_paths([big])
        assert "SLOP-005" in {x.code for x in s.findings}


class TestVerifyEvidence:
    def test_detects_vacuous_zero_test_runs(self):
        assert evd_mod.inspect_output_for_vacuous_pass(0, "=== collected 0 items ===") is not None
        assert evd_mod.inspect_output_for_vacuous_pass(0, "No tests found, exiting 0") is not None
        assert evd_mod.inspect_output_for_vacuous_pass(0, "=== 28 passed in 0.31s ===") is None

    def test_executes_real_command_and_captures_proof(self):
        proof = evd_mod.run_proof_command(f'"{sys.executable}" -c "print(\'12 passed\')"')
        assert proof.passed is True
        assert proof.exit_code == 0
        assert "12 passed" in proof.output_excerpt


class TestPlanValidatorAndModelRouting:
    def test_valid_and_vague_plans(self):
        good = """# Cache Plan
### Task 1: Add LRU store
- Files: `src/cache.py`, `tests/test_cache.py`
- Verify: `pytest tests/test_cache.py -q`
"""
        assert plan_mod.validate_plan_text(good) == []

        bad = """# Vague Plan
### Task 1: Do caching
Update as needed and handle edge cases appropriately.
"""
        codes = {f.code for f in plan_mod.validate_plan_text(bad)}
        assert {"PLAN-002", "PLAN-003", "PLAN-004"}.issubset(codes)

    def test_configure_models_writes_all_presets_and_harness_rules(self, temp_dir):
        for preset in ("balanced", "max-rigor", "fast", "inherit"):
            out = models_mod.write_routing_config(temp_dir, preset, emit_harness_rules=True)
            data = json.loads(out.read_text(encoding="utf-8"))
            assert data["preset"] == preset
            assert {"scout", "builder", "judge"} == set(data["roles"].keys())
        assert (temp_dir / ".claude" / "apex-models.md").is_file()
        assert (temp_dir / ".cursor" / "rules" / "apex-models.mdc").is_file()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook tests")
class TestApexLifecycleHooks:
    def test_session_bootstrap_emits_triage_and_reads_models_json(self, temp_dir):
        models_mod.write_routing_config(temp_dir, "max-rigor", emit_harness_rules=False)
        proc = subprocess.run(
            ["node", str(SESSION_HOOK)],
            cwd=str(temp_dir),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        assert "TRIAGE FIRST" in ctx
        assert 'preset="max-rigor"' in ctx

    def test_post_edit_hook_catches_swallowed_exception_and_stays_silent_on_clean_code(self, temp_dir):
        bad_py = temp_dir / "worker.py"
        bad_py.write_text(
            "def run():\n    try:\n        work()\n    except Exception:\n        pass\n",
            encoding="utf-8",
        )
        proc_bad = subprocess.run(
            ["node", str(POST_EDIT_HOOK)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(bad_py)}}),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert proc_bad.returncode == 0
        out_bad = json.loads(proc_bad.stdout)
        assert "SLOP-003" in out_bad["hookSpecificOutput"]["additionalContext"]

        clean_py = temp_dir / "ok.py"
        clean_py.write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
        proc_ok = subprocess.run(
            ["node", str(POST_EDIT_HOOK)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(clean_py)}}),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert proc_ok.returncode == 0
        assert proc_ok.stdout.strip() == ""
