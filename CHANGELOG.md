# Changelog

Package version (pip) · engine version (shown in every report). Newest first.

## 0.2.6 — missing parts and BIM properties are named (2026-12-24) · engine 2.9.9-rd34

The six bundled example cases give the same verdicts as in 0.2.5. Results can change for IFC originals and for results that lost hidden parts.

- A part that cannot be seen from outside and is missing in the result is now named, and the default preset says "review" (it said "pass" without a word). `simulation` already failed it; `visual` still passes but names the part.
- A large panel lost next to another panel a few millimetres away is now reported as missing, not as collapsed.
- IFC originals: openings (the empty volumes cut for doors and windows) are no longer counted as parts whose names were lost. A correct IFC to USD conversion of a house got an information score of 84 and a "review" because of this.
- IFC original against a USD result with BIM data (`ifc:psets:…`, `ifc:qtos:…`): every property value is now really compared, whatever the language of the property name. Before, they were skipped. If all property sets are lost, the information score drops.
- BIM elements that are not in the result are named (matched by GlobalId). If the result format holds no BIM properties at all, the report says how many were not compared; the score does not count them.
- Reports: when a part is missing, the score line now says that the missing part is not in the score, and a result that is not a pass no longer rounds up to 100.00. A small change in the face count is shown as a number ("40 fewer faces") instead of "no change".
- Reports: when the changed part is hidden behind walls (a room, a building, a housing), the pictures leave out the surfaces in front of it, so the part can be seen. Before, they showed only the outside wall.
- UVs: a part that the converter split into pieces, one per material, is counted as one part. Before, its UVs were reported as lost although they were there (a 555-part model got an information score of 94.8 instead of 99.98). A real UV loss is still found.
- `omnimetric gate` passes on the reason when a pair cannot be measured (for example a compressed GLB without the decoder).

## 0.2.5 — tolerance check in assemblies fixed (2026-12-24) · engine 2.9.9-rd33

The six bundled example cases give the same verdicts as in 0.2.3. Scores can rise slightly on assemblies. 0.2.4 was not released on its own; its changes are included here.

- **Tolerance check in assemblies (please re-check results close to your tolerance).** The largest difference used the nearest surface of the whole model. When a neighbouring part sat very close, such as a bolt inside a hole, that neighbour could hide part of the change: a hole reduced from 23 to 19 mm (2.0 mm per side) around a 20 mm bolt was reported as 1.5 mm and passed a 1.8 mm tolerance. Every part is now also measured against the same part in the other file, with the same two independent methods, and the larger value is used for the tolerance verdict and the reported maximum. It needs part names that match in both files; without them the earlier whole-model value is used. Scores do not change. New JSON field: `by_part`. New note `PART_MAX` names the part with the largest difference. The check takes longer on large assemblies.
- USD per-corner (faceVarying) normals are read as written instead of being averaged at the shared point. Flat-shaded walls and boxes no longer get a false "shading" note. Where two faces touch back to back, shading is compared with the face that points the same way.
- Largest error relative to part size: a deviation on a large part is no longer divided by the size of a small part touching it. A result point is matched to its own part (same name, otherwise the original part most of its body lies on). The check from original to result is unchanged, so damaged small parts are still caught.

## 0.2.4 — not released separately, included in 0.2.5 · engine 2.9.9-rd31

Verdicts and scores are the same as in 0.2.3.

- `omnimetric gate` (also used by the hosted MCP on Hugging Face) now names the missing and badly changed parts, says what each finding code means, and gives the next step. New fields: `missing_parts`, `missing_count`, `badly_changed_parts`, `badly_changed_count`, `next_step`, and `meaning` in each of `top_issues`. The earlier fields are unchanged.
- The local MCP answer (`omnimetric_check`) also has `meaning` for each flag and `next_step`.

## 0.2.3.post1 — install fix for new Python (2026-12-21) · engine 2.9.9-rd31

Packaging only; results are the same as 0.2.3.

- `uvx`/`uv` on a computer without a suitable Python picked Python 3.15, where open3d has no wheel yet, so the install failed. The package now declares Python 3.10–3.14. The install lines (README, `omnimetric mcp-config`, `--selftest` hints, MCP registry entry) now pass `--python 3.12` to uvx, because uvx picks its Python before it reads the package's Python range.

## 0.2.3 — IFC vs USD/GLB, USD normals, OBJ names, clearer AI tool description (2026-12-21) · engine 2.9.9-rd31

The six bundled example cases give the same verdicts and scores as in 0.2.2. Results can change for the pairs listed below.

- IFC original vs USD or GLB result: the IFC is turned Y-up like the converted file, and IfcSpace (room volumes) and openings are left out, so a correct conversion is no longer failed for an axis or room mismatch. Parts split by material are compared as one part.
- USD results: vertex normals are read, so a USD result that has normals no longer gets a false "normals lost" note. If USD support is not installed, the message says how to add it.
- OBJ without materials: part names from `o`/`g` lines are kept, so the name retention score is no longer 0%.
- Originals with flat (faceted) normals no longer get a "normals lost" note when the result keeps them flat.
- MCP: `serverInfo.version` is the package version; the tool description now says when to use it (after converting, reducing or AI-editing a 3D file) and the server tells the agent to treat it as an exit gate. `SKILL.md` is at the repository top.

## 0.2.2 — gate command and GitHub Action (2026-12-20) · engine 2.9.9-rd31

Verdicts, scores and report fingerprints are the same as in 0.2.1.

- `omnimetric gate ORIGINAL CONVERTED`: the agent and CI gate is now a built-in command (short verdict JSON, exit 0 only on pass, `--allow-review`, `--json-out`, `--preset`, `--unit`, `--tol-mm`). `examples/agent/gate.py` now calls it.
- GitHub Action (`action.yml`): `uses: pocketmemory-ai/pm-omnimetric@v0.2.2` with `original` and `converted`; outputs `verdict` and `score`, writes the job summary and keeps the report as an artifact.
- The verdict JSON now carries the package version in `version`.

## 0.2.1 — STEP and English output fixes, report pictures, agent gate example (2026-12-20) · engine 2.9.9-rd31

Verdicts, scores and report fingerprints for GLB, glTF, OBJ, STL and PLY pairs are the same as in 0.2.0 (20 fixed cases checked). STEP pairs can change, as listed below.

- STEP and IGES: each part is read as one mesh, so a part is no longer split into pieces (one missing bolt is one missing part, not three).
- A renamed top assembly (for example `jig` to `jig2`) is compared as the same assembly; renaming it alone no longer lowers the structure score.
- `--unit` on the command line no longer rescales STEP, IGES or IFC files (they carry their own unit; distances were 1000 times too small with `--unit mm`). The report says the unit was not used.
- English runs also write `report_en.json`: verdict, levels and flag sentences in English. `report.json` is unchanged and stays the file `omnimetric-verify` checks.
- Report: when pieces of one part are grouped, the missing-part sentence counts parts by name (ko, en, ja), as the MCP answer does.
- Report: problem-area close-ups now appear (they were never drawn in the public versions; a picture setting was missing).
- Report: the "Original vs result" picture uses the view where the change shows most, instead of always the first view.
- Report: a review or fail report ends with one line and a link to PM AutoTwin Studio, for fixing the file or checking customer-scale files. Not shown on pass; `report.json` unchanged.
- For AI agents and CI: `examples/agent/gate.py` compares two files, prints a short verdict JSON (`schema/verdict.schema.json`) and exits 0 on pass, 1 on review or fail, 2 when the pair could not be measured.
- Issue form "Result looks wrong" (false alarm, missed problem, wrong number, or confirmed by an engineer).
- Every push now re-checks the six example pairs on Windows, Linux and macOS (verdict, score and flags must match `tests/expected_examples.json`).

## 0.2.0 — judge by your tolerance, opt-in (2026-12-17) · engine 2.9.9-rd31 (unchanged)

Without the new option, verdicts, scores and report fingerprints are the same as in 0.1.3.

- `--judge-by-tol` (with `--tol-mm`), MCP `judge="tolerance"`, `omnimetric batch --judge-by-tol`: when no critical flag is found and every point is within your tolerance (the upper bound included), the verdict is **Pass (by your tolerance)**. The report shows the tag, the rule and the verdict the score alone would give. If any condition is not met, the usual rule applies and the report says why ("tolerance rule not applied").
- Off by default. A missing part or a distance over your tolerance still fails.
- Report header: "Version: Package 0.2.0 · Engine 2.9.9", so the pip version and the engine version are told apart.
- Report summary: under the default reference limit (no tolerance of yours), one line says it is a reference, not a pass/fail line: a part above it is noted as Info, and review starts at about 2.4% of part size.
- MCP `omnimetric_check` answer: a one-sentence `summary` first (verdict, missing parts by name, critical causes, largest distance against your tolerance, and why `judge="tolerance"` was not used when it was asked); `top_deviations` (the 3 largest distances with position, the same points as the report heat map); the `MISSING` flag line counts parts by name, not STEP pieces; a hint when part names are kept but parent-child links are lost (usually a renamed assembly).
- MCP and `omnimetric batch`: `unit=` is ignored for STEP and IGES pairs (they carry their own unit; giving one made distances 1000 times too small).

## 0.1.3 — check a folder (2026-12-17) · engine 2.9.9-rd31 (unchanged)

Verdicts, scores and report fingerprints are the same as in 0.1.2.

- `omnimetric batch ORIGINALS RESULTS` and the MCP tool `omnimetric_check_folder`: pair each result with its original by name, check them one by one with progress, and write a one-page summary (`batch_summary.html`, `.md`, `.json`) with pass / review / fail counts, why, the next step and links to each report. Files without a pair are listed as "no pair".
- MCP `omnimetric_check`: with `tol_mm`, the answer now has `tolerance` (largest distance, share within, and a note when all points are within your tolerance but the verdict is still review or fail).
- Pieces of one part (STEP exports such as `screw_4_6`, `screw_4_8`, `screw_4_9`) are listed once, as `screw_4 (3 pieces)`, in the MCP answer and the `--brief` line. The report itself is unchanged.
- `omnimetric --demo`: try it with no files. Two checks on the robot work cell that now ships with the package: the cell made lighter in PM AutoTwin Studio (reduction 50%) passes, the same cell with one screw removed on purpose fails and the screw is named. The package grows by about 5 MB.
- New example `examples/real/cell_studio_50pct.glb` (see `NOTICE.md`), first in the README and on the web page.
- README: what decides the verdict (automatic, from the score and flags; `--tol-mm` never turns review or fail into pass), a large BIM example, a "Checked by PM OmniMetric" badge for your own README, Discussions. Issue forms have an optional "Company / use" field.

## 0.1.2 — MCP setup without paths (2026-12-16) · engine 2.9.9-rd31 (unchanged)

Verdicts, scores and report fingerprints are the same as in 0.1.1; only the MCP setup changed.

- One setting with no path in it, for anyone with uv: `{"command": "uvx", "args": ["--from", "pm-omnimetric[mcp]", "omnimetric-mcp"]}` (README).
- `omnimetric mcp-config [claude-desktop|cursor|vscode|claude-code]` prints a ready-to-paste setting with the full path of your installation, and where the app keeps its settings file (for Claude Code: the `claude mcp add` line). It does not change any file.
- `omnimetric-mcp --selftest` starts the server the way an AI app does, lists the tools, checks a small example pair that now ships with the package, and ends with "OK, ready to connect".

## 0.1.1 — clearer messages (2026-12-16) · engine 2.9.9-rd31 (unchanged)

Verdicts, scores and report fingerprints are the same as in 0.1.0; only messages and report wording changed.

- Wrong unit: when the unit you chose with `--unit` gives an implausible size (for example a model made in millimetres read as metres, or a metre model read as millimetres), the report, the `--brief` line, the JSON output (`unit_check`) and the MCP `unit_hint` now say so and suggest the likely unit.
- Truncated or damaged GLB/OBJ/STL/PLY files: a plain message ("This file could not be read to the end — it may be truncated or damaged") instead of the parser's error. The parser's message stays in `error.json` (`detail`); `error.json` also gets `reason: file_unreadable` and the file name.
- Report header: "Self-check — not an issued report" instead of "Self-check (no report number)".
- Report footer: links to the source code (GitHub) and to contact (www.pmautotwin.com).
- Several places found: `--brief` now lists up to 8 (was 3), says how many places were found, counts pieces of one part at one place once, and numbers parts that share a name (`#1`, `#2`) next to their position. MCP and the browser demo do the same.
- Files possibly swapped: when the result has more parts than the original, shapes were added and nothing is missing, the report, `--brief` (`order:`), the MCP tool (`order_hint`) and the browser demo ask whether the two files were given in the wrong order.
- Reports made by a web page (environment variable `OMNIMETRIC_CONTEXT=web`, used by the Hugging Face Space) explain how to judge against your own tolerance without naming the command-line option `--tol-mm`.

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
