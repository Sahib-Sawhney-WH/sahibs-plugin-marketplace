# Canonical Dapr Audit & Review Report Format

Every static review or audit performed by `dapr-review-and-validate` emits findings in this exact structure so developers and CI pipelines get deterministic, actionable output.

## Rules for Emitting Reports

1. **Read-Only Audit**: Never modify user files during a review unless the user explicitly asks to apply fixes.
2. **Never Leak Secrets**: Never print literal secret, token, password, or connection-string values in findings - cite only `file:line` and the metadata/variable key name.
3. **Accurate Counts**: Write the finding bullets under `## Critical`, `## Warnings`, `## Suggestions`, and `## Please verify` **first**, count the bullets in each section, and then write the four exact counts into the `Found:` summary line. Omit empty severity headings.
4. **Stable Rule IDs**:
   - `DCRD-NNN` / `DK8S-NNN` / `DACA-NNN` / `DSEC-NNN` - CRDs, Kubernetes workloads, Azure Container Apps, and Security/Resiliency
   - `DWF-DET-NNN` / `DWF-ACT-NNN` / `DWF-MGT-NNN` - Workflow determinism, activities, and management endpoints
   - `DPS-PUB-NNN` / `DPS-SUB-NNN` / `DPS-CFG-NNN` - Pub/Sub publishing, subscriptions, and broker config
   - `DAG-TOOL-NNN` / `DAG-MEM-NNN` / `DAG-ORCH-NNN` / `DAG-OBS-NNN` / `DAG-HOOK-NNN` - Open-source Dapr Agents

## Template

```markdown
# Dapr Audit Report

Target: <scope path or files>
Environment / Stack: <e.g., Python + Kubernetes | .NET + Azure Container Apps | dapr-agents local>
Found: <C> critical, <W> warnings, <S> suggestions, <V> to verify

## Critical
- [<RULE-ID>] `<file>:<line>` - <concise problem statement>
  Why: <runtime failure, data loss, or security impact>
  Fix: <specific, copy-pasteable remediation>

## Warnings
- [<RULE-ID>] `<file>:<line>` - <concise problem statement>
  Why: <operational, resiliency, or correctness risk>
  Fix: <specific remediation>

## Suggestions
- [<RULE-ID>] `<file>:<line>` - <concise improvement>
  Why: <maintainability, performance, or observability benefit>
  Fix: <specific improvement>

## Please verify
- [<RULE-ID>] `<file>:<line>` - <item that depends on external cluster/IAM/broker config>
  Why: <what cannot be proven statically>
  Fix: <how to confirm or harden>

## Next steps
- <1-3 prioritized follow-up actions>
```
