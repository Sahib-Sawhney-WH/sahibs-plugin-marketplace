# The 4-Level `/apex:codify` Structural Hierarchy

## Why Prose Instructions Decay
Agents skip or forget markdown bullets under long contexts; compilers, AST hooks, and test runners never forget!

| Mistake Class | Weak Fix (Level 5 Prose) | Strong Structural Fix (Levels 1–3) |
| :--- | :--- | :--- |
| Agents pass raw unvalidated strings as SQL/OData IDs | `"Remember to validate IDs"` in `AGENTS.md` | **Level 2 Type**: `RecordId` branded/validated type accepted by repository methods |
| Agents copy an outdated helper `legacyFetch()` still sitting in `utils/` | `"Do not use legacyFetch()"` | **Level 1 Architecture**: Migrate remaining callers and **delete `legacyFetch()`** |
| Agents forget version parity across 6 JSON/MD files | `"Update all 6 files on release"` | **Level 3 Script**: `validate-plugin.mjs` version-parity gate in CI + clear fix message |
| Agents swallow exceptions with `except Exception: pass` | `"Never swallow errors"` | **Level 3 Hook**: `lean_diff_check.py` `SLOP-003` running in `PostToolUse` |

## Verification Rule for Every `/apex:codify` Change
1. Re-introduce the exact historical mistake temporarily.
2. Run the new typecheck / lint / test command and **capture it failing with an actionable message**.
3. Restore the clean code and confirm `exit 0`.
