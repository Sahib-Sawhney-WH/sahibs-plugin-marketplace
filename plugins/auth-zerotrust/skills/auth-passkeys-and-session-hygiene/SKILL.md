---
name: auth-passkeys-and-session-hygiene
description: "Implement phishing-resistant WebAuthn / Passkey registration and authentication ceremonies, single-use challenges, signCount clone detection, and BFF cookie CSRF protection."
---

# Passkeys (`WebAuthn`) & Zero-Trust Session Hygiene

Protect interactive authentication and step-up flows against phishing, assertion replay, cloned authenticators, session fixation, and CSRF.

## References
- **Working `@simplewebauthn/server` registration & assertion ceremonies**: [obo-passkeys-and-postgres-rls-blueprints.md](../auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md)
- **Refresh-token rotation, reuse revocation & forbidden session patterns**: [version-matrix-idp-comparison-and-forbidden-patterns.md](../auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md)

---

## Mandatory Ceremony & Session Invariants

1. **Single-Use Ceremony-Bound Challenges (`>= 32` random bytes, `<= 300s` TTL)**:
   - Bind challenges to both ceremony type (`webauthn:reg:<uid>` vs `webauthn:authn:<sid>`) and caller session, and consume them atomically (`GETDEL` / `DELETE ... RETURNING`) before verifying the response so challenges can never be replayed.
2. **Server-Pinned `rpId` & `origin` + User Verification**:
   - Verify `expectedOrigin === "https://app.example.com"` and `expectedRPID === "app.example.com"` from immutable server configuration (never derive expected `origin` from the unverified `Origin` or `Host` request header) and require `userVerification: "required"` (`uv` flag).
3. **Authenticator `signCount` Progression & Clone Detection**:
   - When stored `counter > 0` or assertion `newCounter > 0`, require strict progression (`newCounter > storedCounter`). If `newCounter <= storedCounter`, quarantine the credential, emit a high-severity clone alert, and reject the login; otherwise persist `newCounter` atomically.
4. **Session Rotation, `__Host-` Prefix & CSRF Defense**:
   - Regenerate the session ID immediately after Passkey login or step-up elevation, set `__Host-session` (`HttpOnly; Secure; SameSite=Lax; Path=/`, **never** set a `Domain` attribute on `__Host-`; use `__Secure-` only when cross-subdomain scoping is required), and verify `Sec-Fetch-Site` + CSRF tokens on state-changing BFF endpoints.
