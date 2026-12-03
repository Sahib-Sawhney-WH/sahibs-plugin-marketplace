# ASP.NET Core `ServiceClient` DI, OBO Delegation & Event-Driven Webhooks

## 1. ASP.NET Core Singleton `ServiceClient` Registration (`.NET 8 / 9 / 10`)

Never instantiate `new HttpClient()` or `new ServiceClient()` per HTTP request (exhausts ephemeral sockets and repeats metadata handshakes!). Register one singleton `ServiceClient` and call `.Clone()` per scoped request if mutating `CallerId` / `CallerObjectId`:

```csharp
using Azure.Core;
using Azure.Identity;
using Microsoft.PowerPlatform.Dataverse.Client;

builder.Services.AddSingleton<ServiceClient>(_ =>
{
    var orgUri = new Uri(builder.Configuration["Dataverse:Url"]!);
    var cred = new DefaultAzureCredential();
    var scope = $"{orgUri.GetLeftPart(UriPartial.Authority)}/.default";
    return new ServiceClient(
        orgUri,
        async _ => (await cred.GetTokenAsync(new TokenRequestContext(new[] { scope }))).Token,
        useUniqueInstance: true
    );
});
```

---

## 2. User-Context APIs: OAuth 2.0 On-Behalf-Of (OBO) vs `CallerObjectId`
- **OBO Flow**: Frontend SPA acquires token for your middle-tier API; middle-tier exchanges user assertion via MSAL `AcquireTokenOnBehalfOf` for `https://<org>.crm.dynamics.com/.default` so Dataverse enforces the signed-in user's exact Security Roles, Business Unit, and Column-Level Security!
- **Never** embed client secrets in browser SPAs; for pure SPAs without a backend, use MSAL.js Authorization Code Flow + PKCE with delegated `user_impersonation` permission.

---

## 3. Event-Driven Outbound Integration (Zero Polling!)
Instead of polling Dataverse tables from Azure microservices, register a **Service Endpoint** via Plug-in Registration (`pac tool prt` or solution package) to push `RemoteExecutionContext` events directly to:
- **Azure Service Bus** (Queue or Topic — supports Managed Identity / SAS + dead-lettering!)
- **Azure Event Grid** / **Azure Event Hubs**
- **Webhooks** (HTTPS endpoint validated via query/header secret)
