# Apex (`v1.5.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

Scales spec and verification rigor to task size, delegating only where it pays (short work is built in the main session and audited once; long, parallel, or risky plans go to per-task subagents with mechanical `task_brief.py` extraction), code & test-bloat hygiene checks, and an opt-in autopilot that logs every decision.

Built from [`obra/superpowers`](https://github.com/obra/superpowers) and [`cursor/plugins/pstack`](https://github.com/cursor/plugins/tree/main/pstack) for Claude Code, Antigravity, Cursor, Gemini CLI, Codex, Copilot, Windsurf, Cline, and OpenCode.

---

## Install

```bash
# Claude Code Marketplace
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install apex@sahibs-plugin-marketplace

# Universal Skills CLI (Claude Code, Cursor, Codex, Antigravity, Copilot, Windsurf, Cline, OpenCode)
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/apex

# Gemini CLI
gemini extensions install https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace --path plugins/apex
```

For Cursor marketplace installs, add `Sahib-Sawhney-WH/sahibs-plugin-marketplace` via `.cursor-plugin/marketplace.json`.

> **Migrating from `superpowers` or `pstack`**: Apex replaces both. Disable or uninstall `superpowers` first (`/plugin disable superpowers`) so its startup hook does not conflict with Apex's fast-track rules on small edits.

---

## How It Works (`v1.5.1`)

Small changes should not get stuck in a 20-minute spec loop, and multi-task plans should never drift into 9-task inline context bloat. Under `delegation="subagent"` (default), the main chat owns the architecture, Short Contract or Plan, `.apex/ledger/`, `.apex/decisions.tsv`, and verdicts - **never production code above `Surgical`**:

| Tier / Mode | When It Runs | What Happens |
| :--- | :--- | :--- |
| `Surgical` | `1-2` already-known files AND `<30 LOC`, clear fix | Edit inline (`0` `Agent` calls), run a real verification command, strip slop, report. |
| `Tactical` | `3-5` files OR `30-250 LOC`, clear goal | Post a 3-line **Short Contract** + checklist, then pick the mode by the **Delegation Payoff Rule**: `lean` for 1-2 tasks under ~150 LOC with no risky area (the main session builds and commits per task, then one `apex:spec-auditor` audits the whole range), otherwise `subagent` (`apex:slice-builder` + `apex:spec-auditor` per task). `--inline` opts out. |
| `Architectural` | Ambiguous scope, API/schema boundary, `6+` files / `>250 LOC` | Pin verbatim `file:line` signatures at plan time via `apex:scout`, align on a spec + plan, ask **1. Subagent-driven (Recommended - loads `apex:execute`) vs 2. Inline** (plain `"approved"` defaults to `apex:execute`, recorded in `.apex/ledger/`), and dispatch **every** task via `task_brief.py --emit-all .apex/briefs` -> `apex:slice-builder` -> per-task commit -> `apex:spec-auditor`. |
| `Autopilot` (opt-in) | `/apex:autopilot`, `/apex:go --auto`, or *"don't block"* | Logs a falsifiable Exit Predicate + `delegation` ruling in `.apex/decisions.tsv`, executes saved plans or new goals through per-task `task_brief.py` -> `apex:slice-builder` + `apex:spec-auditor` workers without asking, and pauses **only** on the 4 Hard Gates. |

**Lean Test & Safe CI Hygiene**: Apex requires every committed test to pin a real recorded runtime shape or a reachable safety invariant (1 parametrized test per behavior), classifies `/apex:interrogate` reachability without dropping security/data-loss bugs, requires the full test suite at `/apex:ship` unless `verify_evidence.py --ship --tier affected` confirms an automated CI full-suite workflow (`EVD-002`), and scans Python & JS/TS test diffs (`lean_diff_check.py`) for session-cached repo-walk memory hogs (`TEST-001`), `2^N` boolean flag grids (`TEST-002`), and mock `return X -> assert X` tautologies (`TEST-003`).

Guardrails are active by default (`--activation always`), and every hook runs in Node.js (~30-40ms, no Python startup). To keep Apex dormant in a repo until you type `/apex:*`, run `/apex:setup --activation on-demand`; to default a repo to inline execution, run `/apex:setup --delegation inline`.

### Enforced Rules (`v1.5.1`)

Skill text tells the model what to do; these hooks stop it when it drifts. Each check returns a real deny, ask, or block decision on the host, not advice:

| Check id | Hook | Rule enforced |
| :--- | :--- | :--- |
| `git-chain` | PreToolUse (shell) | Each git command that changes the repo runs as its own call: denies it joined with `&&`, `\|\|`, `;`, `&`, or newlines. Read-only git (`status`, `log`, `diff`, `show`, `rev-parse`, `rev-list`, `ls-remote`, ...) may chain; quotes, heredoc bodies, and pipes are fine. The deny lists only the repo-changing commands to split out (folding `cd <dir>` into `git -C <dir>`); the rest may stay chained. |
| `hard-gates` | PreToolUse (shell) | Asks for human approval on `git push`, `gh pr merge`, releases, destructive git (`reset --hard`, `clean -f`, `branch -D`, `checkout .`), `kubectl`/`helm` writes to a non-local cluster (local means the target context's API server is loopback, as with Lima, k3d, kind and OrbStack, or a `--context` like `orbstack`/`kind-*`, or an entry in `.apex/models.json` `"localKube"`: context names or kubeconfig paths such as `["dev-k3s", "~/.lima/"]`), `terraform`/`tofu apply`, cloud deploys, package publishes, `rm -rf` on root/home/parent/`.git`, and `DROP`/`TRUNCATE` SQL. Applies in every gear, autopilot included. When a gated step sits in a multi-step command, the prompt lists which steps tripped the gate (`step 3: kubectl apply ...`); approving still runs the whole command, since later steps often depend on earlier ones. `gh api` merges, releases, ref and workflow writes, and any `DELETE` are gated too. |
| `shell-writes` | PreToolUse (shell) | Denies file writes that bypass the edit checks: inline `python`/`node` scripts that write files, `sed -i`/`perl -i`, and any command's redirect into a source, plan, or doc file, or into a target hidden behind a variable (`> "$F"`). Output of a committed script or a build/test tool (`python gen.py > data.json`, `npm run ...`) is generated data and allowed. Files in the OS temp folder (`/tmp`, macOS `$TMPDIR`/`/private/tmp`, Windows `%TEMP%`), under `.apex/`, and outside the repo (such as agent memory under `~/.claude/`) are allowed. |
| `subagent-git` | PreToolUse (shell) | Read-only roles (`scout`, `investigator`, `spec-auditor`, `adversarial-judge`, `spec-challenger`) never change git state; `slice-builder`/`deslopper` never push, pull, rebase, reset, stash, switch branches, or rewrite history. |
| `orchestrator-edits` | PreToolUse (edit) | While a subagent-mode plan in `.apex/ledger/` has open tasks, the main session may only edit `.apex/` and `docs/apex/` inside the repo (files outside the repo, such as agent memory, are not covered); code changes, fix rounds included, go to `apex:slice-builder`. The ledger's `Execution Mode:` line decides the mode (`.apex/models.json` `delegation` is the fallback), so `inline` plans are never blocked. |
| `surgical-ceiling` | PreToolUse (edit) | Claude Code main session under `delegation: subagent`: once its own code/config edits since the last commit would pass Surgical (more than 2 files, or ~30 changed lines), the edit is denied and the work goes to `apex:slice-builder` behind a Short Contract. Docs, `.apex/`, and `docs/apex/` don't count; a new commit or 2h idle resets the tally; a ledger recording `Execution Mode: inline (source: user choice)` lifts it. |
| `plan-block` | PostToolUse (edit) | CRITICAL plan findings (`PLAN-001`, `PLAN-003`) block until the plan is fixed. Code findings stay advisory. |
| `ledger-stop` | Stop | Sends the agent back once if a ledger task was committed but never audited (`LEDGER-001`), still sits on `SPEC_FAIL` (`LEDGER-002`), or passed audit without a commit range (`LEDGER-003`). `AUDIT_PENDING`/`AUDITING`, `FIX_PENDING`/`FIXING`, or an "audit/fix ... in flight" note after the latest verdict counts as work in progress. A ledger that records commits or verdicts without checklist task lines is flagged (`LEDGER-004`), since nothing in it can be checked. Inline-mode ledgers are skipped, since no auditor runs there. |
| `guard-tamper` | PreToolUse (shell, edit) | Agents never change their own guardrails: denies edits and shell writes to Apex's guard code (the plugin's hooks, `~/.apex/hooks/`, `.apex/hooks/`) and to the user-only `enforce` / `localKube` keys in `.apex/models.json` (other keys stay editable). Reading and running the guards, `install_hooks.py`, and `.apex/` ledgers are unaffected. Only the user's own environment turns it off (`APEX_ENFORCE_SKIP=guard-tamper`), never `.apex/models.json`. |

Shell checks see through wrappers and nested shells: `timeout 60`, `env X=1`, `time`, `nohup`, `nice`, `sudo`, `xargs`, `( ... )`, `bash -c '...'`, `sh -lc "..."`, and `eval` are checked like the plain command.

Opt out per repo with `.apex/models.json` `"enforce": ["!hard-gates"]` (or `"enforce": "off"`), or per shell with `APEX_ENFORCE_SKIP=hard-gates,shell-writes` / `APEX_ENFORCE=off`.

**Other agents**: Claude Code loads these hooks from the plugin. For Codex, Copilot CLI, Cursor, Gemini CLI, and Antigravity, `install_hooks.py` registers the same guards using the same three scopes as Claude Code's plugin install (existing hooks are kept; re-running is safe):

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py" --host all                              # user: you, every repo (Antigravity has no user file, so it is skipped)
python "${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py" --host all --scope project --repo .     # project: everyone who clones; commit .apex/hooks/ and the configs
python "${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py" --host all --scope local --repo .       # local: you, this repo only; files listed in .git/info/exclude
```

The guards are copied (to `~/.apex/hooks/` for user scope, `.apex/hooks/` in the repo otherwise) and every config points at the copy, never at the versioned plugin folder; repo-scope commands use paths that work on any clone. Re-run after updating Apex to refresh the copy (and commit it again for project scope). Local scope skips any agent whose config file is already committed. Use one scope per repo, or the guards run twice. `--uninstall` removes the entries, and with `--host all` the copy too.

Hosts without a reliable "ask" decision from hooks (Codex, Cursor) block Hard Gates instead and tell the agent to have the user run the command. Cursor, Copilot, and Antigravity cannot block after an edit, so `plan-block` findings arrive as context there.

---

## Commands (`21`)

| Command | Purpose |
| :--- | :--- |
| `/apex:go` | Triage task size, enforce binary `apex:*` delegation (`--auto` runs autopilot, `--inline` opts out), and verify |
| `/apex:autopilot` | Run goals or saved plans end-to-end without Q&A, logging rulings (including delegation) to `.apex/decisions.tsv` |
| `/apex:catchup` | Read-only plain-English summary of what changed, what passed, and any open calls |
| `/apex:pause` | Stop at a clean boundary: start nothing new, let running subagents finish and record their results, then write a cold-start resume note in `.apex/ledger/` |
| `/apex:ship` | Finish a branch safely, open a `<40`-line PR briefing, or `--babysit <pr>` through CI and review threads |
| `/apex:setup` | Configure model presets (`balanced`, `max-rigor`, `fast`, `inherit`), `--activation`, `--autonomy`, and `--delegation` |
| `/apex:spec` | Clarify goals, non-goals, domain terms, and competing designs before coding |
| `/apex:sharpen` | Rewrite a rough prompt to go deeper (expert checks, primary artifacts, and empirical prototypes) |
| `/apex:plan` | Write and validate file-scoped plans (`validate_plan.py`) with plan-time signatures & Subagent vs Inline handoff |
| `/apex:execute` | Run an approved plan in `lean` mode (build inline, one plan audit) or `subagent` mode (`task_brief.py` briefs, `apex:slice-builder` + `apex:spec-auditor` per task) |
| `/apex:arena` | Compare 2-3 parallel implementations in isolated `.apex/worktrees/` and keep the best parts |
| `/apex:debug` | Reproduce, trace boundaries (`apex:investigator`), binary-search root cause, or inspect CPU/heap/SQLite captures |
| `/apex:statechart` | Map Mermaid state transitions and check deadlocks, duplicate events, and partial failures |
| `/apex:interrogate` | Adversarial review where findings survive only when proven by a real run |
| `/apex:prove` | Run `verify_evidence.py` (rejects `0 tests` runs) and check benchmark claims |
| `/apex:unslop` | Remove narration comments, dead wrappers, and swallowed errors (`lean_diff_check.py`) + clean up doc/PR prose |
| `/apex:how` | Trace runtime behavior and module boundaries via a read-only `apex:scout` subagent |
| `/apex:why` | Trace `git log` / blame history, separating commit evidence from inference |
| `/apex:teach` | Explain how and why a subsystem works in plain English with progressive build-up diagrams |
| `/apex:reflect` | Mine the current session for durable lessons and route them to structural checks or local skill updates |
| `/apex:codify` | Turn recurring bugs or corrections into types, lint checks, or tests |

---

## Components

- **10 skills (`skills/`)**: `apex-router`, `apex-spec-and-plan`, `apex-model-routing`, `apex-execute-and-tdd`, `apex-debug-and-forensics`, `apex-verify-and-prove`, `apex-lean-and-unslop`, `apex-review-and-arena`, `apex-understand-and-codify`, `apex-shared`.
- **7 subagents (`agents/`)**: `scout`, `investigator`, `spec-challenger`, `slice-builder`, `spec-auditor`, `adversarial-judge`, `deslopper` (invoked as `apex:<name>` with explicit role models and on-demand `Skill` access).
- **4 hooks (`hooks/`)**: `session-bootstrap.mjs` (`SessionStart` ~145-token router bootstrap), `pre-tool-guard.mjs` (`PreToolUse`), `post-edit-lean-guard.mjs` (`PostToolUse`), and `stop-ledger-audit.mjs` (`Stop`), sharing `core/checks.mjs` (rules), `core/kube.mjs` (local-cluster detection) and `core/host.mjs` (Claude Code, Codex, Copilot CLI, Cursor, Gemini CLI & Antigravity formats).
- **7 stdlib Python CLI scripts**: `configure_models.py`, `install_hooks.py`, `task_brief.py`, `log_decision.py` (refuses decision reasons that claim users, data or deployments without evidence, `DEC-001`), `lean_diff_check.py`, `verify_evidence.py`, `validate_plan.py`.

---

## Verify Locally

```bash
node scripts/validate-plugin.mjs
python scripts/configure_models.py --self-test
python scripts/install_hooks.py --self-test
python skills/apex-execute-and-tdd/scripts/task_brief.py --self-test
python skills/apex-execute-and-tdd/scripts/log_decision.py --self-test
python skills/apex-lean-and-unslop/scripts/lean_diff_check.py --self-test
python skills/apex-verify-and-prove/scripts/verify_evidence.py --self-test
python skills/apex-spec-and-plan/scripts/validate_plan.py --self-test
node scripts/replay_guard.mjs --self-test
python -m pytest tests
```

**Measure the shell guards on your own history**: `node scripts/replay_guard.mjs --out guard-replay.md` replays every shell command in your Claude Code transcripts (`~/.claude/projects`) and Codex sessions (`~/.codex/sessions`) through `git-chain`, `hard-gates`, `shell-writes`, and `guard-tamper`. The report shows how often each would ask or deny, grouped by command shape with masked examples, plus allowed commands that look destructive (possible misses). It runs locally (about 200,000 commands in 5 seconds) and reads nothing else; read the report before sharing it.

See [COMPATIBILITY.md](./COMPATIBILITY.md), [CONTRIBUTING.md](./CONTRIBUTING.md), and [LICENSE](./LICENSE) (MIT, with credit to Jesse Vincent's `obra/superpowers` and Lauren Tan's `cursor/plugins/pstack`).
