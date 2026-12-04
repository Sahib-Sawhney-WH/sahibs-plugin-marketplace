# Contributing to GraphQL Bridge (`v1.1.0`)

## Required Pre-PR Checks

Run from `plugins/graphql-bridge/`:

```bash
node scripts/validate-plugin.mjs
python skills/graphql-review-and-validate/scripts/validate_graphql_bff.py --self-test
python skills/graphql-translation-planner/scripts/plan_graphql_translation.py --self-test
python -m pytest tests
```
