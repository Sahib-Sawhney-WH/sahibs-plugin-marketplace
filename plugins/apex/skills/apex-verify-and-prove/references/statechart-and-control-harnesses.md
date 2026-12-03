# Statechart Invariant Matrices & App Verification Harnesses

## 1. Statechart Transition & Invariant Table

Before shipping stateful code, enumerate the `State × Event` matrix and render a clean `stateDiagram-v2`:

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Leasing: acquire_lease [slot free]
    Leasing --> Running: start_worker
    Running --> Completed: finish_ok
    Running --> Retrying: transient_error [attempts < max]
    Retrying --> Running: backoff_elapsed
    Running --> Failed: permanent_error_or_exhausted
    Leasing --> Failed: lease_timeout
    Completed --> [*]
    Failed --> [*]
```

Every `breaks` or `missing transition` cell (e.g., `Leasing` + process crash with no `lease_timeout` sweeper!) becomes a mandatory test case before merge.

---

## 2. Reusable App Verification Harness (`.apex/verify-app.md`)

Write this cold-start guide for future agents whenever verifying a web app, API, or CLI:
1. **`Launch`**: Exact command to reach a usable state from a clean temp dir/port (migrations + seed data included; readiness log/probe named).
2. **`Doctor`**: One read-only check confirming our process owns the port, build matches HEAD, and auth/DB are healthy.
3. **`Drive`**: Exact `curl` / CLI / Playwright commands using stable selectors/routes (never screen coordinates!).
4. **`Evidence`**: Exact response bodies, DB counts, or exit codes saved outside scratch dirs so proof survives cleanup.
5. **`Cleanup`**: Kill **only** PIDs started by this run (never `killall node`/`python`!).
