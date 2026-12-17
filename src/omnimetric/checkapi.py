"""PM OmniMetric check for programs: runs the installed checker on two files and returns a short result dict.
Used by the MCP server (omnimetric-mcp) and by `omnimetric batch`; needs no MCP package."""
import json
import os
import subprocess
import sys
import time

from omnimetric import pieces

ALLOWED = {".glb", ".gltf", ".obj", ".stl", ".ply", ".usd", ".usda", ".usdc", ".usdz",
           ".step", ".stp", ".iges", ".igs", ".ifc", ".dae"}
PRESETS = ("general", "simulation", "visual")
UNITS = ("mm", "cm", "m", "in")
TIMEOUT = int(os.environ.get("OMNIMETRIC_TIMEOUT_SEC", "1800"))
MAX_FLAGS = 8

def _cmd(module: str) -> list:
    """omnimetric.cli / omnimetric.verify in this Python, or in OMNIMETRIC_PYTHON if the engine lives elsewhere."""
    return [os.environ.get("OMNIMETRIC_PYTHON") or sys.executable, "-m", f"omnimetric.{module}"]


def _env() -> dict:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _bad_file(path: str):
    if not path or not os.path.isfile(path):
        return f"File not found: {path}"
    if os.path.splitext(path)[1].lower() not in ALLOWED:
        return "Unsupported format. Allowed: " + ", ".join(sorted(ALLOWED))
    return None


def _first_json(text: str):
    i = text.find("{")
    if i < 0:
        return None
    try:
        return json.loads(text[i:])
    except json.JSONDecodeError:
        return None


def _where(c):
    """Same words as the HTML report: place inside the model box (Y up, +X right, +Z front) and the nearest kept part."""
    b = c.get("box")
    if not b:
        return None
    t3 = lambda x: 0 if x < 0.34 else (2 if x > 0.66 else 1)
    ws = [w for w in (("lower", "", "upper")[t3(b[1])], ("left", "", "right")[t3(b[0])], ("back", "", "front")[t3(b[2])]) if w]
    txt = (" ".join(ws) + " part of the model") if ws else "middle of the model"
    return txt + (", near " + str(c["near"]) if c.get("near") else "")


def check(original_path: str, optimized_path: str, unit: str = None,
          preset: str = "general", tol_mm: float = None, out_dir: str = None, judge: str = "score") -> dict:
    """Check whether an optimized (lighter) 3D file still matches its original, with PM OmniMetric.

    Runs on this computer only; the files are not uploaded anywhere.
    Returns the verdict (pass / review / fail), the shape fidelity score (0-100), the information and
    structure score (part names, hierarchy, attributes), the main flags with their causes, the report ID
    and the paths of the HTML/JSON report. Formats: GLB, glTF, OBJ, STL, PLY, DAE, USD, STEP, IGES, IFC
    (USD/IFC/STEP need the matching pip extra).

    unit: unit of files without unit information (GLB, OBJ, STL, PLY): mm, cm, m or in. Default: metres.
    preset: general (viewing, sharing), simulation (physics, robots) or visual (rendering).
    tol_mm: optional tolerance line in millimetres, shown in the report.
    out_dir: folder for the report. Default: "<optimized file name>_omnimetric" next to the optimized file.
    Large originals take longer: about 1 minute for 1-2 million faces, up to about 10 minutes above 3 million.
    """
    original_path = os.path.realpath(original_path or "")
    optimized_path = os.path.realpath(optimized_path or "")
    for p in (original_path, optimized_path):
        bad = _bad_file(p)
        if bad:
            return {"error": "bad_input", "message": bad}
    if preset not in PRESETS:
        return {"error": "bad_input", "message": "preset must be one of: " + ", ".join(PRESETS)}
    if judge not in ("score", "tolerance"):
        return {"error": "bad_input", "message": "judge must be \"score\" (default) or \"tolerance\""}
    if judge == "tolerance" and tol_mm is None:
        return {"error": "bad_input", "message": "judge=\"tolerance\" needs tol_mm (your tolerance in mm)"}
    if unit is not None and unit not in UNITS:
        return {"error": "bad_input", "message": "unit must be one of: " + ", ".join(UNITS)}
    if not out_dir:
        base, _ = os.path.splitext(os.path.abspath(optimized_path))
        out_dir = base + "_omnimetric"
    os.makedirs(out_dir, exist_ok=True)

    args = _cmd("cli") + [os.path.abspath(original_path), os.path.abspath(optimized_path),
                          "--out", os.path.abspath(out_dir), "--lang", "en", "--preset", preset]
    if unit:
        args += ["--unit", unit]
    if tol_mm is not None:
        args += ["--tol-mm", str(tol_mm)]
    if judge == "tolerance":
        args += ["--judge-by-tol"]
    t0 = time.time()
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=_env(), timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return {"error": "not_installed", "message": "The omnimetric checker was not found. Install it: pip install pm-omnimetric"}
    except subprocess.TimeoutExpired:
        return {"error": "timeout", "message": f"The check took longer than {TIMEOUT} s and was stopped."}
    secs = round(time.time() - t0, 1)

    if r.returncode != 0:
        msg = ""; e = {}
        err = os.path.join(out_dir, "error.json")
        if os.path.isfile(err):
            try:
                e = json.load(open(err, encoding="utf-8"))
                msg = e.get("msg_en") or e.get("msg") or ""
            except (OSError, json.JSONDecodeError):
                pass
        if not msg:
            msg = (r.stderr or r.stdout or "").strip()[-800:]
        out = {"error": "could_not_measure", "exit_code": r.returncode, "message": msg, "seconds": secs}
        if e.get("reason"):   # e.g. file_unreadable: the file is truncated or damaged (plain words; parser detail kept)
            out.update(reason=e["reason"], file=e.get("file"), detail=e.get("detail"))
        return out

    rep = _first_json(r.stdout)
    if rep is None:
        try:
            rep = json.load(open(os.path.join(out_dir, "report.json"), encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"error": "no_result", "message": "The checker finished but no report was found.", "seconds": secs}

    flags = rep.get("flags") or []
    order = {"critical": 0, "warning": 1, "info": 2}
    flags = sorted(flags, key=lambda f: (bool(f.get("derived")), order.get(f.get("level_code") or f.get("level"), 3)))
    info = rep.get("info") or {}
    um = rep.get("unit_m") or (rep.get("input") or {}).get("unit_m")
    if any(f.get("code") == "UNIT_SUSPECT" for f in flags) or (rep.get("unit_check") or {}).get("suspect"):
        um = None   # sizes would be far off; see unit_hint
    missing = [dict(part=c.get("part"), size_mm=round(c["part_size"] * um * 1000, 1) if c.get("part_size") and um else None,
                    where=_where(c), center_mm=[round(x * um * 1000, 1) for x in c["center"]] if c.get("center") and um else None
                    , _kind=c.get("kind"), **({"pieces": len(c["_pieces"]), "piece_names": c["_pieces"]} if c.get("_pieces") else {}))
               for c in pieces.group((rep.get("collapsed_parts") or {}).values())]   # 0.1.3: pieces of one part (STEP) shown once
    changed = [{k: v for k, v in m.items() if k != "_kind"} for m in missing if m["_kind"] not in ("사라짐", "missing")]   # still there, shape badly changed
    missing = [{k: v for k, v in m.items() if k != "_kind"} for m in missing if m["_kind"] in ("사라짐", "missing")]
    html = os.path.join(out_dir, "report_en.html")
    return {
        "verdict": rep.get("verdict_code"),
        "verdict_basis": "tolerance" if (rep.get("judge") or {}).get("applied") else "score",
        "judge": rep.get("judge"),
        "fidelity_score": rep.get("fidelity"),
        "information_score": round(info["score"], 1) if isinstance(info.get("score"), (int, float)) else None,
        "flags": [{"code": f.get("code"), "level": f.get("level_code") or f.get("level"),
                   "message": f.get("msg"), "follow_on": bool(f.get("derived"))} for f in flags[:MAX_FLAGS]],
        "more_flags": max(0, len(flags) - MAX_FLAGS),
        "missing_parts": missing,
        "badly_changed_parts": changed,
        "unit_hint": ("The sizes look like millimetres but the files were read as metres: call again with unit=\"mm\" for correct mm numbers."
                      if any(f.get("code") == "UNIT_SUSPECT" for f in flags) else
                      ((rep.get("unit_check") or {}).get("message") if (rep.get("unit_check") or {}).get("suspect") else None)),  # names of parts that are gone in the result; size_mm = corner to corner
        "order_hint": _order_hint(rep, missing),
        "tolerance": _tolerance(rep),
        "report_id": (rep.get("repro") or {}).get("id"),
        "report_html": os.path.normpath(html) if os.path.isfile(html) else None,
        "report_json": os.path.normpath(os.path.join(out_dir, "report.json")),
        "engine": rep.get("tool"),
        "seconds": secs,
        "how_to_read": ("A critical flag means fail; a warning flag means at least review; info flags never change "
                        "the verdict. follow_on flags are consequences of an earlier cause."),
    }


def _tolerance(rep):
    """0.1.3: result of tol_mm (report.json 'tolerance'), in words. Display only; the verdict rule is unchanged."""
    t = rep.get("tolerance")
    if not isinstance(t, dict) or t.get("tol_mm") is None:
        return None
    ok = t.get("verdict") in ("합격", "pass")
    out = {"tol_mm": t.get("tol_mm"), "max_mm": round(t["max_mm"], 3) if isinstance(t.get("max_mm"), (int, float)) else None,
           "within_pct": t.get("within_pct"), "all_within": ok}
    if ok and rep.get("verdict_code") != "pass":
        out["note"] = ("Every measured point is within your tolerance, but the overall verdict also weighs the shape score "
                       "(75 or more to pass) and the flags, so an intended change such as a resized hole can still show "
                       f"{rep.get('verdict_code')}. Look at where it changed in the report before you decide.")
    elif not ok:
        out["note"] = "Some points are farther from the original than your tolerance; see the report for where."
    return out


def _order_hint(rep, missing):
    """0.1.1: the result has more parts than the original and nothing is missing - the files may be swapped."""
    p = (rep.get("structure") or {}).get("parts") or [None, None]
    extra = any(f.get("code") == "EXTRA" for f in rep.get("flags") or [])
    if isinstance(p[0], int) and isinstance(p[1], int) and p[1] > p[0] and not missing and extra:
        return (f"The optimized file has more parts than the original ({p[0]} -> {p[1]}). If the two paths are swapped, "
                "call again with the complete original as original_path.")
    return None
