# OData v4 Query Syntax Reference (`Web API v9.2`)

## 1. Core Query Parameters

| Parameter | Purpose | Example |
| :--- | :--- | :--- |
| `$select` | Explicit column logical names (**always specify!**) | `$select=accountid,name,telephone1` |
| `$filter` | Boolean filter predicate | `$filter=statecode eq 0 and revenue gt 1000000` |
| `$orderby` | Sort order (`asc` / `desc`) | `$orderby=revenue desc,name asc` |
| `$top` | Cap total records returned (no `Prefer: odata.maxpagesize` together with `$top`!) | `$top=50` |
| `$expand` | Join single-valued or collection-valued navigation properties | `$expand=primarycontactid($select=fullname,emailaddress1)` |
| `$count` | Include `@odata.count` (capped at 5,000 unless FetchXML aggregate used) | `$count=true` |
| `$apply` | OData server-side `groupby` / `aggregate` | `$apply=groupby((industrycode),aggregate(revenue with sum as total))` |

---

## 2. Comparison, Logical & String Operators

- **Comparison**: `eq`, `ne`, `gt`, `ge`, `lt`, `le`
- **Logical**: `and`, `or`, `not`, parentheses `(...)`
- **Strings**: `contains(name,'Contoso')`, `startswith(name,'Con')` *(prefer `startswith` over leading-wildcard `contains` for SQL index seek!)*, `endswith(emailaddress1,'@contoso.com')`
- **Escaping**: Escape single quotes by doubling them: `contains(name,'O''Reilly')`, and URL-encode `#`, `&`, `%`, `+` in raw query strings.

---

## 3. Lookups, GUIDs, Choices & Dataverse Filter Functions

```text
# Filter by Primary Key or Lookup GUID (NO quotes around GUIDs!)
accountid eq 11111111-1111-1111-1111-111111111111
_parentaccountid_value eq 11111111-1111-1111-1111-111111111111

# MultiSelect Choice (Picklist)
Microsoft.Dynamics.CRM.ContainValues(PropertyName='contoso_tags',PropertyValues=['725000001','725000002'])

# Relative Date & User Context Functions
Microsoft.Dynamics.CRM.LastXDays(PropertyName='createdon',PropertyValue=30)
Microsoft.Dynamics.CRM.EqualUserId(PropertyName='ownerid')
Microsoft.Dynamics.CRM.EqualBusinessId(PropertyName='owningbusinessunit')
```

---

## 4. Collection `$expand` & Formatted Annotations

```http
GET /api/data/v9.2/accounts?$select=name&$expand=contact_customer_accounts($select=fullname,emailaddress1;$filter=statecode eq 0;$top=5) HTTP/1.1
Prefer: odata.maxpagesize=250,odata.include-annotations="OData.Community.Display.V1.FormattedValue"
```
Formatted labels return alongside raw values as `<column>@OData.Community.Display.V1.FormattedValue`.
