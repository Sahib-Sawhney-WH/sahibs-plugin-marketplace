---
name: dapr-cli-and-local-dev
description: Checks prerequisites, installs and initializes the Dapr CLI, configures dapr.yaml Multi-App Run, slim mode, Docker Compose sidecars, .NET Aspire, and open-source Dapr Dashboard. Use when setting up Dapr locally, verifying SDK environments, or debugging local sidecars.
---

# Dapr CLI & Local Development Setup

Guides installation, prerequisite verification, `dapr init` (containerized and Docker-less `--slim`), Multi-App Run (`dapr.yaml`), Docker Compose sidecars, .NET Aspire (`CommunityToolkit.Aspire.Hosting.Dapr`), and open-source local observability (`dapr dashboard` + Zipkin).

## Workflow

1. **Run Environment Check (Cross-Platform)** — Execute [`scripts/check_dapr_env.py`](./scripts/check_dapr_env.py) to inspect Dapr CLI, local `~/.dapr` runtime initialization, Docker/Podman containers (`dapr_redis`, `dapr_placement`, `dapr_scheduler`, `dapr_zipkin`), language runtimes, and port availability:
   ```bash
   python skills/dapr-cli-and-local-dev/scripts/check_dapr_env.py
   ```
   *(Add `--json` for structured output or `--k8s` to also inspect `dapr status -k`.)*
2. **Install or Initialize Dapr** — If missing or uninitialized, consult [`references/installation-and-slim-mode.md`](./references/installation-and-slim-mode.md) for OS-specific install commands (Windows `winget`/PowerShell, macOS Homebrew, Linux) and `dapr init` vs `dapr init --slim`.
3. **Configure Local Multi-App Orchestration** — Consult [`references/multi-app-compose-and-aspire.md`](./references/multi-app-compose-and-aspire.md) to wire:
   - `dapr.yaml` (`dapr run -f .`) with collision-free `appPort`, `daprHTTPPort`, `daprGRPCPort`, and `metricsPort`
   - Docker Compose sidecar networking (`network_mode: "service:<app>"`)
   - .NET Aspire AppHost (`CommunityToolkit.Aspire.Hosting.Dapr`)

## Essential CLI Cheat Sheet

| Task | Command | Key Gotcha |
| :--- | :--- | :--- |
| Initialize with Docker/Podman | `dapr init` (`--container-runtime podman` for Podman) | Starts `dapr_redis` (`:6379`), `dapr_placement`, `dapr_scheduler`, and `dapr_zipkin` (`:9411`). Do **not** spin up a second Redis container unless custom-isolated. |
| Initialize without Docker | `dapr init --slim` | Requires starting `placement` and `scheduler` manually on distinct health/metrics ports if using Actors or Workflows. |
| Run single app | `dapr run --app-id orders --app-port 8000 --resources-path ./resources -- <cmd>` | Setting `--resources-path` **replaces** `~/.dapr/components`; copy or define `statestore.yaml` / `pubsub.yaml` inside `./resources`. |
| Run multi-app topology | `dapr run -f .` | Reads `dapr.yaml` in the current directory. Every app needs unique `appID`, `appPort`, `daprHTTPPort`, `daprGRPCPort`, and `metricsPort`. |
| List local instances | `dapr list` | `dapr status -k` is **Kubernetes-only** (`dapr status` without `-k` errors). Use `dapr list` locally. |
| Open-source UI | `dapr dashboard` | Opens `http://localhost:8080` (`dapr dashboard -k` for Kubernetes). Zipkin traces live at `http://localhost:9411`. |
| Inspect workflows (CLI) | `dapr workflow list --app-id <app>` | Supports `run`, `list`, `history`, `pause`, `resume`, `raise-event`, `terminate`, `purge`, `rerun`. |

## References

- [`references/installation-and-slim-mode.md`](./references/installation-and-slim-mode.md) — Windows, macOS, Linux CLI installation, Podman, and `--slim` mode without Docker.
- [`references/multi-app-compose-and-aspire.md`](./references/multi-app-compose-and-aspire.md) — `dapr.yaml` reference, Docker Compose sidecar pattern, and .NET Aspire wiring.
- [`../dapr-shared/dapr-versions.md`](../dapr-shared/dapr-versions.md) — Recommended Dapr 1.19+ CLI and SDK versions.
- [`../dapr-shared/error-codes.md`](../dapr-shared/error-codes.md) — Official `daprd` error codes and troubleshooting lookup.
