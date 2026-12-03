# Workflow from Diagram or BPMN 2.0 XML

Turns a visual diagram (PNG, JPG, WebP sketch/architecture diagram), Mermaid flowchart, or BPMN 2.0 `.bpmn` XML file into runnable Dapr Workflow code in Python, .NET, TypeScript, Go, or Java.

## Step-by-Step Conversion Procedure

1. **Extract Intermediate Representation (IR)** — Before writing any code, inspect the image, Mermaid text, or BPMN XML (`<bpmn:process>`, `<bpmn:serviceTask>`, `<bpmn:userTask>`, `<bpmn:exclusiveGateway>`, `<bpmn:parallelGateway>`, `<bpmn:intermediateCatchEvent>`, `<bpmn:boundaryEvent>`) and present a concise IR table for confirmation if anything is ambiguous:
   - **Start Event & Input Schema**
   - **Activities** (`serviceTask` / boxes) with input -> output types
   - **Gateways**:
     - Exclusive (`XOR` diamond) -> `if / elif / else` in workflow body
     - Parallel fork + join (`AND` `+` diamond) -> Fan-Out/Fan-In (`when_all` / `Task.WhenAll`)
   - **Events & Timers**:
     - `userTask` / message catch event -> `wait_for_external_event("<event>")` + timeout timer race (`when_any`)
     - Timer catch event -> `create_timer(...)`
     - Error boundary / compensation edge -> `try / except` Saga compensation stack
   - **Sub-Processes** -> Child Workflows (`call_child_workflow` / `CallChildWorkflowAsync`)
2. **Generate Clean Project** — Using the target language template from [`sdk-implementations.md`](./sdk-implementations.md):
   - Create typed input/output models for every extracted step.
   - Implement each extracted task as an idempotent Activity stub (clearly marking external integration TODOs) and wire the exact branching/parallel/timer/event flow in the Workflow orchestrator.
   - Expose `/workflows/raise-event` whenever any `userTask` or external message event exists in the diagram.
   - Generate `dapr.yaml`, `resources/statestore.yaml` (`actorStateStore: "true"`), and a `README.md` containing a clean Mermaid diagram of the extracted workflow.
