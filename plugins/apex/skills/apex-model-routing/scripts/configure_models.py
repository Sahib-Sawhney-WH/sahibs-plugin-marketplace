#!/usr/bin/env python3
"""
Apex Cognitive Multi-Model, Activation, Autonomy & Delegation Configurator (`configure_models.py`)
==================================================================================================

Generates `.apex/models.json` (and optional `.cursor/rules/apex-models.mdc` +
`.claude/rules/apex-models.md`) mapping cognitive engineering roles to optimal model
tiers, configuring session activation (`always` vs `on-demand`), setting the
human-autonomy gear (`adaptive`, `autopilot`, `collaborative`), and locking the
default execution delegation mode (`subagent` vs `inline`):

Roles:
- `scout`:   Fast, low-latency repo search & `/apex:how` / `/apex:why` tracing (`apex:scout`)
- `builder`: Frontier coding model for TDD slices, forensics & cleanup (`apex:slice-builder`, `apex:investigator`, `apex:deslopper`)
- `judge`:   Deep-reasoning model for spec audits, trade-offs & `/apex:interrogate` (`apex:spec-auditor`, `apex:spec-challenger`, `apex:adversarial-judge`)

Delegation Modes (`--delegation`):
- `subagent` (default): the Delegation Payoff Rule. Surgical (1-2 known files, <30 LOC) runs
  inline; short Tactical (1-2 tasks, <=150 LOC, no risky area) runs `lean` (main session builds,
  one `apex:spec-auditor` plan audit); longer, parallel, risky, or Architectural work dispatches
  each task to `apex:slice-builder` + `apex:spec-auditor` (`--inline` opts out per run).
- `inline`: Execute tasks inline in the main conversation unless subagents are explicitly requested.

Run `python configure_models.py --self-test` to verify offline.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

ACTIVATION_MODES: Dict[str, str] = {
    "always": "Always-on lightweight guardrails (`SessionStart` router bootstrap + `PostToolUse` anti-slop checks active by default).",
    "on-demand": "Explicit `/poteto-mode`-style activation: hooks stay dormant until you invoke `/apex:go`, `/apex:autopilot`, or another `/apex:*` command.",
}

AUTONOMY_MODES: Dict[str, str] = {
    "adaptive": (
        "3-tier adaptive alignment: Surgical (1-2 known files, <30 LOC) executes inline; "
        "Tactical (3-5 files or 30-250 LOC) posts a Short Contract and runs `lean` or `subagent` per the Delegation Payoff Rule; "
        "Architectural (6+ files / >250 LOC / boundary) runs Socratic spec + plan approval (asking subagent-driven vs inline, defaulting to subagent-driven)."
    ),
    "autopilot": (
        "Never Block on the Human: main chat owns architecture, plan, ledger, and verdicts - NEVER multi-task code. "
        "Self-ground via `apex:scout` + `apex:spec-challenger`, log the delegation ruling in `.apex/decisions.tsv`, "
        "run each task in the mode the Delegation Payoff Rule picks (`lean` or `subagent`; `inline` only with `--inline` or `delegation=\"inline\"`), "
        "and pause ONLY on the 4 Hard Gates."
    ),
    "collaborative": (
        "Human-gated alignment: present a concise spec/plan & the execution mode the Delegation Payoff Rule picks (lean or subagent, inline on request) "
        "and wait for explicit approval before Tactical or Architectural implementation."
    ),
}

DELEGATION_MODES: Dict[str, str] = {
    "subagent": (
        "Delegation Payoff Rule above Surgical: short Tactical work (1-2 tasks, <=150 LOC, no risky area) runs `lean` "
        "(main session builds, one `apex:spec-auditor` plan audit); longer, parallel, risky, or Architectural work "
        "dispatches each task to `apex:slice-builder` followed by `apex:spec-auditor` (`--inline` opts out)."
    ),
    "inline": (
        "Inline execution in the main conversation unless `--subagents`, `/apex:execute`, or `/apex:arena` is explicitly requested."
    ),
}

PRESETS: Dict[str, Dict[str, Any]] = {
    "balanced": {
        "preset": "balanced",
        "description": "Fast Scout for context hygiene, balanced Builder for TDD slices, high-reasoning Judge for architecture & adversarial review.",
        "roles": {
            "scout": {"claude": "haiku", "antigravity": "flash", "cursor": "inherit", "reasoning_effort": "low"},
            "builder": {"claude": "sonnet", "antigravity": "inherit", "cursor": "inherit", "reasoning_effort": "medium"},
            "judge": {"claude": "opus", "antigravity": "pro", "cursor": "inherit", "reasoning_effort": "high"},
        },
        "arena_candidates": ["minimal-baseline", "clean-architecture"],
    },
    "max-rigor": {
        "preset": "max-rigor",
        "description": "High-reasoning frontier models across both Builder and Judge roles for mission-critical distributed/security systems.",
        "roles": {
            "scout": {"claude": "sonnet", "antigravity": "flash", "cursor": "inherit", "reasoning_effort": "medium"},
            "builder": {"claude": "opus", "antigravity": "pro", "cursor": "inherit", "reasoning_effort": "high"},
            "judge": {"claude": "opus", "antigravity": "pro", "cursor": "inherit", "reasoning_effort": "xhigh"},
        },
        "arena_candidates": ["minimal-baseline", "types-first-redesign", "performance-first"],
    },
    "fast": {
        "preset": "fast",
        "description": "Low-latency iteration for rapid prototyping while keeping a strong Judge for final verification.",
        "roles": {
            "scout": {"claude": "haiku", "antigravity": "flash_lite", "cursor": "inherit", "reasoning_effort": "low"},
            "builder": {"claude": "sonnet", "antigravity": "flash", "cursor": "inherit", "reasoning_effort": "medium"},
            "judge": {"claude": "sonnet", "antigravity": "pro", "cursor": "inherit", "reasoning_effort": "high"},
        },
        "arena_candidates": ["minimal-baseline", "pragmatic-slice"],
    },
    "inherit": {
        "preset": "inherit",
        "description": "All subagents inherit the active session model (zero cross-model switching).",
        "roles": {
            "scout": {"claude": "inherit", "antigravity": "inherit", "cursor": "inherit", "reasoning_effort": "inherit"},
            "builder": {"claude": "inherit", "antigravity": "inherit", "cursor": "inherit", "reasoning_effort": "inherit"},
            "judge": {"claude": "inherit", "antigravity": "inherit", "cursor": "inherit", "reasoning_effort": "inherit"},
        },
        "arena_candidates": ["minimal-baseline", "clean-architecture"],
    },
}


def render_markdown_rule(cfg: Dict[str, Any]) -> str:
    r = cfg["roles"]
    activation = cfg.get("activation", "always")
    autonomy = cfg.get("autonomy", "adaptive")
    delegation = cfg.get("delegation", "subagent")
    activation_desc = ACTIVATION_MODES.get(activation, ACTIVATION_MODES["always"])
    autonomy_desc = AUTONOMY_MODES.get(autonomy, AUTONOMY_MODES["adaptive"])
    delegation_desc = DELEGATION_MODES.get(delegation, DELEGATION_MODES["subagent"])
    return (
        f"# Apex Multi-Model Routing, Autonomy & Delegation (`{cfg['preset']}` | activation=`{activation}` | autonomy=`{autonomy}` | delegation=`{delegation}`)\n\n"
        f"> **Subagent Bypass**: If you were spawned as an `apex:*` subagent (`scout`, `investigator`, `slice-builder`, `deslopper`, "
        f"`spec-challenger`, `spec-auditor`, `adversarial-judge`), execute your assigned brief directly and NEVER spawn or delegate to subagents.\n\n"
        f"- **Activation Mode (`{activation}`)**: {activation_desc}\n"
        f"- **Autonomy Gear (`{autonomy}`)**: {autonomy_desc}\n"
        f"- **Delegation Mode (`{delegation}`)**: {delegation_desc}\n"
        f"- **Scout (`apex:scout` - unfamiliar repo sweeps, `/apex:how`, `/apex:why`, verbatim `file:line` signatures, <400 words)**: "
        f"Claude `{r['scout']['claude']}` | Antigravity `{r['scout']['antigravity']}` | Cursor `{r['scout']['cursor']}` (effort: `{r['scout']['reasoning_effort']}`)\n"
        f"- **Builder (`apex:slice-builder` for each task in `subagent` mode, `apex:investigator` for read+Bash forensics, `apex:deslopper` for >=80-LOC cleanup)**: "
        f"Claude `{r['builder']['claude']}` | Antigravity `{r['builder']['antigravity']}` | Cursor `{r['builder']['cursor']}` (effort: `{r['builder']['reasoning_effort']}`)\n"
        f"- **Judge (`apex:spec-auditor` per task in `subagent` mode and once per `lean` plan, `apex:spec-challenger`, and `apex:adversarial-judge` for high-risk slices, final gates & `/apex:interrogate`)**: "
        f"Claude `{r['judge']['claude']}` | Antigravity `{r['judge']['antigravity']}` | Cursor `{r['judge']['cursor']}` (effort: `{r['judge']['reasoning_effort']}`)\n"
    )


# Hand-set enforcement keys that /apex:setup never generates, kept when the file is rewritten.
USER_KEYS = ("enforce", "localKube")


def write_routing_config(
    workspace: Path,
    preset: str = "balanced",
    emit_harness_rules: bool = False,
    autonomy: str = "adaptive",
    activation: str = "always",
    delegation: str = "subagent",
) -> Path:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: {', '.join(PRESETS)}")
    if autonomy not in AUTONOMY_MODES:
        raise ValueError(f"Unknown autonomy mode '{autonomy}'. Choose from: {', '.join(AUTONOMY_MODES)}")
    if activation not in ACTIVATION_MODES:
        raise ValueError(f"Unknown activation mode '{activation}'. Choose from: {', '.join(ACTIVATION_MODES)}")
    if delegation not in DELEGATION_MODES:
        raise ValueError(f"Unknown delegation mode '{delegation}'. Choose from: {', '.join(DELEGATION_MODES)}")

    cfg = copy.deepcopy(PRESETS[preset])
    cfg["activation"] = activation
    cfg["autonomy"] = autonomy
    cfg["delegation"] = delegation

    apex_dir = workspace / ".apex"
    apex_dir.mkdir(parents=True, exist_ok=True)
    out_json = apex_dir / "models.json"
    if out_json.is_file():
        try:
            previous = json.loads(out_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
        for key in USER_KEYS:
            if isinstance(previous, dict) and key in previous:
                cfg[key] = previous[key]
    out_json.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    if emit_harness_rules:
        md_body = render_markdown_rule(cfg)
        claude_rule = workspace / ".claude" / "rules" / "apex-models.md"
        claude_rule.parent.mkdir(parents=True, exist_ok=True)
        claude_rule.write_text(md_body, encoding="utf-8")

        always_apply = "true" if activation == "always" else "false"
        cursor_rule = workspace / ".cursor" / "rules" / "apex-models.mdc"
        cursor_rule.parent.mkdir(parents=True, exist_ok=True)
        cursor_rule.write_text(
            f"---\ndescription: Apex cognitive model routing, autonomy, and delegation configuration\nalwaysApply: {always_apply}\n---\n\n"
            + md_body,
            encoding="utf-8",
        )
    return out_json


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        for name in PRESETS:
            for mode in AUTONOMY_MODES:
                for act in ACTIVATION_MODES:
                    for deleg in DELEGATION_MODES:
                        out = write_routing_config(
                            ws,
                            name,
                            emit_harness_rules=True,
                            autonomy=mode,
                            activation=act,
                            delegation=deleg,
                        )
                        parsed = json.loads(out.read_text(encoding="utf-8"))
                        assert parsed["preset"] == name
                        assert parsed["autonomy"] == mode
                        assert parsed["activation"] == act
                        assert parsed["delegation"] == deleg
                        assert {"scout", "builder", "judge"} == set(parsed["roles"].keys())
                        md_text = (ws / ".claude" / "rules" / "apex-models.md").read_text(encoding="utf-8")
                        assert f"Autonomy Gear (`{mode}`)" in md_text
                        assert f"Activation Mode (`{act}`)" in md_text
                        assert f"Delegation Mode (`{deleg}`)" in md_text
                        assert "Subagent Bypass" in md_text
                        mdc_text = (ws / ".cursor" / "rules" / "apex-models.mdc").read_text(encoding="utf-8")
                        expected_apply = "true" if act == "always" else "false"
                        assert f"alwaysApply: {expected_apply}" in mdc_text
    print(
        "PASS  configure_models.py self-test "
        "(all 4 presets x 3 autonomy gears x 2 activation modes x 2 delegation modes & rule writers succeeded)"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure Apex multi-model routing, activation, autonomy gear, and delegation mode")
    parser.add_argument("--preset", choices=list(PRESETS.keys()), default=None, help="Model routing preset (default: balanced or existing)")
    parser.add_argument(
        "--activation",
        choices=list(ACTIVATION_MODES.keys()),
        default=None,
        help="Session activation mode: always (default) or on-demand",
    )
    parser.add_argument(
        "--autonomy",
        choices=list(AUTONOMY_MODES.keys()),
        default=None,
        help="Default alignment/autonomy gear: adaptive (default), autopilot, or collaborative",
    )
    parser.add_argument(
        "--delegation",
        choices=list(DELEGATION_MODES.keys()),
        default=None,
        help="Default execution delegation above Surgical: subagent (default, Delegation Payoff Rule: lean or per-task subagents) or inline",
    )
    parser.add_argument("--workspace", default=".", help="Target project workspace root")
    parser.add_argument("--emit-rules", action="store_true", help="Also write .claude/rules/apex-models.md and .cursor/rules/apex-models.mdc")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    ws = Path(args.workspace).resolve()
    existing_preset = "balanced"
    existing_autonomy = "adaptive"
    existing_activation = "always"
    existing_delegation = "subagent"
    existing_path = ws / ".apex" / "models.json"
    if existing_path.is_file():
        try:
            existing_cfg = json.loads(existing_path.read_text(encoding="utf-8"))
            if existing_cfg.get("preset") in PRESETS:
                existing_preset = existing_cfg["preset"]
            if existing_cfg.get("autonomy") in AUTONOMY_MODES:
                existing_autonomy = existing_cfg["autonomy"]
            if existing_cfg.get("activation") in ACTIVATION_MODES:
                existing_activation = existing_cfg["activation"]
            if existing_cfg.get("delegation") in DELEGATION_MODES:
                existing_delegation = existing_cfg["delegation"]
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"Warning: ignoring malformed {existing_path} ({exc})\n")

    chosen_preset = args.preset or existing_preset
    chosen_autonomy = args.autonomy or existing_autonomy
    chosen_activation = args.activation or existing_activation
    chosen_delegation = args.delegation or existing_delegation

    out = write_routing_config(
        ws,
        chosen_preset,
        emit_harness_rules=args.emit_rules,
        autonomy=chosen_autonomy,
        activation=chosen_activation,
        delegation=chosen_delegation,
    )
    print(
        f"Wrote Apex `{chosen_preset}` profile (activation=`{chosen_activation}`, autonomy=`{chosen_autonomy}`, delegation=`{chosen_delegation}`) to {out}"
    )


if __name__ == "__main__":
    main()
