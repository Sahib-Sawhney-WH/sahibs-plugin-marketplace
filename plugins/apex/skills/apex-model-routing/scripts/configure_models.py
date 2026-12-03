#!/usr/bin/env python3
"""
Apex Cognitive Multi-Model Routing Configurator (`configure_models.py`)
=======================================================================

Generates `.apex/models.json` (and optional `.cursor/rules/apex-models.mdc` +
`.claude/apex-models.md`) mapping cognitive engineering roles to optimal model tiers:

- `scout`:   Fast, low-latency repo search & `/apex:how` / `/apex:why` tracing
- `builder`: Balanced frontier coding model for file-scoped TDD & refactoring slices
- `judge`:   Deep-reasoning model for architecture trade-offs, statecharts & `/apex:interrogate`
- `arena`:   Diverse candidate generators for `/apex:arena` parallel bake-offs

Run `python configure_models.py --self-test` to verify offline.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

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
    return (
        f"# Apex Multi-Model Cognitive Routing (`{cfg['preset']}`)\n\n"
        f"- **Scout (`scout` subagent — repo search, `/apex:how`, `/apex:why`)**: "
        f"Claude `{r['scout']['claude']}` | Antigravity `{r['scout']['antigravity']}` | Cursor `{r['scout']['cursor']}` (effort: `{r['scout']['reasoning_effort']}`)\n"
        f"- **Builder (`slice-builder` & `deslopper` — TDD slices & lean diffs)**: "
        f"Claude `{r['builder']['claude']}` | Antigravity `{r['builder']['antigravity']}` | Cursor `{r['builder']['cursor']}` (effort: `{r['builder']['reasoning_effort']}`)\n"
        f"- **Judge (`spec-challenger`, `spec-auditor`, `adversarial-judge` — trade-offs & `/apex:interrogate`)**: "
        f"Claude `{r['judge']['claude']}` | Antigravity `{r['judge']['antigravity']}` | Cursor `{r['judge']['cursor']}` (effort: `{r['judge']['reasoning_effort']}`)\n"
    )


def write_routing_config(workspace: Path, preset: str, emit_harness_rules: bool = False) -> Path:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: {', '.join(PRESETS)}")
    cfg = PRESETS[preset]
    apex_dir = workspace / ".apex"
    apex_dir.mkdir(parents=True, exist_ok=True)
    out_json = apex_dir / "models.json"
    out_json.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    if emit_harness_rules:
        md_body = render_markdown_rule(cfg)
        claude_rule = workspace / ".claude" / "apex-models.md"
        claude_rule.parent.mkdir(parents=True, exist_ok=True)
        claude_rule.write_text(md_body, encoding="utf-8")

        cursor_rule = workspace / ".cursor" / "rules" / "apex-models.mdc"
        cursor_rule.parent.mkdir(parents=True, exist_ok=True)
        cursor_rule.write_text(
            "---\ndescription: Apex cognitive model routing configuration\nalwaysApply: true\n---\n\n" + md_body,
            encoding="utf-8",
        )
    return out_json


def _run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        for name in PRESETS:
            out = write_routing_config(ws, name, emit_harness_rules=True)
            parsed = json.loads(out.read_text(encoding="utf-8"))
            assert parsed["preset"] == name
            assert {"scout", "builder", "judge"} == set(parsed["roles"].keys())
        assert (ws / ".claude" / "apex-models.md").is_file()
        assert (ws / ".cursor" / "rules" / "apex-models.mdc").is_file()
    print("PASS  configure_models.py self-test (all 4 cognitive routing presets & Cursor/Claude rule writers succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure Apex cognitive multi-model routing")
    parser.add_argument("--preset", choices=list(PRESETS.keys()), default="balanced")
    parser.add_argument("--workspace", default=".", help="Target project workspace root")
    parser.add_argument("--emit-rules", action="store_true", help="Also write .claude/apex-models.md and .cursor/rules/apex-models.mdc")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    out = write_routing_config(Path(args.workspace).resolve(), args.preset, emit_harness_rules=args.emit_rules)
    print(f"Wrote Apex `{args.preset}` model routing profile to {out}")


if __name__ == "__main__":
    main()
