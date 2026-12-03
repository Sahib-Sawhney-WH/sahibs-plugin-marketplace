---
description: "Configure cognitive multi-model routing (Scout, Builder, Judge & Arena presets) in .apex/models.json and optional Cursor/Claude rule files"
argument-hint: "[balanced|max-rigor|fast|inherit]"
---

# `/apex:setup` — Configure Multi-Model Routing

Configure role-based model assignments (`skills/apex-model-routing/SKILL.md`) for this workspace:

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/configure_models.py" --preset balanced --emit-rules
```

Available presets:
- `balanced` (Default): Fast `scout` (`haiku`/`flash`), balanced `builder` (`sonnet`/`inherit`), high-reasoning `judge` (`opus`/`pro`).
- `max-rigor`: High-reasoning frontier models across both `builder` and `judge` for critical systems.
- `fast`: Low-latency prototyping with a strong `judge` gate at completion.
- `inherit`: All subagents inherit the active session model.
