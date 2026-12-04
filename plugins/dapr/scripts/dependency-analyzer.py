#!/usr/bin/env python3
"""
Dapr Cross-File Dependency Analyzer (v3.0)

Analyzes dependencies across Dapr configuration files to detect:
- Circular dependencies between components (via auth.secretStore / secretKeyRef)
- Missing secret store references
- Service dependency chains & unknown scopes against dapr.yaml / Kubernetes workloads

Usage: python dependency-analyzer.py [--path <config-dir>] [--json] [--strict]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:
    print("Error: PyYAML is required. Install with: pip install pyyaml", file=sys.stderr)
    sys.exit(1)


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
class AppNode:
    app_id: str
    app_port: int
    app_dir: str
    file_path: str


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
    def __init__(self, config_dir: str) -> None:
        self.config_dir = Path(config_dir)
        self.components: Dict[str, ComponentNode] = {}
        self.apps: Dict[str, AppNode] = {}
        self.graph = DependencyGraph()
        self.issues: List[Dict[str, Any]] = []
        self.warnings: List[Dict[str, Any]] = []

    def analyze(self) -> Dict[str, Any]:
        self._load_components()
        self._load_apps()
        self._build_dependency_graph()
        self._detect_circular_dependencies()
        self._validate_secret_references()
        self._validate_scope_references()
        self._validate_service_dependencies()
        self._analyze_component_chains()
        return {
            "components": len(self.components),
            "apps": len(self.apps),
            "issues": self.issues,
            "warnings": self.warnings,
            "graph_summary": self._get_graph_summary(),
        }

    def _load_components(self) -> None:
        candidate_dirs = [
            self.config_dir / "resources",
            self.config_dir / "components",
            self.config_dir / "dapr" / "components",
            self.config_dir / "k8s",
            self.config_dir / "infra",
            self.config_dir / "deploy",
            self.config_dir / "manifests",
            self.config_dir / "middleware",
            self.config_dir / "bindings",
        ]
        seen_files: Set[Path] = set()
        for comp_dir in candidate_dirs:
            if not comp_dir.exists():
                continue
            for ext in ("**/*.yaml", "**/*.yml"):
                for yaml_file in comp_dir.glob(ext):
                    resolved = yaml_file.resolve()
                    if resolved not in seen_files:
                        seen_files.add(resolved)
                        self._parse_yaml_file(yaml_file)

    def _parse_yaml_file(self, file_path: Path) -> None:
        helm_re = re.compile(r"\{\{-?\s*(?:if|with|range|define|include|template|toYaml|\.Values|\.Release|\.Chart)\b")
        try:
            raw = file_path.read_text(encoding="utf-8")
            if helm_re.search(raw):
                return
            docs = list(yaml.safe_load_all(raw))
            for content in docs:
                if not isinstance(content, dict):
                    continue
                kind = content.get("kind")
                if kind in {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Pod", "ReplicaSet"}:
                    if kind == "Pod":
                        t_meta = content.get("metadata") or {}
                    elif kind == "CronJob":
                        t_meta = ((((content.get("spec") or {}).get("jobTemplate") or {}).get("spec") or {}).get("template") or {}).get("metadata") or {}
                    else:
                        t_meta = (((content.get("spec") or {}).get("template") or {}).get("metadata") or {})
                    ann = t_meta.get("annotations") or {}
                    if str(ann.get("dapr.io/enabled", "")).lower() == "true" and ann.get("dapr.io/app-id"):
                        aid = str(ann["dapr.io/app-id"])
                        self.apps.setdefault(
                            aid,
                            AppNode(aid, int(ann.get("dapr.io/app-port", 0) or 0), "", str(file_path)),
                        )
                    continue

                if kind != "Component":
                    continue
                metadata = content.get("metadata") or {}
                spec = content.get("spec") or {}
                name = str(metadata.get("name", ""))
                if not name:
                    continue

                secret_refs: List[str] = []
                for item in spec.get("metadata") or []:
                    if isinstance(item, dict) and isinstance(item.get("secretKeyRef"), dict):
                        ref_name = item["secretKeyRef"].get("name", "")
                        if ref_name:
                            secret_refs.append(str(ref_name))

                # Root-level scopes & auth per upstream dapr/pkg/apis Go structs
                scopes = [str(s) for s in (content.get("scopes") or [])]
                auth_store = (content.get("auth") or {}).get("secretStore")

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
        except Exception as exc:  # noqa: BLE001
            self.warnings.append({"type": "parse_error", "file": str(file_path), "message": str(exc)})

    def _load_apps(self) -> None:
        dapr_yaml = self.config_dir / "dapr.yaml"
        if not dapr_yaml.exists():
            return
        try:
            with open(dapr_yaml, "r", encoding="utf-8") as f:
                content = yaml.safe_load(f)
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
        for name, comp in self.components.items():
            if comp.component_type.startswith("secretstores."):
                continue
            if comp.auth_secret_store and comp.auth_secret_store not in secret_stores and comp.auth_secret_store not in builtin_stores:
                self.issues.append(
                    {
                        "type": "missing_secret_store",
                        "severity": "error",
                        "component": name,
                        "file": comp.file_path,
                        "message": f"Component '{name}' sets auth.secretStore '{comp.auth_secret_store}', which is not defined.",
                    }
                )
            elif comp.secret_refs and not secret_stores and comp.auth_secret_store not in builtin_stores:
                self.warnings.append(
                    {
                        "type": "implicit_kubernetes_secret_store",
                        "component": name,
                        "file": comp.file_path,
                        "message": f"Component '{name}' uses secretKeyRef with no explicit secretstores.* component (will rely on Kubernetes secrets if deployed to K8s).",
                    }
                )

    def _validate_scope_references(self) -> None:
        if not self.apps:
            return
        for name, comp in self.components.items():
            for scope in comp.scopes:
                if scope not in self.apps:
                    self.warnings.append(
                        {
                            "type": "unknown_scope",
                            "component": name,
                            "scope": scope,
                            "file": comp.file_path,
                            "message": f"Component '{name}' scoped to '{scope}' which is not declared in dapr.yaml or K8s Deployments.",
                        }
                    )

    def _validate_service_dependencies(self) -> None:
        invoke_re = re.compile(r'invoke_method\s*\(\s*(?:app_id\s*=\s*)?["\']([a-zA-Z0-9_-]+)["\']')
        for app_id, app in self.apps.items():
            app_dir = (self.config_dir / app.app_dir).resolve() if app.app_dir else None
            if not app_dir or not app_dir.exists():
                continue
            invoked: Set[str] = set()
            for pattern in ("**/*.py", "**/*.ts", "**/*.js", "**/*.cs", "**/*.go"):
                for code_file in app_dir.glob(pattern):
                    if any(p in {"node_modules", ".venv", "bin", "obj"} for p in code_file.parts):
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
    current = Path(start_path).resolve()
    while current != current.parent:
        if (current / "dapr.yaml").exists() or (current / "resources").exists() or (current / "components").exists():
            return current
        current = current.parent
    return Path(start_path).resolve()


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze Dapr configuration dependencies")
    parser.add_argument("--path", "-p", type=str, default=".", help="Path to Dapr project directory")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if issues are found")
    parser.add_argument("--warnings-as-errors", action="store_true", help="Treat warnings as errors in strict mode")
    args = parser.parse_args()

    config_path = find_config_root(args.path)
    results = DependencyAnalyzer(str(config_path)).analyze()

    if args.json:
        print(json.dumps(results, indent=2, default=str))
    else:
        print("\nDapr Dependency Analysis")
        print("========================")
        print(f"Config path: {config_path}")
        print(f"Components:  {results['components']}")
        print(f"Apps:        {results['apps']}\n")
        if results["issues"]:
            print(f"Issues ({len(results['issues'])}):")
            for issue in results["issues"]:
                print(f"  [{issue['severity'].upper()}] {issue['type']}: {issue['message']}")
            print()
        if results["warnings"]:
            print(f"Warnings ({len(results['warnings'])}):")
            for warning in results["warnings"]:
                print(f"  [WARN] {warning['type']}: {warning['message']}")
            print()
        if not results["issues"] and not results["warnings"]:
            print("No dependency issues found.")

    if args.strict and (results["issues"] or (args.warnings_as_errors and results["warnings"])):
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
