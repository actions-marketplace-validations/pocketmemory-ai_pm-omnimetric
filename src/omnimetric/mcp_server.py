"""PM OmniMetric MCP server (local version, part of pm-omnimetric).

Runs the `omnimetric` checker that is installed on this computer and returns its verdict to the AI tool.
No network, no login, no upload: the two files never leave this computer. No shell is used (arguments
are passed as a list). Only the report folder is written; input files are opened read-only. Results are written next to
the optimized file (or to out_dir) and stay there.

Tools
  omnimetric_check(original_path, optimized_path, unit=None, preset="general", tol_mm=None, out_dir=None)
  omnimetric_verify(report_json, original_path=None, optimized_path=None)

Install:  pip install "pm-omnimetric[mcp]"   (add [usd], [ifc], [cad] for those formats)
Run:      omnimetric-mcp                       (stdio)
Test:     omnimetric-mcp --selftest            (starts the server, lists the tools, checks an example pair)
Setting:  omnimetric mcp-config                (prints a ready-to-paste setting for Claude Desktop, Cursor, VS Code, Claude Code)
Engine: this Python (-m omnimetric.cli); OMNIMETRIC_PYTHON points to another Python that has pm-omnimetric, timeout OMNIMETRIC_TIMEOUT_SEC (default 1800).
"""
import json
import os
import subprocess
import sys
import time

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

ALLOWED = {".glb", ".gltf", ".obj", ".stl", ".ply", ".usd", ".usda", ".usdc", ".usdz",
           ".step", ".stp", ".iges", ".igs", ".ifc", ".dae"}
PRESETS = ("general", "simulation", "visual")
UNITS = ("mm", "cm", "m", "in")
TIMEOUT = int(os.environ.get("OMNIMETRIC_TIMEOUT_SEC", "1800"))
MAX_FLAGS = 8

mcp = FastMCP("pm-omnimetric")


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


@mcp.tool(annotations=ToolAnnotations(title="PM OmniMetric check", readOnlyHint=False, destructiveHint=False,
                                     idempotentHint=True, openWorldHint=False))
def omnimetric_check(original_path: str, optimized_path: str, unit: str = None,
                     preset: str = "general", tol_mm: float = None, out_dir: str = None) -> dict:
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
                    , _kind=c.get("kind"))
               for c in (rep.get("collapsed_parts") or {}).values() if c.get("part")]
    changed = [{k: v for k, v in m.items() if k != "_kind"} for m in missing if m["_kind"] not in ("사라짐", "missing")]   # still there, shape badly changed
    missing = [{k: v for k, v in m.items() if k != "_kind"} for m in missing if m["_kind"] in ("사라짐", "missing")]
    html = os.path.join(out_dir, "report_en.html")
    return {
        "verdict": rep.get("verdict_code"),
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
        "report_id": (rep.get("repro") or {}).get("id"),
        "report_html": os.path.normpath(html) if os.path.isfile(html) else None,
        "report_json": os.path.normpath(os.path.join(out_dir, "report.json")),
        "engine": rep.get("tool"),
        "seconds": secs,
        "how_to_read": ("A critical flag means fail; a warning flag means at least review; info flags never change "
                        "the verdict. follow_on flags are consequences of an earlier cause."),
    }


def _order_hint(rep, missing):
    """0.1.1: the result has more parts than the original and nothing is missing - the files may be swapped."""
    p = (rep.get("structure") or {}).get("parts") or [None, None]
    extra = any(f.get("code") == "EXTRA" for f in rep.get("flags") or [])
    if isinstance(p[0], int) and isinstance(p[1], int) and p[1] > p[0] and not missing and extra:
        return (f"The optimized file has more parts than the original ({p[0]} -> {p[1]}). If the two paths are swapped, "
                "call again with the complete original as original_path.")
    return None


@mcp.tool(annotations=ToolAnnotations(title="PM OmniMetric verify", readOnlyHint=True, destructiveHint=False,
                                     idempotentHint=True, openWorldHint=False))
def omnimetric_verify(report_json: str, original_path: str = None, optimized_path: str = None) -> dict:
    """Check that a PM OmniMetric report.json was not edited after it was written.

    With the two input files, also checks that these are the files that were measured.
    The fingerprints catch mistakes and casual edits; they are not a cryptographic signature.
    """
    if not os.path.isfile(report_json):
        return {"error": "bad_input", "message": f"File not found: {report_json}"}
    args = _cmd("verify") + [os.path.abspath(report_json)]
    if original_path or optimized_path:
        for p in (original_path, optimized_path):
            if not p or not os.path.isfile(p):
                return {"error": "bad_input", "message": "Give both input files, or neither."}
        args += [os.path.abspath(original_path), os.path.abspath(optimized_path)]
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=_env(), timeout=600, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return {"error": "not_installed", "message": "Install it: pip install pm-omnimetric"}
    out = (r.stdout or "").strip()
    return {"all_pass": r.returncode == 0 and "ALL PASS" in out, "output": out[-2000:]}


def _selftest() -> int:
    """omnimetric-mcp --selftest: start the server as an AI app would, list its tools, check the example pair."""
    import asyncio
    import shutil
    import tempfile
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from omnimetric.mcp_config import server_command

    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "selftest")
    cmd, args = server_command()
    out = tempfile.mkdtemp(prefix="omnimetric_selftest_")
    log = open(os.path.join(out, "server_log.txt"), "w", encoding="utf-8")   # server messages, shown only if something fails

    async def run():
        print("1/3 Starting the MCP server the way your AI app will:\n    " + " ".join([cmd] + args), flush=True)
        async with stdio_client(StdioServerParameters(command=cmd, args=args, env=_env()), errlog=log) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = sorted(t.name for t in (await s.list_tools()).tools)
                print("2/3 Tools found: " + ", ".join(names), flush=True)
                if names != ["omnimetric_check", "omnimetric_verify"]:
                    return "unexpected tool list"
                print("3/3 Checking the example pair (a bracket with two bolts removed, about 30 s)...", flush=True)
                res = await s.call_tool("omnimetric_check", {"original_path": os.path.join(ex, "original.glb"),
                                                             "optimized_path": os.path.join(ex, "converted.glb"),
                                                             "unit": "mm", "out_dir": out})
                d = json.loads(res.content[0].text)
                if d.get("error"):
                    return f"{d.get('error')}: {d.get('message')}"
                miss = sorted(m.get("part") or "" for m in d.get("missing_parts") or [])
                print(f"    verdict {d.get('verdict')}, missing parts: {', '.join(miss) or 'none'}  ({d.get('seconds')} s) - as expected, the bolts were removed on purpose", flush=True)
                if d.get("verdict") != "fail" or miss != ["bolt3", "bolt4"]:
                    return "the example did not give the expected result (fail, bolt3 and bolt4 missing)"
        return None

    try:
        err = asyncio.run(run())
    except Exception as e:   # the server did not start or stopped
        err = f"{type(e).__name__}: {e}"
    finally:
        log.close()
        try:
            tail = open(log.name, encoding="utf-8", errors="replace").read().strip()[-1500:]
        except OSError:
            tail = ""
        shutil.rmtree(out, ignore_errors=True)
    if err:
        print("NOT READY: " + err)
        if tail:
            print("Server messages (last lines):\n" + tail)
        print('Check that "pm-omnimetric[mcp]" is installed in this Python, then run omnimetric-mcp --selftest again.')
        return 1
    print("OK, ready to connect. Next, add the server to your AI app:")
    print("  installed with pip:  omnimetric mcp-config [claude-desktop|cursor|vscode|claude-code]   (prints the setting)")
    print('  with uv, Claude Code:  claude mcp add --scope user pm-omnimetric -- uvx --from "pm-omnimetric[mcp]" omnimetric-mcp')
    print('  with uv, other apps:  {"mcpServers": {"pm-omnimetric": {"command": "uvx", "args": ["--from", "pm-omnimetric[mcp]", "omnimetric-mcp"]}}}')
    return 0


def main():
    if "--selftest" in sys.argv[1:]:
        sys.exit(_selftest())
    mcp.run()


if __name__ == "__main__":
    main()
