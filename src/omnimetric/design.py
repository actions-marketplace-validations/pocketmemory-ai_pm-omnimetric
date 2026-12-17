"""숫자·판정·표 행은 그대로(엔진 값은 건드리지 않음). 바꾸는 것: CSS 덧씌우기, 감싸기·순서(판정 카드·교차 확인·thead), 문구 바꾸기 표, 인터랙티브(JS 꺼져도 같은 내용).
원본: 홍보 build_v1.py(정규식 기준) — 지금 엔진 출력(brand.cover 의 om-meas 도장 등)에 맞춰 옮김. 문구 표: assets/design_v2/report_text_v2.json
(홍보 replace_*.json 6개를 합친 것 — 숫자가 든 사례 문장은 숫자 자리를 그대로 옮기는 정규식, 바뀌는 건 천 단위 쉼표뿐)."""
import os, re, json

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'design_v2')
_C = {}


def _read(name):
    if name not in _C: _C[name] = open(os.path.join(HERE, name), encoding='utf-8').read()
    return _C[name]


def _table():
    if 'tbl' not in _C: _C['tbl'] = json.load(open(os.path.join(HERE, 'report_text_v2.json'), encoding='utf-8'))
    return _C['tbl']


def _apply_rows(t, rows):
    for row in rows:
        if 're' in row:
            pieces, comma = row['new'], row['comma']
            def rep(m, pieces=pieces, comma=comma):
                out = pieces[0]
                for i, g in enumerate(m.groups()):
                    if comma[i] and ',' not in g and re.fullmatch(r'-?\d+', g): g = f'{int(g):,}'                         
                    out += g + pieces[i + 1]
                return out
            t = re.sub(row['re'], rep, t)
        else:
            cur, new = row['cur'], row['new']
            if cur not in t and cur.replace('"', '&quot;') in t: cur, new = cur.replace('"', '&quot;'), new.replace('"', '&quot;')
            t = t.replace(cur, new)
    return t


L = {                               
    'ko': dict(no='리포트 번호', date='날짜', eng='엔진', ver='버전', pkg='패키지 {v}', engv='엔진 {v}', score='종합 점수', orig='원본', res='결과', legend=('작음', '기준 근처', '붕괴'), reason='판정 이유'),
    'en': dict(no='Report no.', date='Date', eng='Engine', ver='Version', pkg='Package {v}', engv='Engine {v}', score='Overall score', orig='Original', res='Result', legend=('Small', 'Near limit', 'Collapse'), reason='Reasons'),
    'ja': dict(no='レポート番号', date='日付', eng='エンジン', ver='バージョン', pkg='パッケージ {v}', engv='エンジン {v}', score='総合スコア', orig='元モデル', res='結果', legend=('小', '基準付近', '崩れ'), reason='判定の理由'),
}
L2 = {'ko': dict(max='실측 최대 차이', where='어디가 다른가', hint='빨강에 가까울수록 원본과 차이가 큼 · 누르면 크게', mean='평균',
                 cross='교차 확인', internal='독립 재측정 — 같은 엔진, 다른 계산 방법', ext='외부 검사기', ext_none='이 리포트에는 외부 검사기 결과가 첨부되지 않았습니다.'),
      'en': dict(max='Max measured deviation', where='Where it differs', hint='Closer to red = larger difference from the original · click to enlarge', mean='mean',
                 cross='Cross-check', internal='Independent re-measurement — same engine, separate method', ext='External checker', ext_none='No external checker result is attached to this report.'),
      'ja': dict(max='実測最大差', where='差の位置', hint='赤に近いほど元モデルとの差が大きい・クリックで拡大', mean='平均',
                 cross='クロスチェック', internal='独立再測定 — 同一エンジン・別の計算方法', ext='外部検査ツール', ext_none='本レポートには外部検査ツールの結果は添付されていません。')}
BA = {'ko': ('원본 · 결과', '왼쪽 원본 · 오른쪽 결과(같은 방향) · 누르면 크게'), 'en': ('Original vs result', 'Left: original · right: result (same view) · click to enlarge'),
      'ja': ('元モデルと結果', '左：元モデル・右：結果（同じ向き）・クリックで拡大')}                               
SCOPE = {'ko': '측정 범위: 이 리포트에 적힌 항목', 'en': 'Scope: items listed in this report', 'ja': '測定範囲：本レポート記載の項目'}
REL = {'ko': '부품 크기 대비 {}', 'en': '{} of part size', 'ja': '部品寸法比 {}'}

MOBILE = ("@media screen and (max-width:640px){.om-cover{padding:12px 16px 6px}main{padding:12px 16px}.om-top{flex-direction:column;gap:8px}.om-meta{text-align:left}"
          ".hero-grid{display:block!important}.hero-map{max-width:100%;margin:12px 0 0}.hero-map img{width:100%;max-width:100%;height:auto}"
          ".grid.kpi{grid-template-columns:repeat(2,minmax(0,1fr))!important}section{padding:12px;overflow-x:auto}table.ind,table.mt{font-size:11px}}")
COLS = "<colgroup><col class=c-id><col class=c-item><col class=c-val><col class=c-ref><col class=c-dev><col class=c-tol><col class=c-j></colgroup>"


GITHUB_URL = 'https://github.com/pocketmemory-ai/pm-omnimetric'
CONTACT_URL = 'https://www.pmautotwin.com'


def _pkg_version():
    try:
        from importlib.metadata import version
        return version('pm-omnimetric')
    except Exception:
        return ''


def apply(t, lang):
    lb, l2, T = L[lang], L2[lang], _table()

    t = _apply_rows(t, T['pre'].get(lang, []))

    t = t.replace('</style>', '\n/* ===== 디자인 v2 (홍보 시안 2026-11-26) ===== */\n' + _read('om-design.css') + '\n' + _read('om-interactive.css') + '\n' + MOBILE + '\n' + _read('om-lang.css') + '\n</style>', 1)

    t = re.sub(r"</svg>\s*\nPM ", "</svg>\n<span class=pm>PM</span> ", t, count=1)

    def meta(m):
        head = re.split(r"<div class='om-chk", m.group(1))[0]
        lines = [x for x in re.split(r'<br>', head) if x.strip()]
        no = re.sub(r'</?b>', '', lines[0]) if lines else ''
        eng = re.sub(r'^\S+\s', '', lines[1], count=1) if len(lines) > 1 else ''
        date = lines[2] if len(lines) > 2 else ''
        m8 = re.search(r'\d+\.\d+(?:\.\d+)?', eng); pv = _pkg_version()
        if m8: eng = (lb['pkg'].format(v=pv) + ' · ' if pv else '') + lb['engv'].format(v=m8.group(0))   # 0.2.0: package and engine numbers told apart
        no_html = f"<span class='om-j om-j--ref'>{no}</span>" if ('(' in no or '（' in no) else f"<span class=om-id>{no}</span>"
        return (f"<div class='om-meta'><dl><dt>{lb['no']}</dt><dd>{no_html}</dd><dt>{lb['date']}</dt><dd>{date}</dd>"
                f"<dt>{lb['ver']}</dt><dd class=om-id>{eng}</dd></dl></div>")
    t = re.sub(r"<div class='om-meta'>((?:(?!</div>|<div).)*(?:<div class='om-chk[^']*'>.*?</div>)?)</div>", meta, t, count=1, flags=re.S)


    concl = re.search(r'(<h3 id=problem-scenes>.*?</h3>)<p><b>(.*?)</b></p>', t, re.S)
    grid = re.search(r'<section><h3>[^<]*<span style="color:var\(--om-(?:pass|warn|fail)\)">.*?</h3>\s*<p class=s>(.*?)</p>\s*<div class=grid>(.*?)</div>\s*(?:<p class=s>(.*?)</p>\s*)?</section>', t, re.S)
    reason = re.search(r'<section><h3>([^<]*)</h3>(<ul>.*?</ul>.*?)</section>', t, re.S)
    score = re.search(r'<p class=s>([^<]*?)(\d+\.\d+) / 100 ?([^<]*)</p><table class=ind>', t, re.S)
    if grid and reason and score:
        rule, cells, note = grid.group(1), grid.group(2), grid.group(3)
        ul = re.match(r'<ul>(.*?)</ul>(.*)', reason.group(2), re.S)
        empty = bool(ul) and re.fullmatch(r'\s*<li>[^<]{1,6}</li>\s*', ul.group(1)) is not None and not ul.group(2).strip()
        reason_html = f"<p class='hero-reason s'>{reason.group(1)}: {re.sub(r'</?li>', '', ul.group(1)).strip()}</p>" if empty else ''
        reason_sec = '' if empty else f"<section class=reasons><h3>{reason.group(1)}</h3>{reason.group(2)}</section>"
        score_html = (f"<div class=hero-score><span class=lab>{lb['score']}</span><b data-om-count>{score.group(2)}</b><span class=of>/ 100</span>"
                      f"<span class=s>{score.group(3).strip()}</span></div>")
        concl_html = f"<p class=hero-concl>{concl.group(2)}</p>" if concl else ''
        note_html = f"<br>{note}" if note else ''
        t = t.replace(score.group(0), '<table class=ind>', 1)
        if concl: t = t.replace(concl.group(0), concl.group(1), 1)
        t = t.replace(grid.group(0), '', 1).replace(reason.group(0), '', 1)
        t = re.sub(r"(<section class=p1>)<h3>([^<]*)</h3>(<div id=verdict-line class='vline (v-\w+)'>.*?</div>)",
                   lambda m: (f"<section class='p1 hero'><h3>{m.group(2)}</h3><div class=hero-top>{m.group(3)}{score_html}</div>"
                              f"{concl_html}{reason_html}<div class='grid kpi'>{cells}</div>"
                              f"<p class='s hero-note'>{rule}{note_html}</p></section>{reason_sec}<section class=p1b>"), t, count=1, flags=re.S)


    g1 = re.search(r"<td class=om-id>G1</td><td>.*?</td><td class=num>([\d.,]+ ?mm)", t, re.S)
    heat = re.search(r'<section><h3>[^<]*</h3><img src="(data:[^"]+)" style="max-width:100%">', t, re.S)
    if g1 and 'class=hero-top' in t:
        pct = re.search(r'hero-concl>[^<]*?([\d.]+%)', t)
        sub_line = REL[lang].format(pct.group(1)) if pct else ''                                                                
        q = ''
        cm = re.search(r'<p class=hero-concl>(.*?)</p>', t, re.S)
        if cm:
            q = re.split(r'\s+—\s+|\. (?=Largest)', cm.group(1))[0].rstrip('.')
            t = t.replace(cm.group(0), '', 1)
        big = f"<div class=hero-max><span class=lab>{l2['max']}</span><b>{g1.group(1)}</b><span class=s>{sub_line}</span></div>"
        t = t.replace('<div class=hero-top>', '<div class=hero-grid><div class=hero-main><div class=hero-top>', 1)
        sc = re.search(r"<div class=hero-score>.*?</div>(?=</div>)", t, re.S)
        sc_html = sc.group(0) if sc else ''
        if sc: t = t.replace(sc_html, '', 1)
        t = re.sub(r"(<div class=hero-top><div id=verdict-line.*?</div>)</div>",
                   lambda m: m.group(1) + (f"<p class=hero-concl>{q}</p>" if q else '') + '</div>' + big, t, count=1, flags=re.S)

        rs = re.search(r"<p class='hero-reason s'>.*?</p>", t, re.S)
        if rs: t = t.replace(rs.group(0), '', 1)
        t = t.replace("<div class='grid kpi'>", f"<div class=hero-sub>{sc_html}{rs.group(0) if rs else ''}</div><div class='grid kpi'>", 1)
        ba = re.search(r'<div class=views><figure><img src="(data:[^"]+)"><figcaption>', t)                                          
        hz = re.search(r'<!--om-hero (data:[^ ]+) (.*?)-->', t, re.S)                                                                   
        if hz:
            t = t.replace(hz.group(0), '', 1)
            fig = (f"<figure class='hero-map hero-ba hero-zoom'><figcaption class=lab>{BA[lang][0]}</figcaption><img src=\"{hz.group(1)}\" data-om-zoom alt=\"{BA[lang][0]}\" style=\"aspect-ratio:auto\">"
                   f"<p class=s><b>{hz.group(2)}</b><br>{BA[lang][1]}</p></figure>")
        elif ba:
            fig = (f"<figure class='hero-map hero-ba'><figcaption class=lab>{BA[lang][0]}</figcaption><img src=\"{ba.group(1)}\" data-om-zoom alt=\"{BA[lang][0]}\">"
                   f"<p class=s>{BA[lang][1]}</p></figure>")
        elif heat:
            fig = (f"<figure class=hero-map><figcaption class=lab>{l2['where']}</figcaption><img src=\"{heat.group(1)}\" data-om-zoom alt=\"\">"
                   f"<div class=legend><i></i><span>{lb['legend'][0]}</span><span>{lb['legend'][1]}</span><span>{lb['legend'][2]}</span></div>"
                   f"<p class=s>{l2['hint']}</p></figure>")
        else:
            fig = ''
        t = re.sub(r"(<div class=hero-sub>)", lambda m: '</div>' + fig + '</div>' + m.group(1), t, count=1)

    t = re.sub(r'<!--om-hero .*?-->', '', t, count=1, flags=re.S)                                                               

    x1 = re.search(r"<tr class=j-\w+><td class=om-id>X1</td>.*?</tr>", t, re.S)
    if x1:
        t = t.replace(x1.group(0), '', 1)
        head = re.search(r"<table class=ind[^>]*><tr>(.*?)</tr>", t, re.S)
        box = (f"<section class=cross><h3>{l2['cross']}</h3><table class='ind xchk'>{COLS}"
               f"<thead><tr>{head.group(1) if head else ''}</tr></thead><tbody>{x1.group(0)}</tbody></table>"
               f"<p class=s><b>X1</b> · {l2['internal']}</p>"
               f"<div class=ext><b>{l2['ext']}</b><span>{l2['ext_none']}</span></div></section>")
        t = re.sub(r"(<p class=s>[^<]*</p>)(<h3 id=problem-scenes>)", lambda m: m.group(1) + '</section>' + box + '<section class=p1c>' + m.group(2), t, count=1)

    passed = "class='vline v-pass'" in t
    stamp = 'Checked by PM OmniMetric' if passed else 'Measured by PM OmniMetric'
    t = t.replace('</dl></div>', f"</dl><div class='om-chk{'' if passed else ' om-chk--measured'}'><b>{stamp}</b><span>{SCOPE[lang]}</span></div></div>", 1)

    t = re.sub(r"<table class=ind><tr>(.*?)</tr>", lambda m: f"<table class=ind>{COLS}<thead><tr>{m.group(1)}</tr></thead><tbody>", t, count=1, flags=re.S)
    t = re.sub(r"(<table class=ind>.*?)</table>", lambda m: m.group(1) + '</tbody></table>', t, count=1, flags=re.S)

    t = re.sub(r"<section><h3>([^<]*)</h3><table><tr>(<th>.*?)</tr>", r"<section class=metrics data-om-collapse><h3>\1</h3><table class=mt><thead><tr>\2</tr></thead><tbody>", t, count=1, flags=re.S)
    t = re.sub(r"(<table class=mt>.*?)</table>", lambda m: m.group(1) + '</tbody></table>', t, count=1, flags=re.S)
    mt = re.search(r"<table class=mt>.*?</table>", t, re.S)
    if mt:
        rows = [x for x in re.findall(r"<tr>.*?</tr>", mt.group(0), re.S) if "<td" in x]
        new = mt.group(0)
        for i, k in {0: 'mean-err', 1: 'max-err', 5: 'visual'}.items():
            if i < len(rows):
                new = new.replace(rows[i], re.sub(r"<td>((?:(?!<td).)*)</td></tr>$", lambda m: f"<td data-om-def={k}>{m.group(1)}</td></tr>", rows[i], flags=re.S), 1)
        t = t.replace(mt.group(0), new.replace('<table class=mt>', '<table class=mt data-om-rows>'), 1)
    for gid, k in (('G1', 'max-err'), ('G2', 'mean-err'), ('V1', 'visual')):
        t = re.sub(rf"(<td class=om-id>{gid}</td><td>)([^<]+)(</td>)", lambda m, k=k: f"{m.group(1)}<span data-om-term={k}>{m.group(2)}</span>{m.group(3)}", t, count=1)
    t = t.replace('<b class=vword>', '<b class=vword data-om-term=rule>', 1)
    t = t.replace("<p class='s hero-note'>", "<p class='s hero-note' data-om-def=rule>", 1)
    t = t.replace('<table class=ind>', '<table class=ind data-om-rows>', 1)
    t = re.sub(r"<tr>(<td[^>]*><b>(?:종합 보존 점수|종합|Overall|総合)[^<]*</b></td>)", r"<tr class=total>\1", t, count=1)

    t = re.sub(r'<section><h3>([^<]*)</h3><img src="(data:[^"]+)" style="max-width:100%">',
               lambda m: (f'<section class=heat><h3>{m.group(1)}</h3><div class=legend><i></i><span>{lb["legend"][0]}</span><span>{lb["legend"][1]}</span><span>{lb["legend"][2]}</span></div>'
                          f'<img src="{m.group(2)}" data-om-zoom alt="">'), t, count=1, flags=re.S)

    t = re.sub(r'<div class=views>.*?</div>', lambda m: re.sub(r'<figure><img src="(data:[^"]+)"><figcaption>', r'<figure data-om-compare><img src="\1" alt=""><figcaption>', m.group(0)), t, count=1, flags=re.S)
    t = re.sub(r'<figure><img src="(data:[^"]+)"><figcaption>', r'<figure class=scene><img src="\1" data-om-zoom alt=""><figcaption>', t)
    t = t.replace('<div class=views>', '<div class=views data-om-compare-group>', 1)

    t = re.sub(r"<section><h3>([^<]*)</h3><table>\n<tr><td>", r"<section class=repro data-om-collapse><h3>\1</h3><table>\n<tr><td>", t, count=1)
    t = re.sub(r"<b>(OMF-[0-9a-f-]+)</b>", r"<b class=om-fp data-om-copy>\1</b>", t)

    # 0.1.1: real links in the footer (GitHub + contact). www. is needed: the bare domain has no valid TLS certificate.
    _fl = {'ko': ('소스', '문의'), 'ja': ('ソース', 'お問い合わせ')}.get(str(lang).lower(), ('Source', 'Contact'))
    _links = (f"<span><a href='{GITHUB_URL}' target=_blank rel=noopener>{_fl[0]}: GitHub</a> · "
              f"<a href='{CONTACT_URL}' target=_blank rel=noopener>{_fl[1]}: www.pmautotwin.com</a></span>")
    t = re.sub(r"<div class='om-foot'>(.*?) · (pmautotwin\.com)</div>", lambda m: f"<div class='om-foot'><span>{m.group(1)}</span>{_links}</div>", t, count=1)

    t = t.replace('</main></html>', '</main><script>\n' + _read('om-interactive.js') + '\n</script></html>', 1)

    t = _apply_rows(t, T['after'].get(lang, []))
    t = _apply_rows(t, T['fail'].get(lang, []))

    mono = re.search(r'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">.*?</svg>', t, re.S)
    t = re.sub(r"<div class='om-foot'><span>(PM OmniMetric [\d.]+) · PocketMemory</span>",
               lambda m: f"<div class='om-foot'><span>{mono.group(0) if mono else ''}{m.group(1)} · by PocketMemory</span>", t, count=1)
    t = re.sub(r"<h3 id=problem-scenes>[^<]*</h3>(?=<p class=s>)", "", t, count=1)
    g1row = re.search(r"(<tr class=j-\w+><td class=om-id>G1</td>(?:(?!</tr>).)*?)(<br><span class=s>(?:<b>)?([^<]{40,})(?:</b>)?</span>)((?:(?!</tr>).)*</tr>)", t, re.S)                                              
    if g1row:
        t = t.replace(g1row.group(0), g1row.group(1) + g1row.group(4) + f"<tr class=g1note><td></td><td colspan=6>{g1row.group(3)}</td></tr>", 1)
    return t
