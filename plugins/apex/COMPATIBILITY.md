# Apex Compatibility (`v1.5.0`)

Works with any codebase (Python, TypeScript/JavaScript, Rust, Go, C#/.NET, Java, C++, SQL, Terraform/Bicep/Kubernetes).

---

## 1. Supported Coding Agents

| Agent / IDE | Discovery & Enforcement Included |
| :--- | :--- |
| **Claude Code** | `.claude-plugin/plugin.json` + root `.claude-plugin/marketplace.json`, 21 `/apex:*` `commands/`, 7 `agents/` (with tuned `effort:` & on-demand `Skill` access), 10 `skills/`, `hooks/hooks.json` (`SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`), `CLAUDE.md` |
| **Cursor** | `.cursor-plugin/plugin.json` + root `.cursor-plugin/marketplace.json`, `.cursor/rules/apex-guidelines.mdc` (+ `/apex:setup` `.cursor/rules/apex-models.mdc`), `skills/*/SKILL.md` |
| **Google Antigravity** | `plugin.json`, `rules/AGENTS.md`, `skills/*/SKILL.md` |
| **Gemini CLI** | `gemini-extension.json`, `GEMINI.md`, `skills/*/SKILL.md` |
| **OpenAI Codex CLI** | `AGENTS.md`, `skills/*/SKILL.md`, `skills/apex-shared/agents/openai.yaml` |
| **GitHub Copilot** | `.github/copilot-instructions.md`, `skills/*/SKILL.md` |
| **Windsurf / Cline / OpenCode / `npx skills`** | `AGENTS.md` + `agentskills.io`-compliant `skills/*/SKILL.md` |


**Enforcement hooks on other agents**: `python scripts/install_hooks.py --host <codex|copilot|cursor|gemini|all>` copies `pre-tool-guard.mjs`, `post-edit-lean-guard.mjs`, `stop-ledger-audit.mjs`, and `core/` to `~/.apex/hooks/` and registers them in each agent's user-level config: `$CODEX_HOME/hooks.json`, `~/.copilot/hooks/apex.json`, `~/.cursor/hooks.json`, or `~/.gemini/settings.json`. `--scope project --repo .` instead copies the guards to `.apex/hooks/` and writes the repo files (`.codex/hooks.json`, `.github/hooks/apex.json`, `.cursor/hooks.json`, `.gemini/settings.json`, `.agents/hooks.json`) with paths that work on any clone, for committing; `--scope local` writes the same files but lists them in `.git/info/exclude`. Antigravity has no user-level hook file, so it needs project or local scope. Commands never point at the versioned plugin folder, so a plugin update needs only a re-run to refresh the copy. Windsurf, Cline, and OpenCode get the rules as text only.

---

## 2. Runtime Prerequisites

| Runtime | Version | Used By |
| :--- | :--- | :--- |
| **Node.js** | `>= 20.0` | `hooks/*.mjs` (~30-40ms in Node.js, no Python startup during tool calls), `scripts/validate-plugin.mjs` |
| **Python** | `>= 3.10` (stdlib only) | CLI scripts: `configure_models.py`, `install_hooks.py`, `task_brief.py`, `log_decision.py`, `lean_diff_check.py`, `verify_evidence.py`, `validate_plan.py` |
