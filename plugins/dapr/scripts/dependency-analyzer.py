#!/usr/bin/env python3
"""
Dapr Cross-File Dependency Analyzer (v3.4.2)

Analyzes dependencies across Dapr configuration and manifest files to detect:
- Vacuous 0-resource scans (DAPR-DEP-000; exits 1 unless --allow-empty)
- Circular dependencies between components (via auth.secretStore / secretKeyRef)
- Missing secret store references across Component, HTTPEndpoint, and MCPServer
- Cross-CRD references across Subscription, Resiliency, Configuration, and WorkflowAccessPolicy
- Service dependency chains & unknown scopes against dapr.yaml / Kubernetes workloads

Usage: python dependency-analyzer.py [--path <config-dir-or-file>] [--json] [--strict] [--allow-empty] [--self-test]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:
    print("Error: PyYAML is required. Install with: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "bin",
    "obj",
    "dist",
    "build",
    "target",
    ".pytest_cache",
}
DAPR_CRD_KINDS = {
    "Component",
    "Subscription",
    "Configuration",
    "Resiliency",
    "HTTPEndpoint",
    "MCPServer",
    "WorkflowAccessPolicy",
}
SCOPED_DAPR_KINDS = {
    "Component",
    "Subscription",
    "Resiliency",
    "HTTPEndpoint",
    "MCPServer",
    "WorkflowAccessPolicy",
}
K8S_WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Pod", "ReplicaSet"}


@dataclass
class ComponentNode:
    name: str
    component_type: str
    version: str
    file_path: str
    scopes: List[str] = field(default_factory=list)
    secret_refs: List[str] = field(default_factory=list)
    auth_secret_store: Optional[str] = None
    depends_on: List[str] = field(default_factory=list)


@dataclass
class ResourceNode:
    kind: str
    name: str
    file_path: str
    scopes: List[str] = field(default_factory=list)
    secret_refs: List[str] = field(default_factory=list)
    auth_secret_store: Optional[str] = None
    target_components: List[str] = field(default_factory=list)
    target_apps: List[str] = field(default_factory=list)
    requires_history_signing: bool = False
    enables_history_signing: bool = False


@dataclass
class AppNode:
    app_id: str
    app_port: int
    app_dir: str
    file_path: str
    base_dir: str = ""


class DependencyGraph:
    def __init__(self) -> None:
        self.nodes: Dict[str, ComponentNode] = {}
        self.edges: Dict[str, Set[str]] = defaultdict(set)
        self.reverse_edges: Dict[str, Set[str]] = defaultdict(set)

    def add_node(self, component: ComponentNode) -> None:
        self.nodes[component.name] = component

    def add_edge(self, from_node: str, to_node: str) -> None:
        self.edges[from_node].add(to_node)
        self.reverse_edges[to_node].add(from_node)

    def get_dependencies(self, node: str) -> Set[str]:
        return self.edges.get(node, set())


class DependencyAnalyzer:
    def __init__(self, config_dir: str, allow_empty: bool = False) -> None:
        self.config_dir = Path(config_dir).resolve()
        self.allow_empty = allow_empty
        self.components: Dict[str, ComponentNode] = {}
        self.resources: List[ResourceNode] = []
        self.apps: Dict[str, AppNode] = {}
        self.graph = DependencyGraph()
        self.issues: List[Dict[str, Any]] = []
        self.warnings: List[Dict[str, Any]] = []

    def analyze(self) -> Dict[str, Any]:
        self._load_manifests()
        empty_scan = len(self.resources) == 0 and len(self.apps) == 0
        if empty_scan:
            msg = (
                f"DAPR-DEP-000: 0 Dapr components or app manifests found in {self.config_dir} "
                "- cannot claim clean dependencies on an empty scan"
            )
            if self.allow_empty:
                self.warnings.append(
                    {
                        "code": "DAPR-DEP-000",
                        "type": "empty_scan",
                        "file": str(self.config_dir),
                        "message": f"{msg} (--allow-empty enabled)",
                    }
                )
            else:
                self.issues.append(
                    {
                        "code": "DAPR-DEP-000",
                        "type": "empty_scan",
                        "severity": "error",
                        "file": str(self.config_dir),
                        "message": msg,
                    }
                )
        else:
            self._build_dependency_graph()
            self._detect_circular_dependencies()
            self._validate_secret_references()
            self._validate_cross_resource_references()
            self._validate_scope_references()
            self._validate_service_dependencies()
            self._analyze_component_chains()

        kind_counts = dict(sorted(Counter(r.kind for r in self.resources).items()))
        return {
            "components": len(self.components),
            "resources": len(self.resources),
            "resource_kinds": kind_counts,
            "apps": len(self.apps),
            "empty_scan": empty_scan,
            "issues": self.issues,
            "warnings": self.warnings,
            "graph_summary": self._get_graph_summary(),
        }

    def _load_manifests(self) -> None:
        if not self.config_dir.exists():
            return
        if self.config_dir.is_file():
            if self.config_dir.name.lower() in {"dapr.yaml", "dapr.yml"}:
                self._load_dapr_yaml(self.config_dir)
            elif self.config_dir.suffix.lower() in {".yaml", ".yml"}:
                self._parse_yaml_file(self.config_dir)
            return

        seen_files: Set[Path] = set()
        for yaml_file in sorted(self.config_dir.rglob("*")):
            if not yaml_file.is_file() or yaml_file.suffix.lower() not in {".yaml", ".yml"}:
                continue
            rel_parts = yaml_file.relative_to(self.config_dir).parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            resolved = yaml_file.resolve()
            if resolved in seen_files:
                continue
            seen_files.add(resolved)
            if yaml_file.name.lower() in {"dapr.yaml", "dapr.yml"}:
                self._load_dapr_yaml(yaml_file)
            else:
                self._parse_yaml_file(yaml_file)

    @staticmethod
    def _extract_secret_refs_from_items(items: Any) -> List[str]:
        refs: List[str] = []
        if not isinstance(items, list):
            return refs
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("secretKeyRef"), dict):
                ref_name = item["secretKeyRef"].get("name", "")
                if ref_name:
                    refs.append(str(ref_name))
        return refs

    def _parse_yaml_file(self, file_path: Path) -> None:
        helm_re = re.compile(
            r"\{\{-?\s*(?:if|with|range|define|include|template|toYaml|\.Values|\.Release|\.Chart)\b"
        )
        try:
            raw = file_path.read_text(encoding="utf-8")
            if helm_re.search(raw):
                return
            docs = list(yaml.safe_load_all(raw))
            for content in docs:
                if not isinstance(content, dict):
                    continue
                kind = str(content.get("kind") or "")
                api_version = str(content.get("apiVersion") or "")

                if kind in K8S_WORKLOAD_KINDS:
                    if kind == "Pod":
                        t_meta = content.get("metadata") or {}
                    elif kind == "CronJob":
                        t_meta = (
                            ((((content.get("spec") or {}).get("jobTemplate") or {}).get("spec") or {}).get("template") or {})
                            .get("metadata")
                            or {}
                        )
                    else:
                        t_meta = ((content.get("spec") or {}).get("template") or {}).get("metadata") or {}
                    ann = t_meta.get("annotations") or {}
                    if str(ann.get("dapr.io/enabled", "")).lower() == "true" and ann.get("dapr.io/app-id"):
                        aid = str(ann["dapr.io/app-id"])
                        self.apps.setdefault(
                            aid,
                            AppNode(aid, int(ann.get("dapr.io/app-port", 0) or 0), "", str(file_path)),
                        )
                    continue

                # Support Azure Container Apps Dapr component YAML (`componentType: ...`)
                if not kind and isinstance(content.get("componentType"), str):
                    meta_obj = content.get("metadata")
                    comp_name = (
                        str(meta_obj.get("name", ""))
                        if isinstance(meta_obj, dict)
                        else file_path.stem.replace(".aca", "")
                    )
                    comp_name = comp_name or file_path.stem
                    scopes = [str(s) for s in (content.get("scopes") or [])]
                    secret_refs: List[str] = []
                    if isinstance(meta_obj, list):
                        for item in meta_obj:
                            if isinstance(item, dict) and item.get("secretRef"):
                                secret_refs.append(str(item["secretRef"]))
                    comp = ComponentNode(
                        name=comp_name,
                        component_type=str(content["componentType"]),
                        version=str(content.get("version", "v1")),
                        file_path=str(file_path),
                        scopes=scopes,
                        secret_refs=secret_refs,
                    )
                    self.components[comp_name] = comp
                    self.graph.add_node(comp)
                    self.resources.append(
                        ResourceNode(
                            kind="Component",
                            name=comp_name,
                            file_path=str(file_path),
                            scopes=scopes,
                            secret_refs=secret_refs,
                        )
                    )
                    continue

                if kind not in DAPR_CRD_KINDS:
                    continue
                if api_version and not api_version.startswith("dapr.io/"):
                    continue

                metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
                spec = content.get("spec") if isinstance(content.get("spec"), dict) else {}
                name = str(metadata.get("name", ""))
                if not name:
                    continue

                scopes = [str(s) for s in (content.get("scopes") or [])] if kind in SCOPED_DAPR_KINDS else []

                if kind == "Component":
                    secret_refs = self._extract_secret_refs_from_items(spec.get("metadata"))
                    auth_obj = content.get("auth") if isinstance(content.get("auth"), dict) else {}
                    auth_store = auth_obj.get("secretStore")
                    comp = ComponentNode(
                        name=name,
                        component_type=str(spec.get("type", "unknown")),
                        version=str(spec.get("version", "v1")),
                        file_path=str(file_path),
                        scopes=scopes,
                        secret_refs=secret_refs,
                        auth_secret_store=str(auth_store) if auth_store else None,
                    )
                    self.components[name] = comp
                    self.graph.add_node(comp)
                    self.resources.append(
                        ResourceNode(
                            kind="Component",
                            name=name,
                            file_path=str(file_path),
                            scopes=scopes,
                            secret_refs=secret_refs,
                            auth_secret_store=comp.auth_secret_store,
                        )
                    )
                elif kind == "HTTPEndpoint":
                    secret_refs = self._extract_secret_refs_from_items(spec.get("headers"))
                    client_tls = spec.get("clientTLS") if isinstance(spec.get("clientTLS"), dict) else {}
                    for tls_part in ("rootCA", "certificate", "privateKey"):
                        part_obj = client_tls.get(tls_part)
                        if isinstance(part_obj, dict) and isinstance(part_obj.get("secretKeyRef"), dict):
                            ref_name = part_obj["secretKeyRef"].get("name", "")
                            if ref_name:
                                secret_refs.append(str(ref_name))
                    auth_obj = content.get("auth") if isinstance(content.get("auth"), dict) else {}
                    auth_store = auth_obj.get("secretStore")
                    self.resources.append(
                        ResourceNode(
                            kind="HTTPEndpoint",
                            name=name,
                            file_path=str(file_path),
                            scopes=scopes,
                            secret_refs=secret_refs,
                            auth_secret_store=str(auth_store) if auth_store else None,
                        )
                    )
                elif kind == "MCPServer":
                    endpoint = spec.get("endpoint") if isinstance(spec.get("endpoint"), dict) else {}
                    mcp_secret_refs: List[str] = []
                    mcp_auth_store: Optional[str] = None
                    for transport_key in ("streamableHTTP", "sse", "stdio"):
                        t_cfg = endpoint.get(transport_key)
                        if not isinstance(t_cfg, dict):
                            continue
                        mcp_secret_refs.extend(self._extract_secret_refs_from_items(t_cfg.get("headers")))
                        mcp_secret_refs.extend(self._extract_secret_refs_from_items(t_cfg.get("env")))
                        t_auth = t_cfg.get("auth") if isinstance(t_cfg.get("auth"), dict) else {}
                        if t_auth.get("secretStore"):
                            mcp_auth_store = str(t_auth["secretStore"])
                        oauth2 = t_auth.get("oauth2") if isinstance(t_auth.get("oauth2"), dict) else {}
                        if isinstance(oauth2.get("clientSecretRef"), dict) and oauth2["clientSecretRef"].get("name"):
                            mcp_secret_refs.append(str(oauth2["clientSecretRef"]["name"]))
                    self.resources.append(
                        ResourceNode(
                            kind="MCPServer",
                            name=name,
                            file_path=str(file_path),
                            scopes=scopes,
                            secret_refs=mcp_secret_refs,
                            auth_secret_store=mcp_auth_store,
                        )
                    )
                elif kind == "Subscription":
                    pubsub_name = str(spec.get("pubsubname", "")).strip()
                    self.resources.append(
                        ResourceNode(
                            kind="Subscription",
                            name=name,
                            file_path=str(file_path),
                            scopes=scopes,
                            target_components=[pubsub_name] if pubsub_name else [],
                        )
                    )
                elif kind == "Resiliency":
                    targets = spec.get("targets") if isinstance(spec.get("targets"), dict) else {}
                    t_comps = list((targets.get("components") or {}).keys()) if isinstance(targets.get("components"), dict) else []
                    t_apps = list((targets.get("apps") or {}).keys()) if isinstance(targets.get("apps"), dict) else []
                    self.resources.append(
                        ResourceNode(
                            kind="Resiliency",
                            name=name,
                            file_path=str(file_path),
                            scopes=scopes,
                            target_components=[str(c) for c in t_comps],
                            target_apps=[str(a) for a in t_apps],
                        )
                    )
                elif kind == "Configuration":
                    t_comps_cfg: List[str] = []
                    for pipe_key in ("httpPipeline", "appHttpPipeline"):
                        pipe = spec.get(pipe_key) if isinstance(spec.get(pipe_key), dict) else {}
                        for handler in pipe.get("handlers") or []:
                            if isinstance(handler, dict) and handler.get("name"):
                                t_comps_cfg.append(str(handler["name"]))
                    enables_signing = False
                    for feat in spec.get("features") or []:
                        if (
                            isinstance(feat, dict)
                            and feat.get("name") == "WorkflowHistorySigning"
                            and bool(feat.get("enabled"))
                        ):
                            enables_signing = True
                    self.resources.append(
                        ResourceNode(
                            kind="Configuration",
                            name=name,
                            file_path=str(file_path),
                            target_components=t_comps_cfg,
                            enables_history_signing=enables_signing,
                        )
                    )
                elif kind == "WorkflowAccessPolicy":
                    caller_apps: List[str] = []
                    uses_requires = False
                    for rule in spec.get("rules") or []:
                        if not isinstance(rule, dict):
                            continue
                        for caller in rule.get("callers") or []:
                            if isinstance(caller, dict) and caller.get("appID"):
                                caller_apps.append(str(caller["appID"]))
                        for wf_item in rule.get("workflows") or []:
                            if isinstance(wf_item, dict) and wf_item.get("requires"):
                                uses_requires = True
                    self.resources.append(
                        ResourceNode(
                            kind="WorkflowAccessPolicy",
                            name=name,
                            file_path=str(file_path),
                            scopes=scopes,
                            target_apps=caller_apps,
                            requires_history_signing=uses_requires,
                        )
                    )
        except Exception as exc:  # noqa: BLE001
            self.warnings.append({"type": "parse_error", "file": str(file_path), "message": str(exc)})

    def _load_dapr_yaml(self, dapr_yaml: Path) -> None:
        try:
            content = yaml.safe_load(dapr_yaml.read_text(encoding="utf-8"))
            if not isinstance(content, dict):
                return
            for app_cfg in content.get("apps") or []:
                if not isinstance(app_cfg, dict):
                    continue
                app_id = str(app_cfg.get("appID") or app_cfg.get("appId") or "")
                if not app_id:
                    continue
                self.apps[app_id] = AppNode(
                    app_id=app_id,
                    app_port=int(app_cfg.get("appPort", 0) or 0),
                    app_dir=str(app_cfg.get("appDirPath", "")),
                    file_path=str(dapr_yaml),
                    base_dir=str(dapr_yaml.parent),
                )
        except Exception as exc:  # noqa: BLE001
            self.warnings.append({"type": "dapr_yaml_error", "file": str(dapr_yaml), "message": str(exc)})

    def _build_dependency_graph(self) -> None:
        secret_stores = {
            name for name, comp in self.components.items() if comp.component_type.startswith("secretstores.")
        }
        for name, comp in self.components.items():
            if comp.auth_secret_store and comp.auth_secret_store in self.components and comp.auth_secret_store != name:
                self.graph.add_edge(name, comp.auth_secret_store)
                comp.depends_on.append(comp.auth_secret_store)
            elif comp.secret_refs and not comp.auth_secret_store:
                for store_name in secret_stores:
                    if store_name != name:
                        self.graph.add_edge(name, store_name)
                        comp.depends_on.append(store_name)

    def _detect_circular_dependencies(self) -> None:
        visited: Set[str] = set()
        rec_stack: Set[str] = set()
        cycles: List[List[str]] = []

        def dfs(node: str, path: List[str]) -> bool:
            visited.add(node)
            rec_stack.add(node)
            path.append(node)
            for neighbor in self.graph.get_dependencies(node):
                if neighbor not in visited:
                    if dfs(neighbor, path):
                        return True
                elif neighbor in rec_stack:
                    idx = path.index(neighbor)
                    cycles.append(path[idx:] + [neighbor])
                    return True
            path.pop()
            rec_stack.remove(node)
            return False

        for node in self.graph.nodes:
            if node not in visited:
                dfs(node, [])

        for cycle in cycles:
            self.issues.append(
                {
                    "type": "circular_dependency",
                    "severity": "error",
                    "cycle": cycle,
                    "message": f"Circular dependency detected: {' -> '.join(cycle)}",
                }
            )

    def _validate_secret_references(self) -> None:
        secret_stores = {
            name for name, comp in self.components.items() if comp.component_type.startswith("secretstores.")
        }
        # Built-in `kubernetes` secret store does not require a Component YAML
        builtin_stores = {"kubernetes"}
        for res in self.resources:
            if res.kind == "Component":
                comp = self.components.get(res.name)
                if comp and comp.component_type.startswith("secretstores."):
                    continue
            if res.auth_secret_store and res.auth_secret_store not in secret_stores and res.auth_secret_store not in builtin_stores:
                self.issues.append(
                    {
                        "type": "missing_secret_store",
                        "severity": "error",
                        "component": res.name,
                        "kind": res.kind,
                        "file": res.file_path,
                        "message": f"{res.kind} '{res.name}' sets secretStore '{res.auth_secret_store}', which is not defined.",
                    }
                )
            elif res.secret_refs and not secret_stores and res.auth_secret_store not in builtin_stores:
                self.warnings.append(
                    {
                        "type": "implicit_kubernetes_secret_store",
                        "component": res.name,
                        "kind": res.kind,
                        "file": res.file_path,
                        "message": f"{res.kind} '{res.name}' uses secret references with no explicit secretstores.* component (will rely on Kubernetes secrets if deployed to K8s).",
                    }
                )

    def _validate_cross_resource_references(self) -> None:
        if self.components:
            for res in self.resources:
                if res.kind == "Subscription":
                    for target in res.target_components:
                        if target not in self.components:
                            self.warnings.append(
                                {
                                    "type": "missing_pubsub_component",
                                    "resource": res.name,
                                    "kind": res.kind,
                                    "file": res.file_path,
                                    "message": f"Subscription '{res.name}' references pubsubname '{target}', which is not defined in scanned Components.",
                                }
                            )
                elif res.kind == "Resiliency":
                    for target in res.target_components:
                        if target not in self.components:
                            self.warnings.append(
                                {
                                    "type": "missing_resiliency_target_component",
                                    "resource": res.name,
                                    "kind": res.kind,
                                    "file": res.file_path,
                                    "message": f"Resiliency '{res.name}' targets component '{target}', which is not defined in scanned Components.",
                                }
                            )
                elif res.kind == "Configuration":
                    for target in res.target_components:
                        if target not in self.components:
                            self.warnings.append(
                                {
                                    "type": "missing_middleware_component",
                                    "resource": res.name,
                                    "kind": res.kind,
                                    "file": res.file_path,
                                    "message": f"Configuration '{res.name}' references pipeline handler '{target}', which is not defined in scanned Components.",
                                }
                            )

        configs = [r for r in self.resources if r.kind == "Configuration"]
        if configs and not any(c.enables_history_signing for c in configs):
            for res in self.resources:
                if res.kind == "WorkflowAccessPolicy" and res.requires_history_signing:
                    self.warnings.append(
                        {
                            "type": "missing_workflow_history_signing",
                            "resource": res.name,
                            "kind": res.kind,
                            "file": res.file_path,
                            "message": f"WorkflowAccessPolicy '{res.name}' uses 'requires:' while no scanned Configuration enables WorkflowHistorySigning.",
                        }
                    )

    def _validate_scope_references(self) -> None:
        if not self.apps:
            return
        for res in self.resources:
            for scope in res.scopes:
                if scope not in self.apps:
                    self.warnings.append(
                        {
                            "type": "unknown_scope",
                            "component": res.name,
                            "kind": res.kind,
                            "scope": scope,
                            "file": res.file_path,
                            "message": f"{res.kind} '{res.name}' scoped to '{scope}' which is not declared in dapr.yaml or K8s workloads.",
                        }
                    )

    def _validate_service_dependencies(self) -> None:
        invoke_re = re.compile(r'invoke_method\s*\(\s*(?:app_id\s*=\s*)?["\']([a-zA-Z0-9_-]+)["\']')
        for app_id, app in self.apps.items():
            base = Path(app.base_dir) if app.base_dir else self.config_dir
            app_dir = (base / app.app_dir).resolve() if app.app_dir else None
            if not app_dir or not app_dir.exists():
                continue
            invoked: Set[str] = set()
            for pattern in ("**/*.py", "**/*.ts", "**/*.js", "**/*.cs", "**/*.go"):
                for code_file in app_dir.glob(pattern):
                    if any(p in SKIP_DIRS for p in code_file.parts):
                        continue
                    try:
                        invoked.update(invoke_re.findall(code_file.read_text(encoding="utf-8")))
                    except Exception:  # noqa: BLE001
                        continue
            for target in invoked:
                if target not in self.apps and target != app_id:
                    self.warnings.append(
                        {
                            "type": "unknown_service",
                            "app": app_id,
                            "invoked_service": target,
                            "message": f"App '{app_id}' invokes '{target}' which is not defined in dapr.yaml.",
                        }
                    )

    def _analyze_component_chains(self) -> None:
        def depth(node: str, visited: Set[str]) -> int:
            if node in visited:
                return 0
            visited.add(node)
            deps = self.graph.get_dependencies(node)
            return 1 if not deps else 1 + max(depth(d, visited.copy()) for d in deps)

        for name in self.graph.nodes:
            d = depth(name, set())
            if d > 3:
                self.warnings.append(
                    {
                        "type": "deep_dependency_chain",
                        "component": name,
                        "depth": d,
                        "message": f"Component '{name}' has dependency chain depth {d}.",
                    }
                )

    def _get_graph_summary(self) -> Dict[str, Any]:
        total_edges = sum(len(deps) for deps in self.graph.edges.values())
        counts = {
            name: len(self.graph.edges.get(name, set())) + len(self.graph.reverse_edges.get(name, set()))
            for name in self.graph.nodes
        }
        most_connected = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:5]
        return {
            "total_nodes": len(self.graph.nodes),
            "total_edges": total_edges,
            "most_connected": [{"name": n, "connections": c} for n, c in most_connected],
            "isolated_components": [n for n, c in counts.items() if c == 0],
        }


def find_config_root(start_path: str) -> Path:
    return Path(start_path).resolve()


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze Dapr configuration dependencies")
    parser.add_argument("--path", "-p", type=str, default=".", help="Path to Dapr project or manifest directory")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if dependency issues are found")
    parser.add_argument("--warnings-as-errors", action="store_true", help="Treat warnings as errors in strict mode")
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="Exit 0 instead of 1 when 0 Dapr resources or app manifests are discovered",
    )
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    config_path = find_config_root(args.path)
    results = DependencyAnalyzer(str(config_path), allow_empty=args.allow_empty).analyze()

    if args.json:
        print(json.dumps(results, indent=2, default=str))
    else:
        print("\nDapr Dependency Analysis")
        print("========================")
        print(f"Config path: {config_path}")
        print(f"Components:  {results['components']}")
        print(f"Dapr CRDs:   {results['resources']}")
        print(f"Apps:        {results['apps']}\n")
        if results["issues"]:
            print(f"Issues ({len(results['issues'])}):")
            for issue in results["issues"]:
                label = issue.get("code") or issue["type"]
                msg = issue["message"]
                if issue.get("code") and msg.startswith(f"{issue['code']}:"):
                    print(f"  [{issue['severity'].upper()}] {msg}")
                else:
                    print(f"  [{issue['severity'].upper()}] {label}: {msg}")
            print()
        if results["warnings"]:
            print(f"Warnings ({len(results['warnings'])}):")
            for warning in results["warnings"]:
                label = warning.get("code") or warning["type"]
                msg = warning["message"]
                if warning.get("code") and msg.startswith(f"{warning['code']}:"):
                    print(f"  [WARN] {msg}")
                else:
                    print(f"  [WARN] {label}: {msg}")
            print()
        if not results["issues"] and not results["warnings"] and not results["empty_scan"]:
            print("No dependency issues found.")

    if results["empty_scan"] and not args.allow_empty:
        return 1
    if args.strict and (results["issues"] or (args.warnings_as_errors and results["warnings"])):
        return 1
    return 0


def run_self_test() -> int:
    import io
    import tempfile
    from contextlib import redirect_stdout

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. Empty folder must emit DAPR-DEP-000 and exit 1 (and exit 0 with --allow-empty)
        empty_dir = root / "empty"
        empty_dir.mkdir()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_empty = run_cli(["--path", str(empty_dir)])
        out_empty = buf.getvalue()
        assert rc_empty == 1, f"Expected exit 1 on empty dir, got {rc_empty}"
        assert "DAPR-DEP-000" in out_empty, f"Missing DAPR-DEP-000 in: {out_empty}"
        assert "No dependency issues found" not in out_empty

        buf_allow = io.StringIO()
        with redirect_stdout(buf_allow):
            rc_allow = run_cli(["--path", str(empty_dir), "--allow-empty"])
        assert rc_allow == 0, f"Expected exit 0 with --allow-empty, got {rc_allow}"
        assert "DAPR-DEP-000" in buf_allow.getvalue()

        # 2. Direct manifest folder with all 7 Dapr CRD kinds (no nested components/ folder!)
        direct_dir = root / "flat-manifests"
        direct_dir.mkdir()
        (direct_dir / "all-crds.yaml").write_text(
            """apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: vault-secrets
spec:
  type: secretstores.hashicorp.vault
  version: v1
  metadata: []
---
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
spec:
  type: pubsub.redis
  version: v1
  metadata:
    - name: redisPassword
      secretKeyRef:
        name: redis-secret
        key: password
auth:
  secretStore: vault-secrets
---
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: orders-sub
spec:
  pubsubname: pubsub
  topic: orders
  routes:
    default: /orders
---
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: app-cfg
spec:
  features:
    - name: WorkflowHistorySigning
      enabled: true
---
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: app-resiliency
spec:
  targets:
    components:
      pubsub:
        outbound:
          retry: defaultRetry
---
apiVersion: dapr.io/v1alpha1
kind: HTTPEndpoint
metadata:
  name: stripe-api
spec:
  baseUrl: https://api.stripe.com
auth:
  secretStore: vault-secrets
---
apiVersion: dapr.io/v1alpha1
kind: MCPServer
metadata:
  name: support-mcp
spec:
  endpoint:
    streamableHTTP:
      url: https://mcp.internal/mcp
      auth:
        secretStore: vault-secrets
---
apiVersion: dapr.io/v1alpha1
kind: WorkflowAccessPolicy
metadata:
  name: wf-policy
spec:
  rules:
    - callers:
        - appID: coordinator
      workflows:
        - name: OrderWorkflow
          operations: ["schedule"]
          requires:
            - eventType: activity.completed
              name: CheckInventory
              appID: inventory
""",
            encoding="utf-8",
        )
        res_direct = DependencyAnalyzer(str(direct_dir)).analyze()
        assert res_direct["components"] == 2
        assert res_direct["resources"] == 8
        assert not res_direct["empty_scan"]
        assert res_direct["issues"] == [], f"Unexpected issues: {res_direct['issues']}"
        assert res_direct["warnings"] == [], f"Unexpected warnings: {res_direct['warnings']}"

        buf_direct = io.StringIO()
        with redirect_stdout(buf_direct):
            rc_direct = run_cli(["--path", str(direct_dir), "--strict"])
        assert rc_direct == 0

    print("PASS  dependency-analyzer.py self-test (direct 7-CRD manifest loading & DAPR-DEP-000 empty-scan guard succeeded)")
    return 0


def main() -> None:
    sys.exit(run_cli())


if __name__ == "__main__":
    main()
