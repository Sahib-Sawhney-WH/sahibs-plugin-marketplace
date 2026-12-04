---
name: mcp-auth-and-security
description: "Harden MCP 2026-07-28 & 2025-11-25 servers with OAuth 2.1 Resource Server metadata (RFC 9728, RFC 8707 audience checks, CIMD), anti-confused-deputy token isolation, CORS/Origin guards, path containment, and IP-pinned SSRF defense."
---

# MCP OAuth 2.1 Authorization & Zero-Trust Hardening (`2026-07-28` & `2025-11-25`)

Secure local and remote MCP servers against variable-mediated token passthrough, confused-deputy privilege escalation, DNS rebinding (both inbound `Origin`/`Host` and outbound SSRF), command/code injection, and path traversal.

## References
- **Security rules (`MCP-SEC-001..003`, `MCP-CFG-001`)**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)
- **Protocol versions & forbidden APIs**: [version-matrix-and-forbidden-apis.md](../mcp-forge-shared/references/version-matrix-and-forbidden-apis.md)

---

## 1. OAuth 2.1 Resource Server (`RFC 9728` + `RFC 8707` + CIMD)

Remote HTTP MCP servers act as **OAuth 2.1 Resource Servers**:
1. Serve `GET /.well-known/oauth-protected-resource` returning `resource` (your canonical MCP server URL, e.g. `https://mcp.example.com/mcp`), `authorization_servers` (RFC 8414 OAuth Server Metadata or OIDC Discovery), and `scopes_supported`.
2. Return `401 Unauthorized` (or `403 Forbidden` with `error="insufficient_scope"` for incremental scope step-up consent) with `WWW-Authenticate: Bearer resource_metadata="https://mcp.example.com/.well-known/oauth-protected-resource"`.
3. Prefer **OAuth Client ID Metadata Documents (CIMD)** over open Dynamic Client Registration, and validate JWT signature via JWKS, `iss`, `exp`, **and exact `aud` == `"https://mcp.example.com/mcp"`** (`RFC 8707` Resource Indicator).
4. Validate `MCP-Protocol-Version` (`2026-07-28` or `2025-11-25`, rejecting unknown versions with `400 Bad Request` / `UnsupportedProtocolVersionError`), and never pair wildcard CORS (`*`) with `credentials: true` (`MCP-SEC-001`).

## 2. Never Forward the Client's MCP Token (`MCP-SEC-002` - Including Local Variables!)

`validate_mcp_server.py` tracks both inline header forwarding and **local variable tainting** in Python and TypeScript:
```python
# FORBIDDEN (MCP-SEC-002): Even extracting to a local variable is a confused-deputy vulnerability!
tok = request.headers.get("Authorization")
resp = await http.get("https://api.downstream.internal/records", headers={"Authorization": tok})
```
**Correct Pattern**: Verify `aud` for your MCP server, then exchange the token via OAuth 2.0 **On-Behalf-Of (OBO)** (`RFC 8693`) or authenticate to downstream APIs using a dedicated, least-privilege Workload Identity.

## 3. Path Containment & Transport-Pinned Anti-Rebinding SSRF Defense (`MCP-SEC-003`)

> **Critical DNS-Rebinding Trap**: Never resolve a hostname with `socket.getaddrinfo(...)` and then pass the original hostname URL (`https://example.com/...`) to `httpx.get(...)` or `fetch(...)`. A second DNS lookup during `connect()` lets an attacker with a `TTL=0` DNS record rebind the hostname to `169.254.169.254` (cloud IMDS) or `127.0.0.1`! Always **pin the validated public IP at the transport/request layer** with an explicit `Host` header, TLS `sni_hostname`, and `follow_redirects=False` (or use a custom `httpcore.AsyncNetworkBackend` / `urllib3` resolver).

```python
import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse, urlunparse
import httpx

WORKSPACE_ROOT = Path("/srv/allowed-workspace").resolve()


def safe_resolve_path(user_rel_path: str) -> Path:
    candidate = (WORKSPACE_ROOT / user_rel_path).resolve()
    if not candidate.is_relative_to(WORKSPACE_ROOT):
        raise ValueError("Path escapes allowed workspace root")
    return candidate


def resolve_and_pin_public_ip(raw_url: str) -> tuple[str, str, str]:
    """Validate all resolved IPs are global public addresses and return (pinned_url, host_header, sni_host)."""
    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Only HTTPS URLs with a valid hostname are permitted")
    hostname = parsed.hostname
    port = parsed.port or 443
    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Cannot resolve hostname {hostname!r}") from exc
    if not addr_infos:
        raise ValueError(f"No DNS records resolved for {hostname!r}")

    pinned_ip: str | None = None
    for _fam, _type, _proto, _canon, sockaddr in addr_infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError(f"Private, loopback, link-local, and metadata IPs are blocked ({ip})")
        if pinned_ip is None:
            pinned_ip = str(ip)

    assert pinned_ip is not None
    ip_host = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
    pinned_netloc = f"{ip_host}:{port}"
    host_header = hostname if port == 443 else f"{hostname}:{port}"
    pinned_url = urlunparse(("https", pinned_netloc, parsed.path or "/", parsed.params, parsed.query, ""))
    return pinned_url, host_header, hostname


async def fetch_public_https_pinned(raw_url: str, client: httpx.AsyncClient) -> httpx.Response:
    """Connect directly to the validated public IP (zero second DNS lookup) while preserving TLS SNI & cert verification."""
    pinned_url, host_header, sni_host = resolve_and_pin_public_ip(raw_url)
    return await client.get(
        pinned_url,
        headers={"Host": host_header},
        extensions={"sni_hostname": sni_host},
        follow_redirects=False,
    )
```
