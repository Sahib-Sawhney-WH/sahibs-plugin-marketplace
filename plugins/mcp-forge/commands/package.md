---
description: "Package an MCP server for distribution via uvx, npx, distroless Docker, secret-free .mcp.json, and MCP Registry server.json"
---

# `/mcp-forge:package` - Package & Publish MCP Server

Prepare zero-secret local client manifests, CLI package entrypoints, and Official MCP Registry metadata using `mcp-skills-prompts-and-resources`.

## Execution Checklist
1. **Configure Single-Command CLI Entrypoints**:
   - **Python (`uvx`)**: Declare `[project.scripts]` in `pyproject.toml` pointing to `main()` (`mcp.run(transport="stdio")` using `from mcp.server import MCPServer`).
   - **TypeScript (`npx`)**: Add `"bin"` in `package.json`, `#!/usr/bin/env node` shebang, and ensure `stdout` never prints npm/dotenv startup banners (`MCP-PROTO-001`).
   - **OCI / Docker**: Use a multi-stage build into a non-root (`USER 65532:65532`), read-only rootfs image with `MCP_TRANSPORT=streamable-http`.
2. **Generate Secret-Free `.mcp.json` & `.vscode/mcp.json` (`MCP-CFG-001`)**:
   - Reference all API keys, tokens, and passwords strictly via `${ENV_VAR}` placeholders - never commit plaintext values.
3. **Author Official MCP Registry `server.json`**:
   - Set `name` (`io.github.<org>/<server>`), semantic `version`, `packages` (`pypi`, `npm`, or `oci`), and `environmentVariables`.
   - Mark sensitive variables `"isSecret": true` and omit `default` / `value` fields.
4. **Validate Manifests & Entrypoint Purity**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` to confirm zero `MCP-CFG-001` or `MCP-SDK-001` findings.
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" -- <packaged_cmd>` to verify clean cold-start handshake.
