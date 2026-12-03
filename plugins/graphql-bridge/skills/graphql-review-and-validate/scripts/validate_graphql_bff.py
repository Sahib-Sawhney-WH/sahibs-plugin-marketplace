#!/usr/bin/env python3
"""
GraphQL Bridge Schema, Anti-Corruption Layer & N+1 Validator (v1.0)
Zero-dependency static analyzer for `.graphql`/`.gql` SDL and Python/TS/C# BFF resolvers.

Enforces:
  - GQL-NPLUS1-001: Direct HTTP/gRPC/DaprClient call inside nested entity field resolver (bypasses DataLoader)
  - GQL-CACHE-001:  Module-level / singleton `DataLoader(...)` shared across HTTP requests (cross-tenant leak)
  - GQL-SEC-001:    GraphQL server (`strawberry.Schema`, `ApolloServer`, `AddGraphQLServer`) missing depth/complexity limits
  - GQL-SCHEMA-001: Monetary field (`price`, `balance`, `amount`, `total`, `fee`) typed as `Float` in `.graphql` SDL
  - GQL-SCHEMA-002: Unbounded entity list field (`orders: [Order!]!`) without pagination (`first`/`after` or `*Connection`)
  - GQL-ACL-001:    Leaky snake_case / legacy DB abbreviation (`cust_num`, `acct_state_cd`, `bal_cents`) in `.graphql` SDL
  - GQL-FED-001:    Federation `@key(fields: "...")` referencing a field missing from the `type` body
  - GQL-I18N-001:   Resolver/middleware reading `Accept-Language` header alongside HTTP caching without `Vary: Accept-Language`
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Set

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "bin", "obj"}
TARGET_EXTS = {".graphql", ".gql", ".py", ".ts", ".tsx", ".js", ".cs"}
ROOT_GQL_TYPES = {"Query", "Mutation", "Subscription"}
SCALAR_NAMES = {"String", "Int", "Float", "Boolean", "ID", "DateTime", "Decimal", "CurrencyCode", "JSON", "Locale"}
MONEY_FIELD_RE = re.compile(r"^\s*(price|balance|amount|total|subtotal|fee|cost|salary|creditLimit)\s*(?:\([^)]*\))?\s*:\s*Float\b", re.I)
LIST_FIELD_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(\([^)]*\))?\s*:\s*\[\s*([A-Za-z_][A-Za-z0-9_]*)\s*!?\s*\]")
SNAKE_OR_LEGACY_FIELD_RE = re.compile(
    r"^\s*([a-z]+_[a-z0-9_]+|custNum|acctStateCd|balCents|firstNm|lastNm|payerRef)\s*(?:\(|:)"
)
TYPE_BLOCK_RE = re.compile(r"\btype\s+([A-Za-z_][A-Za-z0-9_]*)([^{]*)\{([^}]*)\}", re.S)
KEY_DIR_RE = re.compile(r'@key\s*\(\s*fields\s*:\s*"([^"]+)"\s*\)')


@dataclass
class GqlFinding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


def _expr_name(expr: ast.expr) -> str:
    parts: List[str] = []
    cur = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


class GraphqlBridgeValidator:
    def __init__(self) -> None:
        self.findings: List[GqlFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(GqlFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in TARGET_EXTS and item.name not in {"validate_graphql_bff.py", "plan_graphql_translation.py"}:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Missing target.", "Pass a valid path.")

        for f in files:
            if f.name in {"validate_graphql_bff.py", "plan_graphql_translation.py"}:
                continue
            self._validate_file(f)
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        ext = filepath.suffix.lower()
        if ext in {".graphql", ".gql"}:
            self._check_sdl(filepath, text)
            return

        looks_like_gql = any(
            tok in text
            for tok in ("strawberry", "DataLoader", "ApolloServer", "AddGraphQLServer", "HotChocolate", "GraphQLRouter")
        )
        if not looks_like_gql:
            return

        if ext == ".py":
            self._check_python_resolvers(filepath, text)
        elif ext in {".ts", ".tsx", ".js"}:
            self._check_ts_resolvers(filepath, text)
        elif ext == ".cs":
            self._check_csharp_resolvers(filepath, text)

        if "Accept-Language" in text and ("Cache-Control" in text or "responseCache" in text) and "Vary" not in text:
            self.add(
                "GQL-I18N-001",
                "WARNING",
                f"{filepath}:1",
                "`Accept-Language` header read alongside response caching without `Vary: Accept-Language`",
                "Shared HTTP/CDN caches can serve one user's localized GraphQL payload to users in another locale.",
                "Pass explicit `$locale: Locale!` GraphQL variables or set `Vary: Accept-Language` on responses.",
            )

    def _check_sdl(self, filepath: Path, text: str) -> None:
        # Strip triple-quoted descriptions before line/type scanning while preserving line counts
        cleaned = re.sub(r'"""[\s\S]*?"""', lambda m: "\n" * m.group(0).count("\n"), text)

        for idx, raw in enumerate(cleaned.splitlines(), start=1):
            line = raw.split("#", 1)[0]
            if not line.strip():
                continue
            m_money = MONEY_FIELD_RE.match(line)
            if m_money:
                self.add(
                    "GQL-SCHEMA-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    f"Monetary field `{m_money.group(1)}` typed as `Float` in GraphQL SDL",
                    "IEEE-754 floating-point rounding corrupts currency values across microservices.",
                    f"Type `{m_money.group(1)}` as `Money!` (`Decimal!` + `CurrencyCode!`) or integer minor units (`Int!`).",
                )
            m_acl = SNAKE_OR_LEGACY_FIELD_RE.match(line)
            if m_acl and not m_acl.group(1).startswith("_"):
                self.add(
                    "GQL-ACL-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    f"Leaky backend/snake_case field `{m_acl.group(1)}` exposed in public GraphQL SDL",
                    "Leaks downstream database/ERP naming quirks straight to frontend and partner consumers.",
                    "Expose normalized camelCase domain vocabulary and map raw fields inside an Anti-Corruption Layer.",
                )

        for m_type in TYPE_BLOCK_RE.finditer(cleaned):
            tname = m_type.group(1)
            directives = m_type.group(2) or ""
            body = m_type.group(3) or ""
            type_line = cleaned[: m_type.start()].count("\n") + 1

            # Federation @key validation (GQL-FED-001)
            body_fields: Set[str] = set()
            for bline in body.splitlines():
                bclean = bline.split("#", 1)[0].strip()
                fm = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(|:)", bclean)
                if fm:
                    body_fields.add(fm.group(1))

            for key_expr in KEY_DIR_RE.findall(directives):
                for top_field in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", key_expr.split("{")[0]):
                    if top_field not in body_fields:
                        self.add(
                            "GQL-FED-001",
                            "CRITICAL",
                            f"{filepath}:{type_line}",
                            f"Federation entity `{tname}` `@key(fields: \"{key_expr}\")` references missing field `{top_field}`",
                            "Supergraph composition (`rover` / `wgc` / Fusion) fails when `@key` fields are absent from the type.",
                            f"Declare `{top_field}: ID!` (or matching scalar) inside `type {tname}`.",
                        )

            # Unbounded entity list check (GQL-SCHEMA-002)
            if tname.endswith(("Payload", "Edge", "Connection")) or tname.startswith("_"):
                continue
            for offset, bline in enumerate(body.splitlines()):
                bclean = bline.split("#", 1)[0]
                lm = LIST_FIELD_RE.match(bclean)
                if not lm:
                    continue
                fname, fargs, elem_type = lm.group(1), lm.group(2) or "", lm.group(3)
                if elem_type in SCALAR_NAMES or elem_type.endswith("Error") or fname in {"errors", "userErrors", "nodes", "edges"}:
                    continue
                if "first" not in fargs and "limit" not in fargs:
                    self.add(
                        "GQL-SCHEMA-002",
                        "WARNING",
                        f"{filepath}:{type_line + offset}",
                        f"Unbounded entity list `{tname}.{fname}: [{elem_type}]` without pagination arguments",
                        "Allows clients to fetch unbounded child collections in one query and exhaust BFF memory.",
                        f"Use a Relay Connection (`{fname}(first: Int = 20, after: String): {elem_type}Connection!`) or bounded `limit`.",
                    )

    def _check_python_resolvers(self, filepath: Path, text: str) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse file.", "Fix syntax.")
            return

        # Module-level singleton DataLoader check (GQL-CACHE-001)
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                cname = _expr_name(stmt.value.func)
                if cname.endswith("DataLoader"):
                    self.add(
                        "GQL-CACHE-001",
                        "CRITICAL",
                        f"{filepath}:{stmt.lineno}",
                        "Module-level singleton `DataLoader(...)` instantiated outside request context",
                        "Caches records globally across all HTTP requests, leaking User A's data to User B and serving stale state.",
                        "Instantiate `DataLoader` per request inside `context_getter`.",
                    )

        for node in ast.walk(tree):
            # Schema security limiter check (GQL-SEC-001)
            if isinstance(node, ast.Call) and _expr_name(node.func) in {"strawberry.Schema", "strawberry.federation.Schema"}:
                call_src = ast.unparse(node) if hasattr(ast, "unparse") else ""
                if "QueryDepthLimiter" not in call_src and "QueryDepthLimiter" not in text:
                    self.add(
                        "GQL-SEC-001",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        "`strawberry.Schema(...)` omits `QueryDepthLimiter` (and alias/token limiters)",
                        "Unbounded nested queries or alias amplification can DoS downstream microservices.",
                        "Add `extensions=[QueryDepthLimiter(max_depth=8), MaxAliasesLimiter(max_alias_count=15), MaxTokensLimiter(max_token_count=1000)]`.",
                    )

            # Nested entity N+1 resolver check (GQL-NPLUS1-001)
            if isinstance(node, ast.ClassDef) and node.name not in ROOT_GQL_TYPES and not node.name.endswith("Context"):
                is_gql_type = any("type" in (_expr_name(d.func if isinstance(d, ast.Call) else d)) for d in node.decorator_list)
                if not is_gql_type:
                    continue
                for item in node.body:
                    if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    is_field = any("field" in (_expr_name(d.func if isinstance(d, ast.Call) else d)) for d in item.decorator_list)
                    if not is_field:
                        continue
                    fn_src = ast.unparse(item) if hasattr(ast, "unparse") else ""
                    if any(
                        net_call in fn_src
                        for net_call in ("invoke_method(", "httpx.", "requests.", "aiohttp.", "DaprClient(")
                    ):
                        self.add(
                            "GQL-NPLUS1-001",
                            "CRITICAL",
                            f"{filepath}:{item.lineno}",
                            f"Direct network/Dapr RPC inside nested GraphQL field resolver `{node.name}.{item.name}()`",
                            "Executes 1 downstream RPC per parent entity (`N+1` fan-out storm).",
                            f"Batch `{node.name}.{item.name}` through a request-scoped `DataLoader` (`await info.context.loader.load(self.id)`).",
                        )

    def _check_ts_resolvers(self, filepath: Path, text: str) -> None:
        for idx, raw in enumerate(text.splitlines(), start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw)
            if re.match(r"^(?:export\s+)?const\s+[A-Za-z0-9_]+\s*=\s*new\s+DataLoader\s*\(", clean):
                self.add(
                    "GQL-CACHE-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Top-level singleton `new DataLoader(...)` shared across GraphQL requests",
                    "Leaks cached entity results across users/tenants.",
                    "Create `new DataLoader(...)` inside the per-request Apollo/Yoga `context` factory.",
                )
        if "new ApolloServer(" in text and "depthLimit" not in text and "validationRules" not in text:
            self.add(
                "GQL-SEC-001",
                "CRITICAL",
                f"{filepath}:1",
                "`ApolloServer` initialized without `validationRules` (`depthLimit` / complexity)",
                "Leaves the GraphQL gateway vulnerable to recursive query DoS.",
                "Configure `validationRules: [depthLimit(8)]` and complexity/alias caps.",
            )

    def _check_csharp_resolvers(self, filepath: Path, text: str) -> None:
        if "AddGraphQLServer()" in text and "AddMaxExecutionDepthRule" not in text:
            self.add(
                "GQL-SEC-001",
                "CRITICAL",
                f"{filepath}:1",
                "HotChocolate `AddGraphQLServer()` omits `.AddMaxExecutionDepthRule(...)`",
                "Allows deeply nested cyclic GraphQL queries to exhaust backend microservices.",
                "Chain `.AddMaxExecutionDepthRule(8)` on `AddGraphQLServer()`.",
            )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        good_sdl = root / "clean.graphql"
        good_sdl.write_text(
            """
scalar Decimal
scalar CurrencyCode
type Money { amount: Decimal! currency: CurrencyCode! }
type OrderEdge { cursor: String! node: Order! }
type OrderConnection { edges: [OrderEdge!]! }
type Order @key(fields: "id") { id: ID! total: Money! }
type Client @key(fields: "id") {
  id: ID!
  fullName: String!
  balance: Money!
  orders(first: Int = 20, after: String): OrderConnection!
}
""",
            encoding="utf-8",
        )
        v_good = GraphqlBridgeValidator()
        assert v_good.validate_paths([good_sdl]) and v_good.findings == [], f"Unexpected: {v_good.findings}"

        bad_sdl = root / "leaky.graphql"
        bad_sdl.write_text(
            """
type Client @key(fields: "missingKey") {
  cust_num: ID!
  balance: Float!
  orders: [Order!]!
}
type Order { id: ID! }
""",
            encoding="utf-8",
        )
        bad_py = root / "bad_bff.py"
        bad_py.write_text(
            """
import strawberry
from strawberry.dataloader import DataLoader
from dapr.aio.clients import DaprClient

global_loader = DataLoader(load_fn=lambda keys: keys)

@strawberry.type
class Client:
    id: strawberry.ID
    @strawberry.field
    async def balance(self) -> str:
        async with DaprClient() as c:
            r = await c.invoke_method("billing", f"bal/{self.id}")
            return r.text()

@strawberry.type
class Query:
    @strawberry.field
    def ping(self) -> str:
        return "ok"

schema = strawberry.Schema(query=Query)
""",
            encoding="utf-8",
        )
        v_bad = GraphqlBridgeValidator()
        assert not v_bad.validate_paths([bad_sdl, bad_py])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "GQL-NPLUS1-001",
            "GQL-CACHE-001",
            "GQL-SEC-001",
            "GQL-SCHEMA-001",
            "GQL-SCHEMA-002",
            "GQL-ACL-001",
            "GQL-FED-001",
        ):
            assert expected in codes, f"Missing {expected} in {codes}"

    print("PASS  validate_graphql_bff.py self-test (N+1, singleton DataLoader, SDL Money/ACL/Pagination, Federation & Depth checks verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate GraphQL SDL schemas and BFF/Subgraph resolvers.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = GraphqlBridgeValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# GraphQL Bridge Schema & Resolver Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
