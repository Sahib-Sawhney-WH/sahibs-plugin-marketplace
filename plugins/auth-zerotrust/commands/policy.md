---
description: "Author fail-closed OPA Rego v1 (default allow := false) or Cedar (permit/forbid) authorization policies"
---

# `/auth-zerotrust:policy` - Policy-as-Code (`OPA Rego v1` & `Cedar`)

Write fail-closed OPA `.rego` (`default allow := false`, `import rego.v1` on OPA `0.x`) or `.cedar` authorization policies using `skills/auth-abac-opa-and-cedar/SKILL.md` and verify with `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-abac-opa-and-cedar/scripts/check_authz_model.py"`.
