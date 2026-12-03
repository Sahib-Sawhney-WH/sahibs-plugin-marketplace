---
name: dataverse-shared
description: "Shared version matrix, Service Protection API limits, Dataverse hex/HTTP error codes, and audit report formatting referenced by other Dataverse skills."
disable-model-invocation: true
user-invocable: false
---

# Dataverse Shared Reference Library

Internal support assets referenced via `../dataverse-shared/...` by the user-invocable Dataverse skills:
- [versions-and-limits.md](./versions-and-limits.md) - SDK versions (`PowerPlatform-Dataverse-Client` v1.x, `Microsoft.PowerPlatform.Dataverse.Client`, `pac` CLI) & Service Protection limits (`429`, `x-ms-dop-hint`)
- [error-codes.md](./error-codes.md) - Dataverse Web API / OrganizationService hex error codes (`0x8004...`, `0x80072321`, `AADSTS500011`)
- [review-report-format.md](./review-report-format.md) - Canonical severity-graded audit report template
