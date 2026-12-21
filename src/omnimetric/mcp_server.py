"""PM OmniMetric MCP server (local version, part of pm-omnimetric).

Runs the `omnimetric` checker that is installed on this computer and returns its verdict to the AI tool.
No network, no login, no upload: the two files never leave this computer. No shell is used (arguments
are passed as a list). Only the report folder is written; input files are opened read-only. Results are written next to
the optimized file (or to out_dir) and stay there.

Tools
  omnimetric_check(original_path, optimized_path, unit=None, preset="general", tol_mm=None, out_dir=None)
  omnimetric_check_folder(original, results_folder, preset="general", unit=None, tol_mm=None, out_dir=None)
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

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations

from omnimetric.checkapi import ALLOWED, TIMEOUT, _cmd, _env, check as _check  # noqa: F401  (shared with omnimetric batch)

mcp = FastMCP("pm-omnimetric", instructions=(
    "PM OmniMetric checks that a 3D file still matches its original after it was converted, optimized or edited. "
    "When another tool (Blender, a CAD or USD tool, a decimator, an AI model) has changed a 3D file, call omnimetric_check "
    "with the original and the new file before using or delivering the new one. "
    "If the verdict is fail, do not hand the file on: report the missing parts and flags, fix or redo the step, and check again. "
    "For many results of one original use omnimetric_check_folder; to confirm a saved report was not altered use omnimetric_verify. "
    "Everything runs on this computer; files are not uploaded."))
try:   # 0.2.3: serverInfo.version 이 mcp 라이브러리 번호(1.30.0)로 나가던 것 → 우리 패키지 번호
    from importlib.metadata import version as _pkg_version
    mcp._mcp_server.version = _pkg_version("pm-omnimetric")
except Exception:
    pass


@mcp.tool(annotations=ToolAnnotations(title="PM OmniMetric check", readOnlyHint=False, destructiveHint=False,
                                     idempotentHint=True, openWorldHint=False))
def omnimetric_check(original_path: str, optimized_path: str, unit: str = None,
                     preset: str = "general", tol_mm: float = None, out_dir: str = None, judge: str = "score") -> dict:
    """Compare a converted, optimized or AI-edited 3D file with its original and return pass / review / fail, with missing parts by name.

    Use it after any CAD/IFC/USD/GLB conversion, mesh decimation or AI edit, before the file is handed on
    (to a simulator, a customer or the next tool). Works as an exit gate: on fail, do not pass the file on.

    Runs on this computer only; the files are not uploaded anywhere.
    Returns a one-sentence summary (verdict, missing part names, critical causes, tolerance), the verdict (pass / review / fail), the shape fidelity score (0-100), the information and
    structure score (part names, hierarchy, attributes), the main flags with their causes, missing parts by name,
    the 3 largest distances (top_deviations, mm and position), the report ID
    and the paths of the HTML/JSON report. Formats: GLB, glTF, OBJ, STL, PLY, DAE, USD, STEP, IGES, IFC
    (USD/IFC/STEP need the matching pip extra).

    unit: unit of files without unit information (GLB, OBJ, STL, PLY): mm, cm, m or in. Default: metres.
      Leave it out for STEP and IGES (they carry their own unit; it is ignored for them).
    preset: general (viewing, sharing), simulation (physics, robots) or visual (rendering).
    tol_mm: optional tolerance line in millimetres, shown in the report. The answer then has "tolerance" (max_mm, within_pct, all_within);
      the verdict itself still follows the score and flags, unless judge="tolerance".
    judge: "score" (default rule) or "tolerance": pass when nothing critical is found and every point is within
      tol_mm, even if the score is low - for intended changes such as a resized hole. The answer then has
      verdict_basis="tolerance" and the report says "Pass (by your tolerance)". Needs tol_mm.
    out_dir: folder for the report. Default: "<optimized file name>_omnimetric" next to the optimized file.
    Large originals take longer: about 1 minute for 1-2 million faces, up to about 10 minutes above 3 million.
    """
    return _check(original_path, optimized_path, unit=unit, preset=preset, tol_mm=tol_mm, out_dir=out_dir, judge=judge)


@mcp.tool(annotations=ToolAnnotations(title="PM OmniMetric check folder", readOnlyHint=False, destructiveHint=False,
                                     idempotentHint=True, openWorldHint=False))
async def omnimetric_check_folder(original: str, results_folder: str, preset: str = "general", unit: str = None,
                                  tol_mm: float = None, out_dir: str = None, judge: str = "score", ctx: Context = None) -> dict:
    """Check every 3D model in a folder against its original and write a one-page summary.

    original: a folder of originals, or one original file (then every result is checked against it).
    Pairing per result file: an original with the same name; else the only original whose name starts with the
    same word (text before the first "_", "-", "." or space); else, if there is only one original, that one.
    Files without a pair are listed under "unpaired" and not checked.
    Returns the counts (pass / review / fail), one row per file (verdict, why, next step, report path) and the
    paths of batch_summary.html / .md / .json (default folder: <results_folder>/omnimetric_batch).
    Files are checked one at a time, about 15 s to a minute each; progress is reported after each file.
    unit, preset, tol_mm, judge: as in omnimetric_check.
    """
    import asyncio
    import time
    from omnimetric import batch
    if preset not in batch.PRESETS:
        return {"error": "bad_input", "message": "preset must be one of: " + ", ".join(batch.PRESETS)}
    if unit is not None and unit not in batch.UNITS:
        return {"error": "bad_input", "message": "unit must be one of: " + ", ".join(batch.UNITS)}
    if judge == "tolerance" and tol_mm is None:
        return {"error": "bad_input", "message": "judge=\"tolerance\" needs tol_mm (your tolerance in mm)"}
    try:
        pairs, unpaired = batch.pair(original, results_folder)
    except ValueError as e:
        return {"error": "bad_input", "message": str(e)}
    out = os.path.abspath(out_dir or batch.default_out(results_folder))
    rows, t0 = [], time.time()
    for i, (f, o, rule) in enumerate(pairs):
        if ctx is not None:
            await ctx.report_progress(i, len(pairs), f"checking {f} ({i + 1}/{len(pairs)})")
        rows.append(await asyncio.to_thread(batch.check_pair, f, o, results_folder, out, preset, unit, tol_mm, judge))
    if ctx is not None:
        await ctx.report_progress(len(pairs), len(pairs), "summary written")
    s = batch.finish(rows, unpaired, out, time.time() - t0, dict(preset=preset, unit=unit, tol_mm=tol_mm, judge=judge))
    s["rows"] = [{k: v for k, v in r.items() if k not in ("report_id",)} for r in s["rows"]]
    return s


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
                if names != ["omnimetric_check", "omnimetric_check_folder", "omnimetric_verify"]:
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
    print('  with uv, Claude Code:  claude mcp add --scope user pm-omnimetric -- uvx --python 3.12 --from "pm-omnimetric[mcp]" omnimetric-mcp')
    print('  with uv, other apps:  {"mcpServers": {"pm-omnimetric": {"command": "uvx", "args": ["--python", "3.12", "--from", "pm-omnimetric[mcp]", "omnimetric-mcp"]}}}')
    return 0


def main():
    if "--selftest" in sys.argv[1:]:
        sys.exit(_selftest())
    mcp.run()


if __name__ == "__main__":
    main()
