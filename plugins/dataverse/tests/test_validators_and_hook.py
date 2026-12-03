"""
End-to-End Tests for `validate_dataverse_code.py`, `validate_dataverse_xml.py` & `post-edit-guardrail.mjs`
=========================================================================================================
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CODE_VALIDATOR_PATH = PLUGIN_ROOT / "skills" / "dataverse-review-and-validate" / "scripts" / "validate_dataverse_code.py"
XML_VALIDATOR_PATH = PLUGIN_ROOT / "skills" / "dataverse-review-and-validate" / "scripts" / "validate_dataverse_xml.py"
HOOK_SCRIPT_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


code_mod = _load_mod("validate_dataverse_code", CODE_VALIDATOR_PATH)
xml_mod = _load_mod("validate_dataverse_xml", XML_VALIDATOR_PATH)


class TestDataverseCodeValidator:
    def test_catches_bad_entra_scope_and_odata_bind(self, temp_dir):
        f = temp_dir / "client.ts"
        f.write_text(
            """
const scope = "https://contoso.crm.dynamics.com/api/data/v9.2/.default";
const url = "/api/data/v9.2/opportunity";
const body = { "_parentaccountid_value@odata.bind": "/accounts(11111111-1111-1111-1111-111111111111)" };
""",
            encoding="utf-8",
        )
        v = code_mod.DataverseCodeValidator()
        assert not v.validate_paths([f])
        codes = {x.code for x in v.findings}
        assert "DDV-AUTH-001" in codes
        assert "DDV-ODATA-001" in codes
        assert "DDV-ODATA-003" in codes

    def test_version_aware_python_sdk_v1_vs_v0(self, temp_dir):
        v0_dir = temp_dir / "v0_app"
        v0_dir.mkdir()
        (v0_dir / "requirements.txt").write_text("PowerPlatform-Dataverse-Client==0.1.0b1\n", encoding="utf-8")
        (v0_dir / "legacy.py").write_text(
            "from PowerPlatform.Dataverse.client import DataverseClient\ndef f(dv_client):\n    return dv_client.list_tables()\n",
            encoding="utf-8",
        )
        v_ok = code_mod.DataverseCodeValidator()
        assert v_ok.validate_paths([v0_dir])
        assert v_ok.findings == []

        v1_dir = temp_dir / "v1_app"
        v1_dir.mkdir()
        (v1_dir / "pyproject.toml").write_text(
            '[project]\ndependencies = ["PowerPlatform-Dataverse-Client>=1.0.0"]\n',
            encoding="utf-8",
        )
        (v1_dir / "broken.py").write_text(
            "from PowerPlatform.Dataverse import DataverseClient\ndef f(dv_client):\n    return dv_client.list_tables()\n",
            encoding="utf-8",
        )
        v_bad = code_mod.DataverseCodeValidator()
        assert not v_bad.validate_paths([v1_dir])
        assert "DDV-PY-001" in {x.code for x in v_bad.findings}

    def test_catches_stateful_csharp_iplugin_and_missing_depth(self, temp_dir):
        cs = temp_dir / "OrderPlugin.cs"
        cs.write_text(
            """
using System.Net.Http;
using Microsoft.Xrm.Sdk;
using Microsoft.Xrm.Sdk.Query;

public class OrderPlugin : IPlugin
{
    private string _currentCustomerId;
    public void Execute(IServiceProvider serviceProvider)
    {
        var http = new HttpClient();
        var cols = new ColumnSet(true);
        IOrganizationService orgService = null;
        orgService.Update(new Entity("salesorder"));
    }
}
""",
            encoding="utf-8",
        )
        v = code_mod.DataverseCodeValidator()
        assert not v.validate_paths([cs])
        codes = {x.code for x in v.findings}
        assert "DDV-PLG-001" in codes
        assert "DDV-PLG-002" in codes
        assert "DDV-PLG-003" in codes
        assert "DDV-ODATA-002" in codes

    def test_catches_pac_plugin_init_pluginbase_subclass(self, temp_dir):
        cs = temp_dir / "AccountSyncPlugin.cs"
        cs.write_text(
            """
using System.Net.Http;
using Microsoft.Xrm.Sdk;

public class AccountSyncPlugin : PluginBase
{
    private int _executionCounter = 0;
    public AccountSyncPlugin() : base(typeof(AccountSyncPlugin)) {}
    protected override void ExecuteDataversePlugin(ILocalPluginContext localPluginContext)
    {
        var client = new HttpClient();
        localPluginContext.PluginUserService.Update(new Entity("account"));
    }
}
""",
            encoding="utf-8",
        )
        v = code_mod.DataverseCodeValidator()
        assert not v.validate_paths([cs])
        codes = {x.code for x in v.findings}
        assert {"DDV-PLG-001", "DDV-PLG-002", "DDV-PLG-003"} <= codes

    def test_catches_xrm_page_and_sync_xhr(self, temp_dir):
        js = temp_dir / "account_form.js"
        js.write_text(
            """
function onLoad() {
  var v = Xrm.Page.getAttribute("name").getValue();
  var req = new XMLHttpRequest();
  req.open("GET", "/api/data/v9.2/accounts", false);
}
""",
            encoding="utf-8",
        )
        v = code_mod.DataverseCodeValidator()
        assert not v.validate_paths([js])
        assert sum(1 for x in v.findings if x.code == "DDV-JS-001") == 2


class TestDataverseXmlValidator:
    def test_solution_prefix_secret_envvar_and_virtual_pcf(self, temp_dir):
        sol = temp_dir / "Solution.xml"
        sol.write_text(
            """<ImportExportXml><SolutionManifest><UniqueName>Demo</UniqueName><Version>1.0.0.0</Version><Publisher><CustomizationPrefix>new</CustomizationPrefix></Publisher></SolutionManifest></ImportExportXml>""",
            encoding="utf-8",
        )
        settings = temp_dir / "prod.deploymentsettings.json"
        settings.write_text(
            json.dumps(
                {
                    "EnvironmentVariables": [{"SchemaName": "contoso_ClientSecret", "Value": "SuperSecretProd123!"}],
                    "ConnectionReferences": [{"LogicalName": "contoso_dv_conn", "ConnectionId": ""}],
                }
            ),
            encoding="utf-8",
        )
        pcf = temp_dir / "ControlManifest.Input.xml"
        pcf.write_text(
            """<manifest><control namespace="Contoso" constructor="Badge" version="1.0.0" control-type="virtual"><property name="p" of-type="SingleLine.Text" usage="bound"/><resources><code path="index.ts" order="1"/></resources></control></manifest>""",
            encoding="utf-8",
        )
        v = xml_mod.DataverseArtifactValidator()
        assert not v.validate_paths([temp_dir])
        codes = {x.code for x in v.findings}
        assert "DSOL-002" in codes
        assert "DSOL-003" in codes
        assert "DSOL-004" in codes
        assert "DPCF-002" in codes


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook smoke test")
class TestDataversePostEditGuardrailHook:
    def test_hook_flags_stateful_iplugin_cs_edit(self, temp_dir):
        bad_cs = temp_dir / "BrokenPlugin.cs"
        bad_cs.write_text(
            """
using Microsoft.Xrm.Sdk;
public class BrokenPlugin : IPlugin {
    private int _counter = 0;
    public void Execute(IServiceProvider sp) {}
}
""",
            encoding="utf-8",
        )
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(bad_cs)}})
        proc = subprocess.run(
            ["node", str(HOOK_SCRIPT_PATH)],
            input=payload,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "DDV-PLG-001" in out["hookSpecificOutput"]["additionalContext"]

    def test_hook_is_silent_on_unrelated_markdown(self, temp_dir):
        md = temp_dir / "README.md"
        md.write_text("# Hello\n", encoding="utf-8")
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(md)}})
        proc = subprocess.run(
            ["node", str(HOOK_SCRIPT_PATH)],
            input=payload,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        assert proc.stdout.strip() == ""
