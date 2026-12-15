# Changelog

Package version (pip) · engine version (shown in every report). Newest first.

## 0.1.0 — first public release (2026-12-16) · engine 2.9.9-rd31

- `omnimetric original converted --out result`: compares a converted or optimized 3D model with its original and writes a report (HTML in English, Korean or Japanese, plus `report.json`) with a verdict — Pass, Review or Fail — and the reasons for it.
- Inputs: GLB/glTF, OBJ, STL, PLY; with extras also USD (`[usd]`), IFC (`[ifc]`) and STEP/CAD (`[cad]`).
- Names a missing part — or a part that is still there but whose shape changed badly — with its size and where it is in the model.
- Notices when the sizes look like millimetres read as metres and says how to rerun (`--unit mm`).
- Purpose presets (`--preset general | simulation | visual`).
- For scripts and CI: `--brief` (one line) and `--fail-on fail|review` (exit code 1).
- `omnimetric-verify` checks that a report was not edited and, with the input files, that it can be reproduced.
- `omnimetric-compare` puts several results of the same original side by side.
- MCP server `omnimetric-mcp` for AI tools.
