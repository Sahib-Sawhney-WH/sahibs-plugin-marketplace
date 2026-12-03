---
description: "Harden an MCP server with OAuth 2.1 Resource Server metadata (RFC 9728 & RFC 8707 audience checks), Origin validation, anti-confused-deputy rules, and path/SSRF guards"
---

# `/mcp-forge:auth` - OAuth 2.1 & Zero-Trust MCP Hardening

Apply OAuth 2.1 and sandboxing controls from `skills/mcp-auth-and-security/SKILL.md`: serve `/.well-known/oauth-protected-resource`, validate `aud` (`RFC 8707`), eliminate client-token passthrough, enforce `127.0.0.1` + `Origin` on local servers, and verify with `validate_mcp_server.py`.
