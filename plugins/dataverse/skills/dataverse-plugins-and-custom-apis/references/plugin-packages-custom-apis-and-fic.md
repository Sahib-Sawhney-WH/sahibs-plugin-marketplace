# Dependent Assembly Plug-in Packages (`.nupkg`), Managed Identity FIC & Custom APIs

## 1. Modern Dependent Assembly Plug-in Packages (`pac plugin init`)

Never use ILMerge (unsupported by Microsoft!). Package NuGet dependencies (`System.Text.Json`, `Azure.Messaging.ServiceBus`, etc.) into a **Dataverse Plug-in Package (`.nupkg`)** targeting `net462`:
```bash
mkdir Contoso.Plugins && cd Contoso.Plugins
pac plugin init --signing-key-file ContosoKey.snk
dotnet build --configuration Release
# Produces bin/Release/Contoso.Plugins.1.0.0.nupkg ready to register in your Unmanaged Solution!
```

---

## 2. Keyless Outbound Azure Auth from Plug-ins (`IManagedIdentityService`)

Never store Azure Key Vault, Service Bus, or API secrets in Secure/Unsecure Plug-in Configuration! Use **Dataverse Managed Identity with Federated Identity Credentials (FIC)**:
1. Create an Entra App Registration / User-Assigned Managed Identity and add a Federated Credential matching your Dataverse environment issuer.
2. Bind the Managed Identity record to your Plug-in Package/Assembly via `pac`:
   ```bash
   pac managed-identity create --application-id <ENTRA_CLIENT_ID>
   pac managed-identity configure-fic --component-id <PLUGIN_PACKAGE_ID> --component-type PluginPackage
   ```
3. Acquire tokens inside `Execute` with `IManagedIdentityService`:
   ```csharp
   var miService = (IManagedIdentityService)serviceProvider.GetService(typeof(IManagedIdentityService));
   string accessToken = miService.AcquireToken(new[] { "https://vault.azure.net/.default" });
   ```

---

## 3. Custom APIs (Supersedes Legacy Custom Workflow Activities / Custom Process Actions)

Use **Custom APIs** (`customapi` + `customapirequestparameter` + `customapiresponseproperty`) to expose strongly-typed bound or unbound OData endpoints (`/api/data/v9.2/contoso_CalculateTax`):
- Set **`AllowedCustomProcessingStepType`**: `None` (pure MainOperation Stage 30 handler), `AsyncOnly`, or `SyncAndAsync`.
- Set **`IsFunction = true`** for idempotent `GET` functions, or **`IsFunction = false`** for mutating `POST` actions.
- Restrict execution via **`ExecutePrivilegeName`** (e.g. `prvReadAccount` or a custom privilege) so unauthorized callers receive `403 Forbidden` automatically!
