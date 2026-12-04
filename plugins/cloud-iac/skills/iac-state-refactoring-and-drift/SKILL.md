---
name: iac-state-refactoring-and-drift
description: "Refactor OpenTofu and Terraform modules without destroying stateful resources using declarative moved, import, and removed blocks plus deletion/purge protection."
---

# Zero-Destruction State Refactoring & Drift Remediation

Rename resources, split monolith state files into modular stacks, and adopt brownfield cloud resources safely through Git-reviewed `.tf` code instead of risky manual CLI state surgery.

## References
- **Version matrix, OpenTofu `1.11+` state encryption & forbidden state patterns**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)
- **Conftest OPA plan guardrails blocking stateful deletes & `.tftest.hcl` verification**: [gcp-testing-scanners-and-finops.md](../iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md)

---

## Declarative Refactoring Primitives

1. **Rename or Move Into a Module (`moved`)**:
   ```hcl
   moved {
     from = aws_db_instance.orders
     to   = module.orders_db.aws_db_instance.primary
   }
   ```
   Run `tofu plan` / `terraform plan` and verify **`0 to destroy`** before merging!

2. **Adopt Existing Cloud Resources (`import`)**:
   ```hcl
   import {
     to = azurerm_key_vault.core
     id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-prod/providers/Microsoft.KeyVault/vaults/kv-prod"
   }
   ```

3. **Detach Without Deleting (`removed`)**:
   ```hcl
   removed {
     from = aws_s3_bucket.shared_archive
     lifecycle { destroy = false }
   }
   ```
