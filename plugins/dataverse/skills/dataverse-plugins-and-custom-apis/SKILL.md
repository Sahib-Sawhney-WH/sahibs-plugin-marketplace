---
name: dataverse-plugins-and-custom-apis
description: "Develops server-side C# IPlugin classes, Dependent Assembly NuGet Plug-in Packages (.nupkg), Managed Identity Federated Credentials (pac managed-identity), Custom APIs, and Low-Code Power Fx plug-ins for Microsoft Dataverse."
---

# Dataverse Server-Side C# `IPlugin`, Plug-in Packages & Custom APIs

## 1. Execution Pipeline Stages & Transaction Semantics

| Stage | Number | Inside SQL Transaction? | Primary Use Case |
| :--- | :--- | :--- | :--- |
| **`PreValidation`** | `10` | **No** (runs before security & SQL transaction) | Fast validation/rejection before acquiring SQL locks, or cascading delete checks across child rows. |
| **`PreOperation`** | `20` | **Yes** | Mutate `Target` attributes in-memory **before** SQL save (`entity["contoso_code"] = ...`) - **never** call `service.Update(target)` here! |
| **`MainOperation`** | `30` | **Yes** | Platform internal (only implemented by **Custom API** handlers and **Virtual Table** data providers!). |
| **`PostOperation` (Sync)** | `40` | **Yes** (rolls back entire save on exception!) | Create/update related child records atomically using the newly assigned primary key. |
| **`PostOperation` (Async)** | `40` | **No** (queued via `AsyncOperation` system job) | Non-blocking external webhooks, rollups, notifications, and heavy background sync. |

---

## 2. Production Stateless C# `IPlugin` Template

> **Critical Rules (`DDV-PLG-001..003`)**:
> 1. **Stateless Singleton**: Dataverse caches a single `IPlugin` object across concurrent threads and users - **never** declare mutable instance fields (`private IOrganizationService _svc;` leaks data across users!). Only `private readonly` constructor config fields are safe.
> 2. **Infinite Loop Guard**: Always set **Filtering Attributes** when registering `Update` steps AND check `context.Depth` before calling `service.Update`.
> 3. **User-Facing Errors**: Throw `InvalidPluginExecutionException` (other unhandled exceptions surface generic 500 traces).

```csharp
using System;
using Microsoft.Xrm.Sdk;
using Microsoft.Xrm.Sdk.Query;

namespace Contoso.Dataverse.Plugins;

public sealed class AccountPreCreateNormalizePlugin : IPlugin
{
    private readonly string _defaultRegion;

    public AccountPreCreateNormalizePlugin(string unsecureConfig, string secureConfig)
    {
        _defaultRegion = string.IsNullOrWhiteSpace(unsecureConfig) ? "NA" : unsecureConfig.Trim();
    }

    public void Execute(IServiceProvider serviceProvider)
    {
        var tracer = (ITracingService)serviceProvider.GetService(typeof(ITracingService));
        var context = (IPluginExecutionContext)serviceProvider.GetService(typeof(IPluginExecutionContext));

        if (context.Depth > 1)
        {
            tracer.Trace("Skipping recursive execution at Depth={0}", context.Depth);
            return;
        }

        if (!context.InputParameters.Contains("Target") || context.InputParameters["Target"] is not Entity target)
        {
            return;
        }

        var name = target.GetAttributeValue<string>("name");
        if (string.IsNullOrWhiteSpace(name))
        {
            throw new InvalidPluginExecutionException("Account Name is required.");
        }

        // Stage 20 PreOperation: mutate Target directly in memory (zero extra SQL round-trip!)
        target["name"] = name.Trim();
        if (!target.Contains("contoso_region"))
        {
            target["contoso_region"] = _defaultRegion;
        }
    }
}
```

---

## References
- [references/plugin-packages-custom-apis-and-fic.md](./references/plugin-packages-custom-apis-and-fic.md) - Dependent Assembly `.nupkg` (`pac plugin init`), keyless outbound Azure auth via `pac managed-identity` (`IManagedIdentityService`), Custom APIs, and FakeXrmEasy / xUnit testing
