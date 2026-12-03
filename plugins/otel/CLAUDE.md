# CLAUDE.md - OpenTelemetry, Structured Logging & SRE Master Plugin

See [`AGENTS.md`](./AGENTS.md) for the complete skill routing table and core invariants, and [`rules/AGENTS.md`](./rules/AGENTS.md) for detailed polyglot structured logging, OpenTelemetry `SemConv v1.29+`, Collector, and SLO rules.

## Plugin Verification

When editing skills, manifests, or validators in this plugin, run:

```bash
node scripts/validate-plugin.mjs
python skills/otel-review-and-validate/scripts/validate_otel_code.py --self-test
python skills/otel-review-and-validate/scripts/validate_otel_config.py --self-test
python skills/otel-sre-slos-and-dashboards/scripts/generate_slo_alerts.py --self-test
python -m pytest tests
```
