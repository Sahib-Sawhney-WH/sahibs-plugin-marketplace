"""
End-to-End Tests for Multi-Cloud Solution Planner & Dapr 1.19+ Upgrade Readiness Scanner
========================================================================================
"""

import importlib.util
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PLANNER_SCRIPT = PLUGIN_ROOT / "skills" / "dapr-solution-planner" / "scripts" / "plan_dapr_solution.py"
UPGRADE_SCRIPT = PLUGIN_ROOT / "scripts" / "check_upgrade_readiness.py"
VALIDATE_SCRIPT = PLUGIN_ROOT / "skills" / "dapr-review-and-validate" / "scripts" / "validate_dapr.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


planner_mod = _load_module("plan_dapr_solution", PLANNER_SCRIPT)
upgrade_mod = _load_module("check_upgrade_readiness", UPGRADE_SCRIPT)
validate_mod = _load_module("validate_dapr_for_planner", VALIDATE_SCRIPT)


class TestMultiCloudSolutionPlanner:
    @pytest.mark.parametrize("cloud", planner_mod.VALID_CLOUDS)
    def test_all_clouds_emit_valid_starter_manifests(self, temp_dir, cloud):
        plan = planner_mod.build_solution_plan(
            cloud=cloud,
            workloads=["api", "pubsub", "workflow", "agents", "rag", "blobs", "webhooks"],
            portable=(cloud == "multi-cloud"),
        )
        out_dir = temp_dir / cloud
        written = planner_mod.emit_starter_manifests(plan, out_dir, app_id="order-agent", namespace="prod")
        assert len(written) >= 4

        mode = "aca" if cloud == "azure-aca" else ("local" if cloud in {"local", "aws-ecs", "gcp-cloud-run"} else "k8s")
        validator = validate_mod.DaprProjectValidator(mode=mode)
        assert validator.validate_paths([out_dir]), f"{cloud} failed validation: {validator.findings}"
        if cloud in {"aws-ecs", "gcp-cloud-run"}:
            for mf in out_dir.glob("*.yaml"):
                assert "namespace:" not in mf.read_text(encoding="utf-8")

    def test_portable_flag_selects_cloud_neutral_cncf_backends(self):
        plan = planner_mod.build_solution_plan(
            cloud="aws-eks",
            workloads=["api", "pubsub", "workflow"],
            portable=True,
        )
        comp_types = {c.logical_name: c.dapr_type for c in plan.components}
        assert comp_types["statestore"] == "state.postgresql"
        assert comp_types["pubsub"] == "pubsub.kafka"

    def test_gcp_cloud_run_stateful_scale_to_zero_guardrails(self):
        plan = planner_mod.build_solution_plan(
            cloud="gcp-cloud-run",
            workloads=["workflow", "agents"],
            scale_to_zero=True,
        )
        joined = "\n".join(plan.guardrails)
        assert "Scale-to-zero conflicts" in joined
        assert "Cloud Run Services throttle CPU" in joined
        assert "state.gcp.firestore" in joined


class TestDaprUpgradeReadinessScanner:
    def test_detects_python_java_js_dotnet_and_k8s_breaking_changes(self, temp_dir):
        (temp_dir / "requirements.txt").write_text(
            "dapr==1.17.3\ndapr-ext-workflow==1.17.3\nflask-dapr==1.17.0\n",
            encoding="utf-8",
        )
        (temp_dir / "worker.py").write_text(
            "client.schedule_new_workflow(wf, reuse_id_policy='Ignore')\n",
            encoding="utf-8",
        )
        (temp_dir / "pom.xml").write_text(
            "<artifactId>dapr-spring-boot-4-starter</artifactId>\n",
            encoding="utf-8",
        )
        (temp_dir / "package.json").write_text(
            '{"dependencies": {"@dapr/durabletask-js": "^0.2.0"}}\n',
            encoding="utf-8",
        )
        (temp_dir / "App.csproj").write_text(
            '<Project><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup>'
            '<ItemGroup><PackageReference Include="Dapr.Workflow" Version="1.17.0" /></ItemGroup></Project>\n',
            encoding="utf-8",
        )
        (temp_dir / "k8s.yaml").write_text(
            "env: DAPR_GRPC_ENDPOINT=https://dapr.internal:443\n"
            "sched: CRON_TZ=UTC @every 10m\n"
            "image: daprio/daprd:1.17.3\n",
            encoding="utf-8",
        )

        scanner = upgrade_mod.DaprUpgradeScanner()
        findings = scanner.scan_paths([temp_dir])
        codes = {f.code for f in findings}
        assert {
            "UPG-PY-001",
            "UPG-PY-002",
            "UPG-JAVA-001",
            "UPG-JS-001",
            "UPG-NET-001",
            "UPG-NET-002",
            "UPG-CFG-001",
            "UPG-JOBS-001",
            "UPG-K8S-001",
        } <= codes

    def test_clean_dapr_119_repo_has_zero_action_required(self, temp_dir):
        (temp_dir / "pyproject.toml").write_text(
            '[project]\ndependencies = ["dapr[workflow,fastapi]>=1.19.1", "dapr-agents>=1.1.0"]\n',
            encoding="utf-8",
        )
        (temp_dir / "App.csproj").write_text(
            '<Project><PropertyGroup><TargetFramework>net10.0</TargetFramework></PropertyGroup>'
            '<ItemGroup><PackageReference Include="Dapr.Workflow" Version="1.19.1" /></ItemGroup></Project>\n',
            encoding="utf-8",
        )
        scanner = upgrade_mod.DaprUpgradeScanner()
        findings = scanner.scan_paths([temp_dir])
        assert [f for f in findings if f.severity == "ACTION_REQUIRED"] == []
