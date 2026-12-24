# PM OmniMetric

**Did the converted model keep what mattered?**

[![PyPI](https://img.shields.io/pypi/v/pm-omnimetric)](https://pypi.org/project/pm-omnimetric/)
[![Python](https://img.shields.io/pypi/pyversions/pm-omnimetric)](https://pypi.org/project/pm-omnimetric/)
[![install-test](https://github.com/pocketmemory-ai/pm-omnimetric/actions/workflows/install-test.yml/badge.svg)](https://github.com/pocketmemory-ai/pm-omnimetric/actions/workflows/install-test.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/LICENSE)
[![GitHub Marketplace](https://img.shields.io/badge/Marketplace-PM%20OmniMetric%20gate-blue?logo=github)](https://github.com/marketplace/actions/pm-omnimetric-gate)
[![Try it on Hugging Face](https://huggingface.co/datasets/huggingface/badges/resolve/main/open-in-hf-spaces-sm.svg)](https://huggingface.co/spaces/pocketmemory-ai/omnimetric?utm_source=github&utm_medium=readme&utm_campaign=omnimetric-launch)
[![pocketmemory-ai/pm-omnimetric MCP server](https://glama.ai/mcp/servers/pocketmemory-ai/pm-omnimetric/badges/score.svg)](https://glama.ai/mcp/servers/pocketmemory-ai/pm-omnimetric)

PM OmniMetric compares an original 3D model with its converted, optimized or AI-edited copy and gives you a report of what was kept, what was lost and where: shape, parts, names and structure. Use it to validate a CAD-to-USD, IFC-to-USD or STEP-to-GLB conversion, to check a decimated mesh before release, or as an MCP server so an AI agent compares its own 3D output with the original before handing it on.

**한국어:** 변환하거나 가볍게 만든 3D 모델이 원본의 형상·부품·이름·구조를 지켰는지 확인해 리포트로 보여 줍니다. 한국어 리포트: `omnimetric original.glb converted.glb --out result --lang ko`

**No install needed to try it:** drop two files into the [browser demo on Hugging Face](https://huggingface.co/spaces/pocketmemory-ai/omnimetric?utm_source=github&utm_medium=readme&utm_campaign=omnimetric-launch) (GLB, glTF, OBJ, STL or PLY, up to 50 MB each). For your own files, install it and everything runs on your computer.

```bash
pip install pm-omnimetric
omnimetric original.glb converted.glb --out result    # open result/report_en.html
```

Use it from an AI assistant (Claude, Cursor, VS Code): one setting with no path in it, see [Use from an AI tool (MCP)](#use-from-an-ai-tool-mcp).

Try it right away, no files needed:

```bash
pip install pm-omnimetric
omnimetric --demo    # two checks on a 72-part robot cell; reports in ./omnimetric_demo
```

1. The cell made lighter in PM AutoTwin Studio (reduction set to 50%: half the faces, all 72 parts kept): **pass**.
2. The same cell with one M8 cap screw (13 × 33 mm) removed on purpose: **fail**, and the report names the missing screw.

With the repository you can run the passing pair and the other examples:

```bash
git clone https://github.com/pocketmemory-ai/pm-omnimetric
cd pm-omnimetric
omnimetric examples/real/cell_studio_input.glb examples/real/cell_studio_50pct.glb --out demo0   # verdict: pass, half the faces, all 72 parts kept
omnimetric examples/real/cell_base.glb examples/real/cell_missing_screw.glb --out demo   # verdict: fail, MISSING
omnimetric examples/real/cell_base.glb examples/real/cell_merged_no_names.glb --out demo2   # shape score 100, still fail: part names and hierarchy lost
```

The second file has exactly the same shape, but its 72 parts were merged into one unnamed mesh. A shape-only comparison would pass it; OmniMetric fails it because the part names and hierarchy are gone.

The report shows where it happened, original on the left and result on the right:

![The missing M8 screw: red in the original, gone in the result](https://raw.githubusercontent.com/pocketmemory-ai/pm-omnimetric/main/docs/missing_screw_original_vs_result.png)

### Why not just a distance check?

- **Part by part, not one number.** A single average distance for the whole model hides a missing screw. OmniMetric measures every part against its own size, so the screw above fails the check.
- **More than shape.** Part names, the part tree and attributes are compared too, so a model that looks right but lost its structure is caught.
- **A verdict with the reason.** Pass, review or fail for the use you pick (viewing, simulation or rendering), with the part and the criterion that decided it.
- **Anyone can check the report.** Each report carries a fingerprint of its inputs, settings and results, and `omnimetric-verify` confirms it was not edited. The measurement rules are open (Apache-2.0).

### When to use it

- You exported CAD to GLB or OpenUSD for the web, AR or a game engine, and want to know that no part went missing.
- You made a model lighter for robot or physics simulation, and the parts and their volumes have to stay right.
- A supplier or another team sent you a converted model, and you want a report you can attach to your reply.
- An automated conversion runs in CI, and the build should stop when it loses parts.

It does not matter which tool made the converted file: OmniMetric only needs the two files.

<details><summary>First page of the report (demo/report_en.html)</summary>

![PM OmniMetric report, first page](https://raw.githubusercontent.com/pocketmemory-ai/pm-omnimetric/main/docs/report_example.png)

</details>

Built by PocketMemory while preparing robot CAD for NVIDIA Isaac Sim — [read the write-up](https://www.pocketmemory.co.kr/news/robot-cad-to-isaac-sim?utm_source=github&utm_medium=readme&utm_campaign=nvidia-article) (after review, NVIDIA's team promoted it on the official NVIDIA Robotics page; not a certification or partnership).

## Need help with a model?

Want this on your own models (IFC, USD, STEP, large files)? [Talk to us](https://www.pocketmemory.co.kr/omnimetric?src=github)

PM OmniMetric is made by PocketMemory. The checker, the report format and `omnimetric-verify` are free under Apache-2.0, and they stay free. What we offer on top is help: fixing a model that a report flags, running this check on your own files without installing anything, or making models lighter in PM AutoTwin Studio, which adds this report to each result. Email contact@pmautotwin.com.

## Install

```bash
pip install pm-omnimetric            # core: GLB/glTF, OBJ, STL, PLY
pip install "pm-omnimetric[usd]"     # + OpenUSD input
pip install "pm-omnimetric[ifc]"     # + IFC input (installs ifcopenshell, LGPL-3.0)
pip install "pm-omnimetric[cad]"     # + STEP/IGES input
```

| Input | Install | Unit |
|---|---|---|
| GLB / glTF, OBJ, STL, PLY | `pm-omnimetric` | GLB and glTF are read as metres; OBJ, STL and PLY have no unit. Add `--unit mm` for files made in millimetres |
| OpenUSD | `pm-omnimetric[usd]` | taken from the file |
| IFC | `pm-omnimetric[ifc]` | taken from the file |
| STEP / IGES | `pm-omnimetric[cad]` | taken from the file |

Python 3.10 or newer. Tested on Windows, macOS (Apple Silicon) and Ubuntu. The first install takes about 2 minutes and pulls in about 90 packages (mainly the 3D libraries open3d and vtk), about 1 GB on disk on Windows. On Linux the download is larger, because the open3d package there is about 400 MB. In CI, cache the pip folder.

On Linux, Open3D needs the system graphics libraries even on a server without a screen:

```bash
sudo apt-get install -y libegl1 libgl1 libgomp1   # Debian / Ubuntu
```

No GPU is needed. If the machine cannot draw with OpenGL, the color comparison images are skipped and the verdict and scores stay the same.

### Compressed GLB (optional)

To read GLB files with Draco, meshopt or normalized quantization, install the decoder once. It needs Node.js 18 or newer and uses glTF-Transform (MIT), draco3dgltf (Apache-2.0) and meshoptimizer (MIT):

```bash
npm install --prefix "$(python -c "import omnimetric, os; print(os.path.join(os.path.dirname(omnimetric.__file__), 'tools_node'))")"
```

Without it, these files stop with exit code `2` and a message that says so. To keep the decoder somewhere else, set `OMNIMETRIC_NODE_DIR` to that folder.

## Quick start

```bash
omnimetric original.glb optimized.glb --out result --lang en --brief
```

For a report in Korean, use `--lang ko` (`report.html`); in Japanese, `--lang ja` (`report_ja.html`).

`--brief` prints one summary line, plus one line per missing part, or per part whose shape changed beyond the limit, with its name and where it is (for example `missing part: cap_screw_M8_07 (right part of the model)`; with several places, first `N places found`, then up to 8 lines, parts with the same name numbered `#1`, `#2`; the rest are in the report), a `unit:` line when the sizes look like millimetres read as metres or the unit you chose looks wrong, and an `order:` line when the result has more parts than the original and nothing is missing (the two files may be swapped). Without it, the whole result is printed as JSON (useful for tools, long for people).

The `result` folder gets:

| File | What it is |
|---|---|
| `report.json` | every number and the verdict, machine-readable |
| `report_en.html` | the same report for people (open in a browser) |
| `heatmap.png` | the result seen from two sides (front right, and the opposite side); red and orange = where the shape moved most |

### Reading the result

Exit code `0` means the check ran. The verdict is `verdict_code` in `report.json`: `pass`, `review` or `fail`.

### Use in CI

In a script or CI job, add `--fail-on fail` (or `--fail-on review`) and the command exits with `1` when the verdict is that bad or worse:

```bash
omnimetric original.glb optimized.glb --out result --brief --fail-on fail
```

### Gate for AI agents and CI (one line)

`omnimetric gate` prints a short verdict JSON ([schema](schema/verdict.schema.json)) and exits `0` only on pass, so an agent or a pipeline can stop a bad conversion before it is used:

```bash
omnimetric gate original.step converted.glb            # 0 = pass, 1 = review or fail, 2 = could not measure
omnimetric gate original.step converted.glb --allow-review --json-out verdict.json
```

In GitHub Actions, the same gate is one step ([PM OmniMetric gate on GitHub Marketplace](https://github.com/marketplace/actions/pm-omnimetric-gate)). It writes the verdict to the job summary and keeps the full report as an artifact:

```yaml
- uses: pocketmemory-ai/pm-omnimetric@v0.2.3
  with:
    original: models/robot.step
    converted: build/robot.glb
    extras: step          # pip extras for your formats (step, usd, ifc); none for GLB/OBJ/STL/PLY
```

### More about the result

`report.json` is UTF-8. On Windows, read it with `open(path, encoding="utf-8")`.

The checks in this package are the same as in PM AutoTwin Studio. Studio also runs a few more checks that are not in this package, so for some models its report lists more findings and can give a stricter verdict.

On the same kind of processor (x86-64, as on Windows and Linux) the same files and settings give the same report ID. On Apple Silicon (ARM) the last digits of some sampled numbers can differ, so the report ID and, in rare cases, the order of the largest-difference spots can differ too. The verdict and scores stay the same.

Each flag has a `code` (for example `MISSING`, `HOLES`) and a `level_code`: `critical`, `warning` or `info`. The verdict comes from the score (`fidelity`) and the flags: a `critical` flag means `fail`, a `warning` flag means at least `review`, and `info` flags never change it. Two `info` flags you may see on a pass: `NORMALS_LOST` (the result has no vertex normals, so viewers recompute shading; shape is not affected) and `STUDIO_TOL` (on one part the largest error is above 0.5% of that part's size, the limit where PM AutoTwin Studio's quality mode stops reducing; a hint, not a failure).

GLB and glTF files are read as metres (the glTF standard). If the numbers look like millimetres, you get the `UNIT_SUSPECT` info flag; it does not change the verdict. OBJ, STL and PLY files carry no unit, so their sizes are reported without one. Tell OmniMetric the unit with `--unit mm` (also `cm`, `m`, `in`); files that carry their own unit (USD, IFC, STEP) keep it. If the unit you give makes the model implausibly large or small, the report and the `--brief` line say so. Exit code `2` means it could not measure; the reason is printed and saved in `error.json` (`msg_en` in English).

Without `--brief`, the command prints the result in English: `verdict` and each flag's `level` are the English codes, and each `msg` is the same sentence as in `report_en.html`. `report.json` itself is the engine's record and is not translated: read `verdict_code`, `flags[].code` and `flags[].level_code` from it. Each flag's English sentence is in `flags[].msgs.en` (`flags[].msg` is the engine's original Korean text). If a Windows console shows encoding errors, set `PYTHONUTF8=1`.

When the whole model is scaled, moved, mirrored or rotated, almost every other check fails too. Those follow-on flags get `"derived": true`; the HTML report lists the real causes first (at most three) and folds the rest. The verdict does not change.

### Purpose presets

| `--preset` | Use it when the result is for |
|---|---|
| `general` (default) | viewing, review, sharing |
| `simulation` | physics or robot simulation (parts and volume matter more) |
| `visual` | rendering (surface look matters more) |

`--tol-mm 0.5` adds your own tolerance line to the report. `--norender` skips the 3D pictures and is faster; the report ID then differs from a run with pictures.

**What decides the verdict.**
- By default the verdict is automatic: the score and the flags for the preset you pick decide it.
- `--tol-mm` adds your tolerance, and the share of points within it, to the report. On its own it can add a warning when a distance is over it, but it never turns review or fail into pass.
- If a change was on purpose, add `--judge-by-tol` (with `--tol-mm`) to judge by your tolerance instead: when nothing critical is found and every point is within it, the verdict is "Pass (by your tolerance)", and the report shows the verdict the score alone would give. A missing part or a distance over your tolerance still fails. Off by default.

Example: a jig plate where the holes were made larger on purpose (8.5 to 10.5 mm, so surfaces move 1 mm) and your tolerance is 1.5 mm:

```bash
omnimetric jig_original.step jig_new_holes.step --tol-mm 1.5 --judge-by-tol --out jig   # Pass (by your tolerance); the score alone says fail
```

## Examples

A robot work cell (`examples/real/`): a UR10e arm with a Robotiq 2F-85 gripper over a work table with a drilled jig plate, dowel pins, 12 M8 cap screws, a workpiece and two toggle clamps. 72 parts, about 1.4 m wide. `cell_studio_50pct.glb` is the output of PM AutoTwin Studio with the reduction set to 50% from `cell_studio_input.glb` (same 72 parts, half the faces); one M8 cap screw (13 × 33 mm) is missing in the second file; the report gives part size corner to corner, about 38 mm for this screw. The close-up picture at the top of this page was cropped from the 3D view for this README; the report itself shows the whole model with the missing part marked. Arm and gripper from MuJoCo Menagerie (BSD-3-Clause and BSD-2-Clause, see `NOTICE.md`). The files are in metres, so no `--unit` is needed:

```bash
omnimetric examples/real/cell_studio_input.glb examples/real/cell_studio_50pct.glb --out ex00   # Pass: made lighter in PM AutoTwin Studio, all 72 parts kept
omnimetric examples/real/cell_base.glb examples/real/cell_missing_screw.glb --out ex0   # Fail: one cap screw is missing
omnimetric examples/real/cell_base.glb examples/real/cell_merged_no_names.glb --out ex0b   # Fail: same shape, 72 named parts merged into 1 unnamed mesh
```

Three small synthetic cases (a bracket with a block, boss, thin plate and 8 bolts, made for this test set, in millimetres, hence `--unit mm`):

```bash
omnimetric examples/00_base.glb examples/01_same.glb          --unit mm --out ex1   # Pass
omnimetric examples/00_base.glb examples/04_holes.glb         --unit mm --out ex2   # Review: holes in the surface
omnimetric examples/00_base.glb examples/08_missing_bolts.glb --unit mm --out ex3   # Fail: parts missing
```

The numbers in these example reports describe these example files only.

### A large BIM model

In PM AutoTwin Studio, on one public Revit building model (IFC2X3 export from Revit 2027, all property sets on), we converted IFC to OpenUSD and compared the two by GlobalId: 3,258 elements and 162,723 properties, 0 mismatches. Two separate IFC readers (IfcOpenShell and IFClite) gave the same result. That property-by-property comparison runs in PM AutoTwin Studio; this package reads IFC too (install with `[cad]`) and checks shape, parts and names.

## Result format

The core fields of `report.json` are described as a JSON Schema in [`schema/report.schema.json`](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/schema/report.schema.json): input fingerprints, settings, measures, each failed criterion and the verdict. Other tools can write the same fields so their results can be checked the same way.

## Check that a report was not changed

Every report carries an ID such as `OMF-68e3b6ef-97e40467-0d94ff14`, built from fingerprints of the input files, the settings and the result numbers.

```bash
omnimetric-verify ex1/report.json                                  # numbers and settings
omnimetric-verify ex1/report.json examples/00_base.glb examples/01_same.glb   # + the two input files
```

`ALL PASS` means the numbers were not edited after OmniMetric wrote them and, if you gave the files, that these are the files that were measured. The fingerprints are short. They catch mistakes and casual edits. They are not a cryptographic signature.

## Compare several results at once

```bash
omnimetric-compare original.glb toolA.glb toolB.glb --names A,B --out compare
```

You get `compare/compare.csv` and `compare/compare.html`, sorted best first. Add `--unit mm` for files made in millimetres, the same as for a single check.

## Check a whole folder

```bash
omnimetric batch originals/ results/ --unit mm     # or one original file: omnimetric batch original.step results/
```

Each result is paired with the original of the same name, or with the only original whose name starts with the same word (`cell_keep05.glb` → `cell_base.glb`). Files without a pair are listed, not guessed. You get `results/omnimetric_batch/batch_summary.html` (and `.md`, `.json`): how many pass, review and fail, one line on why for each file, what to do next and a link to each report. Files are checked one at a time.

## Use from an AI tool (MCP)

The checker can run as an MCP server, so an AI assistant (Claude, Cursor, VS Code and others) can check a converted file for you. It runs on your computer: no network, no upload, no login.

Two ways to set it up. Both take a few minutes the first time (about 1 GB of libraries) and about 30 seconds to test afterwards.

**Option A: with [uv](https://docs.astral.sh/uv/) — no path to fill in.**

1. Run this once in a terminal. It installs everything, starts the server the way your app will and checks an example pair. The first start takes longer than most apps wait, so do it here first:

   ```bash
   uvx --python 3.12 --from "pm-omnimetric[mcp]" omnimetric-mcp --selftest    # ends with "OK, ready to connect"
   ```

   The example it checks has two bolts removed on purpose, so "verdict fail, missing parts: bolt3, bolt4" is the expected result.

2. Add the server to your app:
   - Claude Code: run `claude mcp add --scope user pm-omnimetric -- uvx --python 3.12 --from "pm-omnimetric[mcp]" omnimetric-mcp`, then check with `claude mcp list` (or `/mcp` inside Claude Code).
   - Claude Desktop, Cursor and others: paste this into the app's MCP settings file (Claude Desktop: Settings > Developer > Edit Config; see Option B for where the file is and how to add to a file that already has servers), then restart the app:

   ```json
   {"mcpServers": {"pm-omnimetric": {"command": "uvx", "args": ["--python", "3.12", "--from", "pm-omnimetric[mcp]", "omnimetric-mcp"]}}}
   ```

**Option B: with pip (no uv needed).** Install, test, then let the checker print the setting for you, with the full path of your installation filled in. If you use a virtual environment, activate it first (or run the commands from its `Scripts` or `bin` folder):

```bash
pip install "pm-omnimetric[mcp]"
omnimetric-mcp --selftest                  # ends with "OK, ready to connect"
omnimetric mcp-config claude-desktop       # or: cursor, vscode, claude-code
```

`omnimetric mcp-config` prints the setting to paste and where the app keeps its settings file (for Claude Desktop also: Settings > Developer > Edit Config). It does not change any file. If the settings file already has `mcpServers`, copy only the `"pm-omnimetric": {...}` entry into it and put a comma after the entry before it.

Restart the app after saving.

In the check result, `missing_parts` gives each missing part's name, its size corner to corner (`size_mm`) and where it was (`where`, for example "right part of the model"). `badly_changed_parts` lists parts that are still there but whose shape changed beyond the limit, in the same form.

Tools:

- `omnimetric_check(original_path, optimized_path, unit=None, preset="general", tol_mm=None, out_dir=None)`: returns the verdict, scores, flags, the names and sizes of any missing parts (`missing_parts`) and the report path. Give `unit="mm"` for GLB, OBJ, STL or PLY files made in millimetres. A check takes from about 15 seconds for small files up to a minute or more for large ones.
- `omnimetric_check_folder(original, results_folder, preset="general", unit=None, tol_mm=None, out_dir=None)`: the same as `omnimetric batch` — checks a folder, reports progress after each file and returns the counts, one row per file (verdict, why, next step, report path) and the summary page.
- `omnimetric_verify(report_json, original_path=None, optimized_path=None)`: checks that a report was not changed.

With `tol_mm`, the answer also has `tolerance` (largest distance, share of points within it). The verdict still follows the score and flags. Pass `judge="tolerance"` (with `tol_mm`) to judge by your tolerance instead; the answer then has `verdict_basis` and `judge`. A STEP part that comes in several pieces (`screw_4_6`, `screw_4_8`, ...) is listed once, as `screw_4` with `pieces: 3`.

Add `[usd]`, `[ifc]` or `[cad]` to the install line above for those input formats (with uv: `"pm-omnimetric[mcp,usd]"`).

mcp-name: io.github.pocketmemory-ai/omnimetric-check

## FAQ

**Are my files uploaded anywhere?**
No. The `omnimetric` command and the MCP server run on your computer. Only the browser demo on Hugging Face receives the files you drop into it. It deletes them, and the results, within about 20 minutes.

**The converted model looks fine in my viewer. Why does it fail?**
Usually because something small is gone (a screw, a clip) or the part names and tree were lost. The report lists the real causes first, with the part, its size and where it was.

**Do I need a GPU?**
No. Without OpenGL, the color comparison pictures are skipped; the verdict and scores stay the same.

**How long does a check take?**
Seconds for small files, about a minute for 1–2 million faces, 10 minutes or more above 3 million faces with thousands of parts.

**Can I use it at work?**
Yes. The code is Apache-2.0, including commercial use.

**Is the result the same as in PM AutoTwin Studio?**
For the checks in this package, yes. Studio runs a few more checks, so for some models it finds more and can be stricter.

## Limits

- A few checks that PM AutoTwin Studio runs are not in this package (see above).
- The largest difference is measured part against the same part only when part names match in both files. Without matching names it uses the nearest surface of the whole model, so a part that sits very close (a bolt in a hole) can make a change look smaller. Results of 0.2.3 and earlier always used the whole model.
- Large originals are slow: 10 minutes or more above 3 million faces with thousands of parts.
- The browser demo reads GLB, glTF, OBJ, STL and PLY up to 50 MB. USD, IFC and STEP need the installed package.
- Compressed GLB (Draco, meshopt) needs the optional Node.js decoder (see Install).
- Report fingerprints catch mistakes and casual edits. They are not a cryptographic signature.

## Cite

If you use PM OmniMetric in a paper or a report, please cite it. GitHub shows the citation under "Cite this repository" (from [`CITATION.cff`](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/CITATION.cff)).

## Version and changes

`omnimetric --version` prints the package version and the measuring engine version, for example `pm-omnimetric 0.1.3 (engine 2.9.9-rd31)`. Every report shows the engine version next to its result, and `omnimetric-verify` uses it to recompute the report ID. The engine number is the same one PM AutoTwin Studio uses for these checks. What changed in each release: [CHANGELOG.md](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/CHANGELOG.md).

## What is open and what is not

Open: the measurement rules, the result format and this checker. Not included: PM AutoTwin's own reduction engine.

## License

Patent pending (KR 10-2026-0258020). Apache-2.0 section 3 gives every user a patent license for this code.

Code: [Apache-2.0](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/LICENSE). The example models keep their own licenses (see `examples/real/NOTICE.md`).

Reports are measurements to help you review a converted model. A pass is a measurement result, not a certification or approval of the model. Reports are provided as is, without warranty (see LICENSE). For safety-critical or contractual use, confirm the parts that matter against your own requirements.

The names PocketMemory, PM AutoTwin and PM OmniMetric and their logos are not licensed under Apache-2.0 (section 6). You may say that your tool works with PM OmniMetric, and use the badge below to link to a report it made.

## Show that a model was checked

[![Checked by PM OmniMetric](https://img.shields.io/badge/checked%20by-PM%20OmniMetric-2ea44f)](https://github.com/pocketmemory-ai/pm-omnimetric)

Put this badge in your own README or delivery notes, and link it to the report it stands for (the HTML report or `report.json` in your repository), so anyone can open the result and run `omnimetric-verify` on it:

```markdown
[![Checked by PM OmniMetric](https://img.shields.io/badge/checked%20by-PM%20OmniMetric-2ea44f)](path/to/report.html)
```

## Questions and problems

- A result looks wrong, or you need another file format: open an issue (there is a form for each). See [CONTRIBUTING.md](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/CONTRIBUTING.md).
- Share a report or ask a question: [Discussions](https://github.com/pocketmemory-ai/pm-omnimetric/discussions) (see "Show your report").
- A security problem: email us, do not open a public issue. See [SECURITY.md](https://github.com/pocketmemory-ai/pm-omnimetric/blob/main/SECURITY.md).

We aim to reply within 5 business days.

[Get release notes & validation cases →](https://www.pocketmemory.co.kr/twinnote?src=omnimetric)
