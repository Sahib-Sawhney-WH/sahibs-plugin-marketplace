# Contributing to Apex (`v1.4.2`)

Every change to Apex applies its own rules: subtract before adding, prove changes work, and encode recurring fixes in validators or tests.

## Authoring Standards

1. **`agentskills.io` Frontmatter & Budget**: Every `skills/<name>/SKILL.md` requires `name: <name>` and a quoted `description` (<400 chars; total visible budget <4,500 chars across all skills).
2. **Self-Contained Links & Zero Em Dashes**: Every Markdown relative link and backtick `references/...` path inside `skills/` must exist on disk and stay inside `skills/`. Never use em dashes (`U+2014`); `validate-plugin.mjs` enforces this automatically.
3. **Zero External Runtime Dependencies**: Hooks run in pure Node.js (`>= 20.0`), and Python CLI scripts under `scripts/` and `skills/*/scripts/` use Python 3.10+ standard library only.
4. **Version Parity**: Keep `plugin.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, root marketplace manifests, `README.md`, `COMPATIBILITY.md`, `CONTRIBUTING.md`, `GEMINI.md`, `AGENTS.md`, and root `README.md` synchronized.

## Required Pre-PR Checks

```bash
node scripts/validate-plugin.mjs
python scripts/configure_models.py --self-test
python skills/apex-execute-and-tdd/scripts/task_brief.py --self-test
python skills/apex-execute-and-tdd/scripts/log_decision.py --self-test
python skills/apex-lean-and-unslop/scripts/lean_diff_check.py --self-test
python skills/apex-verify-and-prove/scripts/verify_evidence.py --self-test
python skills/apex-spec-and-plan/scripts/validate_plan.py --self-test
python -m pytest tests
```
