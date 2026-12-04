---
description: "Audit an existing Dapr 1.15-1.18 codebase and Kubernetes/Helm setup for Dapr 1.19+ breaking changes, SDK package renames, and zero-downtime upgrade steps"
---

# `/dapr:upgrade` - Dapr 1.15-1.18 -> 1.19+ Upgrade Assistant

Audit an existing Dapr repository and generate a safe, zero-downtime upgrade plan to **Dapr `1.19+`** and **`dapr-agents` `1.1+`**.

## Workflow

1. **Run Automated Upgrade Readiness Scan**:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/check_upgrade_readiness.py" .
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" . --mode auto
   python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr_code.py" .
   ```
2. **Resolve SDK & Manifest Breaking Changes** (verified against upstream Dapr 1.19 release notes):
   - **Python**: Remove retired `dapr-ext-workflow`, `dapr-ext-fastapi`, `dapr-ext-grpc`, `dapr-ext-langgraph`, `dapr-ext-strands`, and `flask-dapr`; install `"dapr[...]" >= 1.19.0` (run `pip install --force-reinstall --no-deps dapr` after `pip uninstall dapr-ext-*`). Pass explicit `timeout_in_seconds=` on `wait_for_workflow_start`/`completion`, replace `import flask_dapr` with `from dapr.ext.flask import ...`, and remove deprecated `reuse_id_policy=`.
   - **Java**: Require **Spring Boot 4.0+** for Dapr Java SDK `1.19+`, rename `dapr-spring-boot-4-starter*` -> `dapr-spring-boot-starter*`, and `dapr-spring-6-data` (`io.dapr.spring6.data`) -> `dapr-spring-data` (`io.dapr.spring.data`).
   - **.NET**: Upgrade `Dapr.*` to `1.19.1+`, check `!state.Exists` + catch non-`NotFound` `RpcException` on `GetWorkflowStateAsync`, and plan `net8.0`/`net9.0` -> `net10.0` ahead of Dapr `1.20`.
   - **Endpoints & Schedules**: Replace `CRON_TZ=... @every ...` (rejected in 1.19), use `unix:///abs/path.sock` (never relative `unix://dapr.sock`), and replace `https://host:443` in `DAPR_GRPC_ENDPOINT` with `host:443?tls=true`.
3. **Execute Safe Cluster Upgrade Order**:
   1. `kubectl apply -f` the 1.19 CRDs (`configuration.yaml`, `workflowaccesspolicy.yaml`, `mcpservers.yaml`) **before** `helm upgrade`.
   2. Ensure `dapr-scheduler` has `get`/`list`/`watch` on `pods` in `dapr-system` if using custom RBAC, and set `--set dapr_scheduler.etcdCompactionRetention="10000"`.
   3. Confirm every pod loading a `Configuration` carries matching `dapr.io/config` (`dapr-operator` enforces `PermissionDenied` in 1.19).
   4. `helm upgrade dapr dapr/dapr --version 1.19.1 -n dapr-system --wait`, then `kubectl rollout restart deploy` in app namespaces.
   5. Keep rollback targets `>= 1.17.7` or `1.18.x` (never `<= 1.17.6` due to Ed25519 `dapr-trust-bundle`).

## Examples

```text
/dapr:upgrade
/dapr:upgrade ./services/orders-api
```
