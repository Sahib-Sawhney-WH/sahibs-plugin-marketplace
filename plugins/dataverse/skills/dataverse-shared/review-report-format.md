# Canonical Dataverse Review & Audit Report Format

Structure every Dataverse static code, OData, C# `IPlugin`, PCF, and Solution ALM review strictly in this format (never print raw secrets or tokens):

```markdown
# Dataverse Review & Validation Report

Scope: <files, solutions, plug-ins, or apps reviewed>
Pinned Stack: <Python SDK v1.x vs v0.x | .NET ServiceClient / net462 IPlugin | PCF Virtual/Standard | Web API v9.2>
Found: <C> critical, <W> warnings, <S> suggestions, <V> to verify

## Critical
- [<RULE-ID>] `<file>:<line>` — <concise problem summary>
  Why: <runtime failure, data leak, or throttling impact>
  Fix: <exact code, OData, or XML fix>

## Warnings
- [<RULE-ID>] `<file>:<line>` — <concise problem summary>
  Why: <impact>
  Fix: <exact fix>

## Suggestions
- [<RULE-ID>] `<file>:<line>` — <improvement>

## Please verify
- `<item requiring live environment or Power Platform Admin Center confirmation>`
```
