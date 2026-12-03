---
description: "Migrate SPA localStorage bearer tokens to a zero-XSS Backend-for-Frontend (BFF) with HttpOnly Secure cookies"
---

# `/auth-zerotrust:bff` - Migrate SPA `localStorage` Tokens to BFF

Replace XSS-exposed `localStorage` tokens (`AUTH-STORAGE-001`) with a thin Backend-for-Frontend handling OAuth 2.1 + PKCE code exchange, refresh rotation, and `__Host-` `HttpOnly; Secure; SameSite=Lax` cookies.
