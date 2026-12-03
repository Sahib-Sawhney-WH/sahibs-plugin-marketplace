# Apex Adaptive Engineering OS Compatibility (`v1.1.0`)

Language-agnostic, stack-agnostic engineering workflow plugin compatible with any codebase (Python, TypeScript/JavaScript, Rust, Go, C#/.NET, Java, C++, SQL, Terraform/Bicep/Kubernetes).

---

## 1. Coding Agent & Harness Support

| Agent / IDE | Discovery & Enforcement Included |
| :--- | :--- |
| **Claude Code** | `.claude-plugin/plugin.json` + root `.claude-plugin/marketplace.json`, 17 `/apex:*` `commands/`, 6 `agents/`, 10 `skills/`, `hooks/hooks.json` (`SessionStart` + `PostToolUse`), `CLAUDE.md` |
| **Cursor** | `.cursor-plugin/plugin.json` + root `.cursor-plugin/marketplace.json`, `.cursor/rules/apex-guidelines.mdc` (+ `/apex:setup` `.cursor/rules/apex-models.mdc`), `skills/*/SKILL.md` |
| **Google Antigravity** | `plugin.json`, `rules/AGENTS.md`, `skills/*/SKILL.md` |
| **Gemini CLI** | `gemini-extension.json`, `GEMINI.md`, `skills/*/SKILL.md` |
| **OpenAI Codex CLI** | `AGENTS.md`, `skills/*/SKILL.md`, `skills/apex-shared/agents/openai.yaml` |
| **GitHub Copilot** | `.github/copilot-instructions.md`, `skills/*/SKILL.md` |
| **Windsurf / Cline / OpenCode / `npx skills`** | `AGENTS.md` + `agentskills.io`-compliant `skills/*/SKILL.md` |

---

## 2. Runtime Prerequisites for CLI Helpers & Hooks

| Runtime | Version | Used By |
| :--- | :--- | :--- |
| **Node.js** | `>= 20.0` | `hooks/session-bootstrap.mjs`, `hooks/post-edit-lean-guard.mjs`, `scripts/validate-plugin.mjs` |
| **Python** | `>= 3.10` (stdlib only) | `configure_models.py`, `log_decision.py`, `lean_diff_check.py`, `verify_evidence.py`, `validate_plan.py` (zero third-party pip packages required) |
