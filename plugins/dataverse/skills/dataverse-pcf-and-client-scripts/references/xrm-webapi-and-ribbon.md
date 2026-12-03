# TypeScript `@types/xrm` Form Handlers, Async `OnSave` & Command Bar Guide

## 1. TypeScript Form Handler (`@types/xrm` + `esbuild`)

```bash
npm install --save-dev typescript @types/xrm esbuild
```

```typescript
export namespace Contoso.AccountForm {
  export async function onLoad(executionContext: Xrm.Events.EventContext): Promise<void> {
    const formContext = executionContext.getFormContext();
    const creditAttr = formContext.getAttribute<Xrm.Attributes.NumberAttribute>("creditlimit");
    const creditCtrl = formContext.getControl<Xrm.Controls.NumberControl>("creditlimit");

    if (creditAttr && creditCtrl && (creditAttr.getValue() ?? 0) > 1_000_000) {
      formContext.ui.setFormNotification("High-value credit account: VP approval required.", "INFO", "vip-credit");
    }

    const accountId = formContext.data.entity.getId().replace(/[{}]/g, "");
    if (accountId) {
      const openOpps = await Xrm.WebApi.retrieveMultipleRecords(
        "opportunity",
        `?$select=opportunityid,name&$filter=_parentaccountid_value eq ${accountId} and statecode eq 0&$top=5`
      );
      console.debug(`Open opportunities: ${openOpps.entities.length}`);
    }
  }

  // Enable "Async save handlers" in Model-Driven App Settings to await promises inside OnSave!
  export async function onSave(executionContext: Xrm.Events.SaveEventContext): Promise<void> {
    const eventArgs = executionContext.getEventArgs();
    eventArgs.preventDefaultOnError(); // Cancels save automatically if async validation rejects or calls preventDefault!
  }
}
```

---

## 2. Modern Command Bar (Power Fx Commands vs Classic Ribbon JS)

- Prefer **Modern Commanding (Power Fx)** inside App Designer for declarative `Visible` and `OnSelect` logic (`Patch(Self.Selected.Item, { 'Status Reason': 'Status Reason (Accounts)'.Approved }); Notify("Approved!")`).
- Fall back to TypeScript `CommandBar` functions (`primaryControl: Xrm.FormContext` passed via `PrimaryControl` CRM parameter) only when invoking custom `Xrm.Navigation.navigateTo` modal dialogs or Custom APIs with complex payloads.
