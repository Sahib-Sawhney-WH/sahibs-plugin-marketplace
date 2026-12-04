---
name: dapr-diagrams
description: Draws Dapr and Dapr Agents architecture diagrams in the official docs.dapr.io light/dark SVG and PNG style or as clean Mermaid flowcharts and sequence diagrams. Use when visualizing Dapr sidecars, building blocks, multi-agent topologies, or cloud deployments.
---

# Dapr Architecture Diagrams (`docs.dapr.io` SVG Engine & Mermaid)

Draws publication-grade Dapr and Dapr Agents architecture diagrams in the official `docs.dapr.io` visual style (dual-theme SVG + optional light/dark PNGs via the bundled Apache-2.0 Node.js diagram engine), or generates clean Mermaid diagrams when Node.js 22+ is unavailable or when drawing sequence diagrams.

## Choosing SVG Engine vs Mermaid

- **Use the `docs.dapr.io` SVG Engine** (Sections below) when Node.js `22+` is installed (`node --version`) and the user wants an architecture/topology diagram (apps + sidecars, state stores, pub/sub brokers, `DurableAgent` teams, Kubernetes/cloud boundaries, slides/docs).
- **Use Mermaid (`flowchart LR` / `sequenceDiagram`)** when illustrating temporal call sequences (`sequenceDiagram`), quick inline markdown explanations, or when Node.js `22+` is not installed. Always quote labels containing parentheses or slashes (`app["orders-api (daprd :3500)"]`).

*(Note: To convert an existing diagram or BPMN file **into runnable workflow code**, activate [`../dapr-workflows/SKILL.md`](../dapr-workflows/SKILL.md) instead.)*

---

## `docs.dapr.io` SVG Engine Workflow

`<skill dir>` (`${CLAUDE_SKILL_DIR}`) is the directory containing this `SKILL.md`. Relative paths below (`scripts/setup.mjs`, [`REFERENCE.md`](REFERENCE.md), [`API.md`](API.md)) resolve from `${CLAUDE_SKILL_DIR}`. Run commands from the user's project root.

### 1. Set Up `<diagramsDir>` (Default `diagrams`)
1. Check `node --version` (requires Node.js `22+`).
2. Run `node "${CLAUDE_SKILL_DIR}/scripts/setup.mjs" <diagramsDir>` and act on exit code:
   - `0`: Ready (or restored missing scaffold files).
   - `2`: Newer engine available -> ask user once whether to refresh (`--refresh`).
   - `3`: Folder belongs to something else -> ask for another folder name.
   - `1`: Inspect error; if Chromium install failed, continue in SVG-only mode.
3. Ask the user **once** whether they also want light/dark PNG exports for slides (`--with-browser`, installs Playwright + Chromium into shared user cache; omit for zero-download SVG output). Never edit `<diagramsDir>/_engine/` by hand.

### 2. Confirm Scene & Build
1. Read [`REFERENCE.md`](REFERENCE.md) (Design rules, Scene contract, Worked example, Traps) and [`API.md`](API.md) (all builders & options). Open specialized guides when relevant:
   - [`topics/mermaid.md`](topics/mermaid.md) - Converting a Mermaid flowchart
   - [`topics/matching.md`](topics/matching.md) - Matching an existing sketch/image
   - [`topics/api-blocks.md`](topics/api-blocks.md) - Showing HTTP calls or Dapr API blocks
   - [`topics/brand-marks-custom.md`](topics/brand-marks-custom.md) - Custom brand marks
   - [`topics/slides.md`](topics/slides.md) - Slide aspect ratios & PNGs
   - [`examples/`](examples/) - Worked `.mjs` scenes (`orders-payments.mjs`, `checkout-components.mjs`)
2. Write `<diagramsDir>/scenes/<name>.mjs` and register it in `<diagramsDir>/scenes/index.mjs`.

### 3. Export & Verify
1. Export: `node "<diagramsDir>/_engine/export.mjs" --only <name>`
2. Inspect `<diagramsDir>/out/<name>.svg` (and `<name>-light.png` / `<name>-dark.png` if generated) for overlaps or label clipping, adjusting layout if needed.
3. Verify clean state (mandatory):
   ```bash
   node "<diagramsDir>/_engine/export.mjs" --check
   ```
