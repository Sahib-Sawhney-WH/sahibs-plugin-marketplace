# FetchXML Aggregations, Paging Cookies & Change Tracking Delta Sync

## 1. FetchXML Grouped Aggregations (`aggregate="true"`)

```xml
<fetch aggregate="true">
  <entity name="opportunity">
    <attribute name="estimatedvalue" alias="total_pipeline" aggregate="sum" />
    <attribute name="opportunityid" alias="deal_count" aggregate="countcolumn" />
    <attribute name="stepname" alias="stage" groupby="true" />
    <filter>
      <condition attribute="statecode" operator="eq" value="0" />
    </filter>
  </entity>
</fetch>
```
Execute via `dataverse_query_fetchxml(table_schema_name="opportunity", fetch_xml=...)` or `GET /api/data/v9.2/opportunities?fetchXml=<url-encoded-xml>`.

---

## 2. FetchXML Server-Side Paging Cookies (`>5,000` Rows)

When `@Microsoft.Dynamics.CRM.morerecords` is `true`, extract `@Microsoft.Dynamics.CRM.fetchxmlpagingcookie`, XML-escape its inner `pagingcookie` attribute, and inject `page="2" paging-cookie="<escaped>"` on `<fetch>` for deterministic cursor pagination without offset scan penalties.

---

## 3. End-to-End Change Tracking Delta Loop (Python)

```python
def sync_accounts_delta(session, saved_delta_link: str | None) -> tuple[list[dict], list[str], str]:
    """Returns (upserts, deleted_ids, new_delta_link)."""
    url = saved_delta_link or "accounts?$select=accountid,name,telephone1,statecode"
    headers = {"Prefer": "odata.track-changes,odata.maxpagesize=1000"}
    upserts: list[dict] = []
    deleted_ids: list[str] = []

    while url:
        resp = session.request("GET", url, extra_headers=headers).json()
        for item in resp.get("value", []):
            odata_ctx = str(item.get("@odata.context", ""))
            if odata_ctx.endswith("/$deletedEntity") or item.get("reason") == "deleted":
                deleted_ids.append(item["id"])
            else:
                upserts.append(item)
        if "@odata.deltaLink" in resp:
            return upserts, deleted_ids, resp["@odata.deltaLink"]
        url = resp.get("@odata.nextLink")

    raise RuntimeError("Table does not have Change Tracking enabled in Dataverse.")
```
