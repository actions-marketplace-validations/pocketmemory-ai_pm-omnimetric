---
name: pm-omnimetric
description: Check that an optimized (lighter, decimated, converted) 3D file still matches its original — shape, missing parts, holes, part names and structure — with PM OmniMetric, on this computer. Use after reducing polygons, converting CAD/IFC/USD to GLB or USD, or before handing a 3D asset to someone else.
---

# PM OmniMetric check

Use the `pm-omnimetric` MCP tools. Everything runs on this computer; files are not uploaded.

## When to use
- A 3D model was made lighter (decimated, simplified, compressed) or converted, and you need to know whether it is still usable.
- Someone asks "is this optimized model OK?", "did we lose parts?", "compare these two 3D files".

## Steps
1. Find the original file and the optimized file. Supported: GLB, glTF, OBJ, STL, PLY, DAE, USD (Beta), STEP, IGES, IFC.
2. If the files have no unit information (GLB, OBJ, STL, PLY) and the model looks like it is in millimetres, pass `unit="mm"`.
3. Choose `preset`: `general` (viewing, sharing — default), `simulation` (physics, robots), `visual` (rendering).
4. Call `omnimetric_check(original_path, optimized_path, ...)`. Large models take minutes (about 1 minute for 1–2 million faces).
5. Report to the user, in this order:
   - the verdict (`pass`, `review` or `fail`) and what it means for their use;
   - the flags that are not `follow_on`, most serious first, in plain words;
   - the fidelity score and the information score;
   - the report ID and the path of `report_en.html` so they can open the full report.
6. If asked whether a report is genuine, call `omnimetric_verify(report_json, original_path, optimized_path)`.

## How to read the result
- A `critical` flag means `fail`; a `warning` flag means at least `review`; `info` flags never change the verdict.
- `follow_on` flags are consequences of an earlier cause (for example, the whole model was scaled); explain the cause, not each consequence.
- The numbers describe these two files only. Do not turn them into general claims about a tool or a product.
- `error: could_not_measure` means OmniMetric could not read or measure the files; show the message and suggest the fix it names.

## Do not
- Do not say a model "passed" unless `verdict` is `pass`.
- Do not edit `report.json`; any change makes `omnimetric_verify` fail.
