# GitHub Copilot Instructions - Cloud IaC

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md) when authoring `.bicep`, `.bicepparam`, or `.tf` files:
- Always attach `privateDnsZoneGroups` (`privatelink.*`) to Azure Private Endpoints, mark secrets `@secure()`, forbid `0.0.0.0/0` on admin/DB ports and `*` IAM actions, pin OIDC `sub` claims to exact repo + environment, use `moved`/`import` blocks, and enable purge/deletion protection on production data stores.
