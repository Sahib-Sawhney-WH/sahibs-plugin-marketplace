---
name: dataverse-pcf-and-client-scripts
description: "Builds Power Apps Component Framework (PCF) Virtual React + Fluent UI v9 controls (pac pcf init, ControlManifest.Input.xml, dataset paging) and TypeScript Model-Driven Client Scripts (executionContext.getFormContext(), Xrm.WebApi, Command Bar)."
---

# PCF Virtual Controls (React + Fluent UI v9) & Model-Driven TypeScript

## 1. Modern Virtual PCF Controls (`control-type="virtual"`)

Always prefer **Virtual PCF Controls** (`--framework react`) over Standard DOM controls! Virtual controls share the host Power Apps **React `16.14.0`** and **Fluent UI `9.46.2`** libraries instead of bundling megabytes of duplicate React code (`DPCF-002`):

```bash
mkdir StatusTimelineControl && cd StatusTimelineControl
pac pcf init --namespace Contoso --name StatusTimeline --template field --framework react --run-npm-install
npm start watch   # Launches local PCF test harness
```

### Canonical Virtual `ControlManifest.Input.xml`
```xml
<?xml version="1.0" encoding="utf-8" ?>
<manifest>
  <control namespace="Contoso" constructor="StatusTimeline" version="1.0.0"
           display-name-key="StatusTimeline" description-key="Timeline badge"
           control-type="virtual">
    <property name="stageValue" display-name-key="Stage" of-type="OptionSet" usage="bound" required="true" />
    <resources>
      <code path="index.ts" order="1"/>
      <platform-library name="React" version="16.14.0" />
      <platform-library name="Fluent" version="9.46.2" />
    </resources>
    <feature-usage>
      <uses-feature name="WebAPI" required="false" />
    </feature-usage>
  </control>
</manifest>
```

### Virtual Control `index.ts` (`ComponentFramework.ReactControl`)
```typescript
import * as React from "react";
import { IInputs, IOutputs } from "./generated/ManifestTypes";
import { Badge } from "@fluentui/react-components";

export class StatusTimeline implements ComponentFramework.ReactControl<IInputs, IOutputs> {
  private notifyOutputChanged!: () => void;

  public init(context: ComponentFramework.Context<IInputs>, notifyOutputChanged: () => void): void {
    this.notifyOutputChanged = notifyOutputChanged;
  }

  public updateView(context: ComponentFramework.Context<IInputs>): React.ReactElement {
    const label = context.parameters.stageValue.formatted ?? "Draft";
    return React.createElement(Badge, { appearance: "filled", color: "brand" }, label);
  }

  public getOutputs(): IOutputs {
    return {};
  }

  public destroy(): void {}
}
```

---

## 2. Model-Driven TypeScript Client Scripting (`Xrm.WebApi`)

> **Critical Rules (`DDV-JS-001`)**:
> - **Never use `Xrm.Page`** (removed!). Enable *"Pass execution context as first parameter"* on the form event registration and call `executionContext.getFormContext()`.
> - **Never use synchronous `XMLHttpRequest(..., false)`**! Use `await Xrm.WebApi.retrieveRecord` / `retrieveMultipleRecords` (with explicit `$select`!).

---

## References
- [references/xrm-webapi-and-ribbon.md](./references/xrm-webapi-and-ribbon.md) — Strongly-typed `@types/xrm` TypeScript form handlers, async `OnSave` validation (`preventDefaultOnError`), and Command Bar / Power Fx visibility rules
