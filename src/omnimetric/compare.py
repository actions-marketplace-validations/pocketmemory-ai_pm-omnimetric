"""여러 결과를 한 번에 비교(도구·설정 순위표). 사용:
  python -I -m omnimetric.compare <원본> <결과1> <결과2> ... [--names A,B,C] [--preset general] [--align] [--out 폴더]
→ 폴더에 compare.csv(숫자) + compare.html(순위표). 같은 원본·같은 엔진이라 공정 비교."""
import sys, os, csv, argparse, time, html
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from omnimetric import core
except ImportError as _e:   # 12/8: Linux without libEGL/libGL - Open3D cannot load
    if 'libEGL' in str(_e) or 'libGL' in str(_e):
        sys.stderr.write('Open3D needs the system graphics libraries on Linux (no screen or GPU needed).' + chr(10) + '  Debian/Ubuntu: sudo apt-get install -y libegl1 libgl1 libgomp1' + chr(10) + '  (' + str(_e) + ')' + chr(10)); sys.exit(2)
    raise
import warnings; warnings.filterwarnings('ignore', category=RuntimeWarning)   # 12/8: 계산 경고가 결과 줄에 섞이지 않게(결과 그대로)
for _st in (sys.stdout, sys.stderr):
    try: _st.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass


VC = {'합격': 'pass', '검토': 'review', '불합격': 'fail'}
VW = {'en': {'합격': 'Pass', '검토': 'Review', '불합격': 'Fail'}, 'ko': {'합격': '합격', '검토': '검토', '불합격': '불합격'}}


def fmt_dev(x):
    return 'below 0.05% of size' if x['max_dev'] is None else f"{x['max_dev']} {x['max_dev_unit']}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('orig'); ap.add_argument('results', nargs='+')
    ap.add_argument('--names'); ap.add_argument('--preset', default='general'); ap.add_argument('--align', action='store_true'); ap.add_argument('--out', default='compare_out'); ap.add_argument('--no-info', action='store_true', help='turn off the information/structure check (for PLY/STL files without names)')
    ap.add_argument('--unit', choices=['mm', 'cm', 'm', 'in'], help='file unit for GLB/OBJ/STL/PLY (default: metres, the glTF standard)')
    ap.add_argument('--lang', default='en', choices=['en', 'ko'], help='language of verdict words in the table (default en)')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    names = a.names.split(',') if a.names else [os.path.basename(p) for p in a.results]
    rows = []
    for nm, p in zip(names, a.results):
        t = time.time(); r = core.evaluate(a.orig, p, preset=a.preset, align=a.align, info=not a.no_info, unit=a.unit)
        um = r.get('unit_m'); hs = r.get('hotspots') or []; ms = r.get('mass') or {}; inf = r.get('info') or {}
        rows.append(dict(name=nm, file=os.path.basename(p), faces=r['inputs']['optimized']['tris'], shape_score=round(r['fidelity'], 2), verdict=r['verdict'],
                         info_score=None if inf.get('score') is None else round(inf['score'], 1),
                         max_dev=None if not hs else (round(hs[0]['mm'], 3) if hs[0]['mm'] is not None else round(hs[0]['pct_diag'], 3)),
                         max_dev_unit='mm' if um else '% of size',
                         volume_change_pct=None if not ms else round(ms['volume_change_pct'], 3), inertia_change_pct=None if not ms else round(ms['inertia_change_pct'], 3),
                         flags=' '.join(f['code'] for f in r['flags'] if f['level'] != '정보' or f['code'] == 'UNIT_SUSPECT'), sec=round(time.time() - t, 1)))
        print(nm, rows[-1]['shape_score'], VW[a.lang][rows[-1]['verdict']], ('UNIT_SUSPECT: numbers look like millimetres, try --unit mm' if 'UNIT_SUSPECT' in rows[-1]['flags'] else ''), flush=True)
    rows.sort(key=lambda x: (x['verdict'] != '합격', x['verdict'] == '불합격', -x['shape_score']))
    for x in rows: x['verdict_code'] = VC[x['verdict']]; x['verdict'] = VW[a.lang][x['verdict']]
    with open(os.path.join(a.out, 'compare.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    th = ''.join(f'<th>{h}</th>' for h in ('#', 'Name', 'Faces', 'Shape', 'Verdict', 'Info', 'Max deviation', 'Volume Δ%', 'Inertia Δ%', 'Flags'))
    tr = ''.join(f"<tr><td>{i + 1}</td><td>{html.escape(x['name'])}</td><td>{x['faces']:,}</td><td>{x['shape_score']}</td><td class='v{ {'pass': 'p', 'review': 'w', 'fail': 'f'}[x['verdict_code']]}'>{x['verdict']}</td>"
                 f"<td>{'' if x['info_score'] is None else x['info_score']}</td><td>{fmt_dev(x)}</td>"
                 f"<td>{'' if x['volume_change_pct'] is None else x['volume_change_pct']}</td><td>{'' if x['inertia_change_pct'] is None else x['inertia_change_pct']}</td><td>{html.escape(x['flags'])}</td></tr>" for i, x in enumerate(rows))
    page = f"""<!doctype html><meta charset="utf-8"><title>OmniMetric compare</title>
<style>body{{font:14px Inter,'Malgun Gothic',sans-serif;background:#0b0f1e;color:#e6ebf5;padding:24px}}table{{border-collapse:collapse;width:100%}}th,td{{padding:8px 10px;border-bottom:1px solid #263049;text-align:left}}th{{color:#8fa0bf}}.vp{{color:#3ddc97}}.vw{{color:#ffb020}}.vf{{color:#ff5a6e}}</style>
<h2>PM OmniMetric {core.VERSION} — {html.escape(os.path.basename(a.orig))}</h2><p>Same original, same engine, preset: {html.escape(a.preset)}</p><table><tr>{th}</tr>{tr}</table>"""
    open(os.path.join(a.out, 'compare.html'), 'w', encoding='utf-8').write(page); print('→', os.path.abspath(a.out))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
