"""Exit gate for an AI agent or a CI step: compare original and converted file,
print the short verdict JSON (schema/verdict.schema.json) and exit 0 only on pass.
  python examples/agent/gate.py original.step converted.glb [--allow-review]
Exit codes: 0 = pass (or review with --allow-review) · 1 = review or fail · 2 = could not measure (bad arguments, unreadable file)."""
import json, subprocess, sys, tempfile, os
args = [a for a in sys.argv[1:] if not a.startswith('--')]
allow_review = '--allow-review' in sys.argv
if len(args) != 2:
    print(__doc__.strip(), file=sys.stderr); sys.exit(2)


def error(msg):
    print(json.dumps({'verdict': 'error', 'message': msg, 'original': args[0], 'converted': args[1]}, ensure_ascii=False, indent=1))
    sys.exit(2)


out = tempfile.mkdtemp(prefix='om_gate_')
subprocess.run([sys.executable, '-m', 'omnimetric.cli', args[0], args[1], '--brief', '--norender', '--out', out],
               check=False, stdout=subprocess.DEVNULL)
LEVEL = {'치명': 'critical', '주의': 'warning', '정보': 'info'}   # report.json keeps the original level words
try:
    r = json.load(open(os.path.join(out, 'report.json'), encoding='utf-8'))
except (OSError, ValueError):
    error('OmniMetric could not measure this pair (no report). Check that both files open, then run omnimetric on them to see the message.')
f = r.get('fidelity'); f = f.get('score') if isinstance(f, dict) else f
if f is None or r.get('verdict_code') is None:
    error('The report has no score or verdict, so this pair was not measured.')
info = (r.get('info') or {}).get('score') if isinstance(r.get('info'), dict) else None
v = {
    'verdict': r.get('verdict_code'), 'score': round(float(f), 2), 'info_score': round(float(info), 2) if info is not None else None,
    'top_issues': sorted(({'code': x.get('code'), 'level': LEVEL.get(x.get('level'), x.get('level'))} for x in (r.get('flags') or [])),
                         key=lambda x: ['critical', 'warning', 'info'].index(x['level']) if x['level'] in LEVEL.values() else 3)[:5],
    'max_deviation_pct_part': round(float(((r.get('metrics') or {}).get('2_max_shape_error') or {}).get('pct_part', 0)), 2),
    'report': os.path.join(out, 'report.json'),
    'fingerprint': (r.get('repro') or {}).get('id') or r.get('id', ''),
}
print(json.dumps(v, ensure_ascii=False, indent=1))
sys.exit(0 if v['verdict'] == 'pass' or (allow_review and v['verdict'] == 'review') else 1)
