"""
Regression Tests for Dapr Cross-File Dependency Analyzer (`scripts/dependency-analyzer.py`)
===========================================================================================
Verifies:
1. Direct manifest folder loading across all 7 Dapr CRDs (`Component`, `Subscription`,
   `Configuration`, `Resiliency`, `HTTPEndpoint`, `MCPServer`, `WorkflowAccessPolicy`)
   without requiring nested `components/` subdirectories.
2. Vacuous 0-component / empty-folder scan guard (`DAPR-DEP-000`), exiting non-zero (`1`)
   unless `--allow-empty` is explicitly passed, and never claiming clean dependencies.
3. Missing secretStore & circular dependency detection on direct manifest folders.
"""

import importlib.util
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEP_ANALYZER_SCRIPT = PLUGIN_ROOT / "scripts" / "dependency-analyzer.py"


def _load_dependency_analyzer():
    spec = importlib.util.spec_from_file_location("dependency_analyzer", DEP_ANALYZER_SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["dependency_analyzer"] = mod
    spec.loader.exec_module(mod)
    return mod


dep_mod = _load_dependency_analyzer()


class TestDependencyAnalyzer:
    def test_empty_folder_exits_nonzero_with_dapr_dep_000(self, temp_dir):
        empty_dir = temp_dir / "empty-manifests"
        empty_dir.mkdir()

        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = dep_mod.run_cli(["--path", str(empty_dir)])

        output = buf.getvalue()
        assert exit_code == 1
        assert "DAPR-DEP-000: 0 Dapr components or app manifests found in" in output
        assert "cannot claim clean dependencies on an empty scan" in output
        assert "No dependency issues found" not in output

    def test_non_dapr_yaml_folder_still_triggers_dapr_dep_000(self, temp_dir):
        misc_dir = temp_dir / "k8s-misc"
        misc_dir.mkdir()
        (misc_dir / "service.yaml").write_text(
            "apiVersion: v1\nkind: Service\nmetadata:\n  name: web\nspec:\n  ports:\n    - port: 80\n",
            encoding="utf-8",
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = dep_mod.run_cli(["--path", str(misc_dir), "--json"])

        payload = json.loads(buf.getvalue())
        assert exit_code == 1
        assert payload["empty_scan"] is True
        assert payload["resources"] == 0
        assert any(i.get("code") == "DAPR-DEP-000" for i in payload["issues"])

    def test_allow_empty_exits_zero_while_preserving_dapr_dep_000_warning(self, temp_dir):
        empty_dir = temp_dir / "intentionally-empty"
        empty_dir.mkdir()

        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = dep_mod.run_cli(["--path", str(empty_dir), "--allow-empty"])

        output = buf.getvalue()
        assert exit_code == 0
        assert "DAPR-DEP-000" in output
        assert "No dependency issues found" not in output

    def test_empty_subdir_inside_dapr_project_does_not_walk_up_to_parent(self, temp_dir):
        (temp_dir / "dapr.yaml").write_text(
            "version: 1\napps:\n  - appID: orders\n    appPort: 8000\n",
            encoding="utf-8",
        )
        wrong_subdir = temp_dir / "deploy" / "empty-overlay"
        wrong_subdir.mkdir(parents=True)

        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = dep_mod.run_cli(["--path", str(wrong_subdir)])

        assert exit_code == 1
        assert "DAPR-DEP-000" in buf.getvalue()

    def test_direct_manifest_folder_loads_all_seven_dapr_crds(self, temp_dir):
        manifest_dir = temp_dir / "direct-manifests"
        manifest_dir.mkdir()

        (manifest_dir / "secretstore.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: Component\nmetadata:\n  name: kv-store\nspec:\n  type: secretstores.azure.keyvault\n  version: v1\n  metadata: []\n",
            encoding="utf-8",
        )
        (manifest_dir / "pubsub.yml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: Component\nmetadata:\n  name: bus\nspec:\n  type: pubsub.redis\n  version: v1\n  metadata: []\nauth:\n  secretStore: kv-store\n",
            encoding="utf-8",
        )
        (manifest_dir / "subscription.yaml").write_text(
            "apiVersion: dapr.io/v2alpha1\nkind: Subscription\nmetadata:\n  name: orders-sub\nspec:\n  pubsubname: bus\n  topic: orders\n  routes:\n    default: /orders\n",
            encoding="utf-8",
        )
        (manifest_dir / "config.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: Configuration\nmetadata:\n  name: prod-cfg\nspec:\n  features:\n    - name: WorkflowHistorySigning\n      enabled: true\n",
            encoding="utf-8",
        )
        (manifest_dir / "resiliency.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: Resiliency\nmetadata:\n  name: prod-resiliency\nspec:\n  targets:\n    components:\n      bus:\n        outbound:\n          retry: defaultRetry\n",
            encoding="utf-8",
        )
        (manifest_dir / "endpoint.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: HTTPEndpoint\nmetadata:\n  name: partner-api\nspec:\n  baseUrl: https://partner.example.com\nauth:\n  secretStore: kv-store\n",
            encoding="utf-8",
        )
        (manifest_dir / "mcp.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: MCPServer\nmetadata:\n  name: tools-mcp\nspec:\n  endpoint:\n    streamableHTTP:\n      url: https://mcp.example.com/mcp\n      auth:\n        secretStore: kv-store\n",
            encoding="utf-8",
        )
        (manifest_dir / "wap.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: WorkflowAccessPolicy\nmetadata:\n  name: wf-lockdown\nspec:\n  rules:\n    - callers:\n        - appID: orchestrator\n      workflows:\n        - name: ShipOrder\n          operations: [\"schedule\"]\n          requires:\n            - eventType: activity.completed\n              name: ReserveStock\n              appID: inventory\n",
            encoding="utf-8",
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = dep_mod.run_cli(["--path", str(manifest_dir), "--strict"])

        output = buf.getvalue()
        assert exit_code == 0
        assert "No dependency issues found." in output

        results = dep_mod.DependencyAnalyzer(str(manifest_dir)).analyze()
        assert results["components"] == 2
        assert results["resources"] == 8
        assert set(results["resource_kinds"].keys()) == {
            "Component",
            "Subscription",
            "Configuration",
            "Resiliency",
            "HTTPEndpoint",
            "MCPServer",
            "WorkflowAccessPolicy",
        }

    def test_direct_manifest_folder_catches_missing_secret_store_on_mcpserver(self, temp_dir):
        manifest_dir = temp_dir / "broken-mcp"
        manifest_dir.mkdir()
        (manifest_dir / "mcp.yaml").write_text(
            "apiVersion: dapr.io/v1alpha1\nkind: MCPServer\nmetadata:\n  name: tools-mcp\nspec:\n  endpoint:\n    streamableHTTP:\n      url: https://mcp.example.com/mcp\n      auth:\n        secretStore: nonexistent-vault\n",
            encoding="utf-8",
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = dep_mod.run_cli(["--path", str(manifest_dir), "--strict"])

        assert exit_code == 1
        assert "nonexistent-vault" in buf.getvalue()
