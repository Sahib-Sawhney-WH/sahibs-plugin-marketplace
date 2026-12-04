---
description: "Implement phishing-resistant Passkey / WebAuthn registration and login ceremonies with single-use challenges and rpId pinning"
---

# `/auth-zerotrust:passkeys` - WebAuthn / Passkey Ceremonies

Implement phishing-resistant WebAuthn Level 2/3 Passkey registration and authentication ceremonies in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-passkeys-and-session-hygiene/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md`:

## Ceremony Checklist

- [ ] **1. Generate Single-Use Ceremony-Bound Challenges**:
  - Mint `>= 32` cryptographically random bytes per ceremony, store server-side with `<= 300s` TTL bound to ceremony type (`registration` vs `authentication`) and session/user handle, and atomically delete (`GETDEL` / `DELETE ... RETURNING`) on first verification attempt.
- [ ] **2. Pin Expected `rpId` & `origin` Server-Side**:
  - Verify `expectedRPID` and `expectedOrigin` against immutable server configuration (`https://app.example.com`), never reading expected origin from the unverified `Origin` or `Host` HTTP request header.
- [ ] **3. Require User Verification & Attestation/Credential Hygiene**:
  - Enforce `userVerification: "required"` (or `"preferred"` with `uv` flag policy check), store credential `id`, public key, `transports`, `aaguid`, and `backedUp` (`BE`/`BS`) flags, and pass `excludeCredentials` during registration.
- [ ] **4. Enforce `signCount` Progression & Clone Detection**:
  - During authentication, when stored `signCount > 0` or assertion `newCounter > 0`, verify `newCounter > storedCounter`; if `newCounter <= storedCounter`, block login, mark the credential for clone investigation, and emit a security alert; otherwise persist `newCounter`.
- [ ] **5. Rotate Session ID & Cookie Attributes Post-Ceremony**:
  - Regenerate the session identifier upon Passkey login or step-up elevation and set `__Host-session` (`HttpOnly; Secure; SameSite=Lax; Path=/`, no `Domain`).
