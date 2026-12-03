# CLAUDE.md - GraphQL Bridge Plugin

See [`AGENTS.md`](./AGENTS.md) for the skill routing table and [`rules/AGENTS.md`](./rules/AGENTS.md) for Protocol Translation, Semantic ACL, `DataLoader`, Dapr BFF, and `i18n` invariants.

## Plugin Verification

```bash
node scripts/validate-plugin.mjs
python skills/graphql-review-and-validate/scripts/validate_graphql_bff.py --self-test
python skills/graphql-translation-planner/scripts/plan_graphql_translation.py --self-test
python -m pytest tests
```
