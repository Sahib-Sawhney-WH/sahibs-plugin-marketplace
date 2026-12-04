# Contributing to the OpenTelemetry & Structured Logging Plugin (`v1.0.1`)

## Required Pre-PR Checks

Run from `plugins/otel/`:

```bash
node scripts/validate-plugin.mjs
python skills/otel-review-and-validate/scripts/validate_otel_code.py --self-test
python skills/otel-review-and-validate/scripts/validate_otel_config.py --self-test
python skills/otel-sre-slos-and-dashboards/scripts/generate_slo_alerts.py --self-test
python -m pytest tests
```

## Authoring Standards
- Keep all skills strictly vendor-neutral OTLP (`SemConv v1.29+`) and `agentskills.io`-compliant (`description` < 350 chars, quoted if containing `: `).
- Keep relative links inside `skills/` self-contained (`../otel-shared/...`).
- Update `plugin.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, marketplace manifests, `README.md`, `COMPATIBILITY.md`, `CONTRIBUTING.md`, and `GEMINI.md` together when bumping versions.
