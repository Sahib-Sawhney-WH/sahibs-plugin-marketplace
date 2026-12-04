---
description: "Run single or multi-app Dapr applications locally with sidecar validation, slim mode, or Docker Compose"
---

# `/dapr:run` - Local Dapr Runner

Validate local setup and run single-service (`dapr run`) or multi-app (`dapr run -f .`) topologies using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cli-and-local-dev/SKILL.md`.

## Workflow

1. **Pre-Flight Check**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-cli-and-local-dev/scripts/check_dapr_env.py"` to verify Dapr CLI, `~/.dapr` initialization (`dapr_redis`, `dapr_placement`, `dapr_scheduler`, `dapr_zipkin` or `--slim`), and port availability.
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" . --mode local` on `dapr.yaml` and `./resources` / `./components`.
2. **Launch Mode Selection**:
   - **Multi-App Run** (`dapr.yaml` present):
     ```bash
     dapr run -f .
     ```
   - **Single Service**:
     ```bash
     # Note: --resources-path replaces ~/.dapr/components, so include statestore/pubsub in ./resources
     dapr run --app-id <app-id> --app-port <port> --dapr-http-port 3500 --resources-path ./resources -- <command>
     ```
   - **Pluggable Component Socket** (if custom gRPC component detected): add `--unix-domain-socket /tmp/dapr-components-sockets`.
3. **Observability**:
   - Point user to open-source `dapr dashboard` (`http://localhost:8080`) and Zipkin (`http://localhost:9411`).

## Examples

```text
/dapr:run
/dapr:run ./services/orders-api --port 8080
```
