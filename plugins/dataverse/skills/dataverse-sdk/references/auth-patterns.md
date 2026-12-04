# Dataverse Authentication, Keyless Managed Identity & Application Users

## Critical Rule: Root Entra OAuth Scope (`DDV-AUTH-001`)
Always request tokens for the **root environment URL**:
- **Correct**: `https://contoso.crm.dynamics.com/.default`
- **WRONG (`AADSTS500011`)**: `https://contoso.crm.dynamics.com/api/data/v9.2/.default`

---

## 1. Keyless Production Auth: Managed Identity / Workload Identity (Recommended)

Zero secrets to rotate! Works on Azure Container Apps, AKS (Workload Identity), Azure Functions, App Service, Azure VMs, and GitHub Actions / Azure DevOps OIDC:

```python
import os
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
from PowerPlatform.Dataverse.client import DataverseClient

# User-Assigned Managed Identity (pass AZURE_CLIENT_ID) or System-Assigned MI:
uami_client_id = os.environ.get("AZURE_CLIENT_ID")
credential = (
    ManagedIdentityCredential(client_id=uami_client_id)
    if uami_client_id
    else DefaultAzureCredential()
)
client = DataverseClient(os.environ["DATAVERSE_URL"], credential)
```

### Registering the Managed Identity / Service Principal as a Dataverse Application User
Even with a valid Entra token, Dataverse rejects requests with **`0x80072560`** until the identity is registered inside the environment:
1. Open **Power Platform Admin Center** -> **Environments** -> `<Your Environment>` -> **Settings** -> **Users + permissions** -> **Application users**.
2. Click **+ New app user** -> **+ Add an app** and search by the App Registration or Managed Identity **Client ID (Application ID)**.
3. Select the target **Business Unit** and assign a **least-privilege custom Security Role** (never `System Administrator` for routine app traffic!).

---

## 2. High-Security Certificate Auth (`ClientCertificateCredential`)

When running outside Azure without OIDC federation, prefer X.509 certificates stored in Key Vault / HSM over client secrets:
```python
from azure.identity import ClientCertificateCredential

credential = ClientCertificateCredential(
    tenant_id=os.environ["AZURE_TENANT_ID"],
    client_id=os.environ["AZURE_CLIENT_ID"],
    certificate_path=os.environ["AZURE_CLIENT_CERTIFICATE_PATH"],
)
```

---

## 3. Local Developer Auth (`AzureCliCredential` / `InteractiveBrowserCredential`)

```python
from azure.identity import AzureCliCredential, InteractiveBrowserCredential

# Reuses `az login --scope https://contoso.crm.dynamics.com/.default` session with zero prompts!
credential = AzureCliCredential()
```

---

## 4. User Impersonation (`CallerObjectId`)

When a backend Service Principal acts on behalf of an authenticated Entra user so Dataverse enforces that user's exact row-level security and records them in `createdby`/`modifiedby`:
1. Grant the Application User's security role the **`prvActOnBehalfOfAnotherUser` (`Act on Behalf of Another User`)** privilege.
2. Send header **`CallerObjectId: <user-entra-oid-guid>`** (or `MSCRMCallerID: <systemuserid>`) on each Web API request.
