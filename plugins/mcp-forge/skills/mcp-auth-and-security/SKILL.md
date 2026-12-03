---
name: mcp-auth-and-security
description: "Harden MCP servers with OAuth 2.1 Resource Server metadata (RFC 9728 & RFC 8707 audience checks), anti-confused-deputy token isolation, DNS-rebinding Origin checks, path containment, and SSRF defense."
---

# MCP OAuth 2.1 Authorization & Zero-Trust Hardening

Secure local and remote MCP servers against token passthrough, confused-deputy privilege escalation, DNS rebinding, path traversal, command injection, and indirect prompt injection.

## Reference
- **Security rules (`MCP-SEC-001..003`, `MCP-CFG-001`)**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)

---

## 1. OAuth 2.1 Resource Server (`RFC 9728` + `RFC 8707`)

Remote HTTP MCP servers act as **OAuth 2.1 Resource Servers**:
1. Serve `GET /.well-known/oauth-protected-resource` returning `resource` (your canonical MCP server URL, e.g. `https://mcp.example.com/mcp`), `authorization_servers`, and `scopes_supported`.
2. Return `401 Unauthorized` with `WWW-Authenticate: Bearer resource_metadata="https://mcp.example.com/.well-known/oauth-protected-resource"` when unauthenticated.
3. Validate JWT signature via JWKS, `iss`, `exp`, **and exact `aud` == `"https://mcp.example.com/mcp"`** (`RFC 8707` Resource Indicator).

## 2. Never Forward the Client's MCP Token (`MCP-SEC-002`)

**Forbidden Confused-Deputy Pattern**:
```python
# NEVER DO THIS: forwarding the MCP client's Authorization header to an upstream API!
resp = await http.get("https://api.downstream.internal/records", headers={"Authorization": request.headers["Authorization"]})
```
**Correct Pattern**: Validate the incoming token for your MCP server, then exchange it via OAuth 2.0 **On-Behalf-Of (OBO)** (`RFC 8693`) or use a dedicated, least-privilege Workload Identity for the upstream service.

## 3. Path Containment, SSRF & `READ_ONLY` Mode (`MCP-SEC-003`)

```python
import ipaddress
from pathlib import Path
from urllib.parse import urlparse

WORKSPACE_ROOT = Path("/srv/allowed-workspace").resolve()


def safe_resolve_path(user_rel_path: str) -> Path:
    candidate = (WORKSPACE_ROOT / user_rel_path).resolve()
    if not candidate.is_relative_to(WORKSPACE_ROOT):
        raise ValueError("Path escapes allowed workspace root")
    return candidate


def assert_public_https_url(raw_url: str) -> str:
    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Only HTTPS URLs are permitted")
    try:
        ip = ipaddress.ip_address(parsed.hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            raise ValueError("Private, loopback, and link-local IPs are blocked")
    except ValueError as exc:
        if "blocked" in str(exc):
            raise
    return raw_url
```
