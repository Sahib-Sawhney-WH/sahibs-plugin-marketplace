---
description: "Harden an MCP server with OAuth 2.1 Resource Server metadata (RFC 9728 & RFC 8707 audience checks), Origin/CORS guards, anti-confused-deputy rules, and IP-pinned SSRF defense"
---

# `/mcp-forge:auth` - OAuth 2.1 & Zero-Trust MCP Hardening

Apply zero-trust authentication, authorization, and sandboxing controls from `mcp-auth-and-security` to the target MCP server.

## Execution Checklist
1. **Classify Deployment Exposure**:
   - **Local HTTP**: Bind strictly to `127.0.0.1`, validate `Host` and `Origin` against an explicit allowlist, and never pair wildcard CORS (`*`) with `credentials: true` (`MCP-SEC-001`).
   - **Remote HTTP (`0.0.0.0` / Ingress)**: Act as an OAuth 2.1 Resource Server (`RFC 9728` + `RFC 8707` + CIMD).
2. **Implement OAuth 2.1 Protected Resource Metadata & Token Verification**:
   - Serve `GET /.well-known/oauth-protected-resource` returning `resource`, `authorization_servers`, and `scopes_supported`.
   - Return `401 Unauthorized` (or `403` `insufficient_scope`) with `WWW-Authenticate: Bearer resource_metadata="..."`.
   - Verify JWT signature via JWKS, `iss`, `exp`, and exact `aud == "<canonical_mcp_url>"`, and reject unknown `MCP-Protocol-Version` headers with `400` / `UnsupportedProtocolVersionError`.
3. **Eliminate Confused-Deputy Token Passthrough (`MCP-SEC-002`)**:
   - Never pass client `Authorization` headers (either inline or via local variables like `tok = request.headers.get("Authorization")`) to upstream HTTP calls; use OBO (`RFC 8693`) or dedicated service credentials.
4. **Enforce Filesystem Containment & Transport-Pinned SSRF Guards (`MCP-SEC-003`)**:
   - Canonicalize file paths with `candidate.resolve().is_relative_to(WORKSPACE_ROOT)`.
   - Pin validated public IPs at the HTTP transport/request layer (`Host` header + TLS `sni_hostname` + `follow_redirects=False`) so `TTL=0` DNS rebinding cannot pivot to `169.254.169.254` or `127.0.0.1`.
5. **Verify Hardening**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` to confirm zero `MCP-SEC-*` or `MCP-CFG-001` findings.
