# Dapr CLI Installation & Slim Mode Guide

## 1. Installing Dapr CLI (v1.19+)

### Windows
```powershell
# Option A: winget (Recommended)
winget install Dapr.CLI

# Option B: PowerShell installer (no admin required if DAPR_INSTALL_DIR is set)
powershell -Command "iwr -useb https://raw.githubusercontent.com/dapr/cli/master/install/install.ps1 | iex"
```

### macOS
```bash
brew install dapr/tap/dapr-cli
```

### Linux
```bash
wget -q https://raw.githubusercontent.com/dapr/cli/master/install/install.sh -O - | /bin/bash

# Without sudo:
wget -q https://raw.githubusercontent.com/dapr/cli/master/install/install.sh -O - | DAPR_INSTALL_DIR="$HOME/.local/bin" /bin/bash
```

Verify installation:
```bash
dapr --version
```

---

## 2. Standard Initialization (`dapr init`)

With Docker Desktop, Docker Engine, or Podman running:

```bash
# Docker (default)
dapr init

# Podman
dapr init --container-runtime podman
```

`dapr init` downloads `daprd`, `placement`, `scheduler`, and `dashboard` binaries into `~/.dapr/bin` (`%USERPROFILE%\.dapr\bin` on Windows) and starts **four** containers:
1. `dapr_redis` (`localhost:6379`) — Default state store & pub/sub broker in `~/.dapr/components/`
2. `dapr_placement` (`localhost:50005` Linux/macOS, `localhost:6050` Windows) — Virtual actor placement
3. `dapr_scheduler` (`localhost:50006` Linux/macOS, `localhost:6060` Windows) — Workflows, Jobs, and Actor reminders
4. `dapr_zipkin` (`http://localhost:9411`) — Distributed tracing UI

> [!IMPORTANT]
> When you pass `--resources-path ./resources` (or `resourcesPath: ./resources` in `dapr.yaml`), `daprd` loads **only** `./resources` and ignores `~/.dapr/components`. Always place your own `statestore.yaml` / `pubsub.yaml` inside `./resources` (pointing at `localhost:6379` if reusing `dapr_redis`).

---

## 3. Docker-less Initialization (`dapr init --slim`)

When Docker/Podman is unavailable (air-gapped laptops, CI runners, lightweight devcontainers):

```bash
dapr init --slim
```

1. **Use SQLite / In-Memory Components**: Because Redis is not started, use `state.sqlite` (see [`../../dapr-shared/component-templates/statestores.md`](../../dapr-shared/component-templates/statestores.md)) or `state.in-memory` and `pubsub.in-memory` (single-process only).
2. **Starting `placement` and `scheduler` Manually (Required for Workflows, Jobs & Actors)**:
   Both `placement` and `scheduler` default to `--healthz-port 8080` and `--metrics-port 9090`. Move `scheduler` onto `8081` / `9091` and pass an explicit `--etcd-data-dir` so they do not collide:

   **macOS / Linux:**
   ```bash
   ~/.dapr/bin/placement &
   ~/.dapr/bin/scheduler --etcd-data-dir ./.dapr-data --healthz-port 8081 --metrics-port 9091 &
   ```

   **Windows PowerShell:**
   ```powershell
   Start-Process "$HOME\.dapr\bin\placement.exe" -ArgumentList "--port","6050"
   Start-Process "$HOME\.dapr\bin\scheduler.exe" -ArgumentList "--port","6060","--etcd-data-dir",".\.dapr-data","--healthz-port","8081","--metrics-port","9091"
   ```
   *(Add `.dapr-data/` to `.gitignore`.)*

---

## 4. Language Prerequisite Summary

| Stack | Runtime | Package Manager & Key Check |
| :--- | :--- | :--- |
| **Python** | Python `3.11`–`3.14` | `uv` recommended (`uv --version`). Quote extras: `uv add "dapr[workflow,fastapi]>=1.19.0"` or `uv add "dapr-agents>=1.0.9"`. On Windows, keep project paths short or enable `LongPathsEnabled` to avoid 260-char `.venv` DLL errors. |
| **.NET** | .NET `8.0`, `9.0`, or `10.0` SDK | `dotnet --version`. Packages `Dapr.*` `1.19.1+`. |
| **TypeScript / Node** | Node.js `22+` (LTS) | `node --version`, `npm`/`pnpm`. Package `@dapr/dapr` `3.19.0+`. |
| **Go** | Go `1.23+` | `go version`. Module `github.com/dapr/go-sdk`. |
| **Java** | JDK `17+` (`21` LTS recommended) | Maven `3.9+` or Gradle `8.x+`. `io.dapr.spring:dapr-spring-bom:1.19.1+`. |
