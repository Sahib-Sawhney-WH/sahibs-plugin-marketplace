---
description: "Analyze and generate Dapr Resiliency policies for retries, timeouts, circuit breakers, and dead-letter queues"
---

# `/dapr:resiliency` - Dapr Resiliency Policy Manager

Audit existing resiliency posture or generate production `kind: Resiliency` (`dapr.io/v1alpha1`) policies using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-shared/component-templates/resiliency-and-security.md` and `${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/SKILL.md`.

## Workflow

1. **Audit Current Project** (`analyze` mode):
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" .` to detect `DPS-CFG-003` (`Subscription` with `deadLetterTopic` lacking inbound `Resiliency` retry) and unscoped `Resiliency` resources (`DCRD-001` / `DSEC-005`).
   - Map all `apps`, `actors`, and `components` (outbound state/pubsub + inbound pubsub) lacking retry, timeout, or circuit-breaker targets.
2. **Generate `kind: Resiliency`** (`apply` mode):
   - Place `scopes:` at the **root** level (never inside `spec:`).
   - Pair every `Subscription` using `deadLetterTopic` with an `inbound` component retry policy so transient errors retry before dead-lettering.
   - Avoid stacking SDK-level retry loops on top of Dapr `Resiliency` retries for the same outbound call (prevents multiplicative retry storms).
   - For Dapr Workflows, keep activity retry logic deterministic via `RetryPolicy` on `call_activity` and reserve Dapr `Resiliency` for underlying component/service-invocation calls.
3. **Validate**:
   - Verify generated YAML with `validate_dapr.py`.

## Examples

```text
/dapr:resiliency analyze
/dapr:resiliency apply --app-id orders-api --pubsub pubsub --statestore statestore
```
