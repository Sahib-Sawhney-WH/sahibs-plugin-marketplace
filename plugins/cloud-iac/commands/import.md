---
description: "Adopt unmanaged brownfield Azure, AWS, or GCP resources into Bicep or OpenTofu/Terraform via declarative import blocks"
---

# `/cloud-iac:import` - Zero-Destruction Brownfield Resource Adoption

Target cloud resources: `$ARGUMENTS`.

## Procedural Checklist

1. **Load State Refactoring & Version Standards**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-refactoring-and-drift/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md`.
2. **Inventory Exact Cloud Resource IDs / ARNs & Live Attributes**:
   - Record canonical resource IDs (Azure ARM `/subscriptions/.../providers/...`, AWS ARN/ID, or GCP `projects/.../locations/...`) and inspect current live settings so initial IaC matches deployed state.
3. **Generate Declarative `import {}` Blocks or Bicep Templates**:
   - For OpenTofu `1.8+` / Terraform `1.9+`, emit Git-reviewed `import { to = <resource_addr>, id = "<cloud_id>" }` blocks (use `tofu plan -generate-config-out=generated.tf` when bootstrapping, then clean up generated HCL).
   - Add `lifecycle { prevent_destroy = true }` on stateful databases, encryption keys, and production storage buckets immediately upon adoption.
4. **Verify Zero-Diff Import Before Incremental Security Hardening**:
   - Run `tofu plan` / `terraform plan` (or `az deployment group what-if`) and confirm **`0 to change, 0 to destroy`** on the initial import commit.
   - In a separate follow-up step, harden security attributes (Private Endpoints, purge/deletion protection, tags) and verify with `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .`.
