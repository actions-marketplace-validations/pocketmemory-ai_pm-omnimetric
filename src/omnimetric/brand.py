"""모든 결과지(로봇·경량화·URDF 점검·단독 검증)가 같은 틀: 왼쪽 위 심볼+글자 로고, by PocketMemory, 제목, "작업: PM ○○ 결과"(작게 한 번),
오른쪽 위 리포트 번호 + 엔진 버전 + 날짜, 합격일 때만 "Checked by PM OmniMetric"(작게, 측정 범위 줄). 색 남색 #25348A.
번호: 납품할 때만 issue() 로 OM-YYMM-0001 발급 + 발행 목록(report_counter.json issued). 그 밖(시험·초안)은 'OM-DRAFT'."""
import os, re, json, html, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
COUNTER = os.path.join(HERE, '..', 'report_counter.json')
                                                                                                            
SYMBOL = os.path.join(HERE, 'assets', 'omni_monogram_16.svg')
CHECKED = 'Checked by PM OmniMetric'
MEASURED = 'Measured by PM OmniMetric'                                                               
NAVY = '#25348A'
TXT = {'KO': dict(no='리포트 번호', draft='자체 점검 — 발행된 리포트 아님', eng='엔진', scope='측정 범위: 이 리포트에 적힌 항목', work='작업: {w}'),
       'EN': dict(no='Report No.', draft='Self-check — not an issued report', eng='Engine', scope='Scope: the items listed in this report', work='Work: {w}'),
       'JA': dict(no='レポート番号', draft='セルフチェック — 正式発行のレポートではありません', eng='エンジン', scope='測定範囲:本レポートに記載の項目', work='作業:{w}')}
CSS = (f".om-top{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid {NAVY};padding-bottom:4px;margin-bottom:6px}}"
       f".om-wm{{font-weight:800;color:{NAVY};font-size:20px;letter-spacing:.4px}}.om-wm svg{{width:22px;height:22px;vertical-align:-4px;margin-right:6px}}"
       ".om-by{font-size:8px;color:#5b6574;letter-spacing:1px}"
       f".om-title{{font-size:15px;margin:2px 0 0;color:{NAVY}}}.om-sub{{color:#5b6574;font-size:9.5px}}"
       ".om-work{font-size:12px;margin-top:2px}.om-work i{display:inline-block;width:8px;height:8px;border-radius:2px;background:#F28C28;margin-right:4px}.om-work svg{width:13px;height:13px;vertical-align:-2px;margin-right:4px}"
       f".om-meta{{text-align:right;font-size:9px;color:#4a5363}}.om-chk{{margin-top:3px;color:{NAVY};font-size:8.4px}}.om-chk span{{color:#5b6574}}.om-meas{{color:#5b6574;border:1px solid #c5ccd6;border-radius:3px;padding:1px 4px;display:inline-block}}"
       ".om-foot{margin-top:6px;color:#6b7482;font-size:8px;border-top:1px solid #dde3ec;padding-top:2px}")


def version():
    return re.search(r"VERSION = '([^']+)'", open(os.path.join(HERE, 'core.py'), encoding='utf-8').read()).group(1)


def public_version(v=None):
    """고객용 표기(rd10): 내부 빌드 꼬리(-rd10 등)를 뺀 번호. 전체 번호는 report.json tool·재현 칸에만."""
    return re.sub(r'-rd\d+$', '', v or version())


def issue(product, subject=''):
    """납품용 번호 발급 + 발행 목록에 한 줄(월 실적). 번호는 해가 바뀌어도 이어진다."""
    ym = datetime.date.today().strftime('%y%m')
    try: c = json.load(open(COUNTER, encoding='utf-8'))
    except Exception: c = {'last': 0, 'issued': []}
    c['last'] += 1; no = f'OM-{ym}-{c["last"]:04d}'
    c.setdefault('issued', []).append(dict(no=no, date=datetime.date.today().isoformat(), product=product, subject=subject, engine=version()))
    json.dump(c, open(COUNTER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return no


def _work_mark(work):
    """PM OmniMetric"""
    f = 'robo_monogram_16.svg' if 'RoboOn' in work else 'studio_monogram_16.svg' if 'AutoTwin' in work else None
    p = os.path.join(HERE, 'assets', f) if f else None
    return re.sub(r'<\?xml[^>]*>', '', open(p, encoding='utf-8').read()) if p and os.path.exists(p) else '<i></i>'


def cover(lang, title, sub='', work='', no='OM-DRAFT', ok=False, date=None):
    """표지 머리. work = 'PM RoboOn 로봇 모델 결과' 처럼 제품 결과 이름(없으면 줄 생략). ok = 판정 합격일 때만 확인 표시."""
    t = TXT[lang]; e = html.escape
    sym = re.sub(r'<\?xml[^>]*>', '', open(SYMBOL, encoding='utf-8').read()) if os.path.exists(SYMBOL) else ''
                                                                                                   
    nos = f"<b>{e(t['draft'])}</b>" if no == 'OM-DRAFT' else f"{t['no']} <b>{e(no)}</b>"
    chk = (f"<div class='om-chk'>{CHECKED}<br><span>{e(t['scope'])}</span></div>" if ok else
           f"<div class='om-chk om-meas'>{MEASURED}<br><span>{e(t['scope'])}</span></div>")
    return (f"<div class='om-top'><div><div class='om-wm'>{sym}PM OmniMetric</div><div class='om-by'>by PocketMemory</div>"
            f"<div class='om-title'>{e(title)}</div>" + (f"<div class='om-sub'>{e(sub)}</div>" if sub else '') +
            (f"<div class='om-work'>{_work_mark(work)}{e(t['work'].format(w=work))}</div>" if work else '') +
            f"</div><div class='om-meta'>{nos}<br>{t['eng']} PM OmniMetric {e(public_version())}<br>{e(date or datetime.date.today().isoformat())}{chk}</div></div>")


def footer(work=''):
    return f"<div class='om-foot'>PM OmniMetric {html.escape(public_version())}" + (f" · {html.escape(work)}" if work else '') + " · PocketMemory · pmautotwin.com</div>"
