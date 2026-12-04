# Dapr on Microsoft Azure (Azure Container Apps & AKS)

Azure supports Dapr in two first-class ways: **serverless without Kubernetes** on **Azure Container Apps (ACA)**, or **full Kubernetes** on **AKS**.

---

## Option 1: Azure Container Apps (ACA) - Managed Serverless Dapr (No Kubernetes!)

ACA manages `daprd` injection, mTLS, upgrades, and KEDA scaling for you - no `helm`, no `dapr-system` pods to operate.

### Critical Differences Between ACA Dapr & Self-Hosted Kubernetes Dapr
1. **Different Component Schema**: ACA Dapr components are Azure ARM resources (`Microsoft.App/managedEnvironments/daprComponents`), **NOT** Kubernetes `dapr.io/v1alpha1` `kind: Component` CRDs!
   - Uses `componentType` (not `spec.type`).
   - Uses `secrets` array on the component + `secretRef: <name>` string in `metadata` (not `secretKeyRef: {name, key}`).
   - Even better: skip `secrets` completely by using **Managed Identity** (`azureClientId` for User-Assigned MI, or zero credential fields for System-Assigned MI!).
2. **`scopes:` Match Dapr `appId`**: `scopes` must list each Container App's `configuration.dapr.appId` (which may differ from the Container App's Azure resource name). Deploy or declare the identity before binding RBAC.
3. **Runtime Feature Tier**: ACA manages the Dapr runtime version; verify availability in your ACA region before relying on newer Dapr `1.18+` CRDs like `MCPServer` or `WorkflowAccessPolicy` (use AKS when you need Dapr `1.18+` CRDs, Dapr `1.19+` `BinaryStore`/`Vector`/`Search` components, or custom `Configuration` resources).

### Production Bicep Template (ACA + User-Assigned Managed Identity + Service Bus + Cosmos DB)

```bicep
param location string = resourceGroup().location
param envName string = 'cae-orders-prod'
param serviceBusNamespace string = 'sb-orders-prod.servicebus.windows.net'
param cosmosEndpoint string = 'https://cosmos-orders-prod.documents.azure.com:443/'

resource appIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-orders-app'
  location: location
}

resource managedEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: envName
  location: location
  properties: {}
}

// 1. Keyless Azure Service Bus Pub/Sub Component
resource pubsubComponent 'Microsoft.App/managedEnvironments/daprComponents@2024-03-01' = {
  parent: managedEnv
  name: 'pubsub'
  properties: {
    componentType: 'pubsub.azure.servicebus.topics'
    version: 'v1'
    ignoreErrors: false
    initTimeout: '15s'
    metadata: [
      { name: 'namespaceName', value: serviceBusNamespace }
      { name: 'azureClientId', value: appIdentity.properties.clientId }
    ]
    scopes: ['orders-api', 'billing-worker']
  }
}

// 2. Keyless Azure Cosmos DB State Store Component
resource stateComponent 'Microsoft.App/managedEnvironments/daprComponents@2024-03-01' = {
  parent: managedEnv
  name: 'statestore'
  properties: {
    componentType: 'state.azure.cosmosdb'
    version: 'v1'
    metadata: [
      { name: 'url', value: cosmosEndpoint }
      { name: 'database', value: 'ordersdb' }
      { name: 'collection', value: 'state' }
      { name: 'actorStateStore', value: 'true' }
      { name: 'azureClientId', value: appIdentity.properties.clientId }
    ]
    scopes: ['orders-api', 'billing-worker']
  }
}

// 3. Dapr-Enabled Container App
resource ordersApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ca-orders-api'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${appIdentity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: managedEnv.id
    configuration: {
      ingress: {
        external: true
        targetPort: 8080
      }
      dapr: {
        enabled: true
        appId: 'orders-api'
        appPort: 8080
        appProtocol: 'http'
        enableApiLogging: false
        logLevel: 'info'
      }
    }
    template: {
      containers: [
        {
          name: 'orders-api'
          image: 'ghcr.io/org/orders-api:1.0.0'
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
        }
      ]
      // Note: Set minReplicas: 1 if running Dapr Workflows, Actors, or Jobs!
      scale: {
        minReplicas: 1
        maxReplicas: 10
      }
    }
  }
}
```
*(Assign Azure RBAC roles to `appIdentity.properties.principalId`: `Azure Service Bus Data Sender` + `Azure Service Bus Data Receiver` on the Service Bus namespace, and Cosmos DB Built-in Data Contributor `00000000-0000-0000-0000-000000000002` on the Cosmos DB account.)*

### Azure CLI Quick Enable
```bash
az containerapp env dapr-component set \
  --name cae-orders-prod --resource-group rg-prod \
  --dapr-component-name pubsub --yaml ./pubsub.aca.yaml

az containerapp dapr enable \
  --name ca-orders-api --resource-group rg-prod \
  --dapr-app-id orders-api --dapr-app-port 8080 --dapr-app-protocol http
```

---

## Option 2: Azure Kubernetes Service (AKS) - Official Dapr Extension + Workload Identity

Use AKS when you want full open-source Dapr 1.19+ control over `Configuration`, `Resiliency`, `Subscription` v2alpha1, Dapr 1.18+ `MCPServer` and `WorkflowAccessPolicy` CRDs, Dapr 1.19+ `BinaryStore`/`Vector`/`Search` components, `dapr-agents` multi-agent child workflows, and HA `dapr-scheduler`:

### 1. Install Official AKS Dapr Cluster Extension (with HA) - Or Upstream Helm Chart
```bash
az k8s-extension create \
  --cluster-type managedClusters \
  --cluster-name aks-prod \
  --resource-group rg-prod \
  --name dapr \
  --extension-type Microsoft.Dapr \
  --auto-upgrade-minor-version true \
  --configuration-settings "global.ha.enabled=true"
```

> [!WARNING]
> **Critical AKS `Microsoft.Dapr` Extension Gotchas**:
> - **Version Lag (`1.17.x-msft`)**: The managed AKS `Microsoft.Dapr` extension trails upstream Dapr releases (often by 1–2 minor versions). Match your Python/.NET/Java/TS SDK minor version to the cluster's `daprd` version (e.g., `dapr==1.17.x` + `dapr-ext-workflow==1.17.x` on `1.17.x-msft`), OR use upstream open-source Helm chart `dapr/dapr` directly when you need Dapr `1.19.x` features immediately.
> - **Never Mix Extension + Helm**: Never install `helm install dapr dapr/dapr` onto a cluster that already has the `Microsoft.Dapr` extension enabled (or vice versa) - conflicting CRDs and mutating webhooks will corrupt `dapr-system`.
> - **Immutable Post-Creation HA Settings**: Set `global.ha.enabled=true` at initial `az k8s-extension create` time; toggling HA or `dapr_placement`/`dapr_scheduler` StatefulSet volume settings via `az k8s-extension update` fails on immutable Kubernetes `StatefulSet` fields unless recreated.

### 2. Keyless Entra Workload Identity for Dapr Pods on AKS
1. Annotate the Kubernetes `ServiceAccount` with `azure.workload.identity/client-id: "<MI_CLIENT_ID>"`.
2. Add pod label **`azure.workload.identity/use: "true"`** on `spec.template.metadata.labels` of your `Deployment` (required so the AKS mutating webhook projects federated OIDC tokens into **both** your app container and the injected `daprd` sidecar!).
3. Add `metadata: [{ name: azureClientId, value: "<MI_CLIENT_ID>" }]` to your Azure Dapr `Component` CRDs (`state.azure.cosmosdb`, `pubsub.azure.servicebus.*`, `secretstores.azure.keyvault`, `conversation.openai`).
