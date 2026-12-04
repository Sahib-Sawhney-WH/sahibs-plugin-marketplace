---
description: "Refactor OpenTofu/Terraform resource addresses or split state safely with declarative moved, import, and removed blocks"
---

# `/cloud-iac:refactor` - Zero-Destruction Declarative State Refactoring

Refactoring goal or target module: `$ARGUMENTS`.

## Procedural Checklist

1. **Load State Refactoring & Conftest Plan Guardrails**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-refactoring-and-drift/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md`.
2. **Protect Stateful Resources Before Moving Addresses**:
   - Confirm `deletion_protection = true` / `enablePurgeProtection: true` (`IAC-DATA-001`) and `lifecycle { prevent_destroy = true }` are enabled on databases, encryption keys, Key Vaults, and stateful buckets before restructuring code.
3. **Author Declarative `moved {}`, `removed {}` & `import {}` Blocks**:
   - **In-State Rename or Module Extraction**: Emit `moved { from = <old_addr>, to = <new_addr> }` inside `moves.tf` so OpenTofu/Terraform updates state addresses atomically during `plan`/`apply`.
   - **Cross-State Stack Split**: Emit `removed { from = <old_addr>, lifecycle { destroy = false } }` in the source root module and `import { to = <new_addr>, id = "<cloud_id>" }` in the destination root module.
   - Never instruct operators to run manual `terraform state rm` or `state mv` CLI surgery against production backends.
4. **Prove Zero Destroys via Plan, OPA & Validator**:
   - Run `tofu plan -out=tfplan.binary` / `terraform plan` and verify **`0 to destroy`** (optionally enforced via `conftest test tfplan.json`), then run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .`.
