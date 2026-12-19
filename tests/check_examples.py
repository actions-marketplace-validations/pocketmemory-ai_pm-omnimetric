"""Run every public example pair and compare with tests/expected_examples.json.
Usage: python tests/check_examples.py   (exit 1 if any case drifts)"""
import json, os, subprocess, sys, tempfile

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
spec = json.load(open(os.path.join(here, 'expected_examples.json'), encoding='utf-8'))
tol, bad = spec['tol'], 0
for c in spec['cases']:
    out = tempfile.mkdtemp(prefix='om_' + c['name'] + '_')
    cmd = [sys.executable, '-m', 'omnimetric.cli', os.path.join(root, c['a']), os.path.join(root, c['b']),
           '--brief', '--norender', '--out', out]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        r = json.load(open(os.path.join(out, 'report.json'), encoding='utf-8'))
    except OSError:
        print(f"FAIL {c['name']}: no report (exit {p.returncode})\n{p.stdout[-800:]}{p.stderr[-800:]}"); bad += 1; continue
    f = r.get('fidelity'); f = float(f.get('score') if isinstance(f, dict) else f)
    v = r.get('verdict_code') or r.get('verdict')
    codes = {x.get('code') if isinstance(x, dict) else x for x in (r.get('flags') or [])}
    miss = [k for k in c['flags'] if k not in codes]
    ok = v == c['verdict'] and abs(f - c['score']) <= tol and not miss
    print(f"{'ok  ' if ok else 'FAIL'} {c['name']}: verdict {v} (want {c['verdict']}), score {f:.2f} (want {c['score']}±{tol})"
          + (f", missing flags {miss}" if miss else ''))
    bad += not ok
print(f"{len(spec['cases']) - bad}/{len(spec['cases'])} cases match")
sys.exit(1 if bad else 0)
