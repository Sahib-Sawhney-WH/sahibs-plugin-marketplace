---
name: graphql-review-and-validate
description: "Audit .graphql/.gql SDL schemas and Python, .NET, TypeScript, and Go resolvers for N+1 RPC storms, singleton DataLoader leaks, missing depth/alias limits, Float money fields, and leaky ACL names."
---

# GraphQL Schema & BFF Resolver Audit

Run `scripts/validate_graphql_bff.py` across `.graphql`/`.gql` SDL files and Python (`Strawberry`), TypeScript (`Apollo`/`Yoga`/`Pothos`), C# (`HotChocolate 16`), and Go (`gqlgen`) resolver code.

## References
- **Complete `GQL-*` rule catalog**: [translation-patterns-and-rules.md](../graphql-bridge-shared/references/translation-patterns-and-rules.md)
- **Ecosystem version matrix & forbidden anti-patterns**: [version-matrix-and-forbidden-patterns.md](../graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md)

```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_graphql_bff.py" <src-or-schema-dir>
```
