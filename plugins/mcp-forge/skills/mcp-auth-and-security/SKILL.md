---
name: mcp-auth-and-security
description: "Harden MCP 2025-11-25 servers with OAuth 2.1 Resource Server metadata (RFC 9728, RFC 8707 audience checks, Client ID Metadata Documents), anti-confused-deputy token isolation, DNS-rebinding Origin/Host checks, path containment, and DNS-resolved SSRF defense."
---

# MCP OAuth 2.1 Authorization & Zero-Trust Hardening (`2025-11-25`)

Secure local and remote MCP servers against token passthrough, confused-deputy privilege escalation, DNS rebinding, path traversal, command injection, and indirect prompt injection.

## Reference
- **Security rules (`MCP-SEC-001..003`, `MCP-CFG-001`)**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)

---

## 1. OAuth 2.1 Resource Server (`RFC 9728` + `RFC 8707` + `2025-11-25` CIMD)

Remote HTTP MCP servers act as **OAuth 2.1 Resource Servers**:
1. Serve `GET /.well-known/oauth-protected-resource` returning `resource` (your canonical MCP server URL, e.g. `https://mcp.example.com/mcp`), `authorization_servers` (supporting both RFC 8414 OAuth Server Metadata and OpenID Connect Discovery `/.well-known/openid-configuration`), and `scopes_supported`.
2. Return `401 Unauthorized` (or `403 Forbidden` with `error="insufficient_scope"` for `2025-11-25` incremental scope step-up consent) with `WWW-Authenticate: Bearer resource_metadata="https://mcp.example.com/.well-known/oauth-protected-resource"`.
3. Prefer **OAuth Client ID Metadata Documents (CIMD)** (`2025-11-25`) over open Dynamic Client Registration where supported, and validate JWT signature via JWKS, `iss`, `exp`, **and exact `aud` == `"https://mcp.example.com/mcp"`** (`RFC 8707` Resource Indicator).
4. Enforce the `MCP-Protocol-Version` HTTP header on post-initialization Streamable HTTP requests (`400 Bad Request` on unsupported protocol versions).

## 2. Never Forward the Client's MCP Token (`MCP-SEC-002`)

**Forbidden Confused-Deputy Pattern**:
```python
# NEVER DO THIS: forwarding the MCP client's Authorization header to an upstream API!
resp = await http.get("https://api.downstream.internal/records", headers={"Authorization": request.headers["Authorization"]})
```
**Correct Pattern**: Validate the incoming token for your MCP server, then exchange it via OAuth 2.0 **On-Behalf-Of (OBO)** (`RFC 8693`) or use a dedicated, least-privilege Workload Identity for the upstream service.

## 3. Path Containment, DNS-Resolved SSRF & `READ_ONLY` Mode (`MCP-SEC-003`)

```python
import ipaddress
import socket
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
        raise ValueError("Only HTTPS URLs with a valid hostname are permitted")
    port = parsed.port or 443
    try:
        addr_infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Cannot resolve hostname {parsed.hostname!r}") from exc
    if not addr_infos:
        raise ValueError(f"No DNS records resolved for {parsed.hostname!r}")
    for _fam, _type, _proto, _canon, sockaddr in addr_infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if not ip.is_global:
            raise ValueError(f"Private, loopback, link-local, and metadata IPs are blocked ({ip})")
    return raw_url
```
