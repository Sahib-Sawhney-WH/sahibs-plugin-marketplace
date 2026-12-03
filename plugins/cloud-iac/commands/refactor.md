---
description: "Refactor OpenTofu/Terraform resource addresses or split state safely with declarative moved, import, and removed blocks"
---

# `/cloud-iac:refactor` - Zero-Destruction State Refactoring

Generate `moved {}`, `import {}`, and `removed {}` blocks using `skills/iac-state-refactoring-and-drift/SKILL.md` so `tofu plan` / `terraform plan` reports `0 to destroy`.
