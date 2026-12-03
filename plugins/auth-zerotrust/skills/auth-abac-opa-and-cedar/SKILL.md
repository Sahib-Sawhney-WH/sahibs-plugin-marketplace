---
name: auth-abac-opa-and-cedar
description: "Author fail-closed OPA Rego v1 (import rego.v1, default allow := false) and Cedar (permit/forbid) policies and verify models via check_authz_model.py."
---

# Policy-as-Code ABAC (`OPA Rego v1` & `Cedar`)

Write deterministic, fail-closed authorization policies with unit tests and static model verification.

---

## 1. OPA Rego `v1` (`AUTH-POL-001`)

```rego
package authz.orders

import rego.v1

default allow := false

allow if {
    input.subject.tenant_id == input.resource.tenant_id
    "orders:read" in input.subject.scopes
}

allow if {
    "platform:admin" in input.subject.roles
    not input.resource.legal_hold
}
```

## 2. Cedar (`forbid` Overrides `permit`)

```cedar
permit (
    principal,
    action == Action::"ViewOrder",
    resource
)
when {
    principal.tenantId == resource.tenantId
};

forbid (
    principal,
    action,
    resource
)
when {
    principal.isSuspended == true
};
```
