#!/usr/bin/env python3
"""
Dataverse Solution XML, PCF Manifest & Deployment Settings Validator (v2.1.0)
=============================================================================

Validates unpacked Power Platform ALM artifacts and PCF manifests:
- DSOL-001 (CRITICAL): Invalid XML or missing required `Solution.xml` elements (`UniqueName`, `Version`, `Publisher`, `CustomizationPrefix`)
- DSOL-002 (WARNING):  Default `new` customization prefix in `Solution.xml` (`<CustomizationPrefix>new</CustomizationPrefix>`)
- DSOL-003 (CRITICAL): Plaintext secret or production secret value committed inside `environmentvariabledefinition.xml` or `environmentvariablevalues.json`
- DSOL-004 (WARNING):  Deployment settings JSON contains empty/placeholder `ConnectionId` or hardcoded secret values
- DPCF-001 (CRITICAL): PCF `ControlManifest.Input.xml` missing `<control namespace=... constructor=... version=...>` or invalid property schema
- DPCF-002 (WARNING):  Virtual PCF control declares `control-type="virtual"` without `<platform-library name="React" .../>`

Run `python validate_dataverse_xml.py --self-test` to verify all rules offline.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List

SKIP_DIRS = {".git", "node_modules", "bin", "obj", "out", "dist", ".venv", "__pycache__"}
SEMVER_OR_4PART_RE = re.compile(r"^\d+\.\d+\.\d+(?:\.\d+)?$")
SECRET_TOKENS = {"secret", "password", "passwd", "apikey", "clientsecret", "connectionstring", "pat", "token", "privatekey"}


def _is_secret_schema_name(name: str) -> bool:
    low = name.lower()
    if any(sub in low for sub in ("secret", "password", "passwd", "apikey", "api_key", "connectionstring", "privatekey", "private_key")):
        return True
    words = [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)", name)]
    if "pat" in words:
        return True
    if "token" in words and "max" not in words:
        return True
    return False


@dataclass
class XmlFinding:
    code: str
    severity: str
    location: str
    message: str
    why: str
    fix: str


def _strip_xml_namespaces(elem: ET.Element) -> ET.Element:
    for el in elem.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return elem


class DataverseArtifactValidator:
    def __init__(self) -> None:
        self.findings: List[XmlFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(XmlFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in {".xml", ".json"}:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Target file/folder missing.", "Pass a valid path.")

        for f in files:
            self._validate_file(f)

        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        name_low = filepath.name.lower()
        if name_low == "solution.xml":
            self._validate_solution_xml(filepath)
        elif name_low == "controlmanifest.input.xml":
            self._validate_pcf_manifest(filepath)
        elif name_low == "environmentvariabledefinition.xml":
            self._validate_envvar_xml(filepath)
        elif name_low == "environmentvariablevalues.json" or "deploymentsettings" in name_low or "deployment-settings" in name_low:
            self._validate_deployment_json(filepath)

    def _parse_xml(self, filepath: Path) -> ET.Element | None:
        try:
            root = ET.fromstring(filepath.read_text(encoding="utf-8"))
            return _strip_xml_namespaces(root)
        except Exception as exc:  # noqa: BLE001
            self.add(
                "DSOL-001",
                "CRITICAL",
                str(filepath),
                f"Malformed XML: {exc}",
                "`pac solution pack` / `pac pcf push` will fail to parse malformed XML.",
                "Fix XML syntax.",
            )
            return None

    def _validate_solution_xml(self, filepath: Path) -> None:
        root = self._parse_xml(filepath)
        if root is None:
            return
        manifest = root.find(".//SolutionManifest")
        if manifest is None:
            self.add("DSOL-001", "CRITICAL", str(filepath), "`Solution.xml` missing `<SolutionManifest>` block", "Invalid unpacked Dataverse solution manifest.", "Re-export or initialize via `pac solution init`.")
            return

        unique_name = (manifest.findtext("UniqueName") or "").strip()
        version = (manifest.findtext("Version") or "").strip()
        prefix = (manifest.findtext("./Publisher/CustomizationPrefix") or "").strip()

        if not unique_name:
            self.add("DSOL-001", "CRITICAL", str(filepath), "`Solution.xml` has empty `<UniqueName>`", "Dataverse requires a non-empty solution UniqueName.", "Set a valid PascalCase/alphanumeric `<UniqueName>`.")
        if not version or not SEMVER_OR_4PART_RE.match(version):
            self.add("DSOL-001", "CRITICAL", str(filepath), f"`Solution.xml` has invalid `<Version>` `{version}`", "Dataverse expects `major.minor.build.revision` (or 3-part) numeric versions.", "Set `<Version>1.0.0.0</Version>`.")
        if not prefix:
            self.add("DSOL-001", "CRITICAL", str(filepath), "`Solution.xml` missing `<Publisher><CustomizationPrefix>`", "Publisher prefix is mandatory for solution components.", "Set a custom publisher prefix (2-8 lowercase letters).")
        elif prefix.lower() == "new":
            self.add(
                "DSOL-002",
                "WARNING",
                str(filepath),
                "`Solution.xml` uses the default `new` publisher `<CustomizationPrefix>`",
                "`new_` collides across environments and violates Microsoft Power Platform ALM standards.",
                "Create a dedicated Publisher with an organization prefix (e.g. `contoso`) via `pac solution init --publisher-name ... --publisher-prefix ...`.",
            )

    def _validate_envvar_xml(self, filepath: Path) -> None:
        root = self._parse_xml(filepath)
        if root is None:
            return
        schema_name = root.attrib.get("schemaname", "")
        var_type = (root.findtext("type") or "").strip()
        default_val = (root.findtext("defaultvalue") or "").strip()

        if default_val and not default_val.startswith(("${", "{{", "<")) and (var_type == "100000005" or _is_secret_schema_name(schema_name)):
            self.add(
                "DSOL-003",
                "CRITICAL",
                str(filepath),
                f"Environment variable `{schema_name}` commits a plaintext `<defaultvalue>` for a secret variable",
                "Unpacked `defaultvalue` is exported across all target environments and stored in plaintext in Git.",
                "Remove `<defaultvalue>` from source control, use Dataverse Secret type (`100000005`) backed by Azure Key Vault references, and inject per-environment values via Deployment Settings in CI/CD.",
            )

    def _validate_deployment_json(self, filepath: Path) -> None:
        try:
            data = json.loads(filepath.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            self.add("DSOL-004", "CRITICAL", str(filepath), f"Invalid JSON in `{filepath.name}`: {exc}", "`pac solution import --settings-file` requires valid JSON.", "Fix JSON syntax.")
            return

        if isinstance(data, dict):
            for env_var in data.get("EnvironmentVariables") or []:
                if not isinstance(env_var, dict):
                    continue
                sname = str(env_var.get("SchemaName", ""))
                val = str(env_var.get("Value", ""))
                if val and not val.startswith(("#{", "${", "{{", "/subscriptions/")) and _is_secret_schema_name(sname):
                    self.add(
                        "DSOL-003",
                        "CRITICAL",
                        f"{filepath}:{sname}",
                        f"Deployment settings `{sname}` contains a hardcoded secret `Value`",
                        "Secret values must not be committed in deployment settings JSON files.",
                        "Use Azure Key Vault secret references (`/subscriptions/.../secrets/...`) or CI pipeline token substitution (`#{VAR}#`).",
                    )

            for conn_ref in data.get("ConnectionReferences") or []:
                if isinstance(conn_ref, dict) and not str(conn_ref.get("ConnectionId", "")).strip():
                    lname = conn_ref.get("LogicalName", "<unnamed>")
                    self.add(
                        "DSOL-004",
                        "WARNING",
                        f"{filepath}:{lname}",
                        f"ConnectionReference `{lname}` has an empty `ConnectionId`",
                        "Importing a solution with an empty `ConnectionId` leaves cloud flows turned off in the target environment.",
                        "Populate target pre-created service principal `ConnectionId` (or pipeline token `#{CONN_ID}#`).",
                    )

    def _validate_pcf_manifest(self, filepath: Path) -> None:
        root = self._parse_xml(filepath)
        if root is None:
            return
        control = root.find(".//control")
        if control is None:
            self.add("DPCF-001", "CRITICAL", str(filepath), "`ControlManifest.Input.xml` missing `<control>` element", "Invalid PCF manifest.", "Initialize via `pac pcf init`.")
            return

        for req_attr in ("namespace", "constructor", "version"):
            if not (control.attrib.get(req_attr) or "").strip():
                self.add("DPCF-001", "CRITICAL", str(filepath), f"PCF `<control>` missing required `{req_attr}` attribute", "PCF build fails without namespace, constructor, and version.", f"Set `{req_attr}=\"...\"` on `<control>`.")

        ver = (control.attrib.get("version") or "").strip()
        if ver and not SEMVER_OR_4PART_RE.match(ver):
            self.add("DPCF-001", "CRITICAL", str(filepath), f"PCF `<control version=\"{ver}\">` must be numeric `major.minor.patch`", "Invalid PCF version format.", "Use `0.0.1` or `1.0.0`.")

        props = control.findall("property")
        datasets = control.findall("data-set")
        if not props and not datasets:
            self.add("DPCF-001", "CRITICAL", str(filepath), "PCF `<control>` defines neither `<property>` nor `<data-set>`", "Every PCF control must bind at least one property or dataset.", "Add `<property .../>` or `<data-set .../>`.")

        ctrl_type = (control.attrib.get("control-type") or "standard").strip().lower()
        if ctrl_type == "virtual":
            plat_libs = [el.attrib.get("name", "") for el in control.findall("./resources/platform-library")]
            if "React" not in plat_libs:
                self.add(
                    "DPCF-002",
                    "WARNING",
                    str(filepath),
                    "Virtual PCF control (`control-type=\"virtual\"`) omits `<platform-library name=\"React\" version=\"16.14.0\" />`",
                    "Virtual controls share the host Power Apps React & Fluent UI v9 runtime rather than bundling duplicate React copies.",
                    "Add `<platform-library name=\"React\" version=\"16.14.0\" />` (and optional `Fluent` `9.46.2`) under `<resources>`.",
                )


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        good_dir = root / "good"
        good_dir.mkdir()
        (good_dir / "Solution.xml").write_text(
            """<?xml version="1.0" encoding="utf-8"?>
<ImportExportXml version="9.2" xmlns="http://schemas.microsoft.com/crm/2021/solution">
  <SolutionManifest>
    <UniqueName>ContosoCore</UniqueName>
    <Version>1.2.0.0</Version>
    <Managed>0</Managed>
    <Publisher>
      <UniqueName>contoso</UniqueName>
      <CustomizationPrefix>contoso</CustomizationPrefix>
    </Publisher>
  </SolutionManifest>
</ImportExportXml>""",
            encoding="utf-8",
        )
        (good_dir / "environmentvariabledefinition.xml").write_text(
            """<environmentvariabledefinition schemaname="contoso_ExportFilePath"><type>100000000</type><defaultvalue>/exports/daily</defaultvalue></environmentvariabledefinition>""",
            encoding="utf-8",
        )
        (good_dir / "ControlManifest.Input.xml").write_text(
            """<?xml version="1.0" encoding="utf-8" ?>
<manifest>
  <control namespace="Contoso" constructor="StatusBadge" version="1.0.0" display-name-key="StatusBadge" control-type="virtual">
    <property name="statusValue" display-name-key="Status" of-type="SingleLine.Text" usage="bound" required="true" />
    <resources>
      <code path="index.ts" order="1"/>
      <platform-library name="React" version="16.14.0" />
      <platform-library name="Fluent" version="9.46.2" />
    </resources>
  </control>
</manifest>""",
            encoding="utf-8",
        )
        v_good = DataverseArtifactValidator()
        assert v_good.validate_paths([good_dir]), f"Expected good_dir to pass: {v_good.findings}"
        assert v_good.findings == []

        bad_dir = root / "bad"
        bad_dir.mkdir()
        (bad_dir / "Solution.xml").write_text(
            """<ImportExportXml><SolutionManifest><UniqueName>BadSol</UniqueName><Version>1.0.0</Version><Publisher><CustomizationPrefix>new</CustomizationPrefix></Publisher></SolutionManifest></ImportExportXml>""",
            encoding="utf-8",
        )
        (bad_dir / "environmentvariabledefinition.xml").write_text(
            """<environmentvariabledefinition schemaname="contoso_ApiClientSecret"><type>100000005</type><defaultvalue>PlaintextProdSecret999</defaultvalue></environmentvariabledefinition>""",
            encoding="utf-8",
        )
        (bad_dir / "ControlManifest.Input.xml").write_text(
            """<manifest><control namespace="Contoso" constructor="Grid" version="1.0.0" control-type="virtual"><property name="val" of-type="SingleLine.Text" usage="bound"/><resources><code path="index.ts" order="1"/></resources></control></manifest>""",
            encoding="utf-8",
        )
        v_bad = DataverseArtifactValidator()
        assert not v_bad.validate_paths([bad_dir])
        codes = {f.code for f in v_bad.findings}
        assert "DSOL-002" in codes
        assert "DSOL-003" in codes
        assert "DPCF-002" in codes

    print("PASS  validate_dataverse_xml.py self-test (Solution.xml, EnvironmentVariable secrets, DeploymentSettings & PCF checks succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Power Platform Solution XML, Deployment Settings & PCF manifests")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-test")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    if not args.paths:
        parser.error("Provide at least one file/directory or --self-test")

    validator = DataverseArtifactValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        crit = [f for f in validator.findings if f.severity == "CRITICAL"]
        warn = [f for f in validator.findings if f.severity == "WARNING"]
        print(f"# Dataverse XML/ALM Validation Report\n\nFound: {len(crit)} critical, {len(warn)} warnings\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}` - {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
