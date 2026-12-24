"""omnimetric gate — exit gate for an AI agent or a CI step.

Compares an original and a converted 3D file, prints the short verdict JSON
(schema/verdict.schema.json) and exits 0 only on pass.

  omnimetric gate original.step converted.glb [--allow-review] [--preset general|simulation|visual]
                  [--unit mm|cm|m|in] [--tol-mm 0.5] [--out DIR] [--json-out verdict.json]

Exit codes: 0 = pass (or review with --allow-review) · 1 = review or fail · 2 = could not measure
(bad arguments, unreadable file). Runs on this computer only; nothing is uploaded."""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from omnimetric.checkapi import _parts, next_for
from omnimetric.codes import meaning

LEVEL = {'치명': 'critical', '주의': 'warning', '정보': 'info'}   # report.json keeps the original level words
ORDER = ['critical', 'warning', 'info']
MAX_PARTS = 20   # names listed in the short verdict; the counts say how many there are


def _emit(v, json_out):
    text = json.dumps(v, ensure_ascii=False, indent=1)
    print(text)
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as fh:
            fh.write(text + '\n')


def _pkg_version():
    try:
        from importlib.metadata import version
        return version('pm-omnimetric')
    except Exception:
        return ''


def verdict_from_report(r, report_path):
    """Short verdict dict from a report.json dict (None if the pair was not measured)."""
    f = r.get('fidelity')
    f = f.get('score') if isinstance(f, dict) else f
    if f is None or r.get('verdict_code') is None:
        return None
    info = (r.get('info') or {}).get('score') if isinstance(r.get('info'), dict) else None
    issues = [{'code': x.get('code'), 'level': LEVEL.get(x.get('level'), x.get('level')), 'meaning': meaning(x.get('code'))}
              for x in (r.get('flags') or [])]
    missing, changed = ([{k: m[k] for k in ('part', 'where', 'pieces') if m.get(k)} for m in ms] for ms in _parts(r, None))
    return {
        'verdict': r.get('verdict_code'),
        'score': round(float(f), 2),
        'info_score': round(float(info), 2) if info is not None else None,
        'top_issues': sorted(issues, key=lambda x: ORDER.index(x['level']) if x['level'] in ORDER else 3)[:5],
        'missing_parts': missing[:MAX_PARTS],
        'missing_count': len(missing),
        'badly_changed_parts': changed[:MAX_PARTS],
        'badly_changed_count': len(changed),
        'next_step': next_for(r.get('verdict_code'), issues),
        'max_deviation_pct_part': round(float(((r.get('metrics') or {}).get('2_max_shape_error') or {}).get('pct_part', 0)), 2),
        'report': report_path,
        'fingerprint': (r.get('repro') or {}).get('id') or r.get('id', ''),
        'version': _pkg_version(),
    }


def _reason(out):
    """The reason the measuring run printed (last JSON line with "msg"), or ''."""
    for line in reversed(out.decode('utf-8', 'replace').splitlines()):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get('msg'):
            return str(d['msg'])
    return ''


def main(argv=None):
    ap = argparse.ArgumentParser(prog='omnimetric gate', description=__doc__.split('\n\n')[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('original'); ap.add_argument('converted')
    ap.add_argument('--allow-review', action='store_true', help='also exit 0 on review')
    ap.add_argument('--preset', default='general', choices=['general', 'simulation', 'visual'])
    ap.add_argument('--unit', choices=['mm', 'cm', 'm', 'in'], help='unit of GLB/OBJ/STL/PLY files (default metres)')
    ap.add_argument('--tol-mm', type=float, help='tolerance line in millimetres, shown in the report')
    ap.add_argument('--out', help='report folder (default: a new temporary folder)')
    ap.add_argument('--json-out', help='also write the verdict JSON to this file')
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0

    def error(msg):
        _emit({'verdict': 'error', 'message': msg, 'original': a.original, 'converted': a.converted}, a.json_out)
        return 2

    for p in (a.original, a.converted):
        if not os.path.exists(p):
            return error('File not found: %s' % p)
    out = a.out or tempfile.mkdtemp(prefix='om_gate_')
    cmd = [sys.executable, '-m', 'omnimetric.cli', a.original, a.converted, '--brief', '--norender', '--out', out,
           '--preset', a.preset]
    if a.unit:
        cmd += ['--unit', a.unit]
    if a.tol_mm is not None:
        cmd += ['--tol-mm', str(a.tol_mm)]
    p = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    report_path = os.path.join(out, 'report.json')
    try:
        with open(report_path, encoding='utf-8') as fh:
            r = json.load(fh)
    except (OSError, ValueError):
        why = _reason(p.stdout)
        if why:
            return error('OmniMetric could not measure this pair: ' + why)
        return error('OmniMetric could not measure this pair (no report). Check that both files open, '
                     'then run omnimetric on them to see the message.')
    v = verdict_from_report(r, report_path)
    if v is None:
        return error('The report has no score or verdict, so this pair was not measured.')
    _emit(v, a.json_out)
    return 0 if v['verdict'] == 'pass' or (a.allow_review and v['verdict'] == 'review') else 1


if __name__ == '__main__':
    sys.exit(main())
