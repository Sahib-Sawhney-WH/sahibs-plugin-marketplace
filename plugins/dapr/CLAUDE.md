# CLAUDE.md - Open-Source Dapr & Dapr Agents Master Plugin

See [`AGENTS.md`](./AGENTS.md) for the complete skill routing table and core engineering invariants, and [`rules/AGENTS.md`](./rules/AGENTS.md) for detailed CRD, SDK, Dapr Agents, and multi-cloud security rules.

## Plugin Verification

When editing skills, manifests, or shared references in this repository, run:

```bash
node scripts/validate-plugin.mjs
python skills/dapr-review-and-validate/scripts/validate_dapr.py --self-test
python skills/dapr-review-and-validate/scripts/validate_dapr_code.py --self-test
python -m pytest tests
```

## Authoring Standards
- Keep every skill inside `skills/<skill-name>/SKILL.md` with lowercase kebab-case `name` matching its directory name.
- Keep `description` fields concise (< 350 chars each, total < 4,000 chars across all skills) and free of unquoted `: ` sequences so YAML parsers across Claude Code, Codex, Cursor, Antigravity, Gemini CLI, and Copilot parse them identically.
- Store shared cross-skill files inside `skills/dapr-shared/` and reference them via `../dapr-shared/...` so `npx skills add` installations remain self-contained.
- Maintain strict adherence to 100% open-source CNCF Dapr and `dapr-agents` (Apache-2.0 / MIT).
