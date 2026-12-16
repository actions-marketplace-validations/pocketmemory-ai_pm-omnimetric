"""omnimetric --demo: two checks on the robot work cell that ships with the package, no files needed.

1. A model made much lighter that kept what mattered -> pass.
2. The same cell with one screw removed on purpose -> fail, the missing screw named.
"""
import argparse
import os
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "demo")

CASES = [
    ("1/2", "pass", "cell_studio_50pct.glb", "pass",
     "Robot work cell (72 parts) made lighter in PM AutoTwin Studio (reduction 50%: half the faces)"),
    ("2/2", "fail", "cell_missing_screw.glb", "fail",
     "The same cell with one M8 cap screw removed on purpose"),
]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="omnimetric --demo", description="Check two example pairs that ship with the package and write their reports.")
    ap.add_argument("--demo", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--out", default="omnimetric_demo", help="folder for the reports (default: ./omnimetric_demo)")
    ap.add_argument("--lang", default="en", help="report language(s): en, ko, ja (comma separated)")
    a = ap.parse_args(argv)
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    from omnimetric import core, report, cli
    langs = [x.strip().lower() for x in a.lang.split(",") if x.strip()]
    orig = os.path.join(HERE, "cell_base.glb")
    print("PM OmniMetric demo: the original robot work cell compared with two results (about 1 minute each).", flush=True)
    bad = 0
    paths = []
    for step, name, conv, want, title in CASES:
        print(f"\n{step} {title}", flush=True)
        r = core.evaluate(orig, os.path.join(HERE, conv), "general", render=True)
        out = os.path.abspath(os.path.join(a.out, name))
        report.write(r, out, "", "OM-DRAFT", langs=langs)
        lines = cli.brief_en(r).splitlines()
        print("    " + lines[0], flush=True)
        for ln in [x for x in lines if x.startswith("missing part")][:3]:
            print("    " + ln, flush=True)
        got = {"합격": "pass", "검토": "review", "불합격": "fail"}.get(r.get("verdict"), r.get("verdict"))
        if got != want:
            bad += 1
            print(f"    expected {want}, got {got} - please open an issue with this output", flush=True)
        rep = os.path.join(out, "report_en.html" if "en" in langs else ("report.html" if "ko" in langs else "report_ja.html"))
        paths.append(rep)
        print("    report: " + rep, flush=True)
    print("\nOpen the reports in any browser:\n  " + "\n  ".join(paths))
    print("Next: omnimetric ORIGINAL RESULT --out report   (your own two files; USD, IFC and STEP need: pip install \"pm-omnimetric[cad]\")")
    print("Example models: UR10e (BSD-3-Clause) and Robotiq 2F-85 (BSD-2-Clause) from MuJoCo Menagerie; see " + os.path.join(HERE, "NOTICE.md"))
    return 1 if bad else 0
