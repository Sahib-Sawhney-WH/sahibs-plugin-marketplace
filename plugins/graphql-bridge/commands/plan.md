---
description: "Plan a GraphQL Protocol Translation BFF, Semantic Anti-Corruption Layer (ACL), Federation v2 supergraph, Dapr bridge, and i18n setup via plan_graphql_translation.py"
---

# `/graphql-bridge:plan` - Plan GraphQL Translation & ACL Architecture

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-translation-planner/scripts/plan_graphql_translation.py" --sources <domain:proto,...> --runtime <stack> --dapr --i18n --emit-dir ./graphql-plan` to generate a full topology recommendation, canonical-to-downstream ACL mapping matrix, and validated starter `.graphql` SDL.
