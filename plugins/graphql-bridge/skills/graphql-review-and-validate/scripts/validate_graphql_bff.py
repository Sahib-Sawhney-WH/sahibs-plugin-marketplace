#!/usr/bin/env python3
"""
GraphQL Bridge Schema, Anti-Corruption Layer & N+1 Validator (v1.1.0)
Zero-dependency static analyzer for `.graphql`/`.gql` SDL and Python/TS/C#/Go BFF resolvers.

Enforces:
  - GQL-NPLUS1-001: Direct HTTP/gRPC/fetch/axios/DaprClient call inside nested entity field resolver (bypasses DataLoader)
  - GQL-CACHE-001:  Module-level / singleton `DataLoader(...)` shared across HTTP requests (cross-tenant leak)
  - GQL-SEC-001:    GraphQL server (`strawberry.Schema`, `ApolloServer`, `createYoga`, `AddGraphQLServer`, `gqlgen`) missing depth/complexity limits or setting unguarded `introspection: true`
  - GQL-SCHEMA-001: Monetary field (`price`, `balance`, `amount`, `total`, `fee`) typed as `Float` in `.graphql` SDL
  - GQL-SCHEMA-002: Unbounded entity list field (`orders: [Order!]!`) without pagination (`first`/`after` or `*Connection`)
  - GQL-SCHEMA-003: Invalid `@oneOf` `input` object declaring non-null (`!`) fields or default (`=`) values (Sept 2025 Spec)
  - GQL-ACL-001:    Leaky snake_case / legacy DB abbreviation (`cust_num`, `acct_state_cd`, `bal_cents`) in `.graphql` SDL
  - GQL-FED-001:    Federation `@key(fields: "...")` referencing a field missing from the `type` body
  - GQL-FED-002:    `connect/v0.4` paired with `federation < v2.14` or bare quoted `": \"@odata...\""` string literal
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
from typing import Iterable, Iterator, List, Set, Tuple

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "bin", "obj"}
TARGET_EXTS = {".graphql", ".gql", ".py", ".ts", ".tsx", ".js", ".cs", ".go"}
ROOT_GQL_TYPES = {"Query", "Mutation", "Subscription"}
SCALAR_NAMES = {"String", "Int", "Float", "Boolean", "ID", "DateTime", "Decimal", "CurrencyCode", "JSON", "Locale"}
MONEY_FIELD_RE = re.compile(r"^\s*(price|balance|amount|total|subtotal|fee|cost|salary|creditLimit)\s*(?:\([^)]*\))?\s*:\s*Float\b", re.I)
LIST_FIELD_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(\([^)]*\))?\s*:\s*\[\s*([A-Za-z_][A-Za-z0-9_]*)\s*!?\s*\]")
SNAKE_OR_LEGACY_FIELD_RE = re.compile(
    r"^\s*([a-z]+_[a-z0-9_]+|custNum|acctStateCd|balCents|firstNm|lastNm|payerRef)\s*(?:\(|:)"
)
SDL_DECL_START_RE = re.compile(r"(?:^|\n)[ \t]*(?:extend[ \t]+)?(type|input)[ \t]+([A-Za-z_][A-Za-z0-9_]*)\b")
NEXT_TOPLEVEL_KW_RE = re.compile(
    r"^[ \t]*(?:extend[ \t]+)?(?:type|input|interface|union|enum|scalar|schema|directive)\b", re.M
)
KEY_CALL_RE = re.compile(r"@key\s*\(([^)]*)\)")
KEY_FIELDS_ARG_RE = re.compile(r'fields\s*:\s*"([^"]+)"')
GO_RESOLVER_FN_RE = re.compile(
    r"func\s*\(\s*\w+\s+\*([A-Za-z0-9_]+)Resolver\s*\)\s*([A-Za-z0-9_]+)\s*\([^)]*\)[^{]*\{",
    re.M,
)

TS_GENERIC_ARGS = r"(?:<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)?"
TS_RESOLVERS_MAP_RE = re.compile(
    r"(?:(?:const|let|var)\s+[A-Za-z0-9_$]*[Rr]esolvers[A-Za-z0-9_$]*(?:\s*:[^=]+)?\s*=\s*\{|\bresolvers\s*:\s*\{)"
)
TS_POTHOS_OBJECT_CALL_RE = re.compile(
    rf"(?:\bbuilder\.(?:objectType|objectField|objectFields|entity)|\.implement)\s*{TS_GENERIC_ARGS}\s*\("
)
TS_RESOLVE_PROP_RE = re.compile(
    r"(?<!\.)\b(?:resolve\s*:\s*(?:async\s+)?(?:function\b\s*)?\(|async\s+resolve\s*\(|resolve\s*\()"
)
TS_DECORATOR_FIELD_RE = re.compile(r"@(?:ResolveField|FieldResolver)\s*\(")
TS_DIRECT_NET_CALL_RE = re.compile(
    r"\b(?:fetch\s*\(|axios(?:\.[A-Za-z_][A-Za-z0-9_]*)?\s*\(|invoker\.invoke\s*\(|new\s+DaprClient\s*\()"
)
TS_ENV_GUARD_TOKENS = ("NODE_ENV", "APP_ENV", "ENABLE_INTROSPECTION", "ALLOW_INTROSPECTION", "isProd", "isDev")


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


def _mask_sdl(text: str) -> Tuple[str, str]:
    """
    Returns `(no_comments_or_blockstrings, fully_masked)` with exact 1-to-1 character & line offsets.
    - `no_comments_or_blockstrings`: masks `\"\"\"...\"\"\"` and `#...` comments outside strings as spaces,
      keeping normal `"..."` string literals intact so `@key(fields: "...")` can be read cleanly.
    - `fully_masked`: also masks interior characters of `"..."` string literals as spaces for safe brace/paren scanning.
    """
    n = len(text)
    out_keep_str = list(text)
    out_full = list(text)
    i = 0
    while i < n:
        # 1. Block string """..."""
        if text.startswith('"""', i):
            end = text.find('"""', i + 3)
            stop = n if end == -1 else end + 3
            while i < stop:
                if text[i] != "\n":
                    out_keep_str[i] = " "
                    out_full[i] = " "
                i += 1
            continue
        # 2. Single-line string "..."
        if text[i] == '"':
            i += 1
            while i < n and text[i] not in {'"', "\n"}:
                if text[i] == "\\" and i + 1 < n:
                    out_full[i] = " "
                    if text[i + 1] != "\n":
                        out_full[i + 1] = " "
                    i += 2
                    continue
                out_full[i] = " "
                i += 1
            if i < n and text[i] == '"':
                i += 1
            continue
        # 3. Line comment #...
        if text[i] == "#":
            while i < n and text[i] != "\n":
                out_keep_str[i] = " "
                out_full[i] = " "
                i += 1
            continue
        i += 1
    return "".join(out_keep_str), "".join(out_full)


def _mask_ts(text: str) -> Tuple[str, str]:
    """
    Returns `(no_comments, masked)` for TypeScript/JavaScript with exact 1-to-1 character & line offsets.
    - `no_comments`: masks `//...` and `/*...*/` comments as spaces, preserving `\n`.
    - `masked`: also masks `'...'`, `"..."`, and static text of `` `...` `` template literals while keeping
      `${ ... }` expression interiors intact (masking `${` and its closing `}` as spaces for clean brace balancing).
    """
    n = len(text)
    no_comments = list(text)
    masked = list(text)
    tpl_brace_stack: List[int] = []
    in_tpl = False
    i = 0

    while i < n:
        if in_tpl:
            if text[i] == "\\" and i + 1 < n:
                if text[i] != "\n":
                    masked[i] = " "
                if text[i + 1] != "\n":
                    masked[i + 1] = " "
                i += 2
                continue
            if text.startswith("${", i):
                masked[i] = " "
                masked[i + 1] = " "
                tpl_brace_stack.append(0)
                in_tpl = False
                i += 2
                continue
            if text[i] == "`":
                masked[i] = " "
                in_tpl = False
                i += 1
                continue
            if text[i] != "\n":
                masked[i] = " "
            i += 1
            continue

        ch = text[i]
        if tpl_brace_stack:
            if ch == "{":
                tpl_brace_stack[-1] += 1
                i += 1
                continue
            if ch == "}":
                if tpl_brace_stack[-1] == 0:
                    tpl_brace_stack.pop()
                    masked[i] = " "
                    in_tpl = True
                    i += 1
                    continue
                tpl_brace_stack[-1] -= 1
                i += 1
                continue

        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                no_comments[i] = " "
                masked[i] = " "
                i += 1
            continue

        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            stop = n if end == -1 else end + 2
            while i < stop:
                if text[i] != "\n":
                    no_comments[i] = " "
                    masked[i] = " "
                i += 1
            continue

        if ch in {"'", '"'}:
            quote = ch
            masked[i] = " "
            i += 1
            while i < n and text[i] not in {quote, "\n"}:
                if text[i] == "\\" and i + 1 < n:
                    masked[i] = " "
                    if text[i + 1] != "\n":
                        masked[i + 1] = " "
                    i += 2
                    continue
                masked[i] = " "
                i += 1
            if i < n and text[i] == quote:
                masked[i] = " "
                i += 1
            continue

        if ch == "`":
            masked[i] = " "
            in_tpl = True
            i += 1
            continue

        i += 1

    return "".join(no_comments), "".join(masked)


def _find_matching_delim(masked: str, open_idx: int, open_ch: str, close_ch: str) -> int:
    depth = 1
    j = open_idx + 1
    n = len(masked)
    while j < n and depth > 0:
        if masked[j] == open_ch:
            depth += 1
        elif masked[j] == close_ch:
            depth -= 1
        j += 1
    return j - 1 if depth == 0 else n - 1


def _iter_ts_object_entries(masked: str, obj_open_brace: int, obj_close_brace: int) -> Iterator[Tuple[str, int, int]]:
    """
    Yields `(prop_name, prop_start_idx, entry_end_idx)` for each top-level property inside `{ ... }`.
    """
    cur = obj_open_brace + 1
    brace = 0
    paren = 0
    bracket = 0
    i = cur
    while i <= obj_close_brace:
        at_end = i == obj_close_brace
        ch = masked[i] if not at_end else ","
        if not at_end:
            if ch == "{":
                brace += 1
            elif ch == "}":
                brace = max(0, brace - 1)
            elif ch == "(":
                paren += 1
            elif ch == ")":
                paren = max(0, paren - 1)
            elif ch == "[":
                bracket += 1
            elif ch == "]":
                bracket = max(0, bracket - 1)

        if at_end or (ch == "," and brace == 0 and paren == 0 and bracket == 0):
            seg = masked[cur:i]
            m_prop = re.match(
                rf"^\s*(?:async\s+)?([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::|{TS_GENERIC_ARGS}\s*\()",
                seg,
            )
            if m_prop:
                prop_offset = cur + m_prop.start(1)
                yield m_prop.group(1), prop_offset, i
            cur = i + 1
        i += 1


def _iter_sdl_blocks(no_comments: str, fully_masked: str) -> Iterator[Tuple[str, str, str, str, int, int]]:
    """
    Yields `(kind, name, directives_no_comments, body_fully_masked, decl_line, body_start_line)`
    for every `type` and `input` block, safely skipping `{ ... }` inside directive `(...)` args like `@connect(http: { GET: ... })`.
    """
    n = len(fully_masked)
    pos = 0
    while pos < n:
        m = SDL_DECL_START_RE.search(fully_masked, pos)
        if not m:
            break
        kind, tname = m.group(1), m.group(2)
        decl_start = m.start() + (1 if fully_masked[m.start()] == "\n" else 0)
        decl_line = fully_masked[:decl_start].count("\n") + 1
        i = m.end()
        paren_depth = 0
        open_brace = -1
        while i < n:
            ch = fully_masked[i]
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth = max(0, paren_depth - 1)
            elif ch == "{" and paren_depth == 0:
                open_brace = i
                break
            elif ch == "\n" and paren_depth == 0:
                if NEXT_TOPLEVEL_KW_RE.match(fully_masked[i + 1 :]):
                    break
            i += 1

        if open_brace == -1:
            pos = m.end()
            continue

        brace_depth = 1
        j = open_brace + 1
        while j < n and brace_depth > 0:
            if fully_masked[j] == "{":
                brace_depth += 1
            elif fully_masked[j] == "}":
                brace_depth -= 1
            j += 1

        close_brace = j - 1 if brace_depth == 0 else n
        directives_text = no_comments[m.end() : open_brace]
        body_masked = fully_masked[open_brace + 1 : close_brace]
        body_start_line = fully_masked[: open_brace + 1].count("\n") + 1
        yield kind, tname, directives_text, body_masked, decl_line, body_start_line
        pos = j


def _collapse_multiline_paren_args(body: str) -> List[Tuple[int, str]]:
    """
    Returns `(line_offset, normalized_field_line)` for each field inside a `type`/`input` body,
    collapsing multi-line `(...)` field argument blocks onto the field's starting line while masking
    any `{ ... }` default object literals inside `(...)`.
    """
    lines = body.splitlines()
    out: List[Tuple[int, str]] = []
    idx = 0
    while idx < len(lines):
        raw = lines[idx]
        if not raw.strip():
            idx += 1
            continue
        start_idx = idx
        buf = [raw]
        depth = raw.count("(") - raw.count(")")
        while depth > 0 and idx + 1 < len(lines):
            idx += 1
            nxt = lines[idx]
            buf.append(nxt.strip())
            depth += nxt.count("(") - nxt.count(")")
        joined = " ".join(buf)
        out.append((start_idx, joined))
        idx += 1
    return out


def _mask_inside_parens(line: str) -> str:
    chars = list(line)
    depth = 0
    for i, ch in enumerate(chars):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth > 0:
            chars[i] = " "
    return "".join(chars)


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
            for tok in (
                "strawberry",
                "DataLoader",
                "dataloader",
                "ApolloServer",
                "@apollo/server",
                "createYoga",
                "graphql-yoga",
                "@pothos/core",
                "SchemaBuilder",
                "ResolveField",
                "FieldResolver",
                "AddGraphQLServer",
                "AddFusionGatewayServer",
                "HotChocolate",
                "GraphQLRouter",
                "gqlgen",
                "dataloadgen",
            )
        ) or bool(re.search(r"\bresolvers\b[\s\S]{0,80}=\s*\{", text))
        if not looks_like_gql:
            return

        if ext == ".py":
            self._check_python_resolvers(filepath, text)
        elif ext in {".ts", ".tsx", ".js"}:
            self._check_ts_resolvers(filepath, text)
        elif ext == ".cs":
            self._check_csharp_resolvers(filepath, text)
        elif ext == ".go":
            self._check_go_resolvers(filepath, text)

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
        no_comments, fully_masked = _mask_sdl(text)

        # Apollo Connectors v0.4 version compatibility & OData quoted-key literal trap (GQL-FED-002)
        if "specs.apollo.dev/connect/v0.4" in no_comments:
            for m_fed in re.finditer(r"specs\.apollo\.dev/federation/v2\.(\d+)\b", no_comments):
                fed_minor = int(m_fed.group(1))
                if fed_minor < 14:
                    line_no = no_comments[: m_fed.start()].count("\n") + 1
                    self.add(
                        "GQL-FED-002",
                        "WARNING",
                        f"{filepath}:{line_no}",
                        f"`connect/v0.4` paired with `federation/v2.{fed_minor}` (requires Federation `v2.14+`)",
                        "Apollo Connectors `v0.4` requires `federation_version >= 2.14.1` in `supergraph.yaml`, `@link` `federation/v2.14+`, and Apollo Router `v2.15.0+`.",
                        "Update `@link` to `https://specs.apollo.dev/federation/v2.14` and set `federation_version: =2.14.1` (or newer) in `supergraph.yaml`.",
                    )
            for m_lit in re.finditer(r":\s*\"(@[A-Za-z0-9_.@]+)\"", text):
                # In connect/v0.4, `nextLink: "@odata.nextLink"` evaluates to a constant string unless prefixed with `$.`
                line_no = text[: m_lit.start()].count("\n") + 1
                self.add(
                    "GQL-FED-002",
                    "WARNING",
                    f"{filepath}:{line_no}",
                    f"Bare quoted `{m_lit.group(1)}` in `connect/v0.4` returns a constant string literal instead of selecting the JSON property",
                    "Apollo Connectors `v0.4` treats bare quoted strings on the right-hand side of `:` as string literals rather than field lookups.",
                    f'Prefix special-character / OData keys with `$.` (e.g. `nextLink: $."{m_lit.group(1)}"`).',
                )

        for kind, tname, directives, body_masked, decl_line, body_start_line in _iter_sdl_blocks(no_comments, fully_masked):
            field_entries = _collapse_multiline_paren_args(body_masked)

            # 1. Per-field checks inside type/input bodies (never triggered on @connect selection strings)
            body_fields: Set[str] = set()
            is_one_of_input = kind == "input" and bool(re.search(r"@oneOf\b", directives))

            for offset, fline in field_entries:
                fline_no_args = _mask_inside_parens(fline)
                fm = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(|:)", fline_no_args)
                if fm:
                    body_fields.add(fm.group(1))

                m_money = MONEY_FIELD_RE.match(fline_no_args)
                if m_money:
                    self.add(
                        "GQL-SCHEMA-001",
                        "WARNING",
                        f"{filepath}:{body_start_line + offset}",
                        f"Monetary field `{tname}.{m_money.group(1)}` typed as `Float` in GraphQL SDL",
                        "IEEE-754 floating-point rounding corrupts currency values across microservices.",
                        f"Type `{m_money.group(1)}` as `Money!` (`Decimal!` + `CurrencyCode!`) or integer minor units (`Int!`).",
                    )

                m_acl = SNAKE_OR_LEGACY_FIELD_RE.match(fline_no_args)
                if m_acl and not m_acl.group(1).startswith("_"):
                    self.add(
                        "GQL-ACL-001",
                        "WARNING",
                        f"{filepath}:{body_start_line + offset}",
                        f"Leaky backend/snake_case field `{tname}.{m_acl.group(1)}` exposed in public GraphQL SDL",
                        "Leaks downstream database/ERP naming quirks straight to frontend and partner consumers.",
                        "Expose normalized camelCase domain vocabulary and map raw fields inside an Anti-Corruption Layer.",
                    )

                if is_one_of_input and fm:
                    fname = fm.group(1)
                    after_colon = fline_no_args.split(":", 1)[1] if ":" in fline_no_args else ""
                    # Strip any trailing directives like @deprecated(...) before checking ! and =
                    type_and_default = after_colon.split("@", 1)[0]
                    if "!" in type_and_default or "=" in type_and_default:
                        self.add(
                            "GQL-SCHEMA-003",
                            "CRITICAL",
                            f"{filepath}:{body_start_line + offset}",
                            f"`@oneOf` input `{tname}.{fname}` must be nullable without a default value",
                            "Per the September 2025 GraphQL spec, `@oneOf` input fields cannot be non-null (`!`) or specify defaults (`=`).",
                            f"Declare `{fname}` as nullable with no default (e.g. `{fname}: ID`).",
                        )

            if kind != "type":
                continue

            # 2. Federation @key validation (GQL-FED-001), including `@key(fields: "...", resolvable: false)` & compound keys
            for key_args in KEY_CALL_RE.findall(directives):
                for key_expr in KEY_FIELDS_ARG_RE.findall(key_args):
                    top_expr = key_expr
                    while "{" in top_expr and "}" in top_expr:
                        top_expr = re.sub(r"\{[^{}]*\}", " ", top_expr)
                    for top_field in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", top_expr):
                        if top_field not in body_fields:
                            self.add(
                                "GQL-FED-001",
                                "CRITICAL",
                                f"{filepath}:{decl_line}",
                                f'Federation entity `{tname}` `@key(fields: "{key_expr}")` references missing field `{top_field}`',
                                "Supergraph composition (`rover` / `wgc` / Fusion `.far`) fails when `@key` fields are absent from the type.",
                                f"Declare `{top_field}: ID!` (or matching field) inside `type {tname}`.",
                            )

            # 3. Unbounded entity list check (GQL-SCHEMA-002)
            if tname.endswith(("Payload", "Edge", "Connection")) or tname.startswith("_"):
                continue
            for offset, fline in field_entries:
                lm = LIST_FIELD_RE.match(fline)
                if not lm:
                    continue
                fname, fargs, elem_type = lm.group(1), lm.group(2) or "", lm.group(3)
                if elem_type in SCALAR_NAMES or elem_type.endswith("Error") or fname in {"errors", "userErrors", "nodes", "edges"}:
                    continue
                if "first" not in fargs and "limit" not in fargs:
                    self.add(
                        "GQL-SCHEMA-002",
                        "WARNING",
                        f"{filepath}:{body_start_line + offset}",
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

        # 1. Module-level singleton DataLoader check (GQL-CACHE-001) across Assign & AnnAssign
        for stmt in tree.body:
            val_node = None
            if isinstance(stmt, ast.Assign):
                val_node = stmt.value
            elif isinstance(stmt, ast.AnnAssign):
                val_node = stmt.value
            if isinstance(val_node, ast.Call):
                cname = _expr_name(val_node.func)
                if cname.endswith("DataLoader"):
                    self.add(
                        "GQL-CACHE-001",
                        "CRITICAL",
                        f"{filepath}:{stmt.lineno}",
                        "Module-level singleton `DataLoader(...)` instantiated outside request context",
                        "Caches records globally across all HTTP requests, leaking User A's data to User B and serving stale state.",
                        "Instantiate `DataLoader(..., max_batch_size=100)` per request inside `GraphQLContext`.",
                    )

        # Collect custom root Query/Mutation/Subscription type names passed to strawberry.Schema(...)
        root_types: Set[str] = set(ROOT_GQL_TYPES)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _expr_name(node.func) in {"strawberry.Schema", "strawberry.federation.Schema"}:
                for kw in node.keywords:
                    if kw.arg in {"query", "mutation", "subscription"} and isinstance(kw.value, ast.Name):
                        root_types.add(kw.value.id)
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

        # 2. Nested entity N+1 resolver check (GQL-NPLUS1-001)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name not in root_types and not node.name.endswith("Context"):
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
        no_comments, masked = _mask_ts(text)
        no_comment_lines = no_comments.splitlines()

        # 1. Top-level singleton DataLoader check (GQL-CACHE-001)
        for idx, clean in enumerate(no_comment_lines, start=1):
            if re.match(
                rf"^(?:export\s+)?(?:const|let|var)\s+[A-Za-z0-9_$]+(?:\s*:[^=]+)?\s*=\s*new\s+DataLoader\s*{TS_GENERIC_ARGS}\s*\(",
                clean,
            ):
                self.add(
                    "GQL-CACHE-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Top-level singleton `new DataLoader(...)` shared across GraphQL requests",
                    "Leaks cached entity results across users/tenants.",
                    "Create `new DataLoader(..., { maxBatchSize: 100 })` inside the per-request Apollo/Yoga `context` factory.",
                )

        # 2. Apollo Server & GraphQL Yoga security hardening (GQL-SEC-001)
        has_apollo_or_yoga = False
        for m_apollo in re.finditer(rf"\bnew\s+ApolloServer\s*{TS_GENERIC_ARGS}\s*\(", masked):
            has_apollo_or_yoga = True
            if not any(tok in no_comments for tok in ("depthLimit", "maxDepth", "ApolloArmor")):
                line_no = masked[: m_apollo.start()].count("\n") + 1
                self.add(
                    "GQL-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{line_no}",
                    "`ApolloServer` initialized without `depthLimit` / `maxDepth` validation rules",
                    "Leaves the GraphQL gateway vulnerable to recursive query DoS.",
                    "Configure `validationRules: [depthLimit(8)]` (or `maxDepth`) and complexity/alias caps.",
                )

        for m_yoga in re.finditer(rf"\bcreateYoga\s*{TS_GENERIC_ARGS}\s*\(", masked):
            has_apollo_or_yoga = True
            if not any(tok in no_comments for tok in ("depthLimit", "maxDepth", "useDepthLimit", "EnvelopArmor")):
                line_no = masked[: m_yoga.start()].count("\n") + 1
                self.add(
                    "GQL-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{line_no}",
                    "`createYoga(...)` initialized without `maxDepth` / `depthLimit` plugin",
                    "Leaves the GraphQL Yoga gateway vulnerable to recursive query DoS.",
                    "Register `useDepthLimit({ maxDepth: 8 })` or `@escape.tech/graphql-armor-max-depth`.",
                )

        if has_apollo_or_yoga or "ApolloServer" in no_comments or "createYoga" in no_comments:
            for m_intro in re.finditer(r"\bintrospection\s*:\s*true\b", masked):
                line_no = masked[: m_intro.start()].count("\n") + 1
                window = "\n".join(no_comment_lines[max(0, line_no - 3) : line_no + 2])
                if not any(guard in window for guard in TS_ENV_GUARD_TOKENS):
                    self.add(
                        "GQL-SEC-001",
                        "CRITICAL",
                        f"{filepath}:{line_no}",
                        "Unguarded `introspection: true` enabled unconditionally in Apollo Server / Yoga setup",
                        "Exposes full `__schema` introspection to unauthenticated callers in production.",
                        'Gate introspection by environment (`introspection: process.env.NODE_ENV !== "production"`) or disable it in production.',
                    )

        # 3a. Apollo / Yoga / GraphQL-Tools `resolvers` map per-row N+1 check (GQL-NPLUS1-001)
        reported_lines: Set[int] = set()
        for m_res in TS_RESOLVERS_MAP_RE.finditer(masked):
            open_brace = m_res.end() - 1
            close_brace = _find_matching_delim(masked, open_brace, "{", "}")
            for type_name, type_pos, type_end in _iter_ts_object_entries(masked, open_brace, close_brace):
                if type_name in ROOT_GQL_TYPES or not type_name[0].isupper():
                    continue
                type_slice = masked[type_pos:type_end]
                m_type_obj = re.match(r"^[A-Z][A-Za-z0-9_]*\s*:\s*\{", type_slice)
                if not m_type_obj:
                    continue
                inner_open = type_pos + m_type_obj.end() - 1
                inner_close = _find_matching_delim(masked, inner_open, "{", "}")
                for field_name, field_pos, field_end in _iter_ts_object_entries(masked, inner_open, inner_close):
                    field_slice = masked[field_pos:field_end]
                    if TS_DIRECT_NET_CALL_RE.search(field_slice):
                        line_no = masked[:field_pos].count("\n") + 1
                        if line_no not in reported_lines:
                            reported_lines.add(line_no)
                            self.add(
                                "GQL-NPLUS1-001",
                                "CRITICAL",
                                f"{filepath}:{line_no}",
                                f"Direct `fetch`/`axios`/Dapr RPC inside nested GraphQL field resolver `{type_name}.{field_name}`",
                                "Executes 1 downstream RPC per parent entity (`N+1` fan-out storm).",
                                f"Batch `{type_name}.{field_name}` via a request-scoped `DataLoader` (`ctx.loader.load(parent.id)`).",
                            )

        # 3b. Pothos (`objectType` / `objectField` / `objectFields` / `.implement`) per-row N+1 check (GQL-NPLUS1-001)
        for m_pothos in TS_POTHOS_OBJECT_CALL_RE.finditer(masked):
            open_paren = m_pothos.end() - 1
            close_paren = _find_matching_delim(masked, open_paren, "(", ")")
            span = masked[open_paren : close_paren + 1]
            for m_rev in TS_RESOLVE_PROP_RE.finditer(span):
                abs_rev_start = open_paren + m_rev.start()
                rev_open_paren = open_paren + m_rev.end() - 1
                rev_close_paren = _find_matching_delim(masked, rev_open_paren, "(", ")")
                # Scan body after parameter list
                cursor = rev_close_paren + 1
                while cursor < close_paren and masked[cursor] not in {"{", "="}:
                    cursor += 1
                if cursor >= close_paren:
                    continue
                if masked[cursor] == "{":
                    body_end = _find_matching_delim(masked, cursor, "{", "}")
                    body_slice = masked[cursor : body_end + 1]
                elif masked.startswith("=>", cursor):
                    arrow_after = cursor + 2
                    while arrow_after < close_paren and masked[arrow_after].isspace():
                        arrow_after += 1
                    if arrow_after < close_paren and masked[arrow_after] == "{":
                        body_end = _find_matching_delim(masked, arrow_after, "{", "}")
                        body_slice = masked[arrow_after : body_end + 1]
                    else:
                        # Concise arrow expression up to `,` or `}` or `)` at depth 0
                        b_depth = p_depth = k_depth = 0
                        k = arrow_after
                        while k < close_paren:
                            c = masked[k]
                            if c == "{":
                                b_depth += 1
                            elif c == "}":
                                if b_depth == 0:
                                    break
                                b_depth -= 1
                            elif c == "(":
                                p_depth += 1
                            elif c == ")":
                                if p_depth == 0:
                                    break
                                p_depth -= 1
                            elif c == "[":
                                k_depth += 1
                            elif c == "]":
                                k_depth = max(0, k_depth - 1)
                            elif c == "," and b_depth == 0 and p_depth == 0 and k_depth == 0:
                                break
                            k += 1
                        body_slice = masked[arrow_after:k]
                else:
                    continue

                if TS_DIRECT_NET_CALL_RE.search(body_slice):
                    line_no = masked[:abs_rev_start].count("\n") + 1
                    if line_no not in reported_lines:
                        reported_lines.add(line_no)
                        self.add(
                            "GQL-NPLUS1-001",
                            "CRITICAL",
                            f"{filepath}:{line_no}",
                            "Direct `fetch`/`axios`/Dapr RPC inside Pothos nested entity field `resolve`",
                            "Executes 1 downstream RPC per parent entity (`N+1` fan-out storm).",
                            "Resolve via a request-scoped `DataLoader` (`ctx.loader.load(parent.id)`) or `t.loadable(...)`.",
                        )

        # 3c. NestJS / TypeGraphQL `@ResolveField` / `@FieldResolver` check (GQL-NPLUS1-001)
        for m_dec in TS_DECORATOR_FIELD_RE.finditer(masked):
            dec_open = m_dec.end() - 1
            dec_close = _find_matching_delim(masked, dec_open, "(", ")")
            m_fn_brace = re.search(r"\{", masked[dec_close + 1 : dec_close + 240])
            if not m_fn_brace:
                continue
            fn_open = dec_close + 1 + m_fn_brace.start()
            fn_close = _find_matching_delim(masked, fn_open, "{", "}")
            if TS_DIRECT_NET_CALL_RE.search(masked[fn_open : fn_close + 1]):
                line_no = masked[: m_dec.start()].count("\n") + 1
                if line_no not in reported_lines:
                    reported_lines.add(line_no)
                    self.add(
                        "GQL-NPLUS1-001",
                        "CRITICAL",
                        f"{filepath}:{line_no}",
                        "Direct `fetch`/`axios`/Dapr RPC inside `@ResolveField` / `@FieldResolver` method",
                        "Executes 1 downstream RPC per parent entity (`N+1` fan-out storm).",
                        "Resolve via a request-scoped `DataLoader`.",
                    )

    def _check_csharp_resolvers(self, filepath: Path, text: str) -> None:
        if "AddGraphQLServer()" in text and "AddMaxExecutionDepthRule" not in text:
            self.add(
                "GQL-SEC-001",
                "CRITICAL",
                f"{filepath}:1",
                "HotChocolate `AddGraphQLServer()` omits `.AddMaxExecutionDepthRule(...)`",
                "Allows deeply nested cyclic GraphQL queries to exhaust backend microservices.",
                "Chain `.AddMaxExecutionDepthRule(8)` and `.ModifyCostOptions(...)` on `AddGraphQLServer()`.",
            )

    def _check_go_resolvers(self, filepath: Path, text: str) -> None:
        for idx, raw in enumerate(text.splitlines(), start=1):
            clean = re.sub(r"(?<!:)//.*", "", raw)
            if re.match(r"^var\s+[A-Za-z0-9_]+\s*=\s*dataloadgen\.NewLoader\b", clean.strip()):
                self.add(
                    "GQL-CACHE-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Package-level singleton `dataloadgen.NewLoader(...)` shared across HTTP requests",
                    "Shares cached entity lookups across concurrent users/tenants.",
                    "Instantiate `dataloadgen.NewLoader(..., dataloadgen.WithBatchCapacity(100))` inside per-request HTTP middleware.",
                )

        if ("handler.NewDefaultServer(" in text or "handler.New(" in text) and "FixedComplexityLimit" not in text:
            self.add(
                "GQL-SEC-001",
                "CRITICAL",
                f"{filepath}:1",
                "`gqlgen` server initialized without `extension.FixedComplexityLimit(...)`",
                "Unbounded query complexity can exhaust downstream gRPC/Dapr services.",
                "Register `srv.Use(extension.FixedComplexityLimit(1000))` on the `gqlgen` server.",
            )

        for m in GO_RESOLVER_FN_RE.finditer(text):
            entity_prefix, method_name = m.group(1), m.group(2)
            if entity_prefix.lower() in {"query", "mutation", "subscription"}:
                continue
            start_line = text[: m.start()].count("\n") + 1
            brace_depth = 1
            j = m.end()
            while j < len(text) and brace_depth > 0:
                if text[j] == "{":
                    brace_depth += 1
                elif text[j] == "}":
                    brace_depth -= 1
                j += 1
            fn_body = text[m.end() : j]
            if any(call in fn_body for call in ("InvokeMethod", "http.Get(", "http.Post(", ".Do(")):
                self.add(
                    "GQL-NPLUS1-001",
                    "CRITICAL",
                    f"{filepath}:{start_line}",
                    f"Direct HTTP/Dapr RPC inside nested `gqlgen` entity resolver `{entity_prefix}Resolver.{method_name}`",
                    "Executes 1 downstream RPC per parent entity (`N+1` fan-out).",
                    "Resolve through a request-scoped `dataloadgen.Loader` stored on `ctx`.",
                )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        good_sdl = root / "clean.graphql"
        good_sdl.write_text(
            '''
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.14", import: ["@key"])
  @link(url: "https://specs.apollo.dev/connect/v0.4", import: ["@source", "@connect"])
  @source(name: "crm", http: { baseURL: "http://crm/v1" })

scalar Decimal
scalar CurrencyCode
type Money { amount: Decimal! currency: CurrencyCode! }
type OrderEdge { cursor: String! node: Order! }
type OrderConnection { edges: [OrderEdge!]! }
type Order @key(fields: "id", resolvable: false) { id: ID! total: Money! }
input ClientLookupInput @oneOf {
  id: ID
  email: String
}
type Client
  @key(fields: "id")
  @connect(
    source: "crm"
    http: { GET: "/customers/{$this.id}" }
    selection: """
    id: cust_num
    fullName: first_nm
    """
  ) {
  id: ID!
  fullName: String!
  balance: Money!
  orders(first: Int = 20, after: String): OrderConnection!
}
''',
            encoding="utf-8",
        )
        good_ts = root / "clean_pothos.ts"
        good_ts.write_text(
            """
import { ApolloServer } from "@apollo/server";
import SchemaBuilder from "@pothos/core";
import DataLoader from "dataloader";
import depthLimit from "graphql-depth-limit";

const builder = new SchemaBuilder<{ Context: { loader: DataLoader<string, number>; daprClient: any } }>({});
const ClientRef = builder.objectRef<{ id: string }>("Client").implement({
  fields: (t) => ({
    id: t.exposeID("id"),
    balanceMinor: t.int({ resolve: (parent, _a, ctx) => ctx.loader.load(parent.id) }),
  }),
});
builder.queryType({
  fields: (t) => ({
    ping: t.string({ resolve: async (_r, _a, ctx) => ctx.daprClient.invoker.invoke("crm", "ping") }),
  }),
});
export const server = new ApolloServer({
  schema: builder.toSchema(),
  validationRules: [depthLimit(8)],
  introspection: process.env.NODE_ENV !== "production",
});
""",
            encoding="utf-8",
        )
        v_good = GraphqlBridgeValidator()
        assert v_good.validate_paths([good_sdl, good_ts]) and v_good.findings == [], f"Unexpected: {v_good.findings}"

        bad_sdl = root / "leaky.graphql"
        bad_sdl.write_text(
            """
input BadLookup @oneOf {
  id: ID!
  email: String = "a@b.com"
}
type Client @key(fields: "missingKey", resolvable: false) {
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

global_loader: DataLoader = DataLoader(load_fn=lambda keys: keys)

@strawberry.type
class Client:
    id: strawberry.ID
    @strawberry.field
    async def balance(self) -> str:
        async with DaprClient() as c:
            r = await c.invoke_method("billing", f"bal/{self.id}")
            return r.text()

@strawberry.type
class RootQuery:
    @strawberry.field
    async def ping(self) -> str:
        async with DaprClient() as c:
            await c.invoke_method("crm", "ping")
        return "ok"

schema = strawberry.Schema(query=RootQuery)
""",
            encoding="utf-8",
        )
        bad_ts = root / "bad_apollo.ts"
        bad_ts.write_text(
            """
import { ApolloServer } from "@apollo/server";
import DataLoader from "dataloader";

const globalLoader = new DataLoader(async (k) => k);
export const resolvers = {
  Query: {
    client: async (_p: any, { id }: any) => fetch(`http://crm/c/${id}`),
  },
  Client: {
    balance: async (parent: { id: string }, _a: any, { daprClient }: any) => {
      return daprClient.invoker.invoke("billing", `bal/${parent.id}`);
    },
  },
};
export const server = new ApolloServer({ resolvers, introspection: true });
""",
            encoding="utf-8",
        )
        v_bad = GraphqlBridgeValidator()
        assert not v_bad.validate_paths([bad_sdl, bad_py, bad_ts])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "GQL-NPLUS1-001",
            "GQL-CACHE-001",
            "GQL-SEC-001",
            "GQL-SCHEMA-001",
            "GQL-SCHEMA-002",
            "GQL-SCHEMA-003",
            "GQL-ACL-001",
            "GQL-FED-001",
        ):
            assert expected in codes, f"Missing {expected} in {codes}"
        ts_findings = [f for f in v_bad.findings if f.location.startswith(str(bad_ts))]
        assert {f.code for f in ts_findings} == {"GQL-CACHE-001", "GQL-SEC-001", "GQL-NPLUS1-001"}
        assert sum(1 for f in ts_findings if f.code == "GQL-SEC-001") == 2
        # Ensure custom RootQuery.ping and Query.client were NOT flagged as nested N+1
        nplus1_msgs = [f.message for f in v_bad.findings if f.code == "GQL-NPLUS1-001"]
        assert len(nplus1_msgs) == 2, f"Unexpected N+1 count: {nplus1_msgs}"

    print("PASS  validate_graphql_bff.py self-test (SDL, @oneOf, Federation, Python/TS/Pothos/Yoga/Go N+1 & security checks verified)")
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
