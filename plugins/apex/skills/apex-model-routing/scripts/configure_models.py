#!/usr/bin/env python3
"""
Apex Cognitive Multi-Model, Activation & Autonomy Configurator (`configure_models.py`)
======================================================================================

Generates `.apex/models.json` (and optional `.cursor/rules/apex-models.mdc` +
`.claude/rules/apex-models.md`) mapping cognitive engineering roles to optimal model
tiers, configuring session activation (`always` vs `on-demand`), and setting
the default human-autonomy gear (`adaptive`, `autopilot`, `collaborative`):

Roles:
- `scout`:   Fast, low-latency repo search & `/apex:how` / `/apex:why` tracing
- `builder`: Balanced frontier coding model for file-scoped TDD & refactoring slices
- `judge`:   Deep-reasoning model for architecture trade-offs, statecharts & `/apex:interrogate`
- `arena`:   Diverse candidate generators for `/apex:arena` parallel bake-offs

Activation Modes (`--activation`):
- `always` (default): Lightweight `SessionStart` + `PostToolUse` guardrails active automatically.
- `on-demand`: `poteto-mode`-style explicit activation; hooks stay dormant until `/apex:go`,
  `/apex:autopilot`, or another `/apex:*` command is invoked.

Autonomy Gears (`--autonomy`):
- `adaptive` (default): Surgical (<30 LOC) runs immediately; Tactical states a 3-line
  contract; Architectural runs Socratic spec + trade-offs before implementation.
- `autopilot`: Opt-in "Never Block on the Human" mode: self-grounds via `scout` +
  internal `spec-challenger`, states a falsifiable Exit Predicate, logs choices to
  `.apex/decisions.tsv`, settles empirical forks via prototypes, and pauses ONLY on
  the 4 Hard Gates.
- `collaborative`: Always align with the human on specs & plans before Tactical or
  Architectural edits.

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
    "always": "Always-on lightweight guardrails (`SessionStart` adaptive triage + `PostToolUse` anti-slop checks active by default).",
    "on-demand": "Explicit `/poteto-mode`-style activation: hooks and background rules stay dormant until you invoke `/apex:go`, `/apex:autopilot`, or another `/apex:*` command.",
}

AUTONOMY_MODES: Dict[str, str] = {
    "adaptive": (
        "3-tier Thin-Orchestrator alignment: Surgical (1-2 known files, <30 LOC) executes inline; "
        "Tactical (3-5 files or 30-250 LOC) posts a 3-line contract + task list and delegates high-output phases "
        "(`scout`, `investigator`, `slice-builder`, `deslopper`); Architectural (6+ files / >250 LOC / boundary) "
        "runs Socratic spec + trade-offs before ledger-backed execution."
    ),
    "autopilot": (
        "Never Block on the Human (Thin Orchestrator): self-ground with `scout` + internal `spec-challenger`, "
        "define a falsifiable Exit Predicate, verify exact `file:line` signatures before dispatching `slice-builder` "
        "workers, log choices to `.apex/decisions.tsv`, and pause ONLY on the 4 Hard Gates."
    ),
    "collaborative": (
        "Human-gated alignment: present a concise spec & verification contract and wait for explicit "
        "approval before Tactical or Architectural implementation."
    ),
}

PRESETS: Dict[str, Dict[str, Any]] = {
    "balanced": {
        "preset": "balanced",
        "description": "Fast Scout for context hygiene, balanced Builder for TDD slices, high-reasoning Judge for architecture & adversarial review.",
        "roles": {
            "scout": {"claude": "haiku", "antigravity": "flash", "cursor": "composer-fast", "reasoning_effort": "low"},
            "builder": {"claude": "sonnet", "antigravity": "inherit", "cursor": "claude-4.5-sonnet", "reasoning_effort": "medium"},
            "judge": {"claude": "opus", "antigravity": "pro", "cursor": "claude-4.5-opus-thinking", "reasoning_effort": "high"},
        },
        "arena_candidates": ["minimal-baseline", "clean-architecture"],
    },
    "max-rigor": {
        "preset": "max-rigor",
        "description": "High-reasoning frontier models across both Builder and Judge roles for mission-critical distributed/security systems.",
        "roles": {
            "scout": {"claude": "sonnet", "antigravity": "flash", "cursor": "claude-4.5-sonnet", "reasoning_effort": "medium"},
            "builder": {"claude": "opus", "antigravity": "pro", "cursor": "claude-4.5-opus-thinking", "reasoning_effort": "high"},
            "judge": {"claude": "opus", "antigravity": "pro", "cursor": "gpt-5-high", "reasoning_effort": "xhigh"},
        },
        "arena_candidates": ["minimal-baseline", "types-first-redesign", "performance-first"],
    },
    "fast": {
        "preset": "fast",
        "description": "Low-latency iteration for rapid prototyping while keeping a strong Judge for final verification.",
        "roles": {
            "scout": {"claude": "haiku", "antigravity": "flash_lite", "cursor": "composer-fast", "reasoning_effort": "low"},
            "builder": {"claude": "sonnet", "antigravity": "flash", "cursor": "composer-fast", "reasoning_effort": "medium"},
            "judge": {"claude": "sonnet", "antigravity": "pro", "cursor": "claude-4.5-sonnet", "reasoning_effort": "high"},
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
    activation_desc = ACTIVATION_MODES.get(activation, ACTIVATION_MODES["always"])
    autonomy_desc = AUTONOMY_MODES.get(autonomy, AUTONOMY_MODES["adaptive"])
    return (
        f"# Apex Multi-Model Routing & Autonomy (`{cfg['preset']}` | activation=`{activation}` | autonomy=`{autonomy}`)\n\n"
        f"> **Subagent Bypass**: If you were spawned as a subagent (`scout`, `investigator`, `slice-builder`, `deslopper`, "
        f"`spec-challenger`, `spec-auditor`, `adversarial-judge`), execute your assigned brief directly and NEVER spawn or delegate to subagents.\n\n"
        f"- **Activation Mode (`{activation}`)**: {activation_desc}\n"
        f"- **Autonomy Gear (`{autonomy}`)**: {autonomy_desc}\n"
        f"- **Scout (`scout` - unfamiliar repo sweeps, `/apex:how`, `/apex:why`, verbatim `file:line` signatures, <400 words)**: "
        f"Claude `{r['scout']['claude']}` | Antigravity `{r['scout']['antigravity']}` | Cursor `{r['scout']['cursor']}` (effort: `{r['scout']['reasoning_effort']}`)\n"
        f"- **Builder (`investigator` for read+Bash root-cause forensics, `slice-builder` for TDD slices, `deslopper` for >=80-LOC cleanup)**: "
        f"Claude `{r['builder']['claude']}` | Antigravity `{r['builder']['antigravity']}` | Cursor `{r['builder']['cursor']}` (effort: `{r['builder']['reasoning_effort']}`)\n"
        f"- **Judge (`spec-challenger`, `spec-auditor`, and risk-gated `adversarial-judge` for concurrency/security/statecharts & `/apex:interrogate`)**: "
        f"Claude `{r['judge']['claude']}` | Antigravity `{r['judge']['antigravity']}` | Cursor `{r['judge']['cursor']}` (effort: `{r['judge']['reasoning_effort']}`)\n"
    )


def write_routing_config(
    workspace: Path,
    preset: str = "balanced",
    emit_harness_rules: bool = False,
    autonomy: str = "adaptive",
    activation: str = "always",
) -> Path:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: {', '.join(PRESETS)}")
    if autonomy not in AUTONOMY_MODES:
        raise ValueError(f"Unknown autonomy mode '{autonomy}'. Choose from: {', '.join(AUTONOMY_MODES)}")
    if activation not in ACTIVATION_MODES:
        raise ValueError(f"Unknown activation mode '{activation}'. Choose from: {', '.join(ACTIVATION_MODES)}")

    cfg = copy.deepcopy(PRESETS[preset])
    cfg["activation"] = activation
    cfg["autonomy"] = autonomy

    apex_dir = workspace / ".apex"
    apex_dir.mkdir(parents=True, exist_ok=True)
    out_json = apex_dir / "models.json"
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
            f"---\ndescription: Apex cognitive model routing and autonomy configuration\nalwaysApply: {always_apply}\n---\n\n"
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
                    out = write_routing_config(ws, name, emit_harness_rules=True, autonomy=mode, activation=act)
                    parsed = json.loads(out.read_text(encoding="utf-8"))
                    assert parsed["preset"] == name
                    assert parsed["autonomy"] == mode
                    assert parsed["activation"] == act
                    assert {"scout", "builder", "judge"} == set(parsed["roles"].keys())
                    md_text = (ws / ".claude" / "rules" / "apex-models.md").read_text(encoding="utf-8")
                    assert f"Autonomy Gear (`{mode}`)" in md_text
                    assert f"Activation Mode (`{act}`)" in md_text
                    mdc_text = (ws / ".cursor" / "rules" / "apex-models.mdc").read_text(encoding="utf-8")
                    expected_apply = "true" if act == "always" else "false"
                    assert f"alwaysApply: {expected_apply}" in mdc_text
    print(
        "PASS  configure_models.py self-test "
        "(all 4 presets x 3 autonomy gears x 2 activation modes & Cursor/Claude rule writers succeeded)"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure Apex multi-model routing, activation mode, and autonomy gear")
    parser.add_argument("--preset", choices=list(PRESETS.keys()), default=None, help="Model routing preset (default: balanced or existing)")
    parser.add_argument(
        "--activation",
        choices=list(ACTIVATION_MODES.keys()),
        default=None,
        help="Session activation mode: always (default lightweight guardrails) or on-demand (/poteto-mode style explicit invocation)",
    )
    parser.add_argument(
        "--autonomy",
        choices=list(AUTONOMY_MODES.keys()),
        default=None,
        help="Default alignment/autonomy gear: adaptive (default), autopilot ('Never Block on the Human'), or collaborative",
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
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"Warning: ignoring malformed {existing_path} ({exc})\n")

    chosen_preset = args.preset or existing_preset
    chosen_autonomy = args.autonomy or existing_autonomy
    chosen_activation = args.activation or existing_activation

    out = write_routing_config(
        ws,
        chosen_preset,
        emit_harness_rules=args.emit_rules,
        autonomy=chosen_autonomy,
        activation=chosen_activation,
    )
    print(
        f"Wrote Apex `{chosen_preset}` profile (activation=`{chosen_activation}`, autonomy=`{chosen_autonomy}`) to {out}"
    )


if __name__ == "__main__":
    main()
