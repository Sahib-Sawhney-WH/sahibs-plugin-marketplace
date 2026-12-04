#!/usr/bin/env python3
"""Thin CLI entrypoint delegating to `skills/apex-model-routing/scripts/configure_models.py`."""

import importlib.util
import sys
from pathlib import Path

_IMPL = Path(__file__).resolve().parent.parent / "skills" / "apex-model-routing" / "scripts" / "configure_models.py"
_SPEC = importlib.util.spec_from_file_location("_apex_configure_models", _IMPL)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules["_apex_configure_models"] = _MOD
_SPEC.loader.exec_module(_MOD)

ACTIVATION_MODES = _MOD.ACTIVATION_MODES
AUTONOMY_MODES = _MOD.AUTONOMY_MODES
DELEGATION_MODES = _MOD.DELEGATION_MODES
PRESETS = _MOD.PRESETS
render_markdown_rule = _MOD.render_markdown_rule
write_routing_config = _MOD.write_routing_config
main = _MOD.main

if __name__ == "__main__":
    main()
