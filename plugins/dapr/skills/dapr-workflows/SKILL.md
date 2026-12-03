---
name: dapr-workflows
description: Creates, adds, versions, and scales durable Dapr Workflows across Python, .NET, TypeScript, Go, and Java, including workflow from diagrams or BPMN. Use when orchestrating multi-step sagas, fan-out/fan-in tasks, human approvals, timers, child workflows, or workflow versioning.
---

# Durable Dapr Workflows (v1.19+)

Scaffolds new Dapr Workflow applications, adds durable workflows to existing services, converts visual diagrams/BPMN into workflow code, and configures safe replay versioning and production scaling.

## Execution Workflow

1. **Clarify Workflow Specification** - Confirm:
   - Target language/framework (Python, .NET / .NET Aspire, TypeScript/Node.js, Go, or Java Spring Boot 4)
   - New project scaffold vs adding a workflow to an existing project (if adding to an existing project, inspect its structure and present a concise plan before editing)
   - Workflow steps, inputs/outputs, branching/parallelism, external events/approvals, and compensation (if user supplied an image or `.bpmn` file, load [`references/from-diagram.md`](./references/from-diagram.md) first)
2. **Load Focused References**:
   - Orchestration patterns, Saga compensation & Replay Determinism -> [`references/patterns-and-determinism.md`](./references/patterns-and-determinism.md)
   - Runnable code & HTTP management endpoints per language -> [`references/sdk-implementations.md`](./references/sdk-implementations.md)
   - Workflow Versioning (`is_patched`/`IsPatched`, named versions), `pull` dispatch, concurrency & `stateRetentionPolicy` -> [`references/versioning-and-scaling.md`](./references/versioning-and-scaling.md)
   - Multi-Application Polyglot Workflows (`app_id` / `TargetAppId` + `WorkflowAccessPolicy`) -> [`references/multi-app-workflows.md`](./references/multi-app-workflows.md)
   - Image / Mermaid / BPMN 2.0 extraction -> [`references/from-diagram.md`](./references/from-diagram.md)
3. **Wire Required Dapr Resources**:
   - Ensure **exactly one** state store in `resources/` has `actorStateStore: "true"` (Dapr Workflow runs on the virtual actor runtime + `dapr_scheduler`).
   - Expose canonical HTTP management routes (`start`, `status`, `pause`, `resume`, `terminate`, `purge`, plus `raise-event` when waiting on external events).
   - Never pass or return raw secrets between activities - workflow inputs and outputs are persisted in workflow history! Read secrets inside the activity that uses them.
4. **Build & Verify** - Compile/typecheck the project (`uv sync && uv run python -m compileall`, `dotnet build`, `npx tsc --noEmit`, `go build ./...`, or `mvn -q -DskipTests compile`) and verify zero errors.

## Non-Negotiable Workflow Rules

1. **Determinism in Workflow Bodies**: Never call wall-clock time (`datetime.now()`, `DateTime.UtcNow`, `Date.now()`, `time.Now()`), random/UUID generators, network/DB/file I/O, `sleep`, background threads, or mutable globals directly inside a workflow orchestrator. Use `ctx.current_utc_datetime` / workflow timers and execute all side effects in **Activities**.
2. **Idempotent Activities**: Activities execute **at-least-once**; always pass a deterministic idempotency key (e.g., `f"{ctx.instance_id}:charge"`) from the workflow into side-effecting activities.
3. **Safe Upgrades**: Never add, remove, or reorder activity/timer/child-workflow calls on a workflow with running instances without `is_patched` / `IsPatched` or named workflow versioning.
