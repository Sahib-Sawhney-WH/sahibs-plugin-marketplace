---
name: auth-passkeys-and-session-hygiene
description: "Implement phishing-resistant WebAuthn / Passkey registration and authentication ceremonies, single-use challenges, rpId/origin binding, and BFF cookie CSRF protection."
---

# Passkeys (`WebAuthn`) & Zero-Trust Session Hygiene

Protect interactive logins against phishing, replay, session fixation, and CSRF.

---

## Mandatory Ceremony Invariants

1. **Single-Use Cryptographic Challenges (`>= 16` random bytes, `<= 5m` TTL)**:
   - Store the generated challenge server-side keyed to the ceremony session and **delete it atomically** upon verification so challenges can never be replayed.
2. **Exact `rpId` & `origin` Verification**:
   - Verify `clientDataJSON.origin === "https://app.example.com"` and `rpIdHash === SHA256("app.example.com")` (never derive expected `origin` from the unverified `Origin` request header!).
3. **Session Rotation on Privilege Change**:
   - Regenerate the session ID immediately after login, Passkey step-up, or MFA elevation, and set `HttpOnly; Secure; SameSite=Lax; Path=/` (`__Host-` cookie prefix when domain-scoped).
