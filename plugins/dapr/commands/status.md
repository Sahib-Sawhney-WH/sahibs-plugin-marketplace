---
description: "Check Dapr CLI, local runtime containers, slim mode, Kubernetes control plane, manifest validity, and cloud CLI auth"
---

# `/dapr:status` - Dapr Environment & Deployment Health Check

Inspect local Dapr CLI/runtime health, project manifest validity, Kubernetes control-plane pods, and cloud CLI authentication.

## Checks Executed

1. **Local Dapr & SDK Environment**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-cli-and-local-dev/scripts/check_dapr_env.py"
   dapr list
   ```
   *(Add `--k8s` to inspect `dapr status -k` on the active Kubernetes context. Remember: `dapr status` requires `-k`; use `dapr list` locally.)*
2. **Project Manifest & Dependency Check**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" . --mode auto
   python "${CLAUDE_PLUGIN_ROOT}/scripts/dependency-analyzer.py" --path .
   ```
3. **Cloud Auth Check** (when `azure`, `aws`, `gcp`, or `all` is requested):
   - `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-azure-auth.py"`
   - `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-aws-auth.py"`
   - `python "${CLAUDE_PLUGIN_ROOT}/scripts/check-gcp-auth.py"`

## Examples

```text
/dapr:status
/dapr:status k8s
/dapr:status azure
```
