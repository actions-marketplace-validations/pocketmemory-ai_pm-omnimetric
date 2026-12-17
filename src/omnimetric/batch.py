"""omnimetric batch ORIGINALS RESULTS [--out DIR] [--preset P] [--unit U] [--tol-mm X]

Checks every model in a results folder against its original and writes a one-page summary
(batch_summary.md, .html and .json): how many pass, review and fail, one line on why, and what to do next.
ORIGINALS is a folder of originals or one original file (then every result is checked against it).

Pairing, for each result file:
  1. an original with the same file name (without extension), or
  2. the only original whose name starts with the same word (text before the first "_", "-", "." or space),
  3. or, if ORIGINALS is a single file (or the folder has only one original), that original.
Anything else is reported as "no pair" and not checked.
The same engine as `omnimetric` and the MCP tool omnimetric_check_folder (one check at a time).
"""
import argparse
import html
import json
import os
import re
import sys
import time

from omnimetric.checkapi import ALLOWED, PRESETS, UNITS, check

NEXT = {
    "pass": "Use it.",
    "review": "Open the report and look at the listed places; if you need close-up views or simulation, convert again with less reduction.",
    "fail": "Do not use it as it is; see why and ask for a new conversion (or, if the change was intended, check the places in the report).",
}


def _models(folder):
    return sorted(f for f in os.listdir(folder)
                  if os.path.isfile(os.path.join(folder, f)) and os.path.splitext(f)[1].lower() in ALLOWED)


def _word(name):
    return re.split(r"[_\-. ]", os.path.splitext(name)[0], maxsplit=1)[0].lower()


def pair(originals, results):
    """Returns (pairs, unpaired): pairs = [(result_file, original_path, rule)], unpaired = [(result_file, reason)]."""
    if not os.path.isdir(results):
        raise ValueError(f"Results folder not found: {results}")
    if os.path.isfile(originals):
        return [(f, os.path.abspath(originals), "one original") for f in _models(results)], []
    if not os.path.isdir(originals):
        raise ValueError(f"Originals folder or file not found: {originals}")
    origs = _models(originals)
    if not origs:
        raise ValueError(f"No model files in {originals}")
    stem = {os.path.splitext(o)[0].lower(): o for o in origs}
    pairs, unpaired = [], []
    same_folder = os.path.abspath(originals) == os.path.abspath(results)
    for f in _models(results):
        if same_folder and f in origs:
            continue
        s = os.path.splitext(f)[0].lower()
        if s in stem:
            pairs.append((f, os.path.join(originals, stem[s]), "same name"))
            continue
        hits = [o for o in origs if _word(o) == _word(f)]
        if len(hits) == 1:
            pairs.append((f, os.path.join(originals, hits[0]), f"same first word '{_word(f)}'"))
        elif len(origs) == 1:
            pairs.append((f, os.path.join(originals, origs[0]), "only original"))
        else:
            unpaired.append((f, "several originals start with the same word" if hits else "no original with the same name or first word"))
    return pairs, unpaired


def _why(c):
    if c.get("error"):
        return c.get("message") or c["error"]
    if c.get("missing_parts"):
        names = [m["part"] + (f" ({m['pieces']} pieces)" if m.get("pieces") else "") for m in c["missing_parts"]]
        return f"{len(names)} part(s) missing: " + ", ".join(names[:4]) + (" ..." if len(names) > 4 else "")
    if c.get("badly_changed_parts"):
        return f"{len(c['badly_changed_parts'])} part(s) lost their shape: " + ", ".join(m["part"] for m in c["badly_changed_parts"][:4])
    lead = [f for f in c.get("flags") or [] if f.get("level") in ("critical", "warning") and not f.get("follow_on")]
    msg = ""
    if lead:
        msg = lead[0].get("message") or lead[0].get("code") or ""
        if lead[0].get("code") == "HOLES" and " — " in msg:   # the fact comes after the advice in this message
            msg = msg.split(" — ", 1)[1]
            msg = msg[:1].upper() + msg[1:]
    sc = c.get("fidelity_score")
    if c.get("verdict") == "fail" and not any(f.get("level") == "critical" for f in lead) and isinstance(sc, (int, float)):
        return f"overall score {sc:.1f} (below 75 is a fail)" + ("; " + msg if msg else "")
    return msg


def check_pair(result_file, original, results, out_root, preset="general", unit=None, tol_mm=None, judge="score"):
    t = time.time()
    c = check(original, os.path.join(results, result_file), unit=unit, preset=preset, tol_mm=tol_mm, judge=judge,
              out_dir=os.path.join(out_root, os.path.splitext(result_file)[0]))
    v = c.get("verdict") if not c.get("error") else "error"
    row = dict(file=result_file, original=os.path.basename(original), verdict=v,
               score=c.get("fidelity_score"), info=c.get("information_score"), why=_why(c)[:200],
               next=NEXT.get(v, "The check could not run; see why."), report_html=c.get("report_html"),
               report_id=c.get("report_id"), seconds=round(time.time() - t, 1))
    if c.get("unit_hint"):
        row["unit_hint"] = c["unit_hint"]
    if c.get("order_hint"):
        row["order_hint"] = c["order_hint"]
    if c.get("tolerance"):
        row["tolerance"] = c["tolerance"]
    if c.get("verdict_basis") == "tolerance":
        row["verdict_basis"] = "tolerance"
        row["why"] = ("pass by your tolerance (score alone: " + str((c.get("judge") or {}).get("verdict_by_score")) + "); " + row["why"]).rstrip("; ")
    return row


def finish(rows, unpaired, out_root, seconds, settings):
    cnt = {k: sum(r["verdict"] == k for r in rows) for k in ("pass", "review", "fail", "error")}
    todo = [r for r in rows if r["verdict"] != "pass"]
    s = dict(counts=cnt, files=len(rows), unpaired=[dict(file=f, reason=w) for f, w in unpaired], seconds=round(seconds, 1),
             settings=settings, rows=rows,
             next=("All checked files pass." if not todo and rows else
                   f"Look first at the {cnt['fail']} fail(s), then the {cnt['review']} review(s); each line says why and what to do.")
             + (f" {len(unpaired)} file(s) had no original and were not checked." if unpaired else ""))
    os.makedirs(out_root, exist_ok=True)
    json.dump(s, open(os.path.join(out_root, "batch_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    order = {"fail": 0, "error": 1, "review": 2, "pass": 3}
    rs = sorted(rows, key=lambda r: (order.get(r["verdict"], 4), r["file"]))
    md = [f"# PM OmniMetric batch — {len(rows)} files, {round(seconds)} s", "",
          f"Pass {cnt['pass']} · Review {cnt['review']} · Fail {cnt['fail']}" + (f" · Could not check {cnt['error']}" if cnt["error"] else "")
          + (f" · No pair {len(unpaired)}" if unpaired else ""), "", s["next"], "",
          "| file | verdict | score | why | next | report |", "|---|---|---|---|---|---|"]
    for r in rs:
        rel = os.path.relpath(r["report_html"], out_root).replace("\\", "/") if r.get("report_html") else ""
        md.append(f"| {r['file']} | {r['verdict']} | {r['score'] if r['score'] is not None else '—'} | {r['why'].replace('|', '/')} | "
                  f"{r['next']} | {f'[open]({rel})' if rel else ''} |")
    if unpaired:
        md += ["", "No pair (not checked):", ""] + [f"- {f}: {w}" for f, w in unpaired]
    open(os.path.join(out_root, "batch_summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    e = html.escape
    col = {"pass": "#1a7f37", "review": "#b7791f", "fail": "#c62828", "error": "#555"}
    trs = "".join(
        f"<tr><td>{e(r['file'])}</td><td style='color:{col.get(r['verdict'], '#000')};font-weight:600'>{e(r['verdict'])}</td>"
        f"<td>{'' if r['score'] is None else r['score']}</td><td>{e(r['why'])}</td><td>{e(r['next'])}</td>"
        f"<td>{'<a href=' + chr(34) + e(os.path.relpath(r['report_html'], out_root).replace(chr(92), '/')) + chr(34) + '>open</a>' if r.get('report_html') else ''}</td></tr>"
        for r in rs)
    nop = "".join(f"<li>{e(f)}: {e(w)}</li>" for f, w in unpaired)
    page = (f"<!doctype html><meta charset=utf-8><title>PM OmniMetric batch</title><body style='font-family:sans-serif;max-width:1100px;margin:24px auto'>"
            f"<h1>PM OmniMetric batch — {len(rows)} files</h1><p style='font-size:20px'><b style='color:#1a7f37'>Pass {cnt['pass']}</b> · "
            f"<b style='color:#b7791f'>Review {cnt['review']}</b> · <b style='color:#c62828'>Fail {cnt['fail']}</b>"
            + (f" · Could not check {cnt['error']}" if cnt["error"] else "") + (f" · No pair {len(unpaired)}" if unpaired else "")
            + f"</p><p>{e(s['next'])}</p><table border=1 cellpadding=6 style='border-collapse:collapse'>"
            f"<tr><th>file</th><th>verdict</th><th>score</th><th>why</th><th>next</th><th>report</th></tr>{trs}</table>"
            + (f"<p>No pair (not checked):</p><ul>{nop}</ul>" if nop else "")
            + f"<p style='color:#666'>{round(seconds)} s · preset {e(str(settings.get('preset')))} · PM OmniMetric</p></body>")
    open(os.path.join(out_root, "batch_summary.html"), "w", encoding="utf-8").write(page)
    s["summary_md"] = os.path.join(out_root, "batch_summary.md")
    s["summary_html"] = os.path.join(out_root, "batch_summary.html")
    return s


def default_out(results):
    return os.path.join(os.path.abspath(results), "omnimetric_batch")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="omnimetric batch", description=__doc__.split("\n\n")[1])
    ap.add_argument("originals", help="folder of originals, or one original file")
    ap.add_argument("results", help="folder of converted models to check")
    ap.add_argument("--out", help="summary and reports folder (default: RESULTS/omnimetric_batch)")
    ap.add_argument("--preset", default="general", choices=PRESETS)
    ap.add_argument("--unit", choices=UNITS, help="unit of GLB/OBJ/STL/PLY files (default metres)")
    ap.add_argument("--tol-mm", type=float, help="your tolerance in mm, shown for each file")
    ap.add_argument("--judge-by-tol", action="store_true", help="pass files with nothing critical and every point within --tol-mm (intended changes)")
    a = ap.parse_args(argv)
    if a.judge_by_tol and a.tol_mm is None:
        print("--judge-by-tol needs --tol-mm (your tolerance in mm)"); return 2
    try:
        pairs, unpaired = pair(a.originals, a.results)
    except ValueError as e:
        print(e); return 2
    out = os.path.abspath(a.out or default_out(a.results))
    for f, w in unpaired:
        print(f"no pair: {f} ({w})", flush=True)
    rows, t0 = [], time.time()
    for i, (f, o, rule) in enumerate(pairs, 1):
        print(f"[{i}/{len(pairs)}] {f}  vs  {os.path.basename(o)} ({rule}) ...", end=" ", flush=True)
        r = check_pair(f, o, a.results, out, a.preset, a.unit, a.tol_mm, "tolerance" if a.judge_by_tol else "score")
        rows.append(r)
        print(f"{r['verdict']} ({r['seconds']} s){' - ' + r['why'][:90] if r['why'] else ''}", flush=True)
    s = finish(rows, unpaired, out, time.time() - t0, dict(preset=a.preset, unit=a.unit, tol_mm=a.tol_mm, judge="tolerance" if a.judge_by_tol else "score"))
    c = s["counts"]
    print(f"\nPass {c['pass']} · Review {c['review']} · Fail {c['fail']}" + (f" · Could not check {c['error']}" if c["error"] else "")
          + (f" · No pair {len(unpaired)}" if unpaired else "") + f" · {s['seconds']} s")
    print(s["next"]); print("Summary: " + s["summary_html"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
