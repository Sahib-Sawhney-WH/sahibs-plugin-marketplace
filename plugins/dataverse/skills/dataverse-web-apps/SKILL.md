---
name: dataverse-web-apps
description: "Integrates .NET, Node.js/TypeScript, and polyglot backends with Microsoft Dataverse Web API v9.2, Entra OAuth 2.0 scopes, Alternate Key Upsert, $batch transactions, and Azure Service Bus / Event Grid webhooks."
---

# Polyglot Web Apps & REST Integration (`Web API v9.2`)

## 1. Critical Web API v9.2 Rules

1. **Entra Token Scope (`DDV-AUTH-001`)**:
   - Token scope: **`https://<org>.crm.dynamics.com/.default`** (root URL!).
   - HTTP base URL: **`https://<org>.crm.dynamics.com/api/data/v9.2/`**.
   - **Never** request scope `https://<org>.crm.dynamics.com/api/data/v9.2/.default` - Entra rejects it with `AADSTS500011`!
2. **Required Headers on Every Request**:
   ```http
   Authorization: Bearer <access_token>
   OData-MaxVersion: 4.0
   OData-Version: 4.0
   Accept: application/json
   ```
3. **Plural `EntitySetName` (`DDV-ODATA-003`)**:
   - `/api/data/v9.2/accounts`, `/contacts`, `/opportunities`, `/incidents`, `/systemusers` (never singular `/account`).
4. **`204 No Content` vs `Prefer: return=representation`**:
   - By default, `POST` and `PATCH` return `204 No Content` with the GUID in the `OData-EntityId` header. Add `Prefer: return=representation` when you want the created/updated JSON body back in one round-trip!

---

## 2. Production TypeScript / Node.js Client (`@azure/identity` + Native `fetch`)

```typescript
import { DefaultAzureCredential } from "@azure/identity";

export class DataverseRestClient {
  private readonly orgUrl: string;
  private readonly apiRoot: string;
  private readonly scope: string;
  private readonly credential = new DefaultAzureCredential();

  constructor(orgUrl: string) {
    this.orgUrl = orgUrl.replace(/\/+$/, "").replace(/\/api\/data\/v\d+\.\d+.*$/i, "");
    this.apiRoot = `${this.orgUrl}/api/data/v9.2`;
    this.scope = `${this.orgUrl}/.default`; // Root org URL scope!
  }

  async request<T = unknown>(path: string, init: RequestInit = {}): Promise<T | null> {
    const { token } = await this.credential.getToken(this.scope);
    const res = await fetch(`${this.apiRoot}/${path.replace(/^\/+/, "")}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/json",
        "OData-MaxVersion": "4.0",
        "OData-Version": "4.0",
        ...(init.body ? { "Content-Type": "application/json; charset=utf-8" } : {}),
        ...(init.headers || {}),
      },
    });
    if (res.status === 204) return null;
    if (!res.ok) throw new Error(`Dataverse HTTP ${res.status}: ${await res.text()}`);
    return (await res.json()) as T;
  }
}
```

---

## References
- [references/dotnet-node-and-webhooks.md](./references/dotnet-node-and-webhooks.md) - ASP.NET Core `ServiceClient` DI, On-Behalf-Of (OBO) user delegation, and Azure Service Bus / Event Grid Dataverse webhooks
