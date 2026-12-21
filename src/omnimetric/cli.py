"""사용: omnimetric <원본> <결과> [--preset general|simulation|visual] [--out 폴더] [--lang ko,en,ja] [--brief]
종료 코드(2.9.7): 0 = 정상(판정은 report.json·출력 JSON의 verdict) · 2 = 측정 불가/오류 — 어떤 예외든 --out 폴더에 error.json을 남김(호출하는 쪽이 실패를 알 수 있게).
정상으로 끝나면 같은 --out 폴더의 옛 error.json은 지움."""
import sys, os, json, argparse, traceback, datetime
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


def _pc(x, d):                                                                              
    return '>10000' if x is not None and x >= 1e4 else f'{x:.{d}f}'


def brief(r):
    m = r['metrics']; f = lambda x: '—' if x is None else f'{x:.1f}'
    sv = m['6_shape_visual']; tv = m['7_texture_visual']
    return (f"점수 {r['fidelity']:.2f} [{r['verdict']}{judge_tag(r, 'ko')}] | 평균 {_pc(m['1_mean_shape_error']['pct_part'], 4)}% 최대 {_pc(m['2_max_shape_error']['pct_part'], 2)}%(부품 대비) "
            f"| SMR {f(m['3_points_within_tol']['score'])} F1 {f(m['4_f1']['score'])} 법선 {f(m['5_normal']['score'])}"
            f"(구멍 {m['5_normal']['pnwe_pct']:.2f}% 모서리 {f(m['5_normal']['edge_preservation'])}) "
            f"| 형상시각 {f(sv['score'] if sv else None)} 텍스처 {f(tv['score'] if tv else None)} | 관문 {[x['code'] for x in r['flags']]} | {r['run']['sec']}초"
            + _unit_line(r, 'ko'))


def judge_tag(r, lg):
    """0.2 (B): verdict decided by the user's tolerance (--judge-by-tol)."""
    j = r.get('judge') or {}
    if not j: return ''
    if j.get('applied'): return ' (허용 오차 기준)' if lg == 'ko' else ' (by your tolerance)'
    return (' (허용 오차 기준 적용 안 됨)' if lg == 'ko' else ' (tolerance rule not applied)')


def brief_en(r):
    m = r['metrics']; f = lambda x: '-' if x is None else f'{x:.1f}'
    sv = m['6_shape_visual']; tv = m['7_texture_visual']
    vc = {'합격': 'pass', '검토': 'review', '불합격': 'fail'}.get(r['verdict'], r['verdict']) + judge_tag(r, 'en')
    return (f"score {r['fidelity']:.2f} [{vc}] | mean {_pc(m['1_mean_shape_error']['pct_part'], 4)}% max {_pc(m['2_max_shape_error']['pct_part'], 2)}% (of part size) "
            f"| SMR {f(m['3_points_within_tol']['score'])} F1 {f(m['4_f1']['score'])} normal {f(m['5_normal']['score'])} "
            f"| shape view {f(sv['score'] if sv else None)} texture {f(tv['score'] if tv else None)} | flags {[x['code'] for x in r['flags']]} | id {r['repro']['id']} | {r['run']['sec']} s"
            + _parts_en(r)
            + ("\nunit: the sizes look like millimetres read as metres - run again with --unit mm" if any(x.get('code') == 'UNIT_SUSPECT' for x in r['flags']) else '')
            + _unit_line(r, 'en'))


def _unit_line(r, lg):
    """0.1.1: --unit 으로 고른 단위로 읽은 크기가 말이 안 되면 한 줄(판정·점수 그대로)."""
    from omnimetric import report
    uc = report.unit_check(r)
    if not uc or not uc['suspect']: return ''
    s = report._len_txt(uc['size_m'])
    if lg == 'ko':
        return f"\n단위 확인: --unit {uc['unit']}(으)로 읽으면 원본 대각선이 약 {s} — {'너무 큼' if uc['suggest'] == 'mm' else '너무 작음'}. {uc['suggest']}로 만든 모델이면 --unit {uc['suggest']} 로 다시 실행"
    return (f"\nunit: read as {uc['unit']}, the original is about {s} corner to corner - looks too {'large' if uc['suggest'] == 'mm' else 'small'}."
            f" If it was made in {uc['suggest']}, run again with --unit {uc['suggest']}")


SHOW = 8   # 0.1.1: places listed (was 3)


def _parts_en(r):
    # 0.1.1 (field test 12/16): pieces of one part at one place counted once; same names numbered; all places up to SHOW
    from omnimetric import pieces
    g = {}
    for c in pieces.group((r.get('collapsed_parts') or {}).values()):   # 0.1.3: STEP pieces of one part shown once
        k = (str(c['part']), c.get('kind'), _where_en(c))
        if k not in g or (c.get('part_size') or 0) > (g[k].get('part_size') or 0): g[k] = c
    cs = sorted(g.values(), key=lambda c: c.get('kind') not in ('사라짐', 'missing'))
    names = [str(c['part']) for c in cs]; seen = {}; lines = []
    if len(cs) > 1: lines.append(f"\n{len(cs)} places found")
    for c in cs[:SHOW]:
        nm = str(c['part']); seen[nm] = seen.get(nm, 0) + 1; tag = f" #{seen[nm]}" if names.count(nm) > 1 else ''
        lines.append(f"\n{'missing part' if c.get('kind') in ('사라짐', 'missing') else 'part shape badly changed (part still there)'}: {pieces.label(c)}{tag} ({_where_en(c)})")
    return ''.join(lines) + (f"\n... and {len(cs) - SHOW} more in the report's part table" if len(cs) > SHOW else '') + _order_en(r)


def _order_en(r):
    """0.1.1: the result has more parts than the original and nothing is missing - maybe the two files were swapped."""
    p = (r.get('structure') or {}).get('parts') or [None, None]
    miss = any(c.get('kind') in ('사라짐', 'missing') for c in (r.get('collapsed_parts') or {}).values())
    extra = any(f.get('code') == 'EXTRA' for f in r.get('flags') or [])
    if isinstance(p[0], int) and isinstance(p[1], int) and p[1] > p[0] and not miss and extra:
        return f"\norder: the result has more parts than the original ({p[0]} -> {p[1]}) - are the files swapped? Give the complete original first"
    return ''


def _where_en(c):
    b = c.get('box'); t3 = lambda x: 0 if x < 0.34 else (2 if x > 0.66 else 1)
    ws = [w for w in (('lower', '', 'upper')[t3(b[1])], ('left', '', 'right')[t3(b[0])], ('back', '', 'front')[t3(b[2])]) if w] if b else []
    return ((' '.join(ws) + ' part of the model') if ws else 'middle of the model') + (f", near {c['near']}" if c.get('near') else '')


ERR_EN = [  # 공개판 화면 출력용 오류 문장 영어표(엔진 오류 25개). 원문은 error.json 'msg'에 그대로 두고 'msg_en'을 더함.
 (r'^파일 없음: (.*)$', r'File not found: \1'),
 (r'^빈 파일\(0바이트\)$', 'Empty file (0 bytes)'),
 (r'^유효한 면이 없음$', 'No valid faces (every triangle has zero area - if the model is extremely small, check its unit or use --unit)'),
 (r'^IFC에 형상이 없음$', 'The IFC file has no geometry'),
 (r'^면\(삼각형\)이 없는 파일 — 점군·선만 있음$', 'No faces (triangles) in the file - points or lines only'),
 (r'^쓸 수 있는 면이 없음\(정점이 모두 깨짐\)$', 'No usable faces (all vertices are broken)'),
 (r'^glTF 머리말 없음$', 'Missing glTF header'),
 (r'^GLB 파일이 깨졌거나 잘림 — 다시 내보내 주세요\((.*)\)$', r'The GLB file is broken or truncated - please export it again (\1)'),
 (r'^GLB 파일이 아님 — 내용은 (.*) 파일로 보임\(확장자를 (.*)로 바꿔 넣어 주세요\)$', r'Not a GLB file - the content looks like \1. Rename it to \2 and try again'),
 (r'^압축 GLB\((.*)\)를 풀지 못함 — 압축을 푼 GLB로 넣어 주세요$', r'Cannot decode compressed GLB (\1) - install the decoder once (README, "Compressed GLB") or use an uncompressed GLB'),
 (r'^정규화 양자화 GLB\(KHR_mesh_quantization\)를 풀지 못함 — 양자화를 푼 GLB로 넣어 주세요$', 'Cannot decode quantized GLB (KHR_mesh_quantization) - install the decoder once (README, "Compressed GLB") or use a dequantized GLB'),
 (r'^ 파일을 읽지 못함 — 깨졌거나 형식이 맞지 않음\((.*)\)$', r'Cannot read the input - it is a folder or has no file extension (\1)'),
 (r'^(\w+) 파일을 읽지 못함 — 깨졌거나 형식이 맞지 않음\((.*)\)$', r'Cannot read the \1 file - broken or wrong format (\2)'),
 (r'^CAD\(STEP·IGES\)를 읽는 변환기가 없음\(GLB로 바꿔 넣어 주세요\)$', 'No converter for CAD (STEP/IGES) is installed - please convert to GLB first'),
 (r'^CAD 변환 실패$', 'CAD conversion failed'),
 (r'^CAD 읽기 실패$', 'Cannot read the CAD file'),
 (r'^FBX는 FBX SDK.*$', 'FBX needs the Autodesk FBX SDK (Python fbx module) or a converter (FBX2glTF or Blender) - please convert to GLB first'),
 (r'^FBX 변환 실패$', 'FBX conversion failed'),
 (r'^FBX 파일을 읽지 못함 — 깨졌거나 형식이 맞지 않음\((.*)\)$', r'Cannot read the FBX file - broken or wrong format (\1)'),
 (r'^FBX 파일을 읽지 못함\(가져오기 실패\)$', 'Cannot read the FBX file (import failed)'),
 (r'^FBX SDK\(fbx 모듈\)가 없음$', 'The FBX SDK (fbx module) is not installed'),
 (r'^GLB 가 아님: (.*)$', r'Not a GLB file: \1'),
 (r'^PM 편집기 관절 JSON\(pm-joints\)이 아님$', 'Not a PM editor joint JSON (pm-joints)'),
 (r'^계산 중 입력 메시가 바뀜\(내부 오류\) — 다시 실행해 주세요$', 'The input mesh changed during the calculation (internal error) - please run again'),
 (r'^pm_constants\.json 없음.*$', 'pm_constants.json not found - set PM_CONSTANTS or reinstall the package'),
 (r'^--lang 은 ko,en,ja 중에서: (.*)$', r'--lang must be ko, en or ja: \1'),
 (r'^인자 오류\(종료 코드 (\d+)\)$', r'Argument error (exit code \1)'),
]


def msg_en(m):
    import re
    for pat, rep in ERR_EN:
        if re.match(pat, m): return re.sub(pat, rep, m)
    return m


def en_view(r):
    # 명령줄에 찍는 결과(영어 보기): 판정·수준은 엔진 영어 코드, 알림 문장은 리포트와 같은 영어 문장. 결과 파일은 그대로.
    from omnimetric import report
    v = {k: x for k, x in r.items() if not k.startswith('_')}
    v['verdict'] = r.get('verdict_code', r.get('verdict'))
    flags = [dict(f, level=f.get('level_code', f.get('level')), msg=report.flag_text(f, 'en', r.get('info'))) for f in r.get('flags', [])]
    from omnimetric.notes_en import view_en
    v = view_en({k: x for k, x in v.items() if k != 'flags'}); v['flags'] = flags
    if isinstance(v.get('info'), dict) and v['info'].get('verdict') in ('합격', '검토', '불합격'): v['info']['verdict'] = {'합격': 'pass', '검토': 'review', '불합격': 'fail'}[v['info']['verdict']]
    if (r.get('judge') or {}).get('applied'): v['verdict_basis'] = 'tolerance'   # 0.2: Pass (by your tolerance)
    if isinstance(r.get('judge'), dict): v['judge'] = dict(r['judge'], verdict_by_score={'합격': 'pass', '검토': 'review', '불합격': 'fail'}.get(r['judge'].get('verdict_by_score'), r['judge'].get('verdict_by_score')))
    uc = report.unit_check(r)   # 0.1.1: printed view only (report.json unchanged)
    if uc: v['unit_check'] = dict(uc, message=(report.unit_check_text(uc, 'en') or (None, None))[1])
    return v


HELP_EN = dict(
 orig='original model (GLB, glTF, OBJ, STL, PLY, IFC, USD; STEP/IGES/FBX need an extra converter)',
 opt='result model to check against the original',
 preset='general | simulation | visual (default general)', out='folder for report.json, report_en.html and images',
 brief='print a one-line summary', unit='file unit (GLB, OBJ, STL and PLY carry no unit; default follows glTF: meters)',
 norender='skip the 3D view images (faster)', align='align the result to the original before measuring',
 tol_mm='your tolerance in mm: shown in the report (exceeding it adds a warning); with --judge-by-tol it also decides the verdict', total_kg='total mass in kg (physics checks)',
 work="report cover 'work' line, e.g. 'my optimizer v2' (empty for a plain check)",
 sample_id="sample report id shown on the cover, e.g. SAMPLE-0001", setting_ratio='reduction setting %% used to make the result (shown in the summary)',
 lang='report languages, comma separated: en, ko, ja (default en)')

READ_FAIL = (r'^GLB 파일이 깨졌거나 잘림', r'^\w+ 파일을 읽지 못함 — 깨졌거나 형식이 맞지 않음', r'^glTF 머리말 없음')
READ_FAIL_T = dict(ko='이 파일을 끝까지 읽지 못했습니다 — 파일이 잘렸거나 손상되었을 수 있습니다: {f}. 원래 프로그램에서 다시 내보내 주세요.',
                   en='This file could not be read to the end — it may be truncated or damaged: {f}. Please export it again from the original program.')


def _read_fail(e):
    """0.1.1: 입력 파일을 읽다가 난 오류(잘림·손상)면 그 파일 이름, 아니면 None.
    이미 쉬운 말이 있는 오류(파일 없음·빈 파일·확장자 바꾸기·압축 GLB 등)는 그대로 둔다."""
    import re
    if isinstance(e, (MemoryError, OSError, KeyboardInterrupt, ImportError)): return None   # not a damaged file: memory, permissions, disk, missing module(0.2.3)
    m = str(e); known = any(re.match(p, m) for p, _ in ERR_EN)
    if known and not any(re.match(p, m) for p in READ_FAIL): return None
    path = None; tb = e.__traceback__
    while tb is not None:
        if os.path.basename(tb.tb_frame.f_code.co_filename) == 'load.py' and isinstance(tb.tb_frame.f_locals.get('path'), str): path = tb.tb_frame.f_locals['path']
        tb = tb.tb_next
    if path is None: return None
    return os.path.basename(path)


def _error(a, stage, e, out_hint=None):
    """실패를 알리는 작은 파일: error.json(엔진 버전·단계·예외 종류·메시지·입력 파일 이름·시각·마지막 줄 추적)."""
    err = dict(verdict='측정 불가', verdict_code='cannot_measure', error=type(e).__name__, msg=str(e)[:500], msg_en=msg_en(str(e)[:500]), stage=stage, tool=f'PM OmniMetric {core.VERSION}',
               orig=os.path.basename(a.orig) if a is not None else None, opt=os.path.basename(a.opt) if a is not None else None,
               time=datetime.datetime.now().isoformat(timespec='seconds'), trace=traceback.format_exc().strip().splitlines()[-6:])
    rf = _read_fail(e) if stage == 'evaluate' else None
    if isinstance(e, ImportError) and (getattr(e, 'name', '') or '').split('.')[0] == 'pxr':   # 0.2.3: USD 지원을 안 깐 경우 — '파일 손상'이 아님
        err.update(reason='missing_usd_support',
                   msg_ko='USD 파일을 읽으려면 USD 지원을 함께 설치해야 합니다: pip install "pm-omnimetric[usd]"',
                   msg_en='Reading USD files needs the optional USD support: pip install "pm-omnimetric[usd]"')
    if rf:   # 0.1.1: plain words instead of the parser's error; the original message stays in 'msg' and 'detail'
        err.update(reason='file_unreadable', file=rf, detail=err['msg_en'], msg_ko=READ_FAIL_T['ko'].format(f=rf), msg_en=READ_FAIL_T['en'].format(f=rf))
    out = a.out if a is not None else out_hint
    if out:
        try:
            os.makedirs(out, exist_ok=True)
            json.dump(err, open(os.path.join(out, 'error.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception: pass
    ko = a is not None and str(getattr(a, 'lang', '')).strip().lower().startswith('ko')
    print(json.dumps(dict(error=err['error'], msg=err['msg_ko'] if ko and err.get('msg_ko') else err['msg_en'], verdict=err['verdict_code'], stage=err['stage'],
                          **({'reason': err['reason']} if err.get('reason') else {})), ensure_ascii=False))
    return 2


def main(argv=None):
    if (sys.argv[1:] if argv is None else list(argv))[:1] == ['mcp-config']:   # 0.1.2: print a ready-to-paste MCP setting
        from omnimetric import mcp_config
        return mcp_config.main((sys.argv[1:] if argv is None else list(argv))[1:])
    if '--demo' in (sys.argv[1:] if argv is None else list(argv)):   # 0.1.3: try it with no files
        from omnimetric import demo
        return demo.main((sys.argv[1:] if argv is None else list(argv)))
    if (sys.argv[1:] if argv is None else list(argv))[:1] == ['gate']:   # 0.2.2: exit gate for agents and CI (exit 0 only on pass)
        from omnimetric import gate
        return gate.main((sys.argv[1:] if argv is None else list(argv))[1:])
    if (sys.argv[1:] if argv is None else list(argv))[:1] == ['batch']:   # 0.1.3: check a folder, one-page summary
        from omnimetric import batch
        return batch.main((sys.argv[1:] if argv is None else list(argv))[1:])
    ap = argparse.ArgumentParser(epilog='Try it with no files: omnimetric --demo. Check a whole folder: omnimetric batch ORIGINALS RESULTS. Gate for agents and CI: omnimetric gate ORIGINAL CONVERTED. Use it from an AI tool (MCP): omnimetric mcp-config prints a ready-to-paste setting.'); ap.add_argument('orig'); ap.add_argument('opt')
    ap.add_argument('--preset', default='general'); ap.add_argument('--out'); ap.add_argument('--brief', action='store_true')
    ap.add_argument('--unit', choices=['mm', 'cm', 'm', 'in'], help='file unit for GLB/OBJ/STL/PLY (these formats store no unit; default is the glTF standard, metres). USD/IFC/STEP keep their own unit'); ap.add_argument('--norender', action='store_true'); ap.add_argument('--align', action='store_true'); ap.add_argument('--tol-mm', type=float); ap.add_argument('--total-kg', type=float, help='total mass in kg (scale or datasheet); for USD with physics values, adds the scale-factor line')
    ap.add_argument('--work', default='', help="'Work:' line on the cover, e.g. 'decimated for web viewer' (leave empty for a stand-alone check)"); ap.add_argument('--issue', action='store_true', help='issue a report number OM-YYMM-0001 for delivery')
    ap.add_argument('--sample-id', help="sample report id (e.g. SAMPLE-0001), shown instead of 'draft (no report number)'")
    ap.add_argument('--setting-ratio', type=float, help='reduction setting %% used for the conversion (e.g. 60), shown before the face-count line')
    try:
        from importlib.metadata import version as _pv; _pkg = _pv('pm-omnimetric')
    except Exception:
        _pkg = 'source'
    ap.add_argument('--version', action='version', version=f'pm-omnimetric {_pkg} (engine {core.VERSION})')
    ap.add_argument('--judge-by-tol', action='store_true', help='pass when nothing critical is found and every point is within --tol-mm, even if the score is low (for intended changes). The report then says "Pass (by your tolerance)". Needs --tol-mm')
    ap.add_argument('--fail-on', choices=['fail', 'review'], help='for scripts/CI: exit with code 1 when the verdict is fail (or review-or-worse with "review"); errors still exit with 2')
    ap.add_argument('--lang', default='en', help='report language(s), comma separated: ko -> report.html, en -> report_en.html, ja -> report_ja.html')
    for _x in ap._actions:
        if _x.dest in HELP_EN: _x.help = HELP_EN[_x.dest]
        if _x.dest in ('issue', 'total_kg'): _x.help = argparse.SUPPRESS   # 회사 공식 리포트 번호 발급은 공개판에서 숨김
    a = None; stage = 'args'
    av = list(sys.argv[1:] if argv is None else argv)
    out_hint = next((av[i + 1] for i, x in enumerate(av[:-1]) if x == '--out'), None) or next((x.split('=', 1)[1] for x in av if x.startswith('--out=')), None)
    try:
        a = ap.parse_args(argv)
        langs = [x.strip().lower() for x in a.lang.split(',') if x.strip()]
        bad = [x for x in langs if x not in ('ko', 'en', 'ja')]
        if bad or not langs: raise ValueError(f'--lang 은 ko,en,ja 중에서: {a.lang}')
        if a.judge_by_tol and a.tol_mm is None: raise ValueError('--judge-by-tol needs --tol-mm (your tolerance in mm)')
        stage = 'evaluate'
        r = core.evaluate(a.orig, a.opt, a.preset, render=not a.norender, align=a.align, tol_mm=a.tol_mm, total_kg=a.total_kg, unit=a.unit, judge='tolerance' if a.judge_by_tol else 'score')
        if a.out:
            stage = 'report'
            from omnimetric import report, brand
            report.write(r, a.out, a.work, brand.issue('lightweight' if a.work else 'verify', os.path.basename(a.opt)) if a.issue else 'OM-DRAFT', langs=langs, sample_id=a.sample_id, setting=a.setting_ratio)
            try: os.remove(os.path.join(a.out, 'error.json'))
            except FileNotFoundError: pass
        stage = 'print'
        print((brief if langs[0] == 'ko' else brief_en)(r) if a.brief else json.dumps(({k: v for k, v in r.items() if not k.startswith('_')} if langs[0] == 'ko' else en_view(r)), ensure_ascii=False, indent=1, default=float))
        if a.fail_on and r.get('verdict') in (('불합격',) if a.fail_on == 'fail' else ('불합격', '검토')): return 1
        return 0
    except SystemExit as e:                                           
        if e.code in (0, None): return 0
        return _error(a, stage, RuntimeError(f'인자 오류(종료 코드 {e.code})'), out_hint)
    except BaseException as e:                                                                  
        return _error(a, stage, e, out_hint)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
