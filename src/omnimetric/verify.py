"""Check a PM OmniMetric report.json against its own fingerprint (and, optionally, the two input files).

usage: omnimetric-verify report.json [original_file optimized_file]

Exit code 0 = every check passed, 1 = a check failed, 2 = could not read.
A pass means the numbers in report.json were not changed after OmniMetric wrote them,
and (when files are given) that they are the same two files that were measured."""
import sys, json, hashlib

for _st in (sys.stdout, sys.stderr):
    try: _st.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass


def _h(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:8]


def _file_sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()[:12]   # same as the measuring side


def check(report, orig=None, opt=None):
    rp = report.get('repro') or {}
    rows = []
    pub = {k: v for k, v in report.items() if not k.startswith('_') and k not in ('run', 'repro')}
    ins = pub.get('inputs')
    if isinstance(ins, dict):   # file paths are not part of the fingerprint (same files, any folder = same ID)
        pub_np = dict(pub, inputs={k: ({kk: vv for kk, vv in v.items() if kk != 'path'}
                                       if k in ('original', 'optimized') and isinstance(v, dict) else v)
                                   for k, v in ins.items()})
    else:
        pub_np = pub
    r_fp = _h(json.dumps(pub_np, sort_keys=True, ensure_ascii=False, default=float))
    name = 'result numbers'
    if r_fp != rp.get('result_fp'):
        old = _h(json.dumps(pub, sort_keys=True, ensure_ascii=False, default=float))
        if old == rp.get('result_fp'):   # reports made before engine 2.9.9-rd19 included the file paths
            r_fp, name = old, 'result numbers (older report format)'
    rows.append((name, r_fp == rp.get('result_fp'), rp.get('result_fp'), r_fp))
    s_fp = _h(json.dumps(rp.get('settings'), sort_keys=True, ensure_ascii=False, default=float))
    rows.append(('settings', s_fp == rp.get('settings_fp'), rp.get('settings_fp'), s_fp))
    if orig and opt:
        i_fp = _h(f'{_file_sha1(orig)}|{_file_sha1(opt)}')
        rows.append(('input files', i_fp == rp.get('input_fp'), rp.get('input_fp'), i_fp))
    want = f"OMF-{rp.get('input_fp')}-{rp.get('settings_fp')}-{rp.get('result_fp')}"
    rows.append(('report id', want == rp.get('id'), rp.get('id'), want))
    return rows


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if len(a) not in (1, 3):
        print(__doc__); return 2
    try:
        report = json.load(open(a[0], encoding='utf-8'))
        rows = check(report, *(a[1:] if len(a) == 3 else []))
    except Exception as e:
        print(f'could not read: {type(e).__name__}: {e}'); return 2
    for name, ok, stored, again in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {name:15s} stored {stored}  recomputed {again}")
    ok = all(r[1] for r in rows)
    print('ALL PASS' if ok else 'FAILED — this report.json does not match its fingerprint')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
