---
name: mcp-forge-shared
description: "Shared MCP 2026-07-28 & 2025-11-25 protocol specification tables, SDK v2 canonical vs forbidden APIs, and MCP-* validator rule catalog referenced by sibling mcp-forge skills."
disable-model-invocation: true
user-invocable: false
---

# Shared MCP Forge Reference Library

Internal reference assets for sibling `mcp-forge` skills (`../mcp-forge-shared/...`):

- [protocol-2025-and-rule-catalog.md](./references/protocol-2025-and-rule-catalog.md) - MCP `2026-07-28` stateless core & `2025-11-25` stateful transport matrix, OAuth 2.1 `RFC 9728` / `RFC 8707` security rules, and the complete `MCP-*` static validator code catalog.
- [version-matrix-and-forbidden-apis.md](./references/version-matrix-and-forbidden-apis.md) - Full `2024-11-05` -> `2025-03-26` -> `2025-06-18` -> `2025-11-25` -> `2026-07-28` feature floors and Python `mcp` SDK v2 / TypeScript / C# / Go forbidden vs canonical APIs.
