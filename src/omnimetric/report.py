"""리포트: report.json + report.html(한 파일, 그림 포함) + heatmap.png. 고객에게 그대로 줄 수 있는 형태(한국어).
2.9.7: 영어 report_en.html · 일본어 report_ja.html(write(langs=...), 문구는 웹 i18n.js 승인 문구 + 리포트 전용 문장 TX)."""
import os, io, re, json, base64, datetime, html, hashlib
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

NAMES = [('1_mean_shape_error', 'chamfer', '평균 형상 오차', '원본과 결과 표면 사이 평균 거리(부품 크기 대비). 전체 충실도의 대표값'),
         ('2_max_shape_error', 'hausdorff', '최대 형상 오차', '가장 많이 벗어난 곳(부품 크기 대비). 최악의 경우'),
         ('3_points_within_tol', 'smr', '허용 범위 내 점 비율', '부품 크기의 1%·1.5% 안에 드는 표면 점 비율(양방향)'),
         ('4_f1', 'f1', 'F1 점수', '결과가 원본을 빠짐없이 덮는지와 군더더기 없이 맞는지를 한 숫자로(100 = 둘 다 맞음). 한쪽으로만 틀린 경우를 잡음'),
         ('5_normal', 'normal', '법선·구멍·모서리', '면 방향 일치 + 새로 생긴 구멍(열린 모서리) + 날카로운 모서리 유지'),
         ('6_shape_visual', 'shape_visual', '형상 시각 점수', '14방향에서 찍은 그림을 원본과 겹쳐 봄 — SSIM = 그림이 닮은 정도(1 = 똑같음), 실루엣 = 바깥 윤곽이 겹치는 비율'),
         ('7_texture_visual', 'texture_visual', '텍스처·색 점수', '보이는 표면의 실제 색을 원본과 직접 대조 — ΔE = 색 차이(0 = 같음, 약 2 안쪽은 눈으로 구분 어려움, 5 넘으면 눈에 띔)')]
LEVEL_COL = {'치명': '#b42318', '주의': '#b45309', '정보': '#1a56db'}


def _b64(img):
    b = io.BytesIO(); Image.fromarray(img).save(b, 'PNG'); return base64.b64encode(b.getvalue()).decode()


NAVY = (22, 40, 110)


def _ring(dr, x, y, rad, w=3):
    dr.ellipse([x - rad, y - rad, x + rad, y + rad], outline=NAVY, width=w)


def hero_view(r):
    """대표 그림(원본·결과)을 고름 — 사라진·무너진 부품이 가장 잘 보이는 방향 + 둘레 동그라미 + 첫 부품 확대(그림만, 숫자·판정 그대로).
    돌려주는 값: dict(i=그림 번호, pair=동그라미 그린 한 장, hero=확대 포함 한 장, names=[부품], kinds=[종류], zoom=배율) 또는 None. r['_imgs']에 한 번만 계산."""
    im = r.get('_imgs')
    if im is None: return None
    if '_hero' in im: return im['_hero']
    shapes, cam = im.get('shape') or [], im.get('shape_cam')
    cps = sorted((v for v in (r.get('collapsed_parts') or {}).values() if v.get('center')), key=lambda v: v.get('kind') != '사라짐')[:8]
    out = None
    if shapes and cps:                                                                                     
        out = dict(i=(r['metrics'].get('6_shape_visual') or {}).get('worst_view', 0), pair=None, hero=None)
        if cam and r.get('_err'):
            try: out.update(_mark(r['_err'], shapes, cam, cps, out['i']))
            except Exception: pass
    im['_hero'] = out
    return out


def _mark(E, shapes, cam, cps, wv):
    from . import render as RD
    from PIL import ImageDraw, ImageFont
    n = cam['size']; R = cam['r'] * 1.05; px = n / (2 * R)                                      
    rad = lambda v: max(10.0, 0.6 * v.get('local_size', 0) * px + 6)
    diff = lambda a, b: np.abs(a.astype(int) - b.astype(int)).max(2) > 12
    best, bi = 0, wv
    for i, (io_, ip_) in enumerate(shapes):                                                                           
        sc = 0
        for j, v in enumerate(cps):
            x, y = RD.project(cam, i, v['center']); q = max(3.0, 0.6 * v.get('local_size', 0) * px)
            if not (q < x < n - 1 - q and q < y < n - 1 - q): continue
            a, b = (slice(int(y - q), int(y + q) + 1), slice(int(x - q), int(x + q) + 1))
            sc += int(diff(io_[a, b], ip_[a, b]).sum()) * (3 if j == 0 else 1)                 
        if sc > best: best, bi = sc, i
    v = cps[0]; sc3 = RD.crop_scenes(E['VA'], E['FA'], E['VB'], E['FB'])
    lim = lambda h: min(max(h, R / 60), R / 3)
    h, cut = lim(2.0 * v.get('local_size', 0)), None
    if not best:   # behind a wall from every side (a room, a housing): cut the model open in front of the part, as far away as it can still be seen
        for cut_ in (R / 2, R / 5, R / 12, 1.2 * h):
            k, i = max((int(diff(*RD.crop_pair(sc3, cam, i, v['center'], h, n // 2, cut_)).sum()), -i) for i in range(len(shapes)))
            if k >= 40: cut, bi = cut_, -i; break
    io_, ip_ = RD.cut_pair(sc3, cam, bi, v['center'], cut) if cut else shapes[bi]; yy, xx = np.mgrid[0:n, 0:n]; near = np.zeros((n, n), bool); rings = []
    for j, v in enumerate(cps):
        x, y = RD.project(cam, bi, v['center'])
        if -20 < x < n + 20 and -20 < y < n + 20:
            rings.append((x, y, rad(v), 4 if j == 0 else 2)); near |= (xx - x) ** 2 + (yy - y) ** 2 <= rad(v) ** 2
    pair = Image.fromarray(np.hstack([_tint(io_, diff(io_, ip_) & near), ip_])); dr = ImageDraw.Draw(pair)
    for x, y, rr, w in rings:
        for o in (0, n): _ring(dr, x + o, y, rr, w)
    co, cp = RD.crop_pair(sc3, cam, bi, v['center'], h, n, cut); m = diff(co, cp) & ((xx - n / 2) ** 2 + (yy - n / 2) ** 2 <= (0.45 * n) ** 2)
    if m.sum() >= 4:                                                                                                              
        ext = max(np.ptp(xx[m]), np.ptp(yy[m]), abs(xx[m] - n / 2).max() * 2, abs(yy[m] - n / 2).max() * 2) + 1
        h2 = lim(h * ext / (0.33 * n))
        if not 0.67 < h2 / h < 1.5:
            h = h2; co, cp = RD.crop_pair(sc3, cam, bi, v['center'], h, n, cut)
            m = diff(co, cp) & ((xx - n / 2) ** 2 + (yy - n / 2) ** 2 <= (0.45 * n) ** 2)
    zoom = R / h
    zrad = max(16.0, (max(abs(xx[m] - n / 2).max(), abs(yy[m] - n / 2).max()) * 1.25 + 8) if m.any() else 0.6 * v.get('local_size', 0) * n / (2 * h) + 8)
    zr = Image.fromarray(np.hstack([_tint(co, m), cp])); dz = ImageDraw.Draw(zr)
    try: font = ImageFont.load_default(size=22)
    except TypeError: font = ImageFont.load_default()
    for o in (0, n):
        _ring(dz, n / 2 + o, n / 2, min(zrad, n / 2 - 4), 4)
        dz.rectangle([o + 1, 1, o + n - 2, n - 2], outline=NAVY, width=3)
        dz.rectangle([o + 4, 4, o + 62, 32], fill=(255, 255, 255)); dz.text((o + 10, 6), f'x{zoom:.0f}', fill=NAVY, font=font)
    gap = 8; hero = Image.new('RGB', (2 * n, 2 * n + gap), (255, 255, 255)); hero.paste(pair, (0, 0)); hero.paste(zr, (0, n + gap))
    return dict(i=bi, pair=np.asarray(pair), hero=np.asarray(hero), names=[c.get('part') or '' for c in cps], kinds=[c.get('kind', '') for c in cps],
                zoom=zoom, seen=best > 0 or bool(cut), cut=bool(cut))


def _mapmiss(r, t):
    """I-227: 빠진 부품은 색 지도에 점 하나로만 보임 → 이름을 지도 아래에 적는다."""
    n = sorted({str(v.get('part') or '') for v in (r.get('collapsed_parts') or {}).values() if v.get('kind') == '사라짐'} - {''})
    return f"<p class=s><b>{html.escape(t['mapmiss'].format(n=', '.join(n[:5]) + (' …' if len(n) > 5 else '')))}</b></p>" if n else ''


def _tint(img, m, col=(242, 107, 58), a=0.6):
    """원본 그림에서 결과에 없는(달라진) 픽셀만 주황으로 — 무엇이 빠졌는지 한눈에."""
    out = img.astype(float).copy(); out[m] = out[m] * (1 - a) + np.array(col) * a; return out.round().astype(np.uint8)


def heatmap(e, size=420, views=((0.52, 0.42, 0.74), (-0.52, 0.42, -0.74))):                                                           
    """원본 표면을 결과와의 오차(부품 크기 대비)로 칠한 그림 — 회색(작음) → 호박 → 빨강(부품 크기의 2% 이상)."""
    import open3d as o3d
    V, F = e['VA'], e['FA']
    sc = e.get('scA')                                                                                              
    if sc is None: sc = o3d.t.geometry.RaycastingScene(); sc.add_triangles(o3d.core.Tensor(V.astype(np.float32)), o3d.core.Tensor(F.astype(np.uint32)))
    cen = V[F].mean(1)
    fe = e['sev'][cKDTree(e['Pa']).query(cen, workers=-1)[1]]                                      
    t = np.clip(fe, 0, 1)
    cmap = heat_rgba(t)[:, :3].astype(float)                                                                         
    lo, hi = V.min(0), V.max(0); c = (lo + hi) / 2; r = np.linalg.norm(hi - lo) / 2
    out = []
    for d in views:
        d = np.asarray(d, float); d /= np.linalg.norm(d)
        up = np.array([0, 1.0, 0]); x = np.cross(up, d); x /= np.linalg.norm(x); y = np.cross(d, x)                                                                                     
        g = (np.arange(size) + .5) / size * 2 - 1; gx, gy = np.meshgrid(g * r * 1.05, -g * r * 1.05)
        O = c + d * r * 3 + gx[..., None] * x + gy[..., None] * y
        h = sc.cast_rays(o3d.core.Tensor(np.concatenate([O, np.broadcast_to(-d, O.shape)], -1).reshape(-1, 6).astype(np.float32)))
        hit = np.isfinite(h['t_hit'].numpy()); pid = h['primitive_ids'].numpy().astype(np.int64)
        n = h['primitive_normals'].numpy(); sh = 0.45 + 0.55 * np.abs(n @ (-d))
        img = np.full((size * size, 3), 255.0); img[hit] = cmap[pid[hit]] * sh[hit, None]
        out.append(img.reshape(size, size, 3).astype(np.uint8))
    return np.hstack(out)


def heat_glb(e, path, max_faces=600000, ref=None):
    """웹 3D 뷰어용: 원본 메시에 심각도 색을 칠한 GLB(크면 화면용으로 줄임). 좌표는 원본 상자 중심 기준.
    rd7: 색은 디자인 토큰 열지도(회색 → 호박 → 빨강). ref = 기준 거리(고객 허용 오차가 있으면 그 값, 없으면 대각선 0.3%) — 기준의 50%까지 회색."""
    import trimesh, open3d as o3d
    V, F = e['VA'], e['FA']
    if len(F) > max_faces:
        m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(V), o3d.utility.Vector3iVector(F)).simplify_quadric_decimation(max_faces)
        V, F = np.asarray(m.vertices), np.asarray(m.triangles)
    diag = float(e['diag'])
                                                  
    hot = e['Pa'][e['dab'] > 0.002 * diag]
    if len(hot):
        import trimesh as _tm
        cen = V[F].mean(1); near = cKDTree(hot).query(cen, workers=-1)[0] < 0.02 * diag
        if near.any():
            sub_v, sub_f = _tm.remesh.subdivide_to_size(V, F[near], max_edge=0.0025 * diag)
            keep = F[~near]; V = np.vstack([V, sub_v]); F = np.vstack([keep, sub_f + len(V) - len(sub_v)])
                                                              
    sb = o3d.t.geometry.RaycastingScene(); sb.add_triangles(o3d.core.Tensor(e['VB'].astype(np.float32)), o3d.core.Tensor(e['FB'].astype(np.uint32)))
    dist = sb.compute_distance(o3d.core.Tensor(V.astype(np.float32))).numpy()
    sev_rel = e['sev'][cKDTree(e['Pa']).query(V, workers=-1)[1]]
    t = np.clip(np.maximum(sev_rel, dist / (ref or 0.003 * diag)), 0, 1)
    tm = trimesh.Trimesh(V, F, vertex_colors=heat_rgba(t), process=False)
    tm.export(path)


                                                                                           
HEAT_STOPS = ([0, .5, .9, 1], [(0xC3, 0xC8, 0xCF), (0xC3, 0xC8, 0xCF), (0xE0, 0xA0, 0x30), (0xD6, 0x45, 0x2F)])


def heat_rgba(t):
    x, c = HEAT_STOPS; c = np.asarray(c, float)
    return np.stack([np.interp(t, x, c[:, 0]), np.interp(t, x, c[:, 1]), np.interp(t, x, c[:, 2]), np.full(len(t), 255)], 1).astype(np.uint8)


def side_glb(e, path, side='B', max_faces=300000, ref=None):
    """rd7 웹 리포트 3D 비교용: 결과(B) 또는 원본(A) 메시 하나를 화면용으로 저장. 색 = 상대 표면까지 거리(heat_glb와 같은 기준·같은 색).
    좌표는 heat.glb·hotspots와 같은 틀(원본 상자 중심). 올린 파일이 아니라 측정에 쓴 메시를 줄인 것 — 리포트와 같이 24시간 뒤 지움."""
    import trimesh, open3d as o3d
    V, F = (e['VB'], e['FB']) if side == 'B' else (e['VA'], e['FA'])
    OV, OF = (e['VA'], e['FA']) if side == 'B' else (e['VB'], e['FB'])
    if len(F) > max_faces:
        m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(V), o3d.utility.Vector3iVector(F)).simplify_quadric_decimation(max_faces)
        V, F = np.asarray(m.vertices), np.asarray(m.triangles)
    so = o3d.t.geometry.RaycastingScene(); so.add_triangles(o3d.core.Tensor(OV.astype(np.float32)), o3d.core.Tensor(OF.astype(np.uint32)))
    dist = so.compute_distance(o3d.core.Tensor(V.astype(np.float32))).numpy()
    t = np.clip(dist / (ref or 0.003 * float(e['diag'])), 0, 1)
    trimesh.Trimesh(V, F, vertex_colors=heat_rgba(t), process=False).export(path)


I18N = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'report_i18n.json')                                                        
MORE_T = {'ko': ('나머지 알림 {n}개 더 보기', '위 원인에서 따라 나온 알림', '부품별 자세히(위 원인에서 따라 나온 결과)'), 'en': ('Show {n} more flags', 'follows from a cause above', 'Part details (follow from the cause above)'), 'ja': ('残りの通知 {n} 件を表示', '上の原因から派生した通知', '部品別の詳細（上の原因から派生）')}
LEVEL_KEY = {'치명': 'crit', '주의': 'warn', '정보': 'info'}; VERDICT_KEY = {'합격': 'pass', '검토': 'warn', '불합격': 'fail'}; KIND_KEY = {'사라짐': 'missing', '붕괴': 'collapse'}
                                                                                                     
TX = {
 'ko': dict(lang='ko', title='PM OmniMetric 리포트', cover='PM OmniMetric 리포트 — 형상·정보 보존', sub='원본 대비 · 용도 기준 "{p}" · 같은 파일·같은 설정이면 같은 결과',
            ex=[n[3] for n in NAMES], na='해당 없음 · 계산 제외', unit='원본 단위', p95='95% 지점', excl=' (제외)',
            normal='일치 {s:.2f}% · 평균 각도 {a:.2f}° · 새 구멍 {h:.2f}% · 모서리 {e}', sv='SSIM {s:.4f} · 실루엣 {i:.2f}% · {v}방향',
            tv='평균 ΔE {m:.2f} · 95% ΔE {p:.2f} · 눈에 띄는 차이(ΔE>5) {j:.2f}%', none='없음', ph=['부품', '종류', '해당 표면', '최대 오차', '그 부분 두께·크기', '부품 크기', '자리'],
            view='방향 {i}: 원본 | 결과', noview='형상 그림 없음',
            rule='판정 규칙: 치명 항목이 하나라도 있으면 불합격 · 점수 75 미만 불합격 · 90 미만이거나 주의 항목이 있으면 검토 · 그 밖은 합격',
            of='원본 · 실제 면 수(인스턴스 펼침)', rf='결과 · 실제 면 수(인스턴스 펼침)', red='{p:.1f}% 감소', uq='고유 형상 {n:,}면', uqn='같은 메시를 여러 곳에 쓰면 1번만 셈(Studio 화면 Polygons 기준) · 측정은 펼친 면 전체',
            comp='부품(덩어리)', smp='표본 점', dirs='× 2방향(원본→결과·결과→원본 거리 — V1의 14방향은 그림 보는 각도)', why='판정 이유', metrics='8개 지표', th=['지표', '값', '점수', '뜻'],
            total='종합 보존 점수', total_ex='위 7개 점수의 가중 평균(해당 없는 지표는 빼고 다시 나눔)',
            basis='오차 기준: 각 부품(연결된 덩어리)의 크기 대비. 한 덩어리 모델이면 전체 대각선 대비와 같음.',
            imp='밖에서 보이는 표면 {v:.1f}%만 색·법선 비교',
            map='오차 지도', mapmiss='결과에 없는 부품(칠할 면이 없어 색으로 안 보임): {n} — 첫 장 동그라미 그림을 보세요', mapn='원본 표면을 차이 크기로 칠함: 회색(작음) → 호박 → 빨강(오차가 부품 크기의 2% 이상이거나, 얇은 부분 두께의 절반 이상 = 붕괴)', same='같은 방향 비교',
            repro='재현 정보', orig='원본', res='결과', faces='면', open='열린 모서리', color='색', tex='텍스처', set='설정',
            setv='표본 {n:,} · 씨앗 {s} · 계산 {t}초', notes='메모'),
 'en': dict(lang='en', title='PM OmniMetric Report', sub='Against the original · Purpose: {p} · {same}',
            ex=['Mean distance between the original and result surfaces (relative to part size). The main indicator of overall fidelity',
                'The place that deviates most (relative to part size). The worst case',
                'Share of surface points within 1% and 1.5% of part size (both directions)',
                'One number for "covers all of the original" and "adds nothing extra" (100 = both met) — catches one-sided errors',
                'Face direction match + newly opened holes (open edges) + sharp edges kept',
                'Pictures from 14 directions laid over the original — SSIM = how alike the pictures look (1 = identical), silhouette = how much the outlines overlap',
                'Actual color of visible surfaces compared directly with the original — ΔE = color difference (0 = same, under about 2 hard to see, over 5 noticeable)'],
            na='{na} · excluded from the calculation', unit='original units', p95='95th percentile', excl=' (excluded)',
            normal='match {s:.2f}% · mean angle {a:.2f}° · new holes {h:.2f}% · edges {e}', sv='SSIM {s:.4f} · silhouette {i:.2f}% · {v} views',
            tv='mean ΔE {m:.2f} · 95% ΔE {p:.2f} · noticeable difference (ΔE>5) {j:.2f}%', none='None', ph=['Part', 'Type', 'Affected surface', 'Max error', 'Local thickness / size', 'Part size', 'Where'],
            view='View {i}: Original | Result', noview='No shape images',
            rule='Verdict rule: any critical item means Fail · a score below 75 means Fail · below 90, or any caution item, means Review · otherwise Pass',
            of='Original · Actual faces (instances expanded)', rf='Result · Actual faces (instances expanded)', red='{p:.1f}% fewer', uq='Unique geometry {n:,} faces', uqn='A mesh reused in several places is counted once (as in the Studio Polygons count) · measurement uses all expanded faces',
            dirs='× 2 directions (original→result and result→original distances — the 14 directions of V1 are viewing angles)', why='Why this verdict', th=['Metric', 'Value', 'Score', 'Meaning'],
            total='Overall retention score', total_ex='Weighted mean of the 7 scores above (N/A metrics are left out and the weights re-divided)',
            basis='Error basis: relative to the size of each part (connected piece). For a one-piece model this equals the overall diagonal.',
            imp='Color and normals are compared only on the {v:.1f}% of surface visible from outside',
            map='Error map', mapmiss='Missing in the result (no surface left to color, so it does not show here): {n} — see the circled picture on the first page', mapn='Original surface colored by deviation: grey (small) → amber → red (error of 2% of part size or more, or at least half of the local thickness = collapse)', same='Same-view comparison',
            repro='Reproduction', faces='faces', open='open edges', color='color', tex='texture', set='Settings',
            setv='samples {n:,} · seed {s} · compute {t} s', notes='Engine notes (Korean original)'),
 'ja': dict(lang='ja', title='PM OmniMetric レポート', sub='原本との比較 · 用途基準：{p} · {same}',
            ex=['原本と結果の表面間の平均距離（部品サイズ比）。全体の忠実度の代表値',
                '最も外れた箇所（部品サイズ比）。最悪のケース',
                '部品サイズの1%・1.5%以内に入る表面点の割合（双方向）',
                '原本を漏れなく覆うか・余計なものがないかを一つの数で（100 = 両方とも満たす）。片側だけの誤りを捉える',
                '面の向きの一致 + 新しくできた穴（開いたエッジ）+ 鋭いエッジの維持',
                '14方向から撮った画像を原本と重ねて比較 — SSIM = 画像の似ている度合い（1 = 同一）、シルエット = 外形の重なり',
                '見える表面の実際の色を原本と直接比較 — ΔE = 色の差（0 = 同じ、約2未満は見分けにくい、5超で目立つ）'],
            na='{na} · 計算から除外', unit='原本の単位', p95='95%点', excl='（除外）',
            normal='一致 {s:.2f}% · 平均角度 {a:.2f}° · 新しい穴 {h:.2f}% · エッジ {e}', sv='SSIM {s:.4f} · シルエット {i:.2f}% · {v}方向',
            tv='平均 ΔE {m:.2f} · 95% ΔE {p:.2f} · 目立つ差（ΔE>5） {j:.2f}%', none='なし', ph=['部品', '種類', '該当する表面', '最大誤差', 'その部分の厚み・大きさ', '部品サイズ', '場所'],
            view='方向 {i}：原本 | 結果', noview='形状画像なし',
            rule='判定ルール：致命的な項目が1つでもあれば不合格 · スコア75未満は不合格 · 90未満または注意項目があれば要確認 · それ以外は合格',
            of='原本・実際の面数（インスタンス展開）', rf='結果・実際の面数（インスタンス展開）', red='{p:.1f}%削減', uq='固有形状 {n:,}面', uqn='同じメッシュを複数箇所で使う場合は1回だけ数える（Studio画面のPolygonsと同じ基準）· 測定は展開した全ての面',
            dirs='× 2方向（元→結果・結果→元の距離 — V1 の14方向は画像を見る角度）', why='判定の理由', th=['指標', '値', 'スコア', '意味'],
            total='総合保持スコア', total_ex='上の7つのスコアの加重平均（該当なしの指標は除いて重みを再配分）',
            basis='誤差の基準：各部品（つながった塊）の大きさに対する比。1つの塊のモデルなら全体の対角線に対する比と同じ。',
            imp='色・法線は外から見える表面 {v:.1f}% のみ比較',
            map='誤差マップ', mapmiss='結果にない部品（塗る面がないため色では見えません）: {n} — 1ページ目の丸印の図を参照', mapn='原本の表面を差の大きさで色分け：グレー（小）→ 琥珀 → 赤（誤差が部品サイズの2%以上、またはその部分の厚みの半分以上 = 崩れ）', same='同じ方向での比較',
            repro='再現情報', faces='面', open='開いたエッジ', color='色', tex='テクスチャ', set='設定',
            setv='サンプル {n:,} · シード {s} · 計算 {t}秒', notes='エンジンのメモ（韓国語の原文）'),
}
WORK_TX = {'PM AutoTwin Studio 경량화 결과': {'en': 'PM AutoTwin Studio optimized result', 'ja': 'PM AutoTwin Studio 軽量化結果'}}                                
_I18N_CACHE = {}
TOKENS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'om_tokens.css')                    


def tokens_css():
    try: return open(TOKENS, encoding='utf-8').read()
    except OSError: return ''


def _i18n():
    if 'd' not in _I18N_CACHE: _I18N_CACHE['d'] = json.load(open(I18N, encoding='utf-8'))
    return _I18N_CACHE['d']


MISSING_NAMED = {'ko': '부품 {n}개가 빠진 것으로 보임: {names} (한 부품의 조각은 한 번만 셈)',
                 'en': '{n} part(s) likely missing: {names} (pieces of one part are counted once)',
                 'ja': '{n}個の部品が欠落している可能性: {names}（1つの部品の断片は1回として数えます）'}


def flag_text_r(f, lg, r):
    """0.2.1: like flag_text, but the MISSING sentence counts parts by name when STEP pieces were grouped (same as the MCP answer)."""
    if f.get('code') == 'MISSING':
        from omnimetric import pieces
        g = [c for c in pieces.group((r.get('collapsed_parts') or {}).values()) if c.get('kind') in ('사라짐', 'missing')]
        if g and any(c.get('_pieces') for c in g):
            names = [str(c['part']) for c in g]
            return MISSING_NAMED.get(lg, MISSING_NAMED['en']).format(n=len(g), names=', '.join(names[:5]) + (' ...' if len(names) > 5 else ''))
    return flag_text(f, lg, r.get('info'), r.get('unit_m'))


def flag_text(f, lang, info=None, um=None):
    """웹 화면(i18n.js flagText)과 같은 방식: 엔진 코드 + 한국어 문장 속 숫자로 영어·일본어 문장을 다시 씀(모르는 코드는 원문 그대로)."""
    if lang == 'ko': return f['msg']
    if f.get('msgs'): return f['msgs'].get(lang, f['msg'])                                                
    if f['code'] in NEWFLAG.get(lang, {}): return _newflag(f, lang, um)
    import re
    I = _i18n(); tbl = I['flag'][lang]
    nums = re.findall(r'-?\d+(?:\.\d+)?(?:e[-+]?\d+)?', re.sub(r'(\d),(?=\d{3})', r'\1', f['msg']), re.I)
    fill = lambda s, n: None if s is None else re.sub('\x01(\\d)\x02', lambda m: n[int(m.group(1))], s)
    code = f['code']
    if code.startswith('LOW_'):
        m_ = re.search(r'낮음\((-?\d+(?:\.\d+)?)\)', f['msg'])                                             
        s = fill(tbl['LOW'][1], [m_.group(1)]) if m_ else fill(tbl['LOW'][min(len(nums), 7)], nums)
        return f['msg'] if s is None else s.replace('\x03', I['page'][lang].get('m.' + code[4:].lower()) or code)
    if code == 'INFO_LOSS' and info and info.get('score') is not None:
        N = I['run'][lang]['infoItems']
        items = [f"{N.get(k, k)} {int(np.floor(100 * v['keep'] + 0.5))}%" for k, v in (info.get('items') or {}).items() if v.get('keep') is not None and v['keep'] < 0.95]                                        
        return fill(tbl['INFO_LOSS'][1], [f"{info['score']:.1f}"]).replace('\x04', (', ' if lang == 'en' else '、').join(items))
    if code not in tbl: return f['msg']
    s = fill(tbl[code][min(len(nums), 7)], nums)
    return f['msg'] if s is None else s.replace('\x04', '')


                                                                                     
P1 = {
 'ko': dict(cover='PM OmniMetric 리포트 — 형상·정보 보존', head=['ID', '항목', '측정값', '기준값', '편차', '공차', '판정'],
            J=dict(pass_='합격', warn='검토', fail='불합격', ref='참고'), ok='치명·주의 항목 없음', sfail='종합 점수 {s:.2f}점이 75점 미만', swarn='종합 점수 {s:.2f}점이 90점 미만',
            score='종합 점수 {s:.2f} / 100 (참고 — 판정은 아래 표와 판정 이유로 정함)', items=dict(G1='최대 형상 차이', G2='평균 형상 차이(단순 평균)', G3='전체 크기(대각선 비)', G4='위치(중심) 이동',
            G7='부품 수(원본 부품 기준)', I1='정보 보존 점수', M1='부피 변화(닫힌 모양)', X1='최대 거리 독립 재측정', V1='여러 방향 모양 점수', C1='보이는 색·텍스처 점수'),
            g8meas='가까워짐 {a}% · 벌어짐 {b}% · 새로 닿음 {c}%', g8tol='검토 >1% / 불합격 ≥{f:g}%(시뮬레이션)', g8ref='이 용도에선 참고', rng='범위 {a} ~ {b}', m1ref='시뮬레이션 용도 기준 · 이 용도에선 판정 제외', g6meas='메워짐 {c} · 새 구멍 {n}', g6vis='보이는 구멍 {a}→{b}(작은 구멍 포함, 참고)', undone='위 숫자는 측정 최대(판정 근거) · 큰 값은 계산 예산 안에 좁히지 못한 계산 상한(안전용, 측정값 아님 — 판정에 쓰지 않음)', ctol='고객 ±{t}', unset='미지정', diag1='대각선 1% = {v}', part2='부품 크기 2%', aligned='정렬 전 {v}', aligned2='→ 맞춘 뒤 {r}',
            agree='일치', disagree='불일치', same='같은 지점', scenes='문제 장면 — 원본 | 결과 (같은 카메라·같은 확대)', cap='{i}. 차이 {v} · 빨강 = 원본과 다른 곳',
            novis='눈에 보이는 형상 차이 없음 — 실측 최대 {v} · 부품 크기 대비 비율이 가장 큰 곳 {p:.3f}%', novis_rev='그림에서 한눈에 띄는 곳은 없습니다 — 판정 이유는 위에(실측 최대 {v} · 부품 크기 대비 {p:.3f}%)', novis_coll='형태가 크게 바뀐 부품이 있습니다(부품은 남아 있음) — 이름·위치는 아래 부품 표에(실측 최대 {v} · 부품 크기 대비 {p:.3f}%)', novis_miss='빠진 부품이 있습니다 — 이름·위치는 아래 부품 표에(실측 최대 {v} · 부품 크기 대비 {p:.3f}%)', fp='재현 지문', fpn='같은 입력 파일 + 같은 설정이면 같은 지문(입력·설정·결과 순)',
            method=dict(bounded='측정 방법: 표본 점 + 삼각형을 나눠 더 잰 점의 양방향 거리 최대 — X1 독립 재측정과 대조 · 계산 상한은 부록(판정에 안 씀)', dense='측정 방법: 꼭짓점·면 중심 + 표본 최대(크기·위치가 크게 달라 정밀 계산 생략)', sample='측정 방법: 표본 최대'),
            align='정렬 적용: 결과를 {v} 옮김 · 축 {ax} · 단위 ×{u} · 맞춘 뒤 남은 중심 차 {r}', pg='판정 요약',
            axis={'그대로': '그대로', 'Y위→Z위': 'Y위→Z위', 'Z위→Y위': 'Z위→Y위'}),
 'en': dict(cover='PM OmniMetric Report — Shape and Information Retention', head=['ID', 'Item', 'Measured', 'Nominal', 'Deviation', 'Tolerance', 'Result'],
            J=dict(pass_='Pass', warn='Review', fail='Fail', ref='Ref.'), ok='No critical or caution items', sfail='Overall score {s:.2f} is below 75', swarn='Overall score {s:.2f} is below 90',
            score='Overall score {s:.2f} / 100 (reference — the verdict comes from the table below and the reasons)', items=dict(G1='Max shape deviation', G2='Mean shape deviation (plain mean)', G3='Overall size (diagonal ratio)',
            G4='Position (center) offset', G7='Part count (by source part)', I1='Information retention score', M1='Volume change (closed shapes)',
            X1='Independent re-measurement of max distance', V1='Multi-view shape score', C1='Visible color and texture score'),
            g8meas='closer {a}% · wider {b}% · new contact {c}%', g8tol='Review >1% / Fail ≥{f:g}% (simulation)', g8ref='reference for this purpose', rng='range {a} – {b}', m1ref='Simulation-preset limit · not judged for this preset', g6meas='closed {c} · new {n}', g6vis='visible holes {a}→{b} (incl. small holes, reference)', undone='The value above is the measured max (basis of the verdict) · the larger value is a computed upper bound not narrowed within the compute budget (a safety value, not a measurement — not used for the verdict)', ctol='Customer ±{t}', unset='not set', diag1='1% of diagonal = {v}', part2='2% of part size', aligned='before alignment {v}', aligned2='→ after alignment {r}',
            agree='Agree', disagree='Disagree', same='same point', scenes='Problem areas — Original | Result (same camera, same zoom)', cap='{i}. Deviation {v} · red = differs from the original',
            novis='No visible shape difference. Largest measured deviation: {v} · largest share of part size {p:.3f}%', novis_rev='No single spot stands out in the pictures — the reasons for the verdict are listed above (largest measured deviation {v} · {p:.3f}% of part size)', novis_coll='A part is still there but its shape changed badly — its name and place are in the part table below (largest measured deviation {v} · {p:.3f}% of part size)', novis_miss='A part is missing — its name and place are in the part table below (largest measured deviation {v} · {p:.3f}% of part size)', fp='Reproduction fingerprint', fpn='Same input files + same settings give the same fingerprint (input · settings · result)',
            method=dict(bounded='Method: max two-way distance at sample points plus points added by splitting triangles — cross-checked with X1 · computed upper bound in the appendix (not used for the verdict)', dense='Method: vertices, face centers and samples (precise step skipped: size or position differs greatly)', sample='Method: sample maximum'),
            align='Alignment applied: result moved {v} · axis {ax} · unit ×{u} · remaining center offset {r}', pg='Summary',
            axis={'그대로': 'unchanged', 'Y위→Z위': 'Y-up → Z-up', 'Z위→Y위': 'Z-up → Y-up'}),
 'ja': dict(cover='PM OmniMetric レポート — 形状・情報保持', head=['ID', '項目', '測定値', '基準値', '偏差', '公差', '判定'],
            J=dict(pass_='合格', warn='要確認', fail='不合格', ref='参考'), ok='致命・注意の項目なし', sfail='総合スコア {s:.2f} が75未満', swarn='総合スコア {s:.2f} が90未満',
            score='総合スコア {s:.2f} / 100（参考 — 判定は下の表と判定の理由による）', items=dict(G1='最大形状偏差', G2='平均形状偏差（単純平均）', G3='全体サイズ（対角線比）', G4='位置（中心）のずれ',
            G7='部品数（元の部品基準）', I1='情報保持スコア', M1='体積変化（閉じた形状）', X1='最大距離の独立再測定', V1='複数方向の形状スコア', C1='見える色・テクスチャのスコア'),
            g8meas='近づいた {a}% · 広がった {b}% · 新たに接触 {c}%', g8tol='要確認 >1% / 不合格 ≥{f:g}%（シミュレーション）', g8ref='この用途では参考', rng='範囲 {a} ～ {b}', m1ref='シミュレーション用途の基準 · この用途では判定対象外', g6meas='塞がり {c} · 新しい穴 {n}', g6vis='見える穴 {a}→{b}（小さな穴を含む・参考）', undone='上の値は実測最大（判定の根拠）· 大きい値は計算予算内に絞り切れなかった計算上限（安全用・測定値ではない — 判定に使わない）', ctol='お客様 ±{t}', unset='未指定', diag1='対角線の1% = {v}', part2='部品サイズの2%', aligned='位置合わせ前 {v}', aligned2='→ 合わせた後 {r}',
            agree='一致', disagree='不一致', same='同じ点', scenes='問題箇所 — 原本 | 結果（同じカメラ・同じ拡大）', cap='{i}. 差 {v} · 赤 = 原本と異なる箇所',
            novis='形状に目視で判別できる差なし — 実測最大差 {v} · 部品寸法比が最も大きい箇所 {p:.3f}%', novis_rev='図で目立つ箇所はありません — 判定の理由は上に（実測最大差 {v} · 部品寸法比 {p:.3f}%）', novis_coll='部品は残っていますが形が大きく崩れています — 名前と位置は下の部品表に（実測最大差 {v} · 部品寸法比 {p:.3f}%）', novis_miss='欠けた部品があります — 名前と位置は下の部品表に（実測最大差 {v} · 部品寸法比 {p:.3f}%）', fp='再現フィンガープリント', fpn='同じ入力ファイル + 同じ設定なら同じ値（入力・設定・結果）',
            method=dict(bounded='測定方法：サンプル点＋三角形分割で追加した点の双方向距離の最大 — X1 独立再測定と照合・計算上限は付録（判定に使わない）', dense='測定方法：頂点・面中心 + サンプル最大', sample='測定方法：サンプル最大'),
            align='位置合わせ適用：結果を{v}移動 · 軸 {ax} · 単位 ×{u} · 合わせた後の中心差 {r}', pg='判定の要約',
            axis={'그대로': 'そのまま', 'Y위→Z위': 'Y上 → Z上', 'Z위→Y위': 'Z上 → Y上'}),
}
                                      
NEWFLAG = {
 'en': dict(ALIGN_SHIFT='Shift hidden by alignment — the whole result was {mm} ({pct:.2f}% of the diagonal) away from the original and was moved back before measuring. Shape deviations do not include this shift (check origin and placement)',
            PART_SHIFT='Whole-part shift on {n} part(s) — largest: "{name}" {mm} ({pct:.1f}% of that part) · {tail}',
            MAX_CHECK='The two max-distance methods differ — main {main}, independent {value} (same point {at}). Check the numbers',
            UNIT_SUSPECT='Unit suspected — read as 1 unit = 1 m per the glTF standard, but the size (diagonal {diag:.4g} units, median part {part:.3g} units) suggests a file made in mm. If it is an mm file, the max shape difference is {mx:.4g} mm (report mm values ÷ 1000). Verdict and score use size ratios and do not change'),
 'ja': dict(ALIGN_SHIFT='位置合わせで隠れた移動 — 結果全体が原本から{mm}（対角線の{pct:.2f}%）離れており、戻してから測定。形状の差にはこの移動は含まれない（原点・配置を確認）',
            PART_SHIFT='部品ごとの移動 {n}個 — 最大「{name}」{mm}（その部品サイズの{pct:.1f}%）· {tail}',
            MAX_CHECK='最大距離の2つの方法が異なる — 主計算 {main}、独立再測定 {value}（同じ点 {at}）。数値の確認が必要',
            UNIT_SUSPECT='単位の疑い — glTF 標準どおり 1単位 = 1m として読んだが、大きさ（対角線 {diag:.4g}単位、部品の中央値 {part:.3g}単位）から mm で作られたファイルの可能性。mm ファイルなら最大形状差は {mx:.4g} mm（レポートの mm 値 ÷ 1000）。判定・点数は大きさの比率で決めるため変わらない'),
}
NEWTAIL = {'en': ('check position and assembly', 'within the customer tolerance'), 'ja': ('位置・組立を確認', 'お客様の許容差内')}


def _fmt(x, um, u='mm'):
    """거리 → '0.090 mm' (단위 없으면 원본 단위 숫자)."""
    if x is None: return '—'
    if um is None: return f'{x:.4g}'
    v = 1000 * x * um
    return (f'{v:.3f}' if abs(v) < 100 else f'{v:.1f}') + f' {u}'


                                                                  
UNITNOTE = {'ko': ('파일 단위 기준(1단위=1m로 읽음)', 'mm로 만든 파일이면 {v}'), 'en': ('based on file units (1 unit read as 1 m)', 'if the file was made in mm: {v}'),
            'ja': ('ファイル単位基準（1単位=1mとして読む）', 'mmで作られたファイルなら {v}')}


def unit_note(r, lg, x=None):
    """GLB(1단위=1m로 읽음)일 때 mm 숫자 옆 한 줄. x = 그 자리 거리(원본 단위) — 단위 의심이면 mm 파일 기준 값도 같이."""
    u = r.get('unit') or {}
    if not u: return ''
    a, b = UNITNOTE.get(lg, UNITNOTE['en'])
    return a + ('' if not (u.get('suspect_mm') and x is not None) else ' · ' + b.format(v=f'{x:.4g} mm'))


USER_UNITS = {'mm': 0.001, 'cm': 0.01, 'm': 1.0, 'in': 0.0254}
UNITNAME = {'en': dict(mm='millimetres', cm='centimetres', m='metres', **{'in': 'inches'}),
            'ko': dict(mm='mm', cm='cm', m='m', **{'in': '인치'}), 'ja': dict(mm='mm', cm='cm', m='m', **{'in': 'インチ'})}


def unit_check(r):
    """0.1.1: 사용자가 고른 단위(--unit)로 읽은 실제 크기 + 그 크기가 말이 안 되면 의심(suspect).
    UNIT_SUSPECT 규칙(대각선 ≥ 1000단위, 또는 ≥ 50단위이면서 부품 가운데값 ≥ 5단위 = mm 숫자)을 그대로 다시 씀.
    화면 알림 전용: report.json·판정·점수·지문에는 넣지 않는다."""
    u = r.get('unit') or {}; um = r.get('unit_m'); O = (r.get('inputs') or {}).get('original') or {}; d_u = O.get('diag')
    if u.get('source') != 'user' or not um or not d_u: return None
    if os.path.splitext(str(O.get('path', '')))[1].lower() not in ('.glb', '.gltf', '.obj', '.stl', '.ply'): return None
    name = next((k for k, v in USER_UNITS.items() if abs(v - um) < 1e-12), None)
    if name is None: return None
    med_u = None
    E = r.get('_err') or {}
    if E.get('La') is not None and E.get('comp') is not None and len(E['comp']):
        _, ix = np.unique(np.asarray(E['comp']), return_index=True); med_u = float(np.median(np.asarray(E['La'])[ix]))
    raw_mm = bool(d_u >= 1000 or (d_u >= 50 and med_u is not None and med_u >= 5))
    d_m = float(d_u * um)
    if name == 'mm': sus = 'm' if d_m < 0.005 else None
    elif name == 'm': sus = 'mm' if raw_mm else None
    else: sus = 'mm' if (raw_mm and d_m >= 20) or d_m >= 1000 else None
    return dict(unit=name, size_m=d_m, suspect=sus is not None, suggest=sus)


def _len_txt(m):
    return f'{m:,.0f} m' if m >= 100 else f'{m:.3g} m' if m >= 1 else f'{1000 * m:.3g} mm'


UNITCHK = {'en': ('Check the unit', 'Read as {u}, the original model is about {s} corner to corner — that looks {how}. If the model was made in {g}, choose {k} and check again. Verdict and score do not change (they use size ratios).',
                  ('too large', 'too small')),
           'ko': ('단위를 확인하세요', '{u}로 읽으면 원본 모델의 대각선이 약 {s}입니다 — {how}. {g}로 만든 모델이면 단위를 {k}로 골라 다시 확인하세요. 판정·점수는 크기 비율로 정하므로 바뀌지 않습니다.',
                  ('너무 큽니다', '너무 작습니다')),
           'ja': ('単位を確認してください', '{u}として読むと元モデルの対角線は約 {s} です — {how}。{g}で作られたモデルなら単位を {k} にして再確認してください。判定・点数は大きさの比率で決めるため変わりません。',
                  ('大きすぎます', '小さすぎます'))}


def unit_check_text(uc, lg):
    """unit_check() 결과 → (제목, 문장) 또는 None."""
    if not uc or not uc.get('suspect'): return None
    h, s, how = UNITCHK.get(lg, UNITCHK['en']); N = UNITNAME.get(lg, UNITNAME['en'])
    big = uc['suggest'] == 'mm'
    return h, s.format(u=N[uc['unit']], s=_len_txt(uc['size_m']), how=how[0 if big else 1], g=N[uc['suggest']], k=uc['suggest'])


def _newflag(f, lg, um):
    a = dict(f.get('args') or {}); T = NEWFLAG[lg][f['code']]
    mm = lambda v: '—' if v is None else f'{v:.3f} mm'
    if f['code'] == 'ALIGN_SHIFT': return T.format(mm=mm(a.get('mm')), pct=a.get('pct', 0))
    if f['code'] == 'UNIT_SUSPECT': return T.format(diag=a.get('diag', 0), part=a.get('part', 0), mx=a.get('mx', 0))
    if f['code'] == 'PART_SHIFT':
        return T.format(n=a.get('n', 1), name=a.get('name', ''), mm=mm(a.get('mm')), pct=a.get('pct', 0), tail=NEWTAIL[lg][f['level'] == '정보'])
    return T.format(main=_fmt(a.get('main'), um), value=_fmt(a.get('value'), um), at=_fmt(a.get('at'), um))


def _z(s):
    """PM OmniMetric"""
    return s[1:] if s[:1] in '+-' and not any(c in '123456789' for c in s) else s


def _judge(r, codes):
    lv = [f['level'] for f in r['flags'] if f['code'] in codes]
    return 'fail' if '치명' in lv else ('warn' if '주의' in lv else 'pass_')


def rows(r, lg):
    """업계식 표 줄: (ID, 항목 HTML, 측정값 HTML, 기준값, 편차, 공차, 판정 키)."""
    P = P1[lg]; um = r.get('unit_m'); m = r['metrics']; out = []; I = P['items']; e = html.escape
    mx = m['2_max_shape_error']; rg = mx.get('range') or [mx['value'], None]
    tl = r.get('tolerance') or {}; tol = tl.get('tol_mm')
    meas = _fmt(mx['value'], um) + (f"<br><span class=s>{e(P['rng'].format(a=_fmt(rg[0], um), b=_fmt(rg[1], um)))}</span>" if rg[1] is not None else '')
    if unit_note(r, lg): meas += f"<br><span class=s>{e(unit_note(r, lg, mx['value']))}</span>"
                                                                                                  
    if (r.get('certified') or {}).get('done') is False and os.environ.get('OM2_SHOW_UNDONE', '1') != '0':
        meas += f"<br><span class=s><b>{e(P['undone'])}</b></span>"
    j1 = 'ref' if not tl.get('verdict') else ('fail' if tl['verdict'] == '불합격' else ('warn' if tl.get('border') else 'pass_'))
    tol_s = P['ctol'].format(t=f'{tol:g} mm') if tol else P['unset']
    out.append(('G1', e(I['G1']), meas, '0', '+' + _fmt(mx['value'], um), tol_s, j1))
    pm = m['1_mean_shape_error'].get('plain')
    out.append(('G2', e(I['G2']), _fmt(pm, um), '0', '+' + _fmt(pm, um), tol_s, 'ref'))
    sr = (r.get('size_check') or {}).get('ratio')
    if sr is not None:
        out.append(('G3', e(I['G3']), f'{sr:.4f}', '1.0000', _z(f'{(sr - 1) * 100:+.2f}%'), {'ko': '주의 ±0.30% / 치명 ±2.00%', 'en': 'Review ±0.30% / Fail ±2.00%', 'ja': '要確認 ±0.30% / 不合格 ±2.00%'}.get(lg, '±0.30% / ±2.00%'), _judge(r, ('SCALE', 'SCALE_SMALL'))))
    al = r.get('alignment') or {}; pos = r.get('position') or {}; dg = r['evidence']['diag']
    mv = e(P['aligned'].format(v=_fmt(al['shift_len'], um))) + (f" <!--x-->{e(P['aligned2'].format(r=_fmt(al['residual'], um)))}<!--/x-->" if al.get('residual') is not None else '') if al.get('applied') else _fmt(pos.get('offset'), um)
    out.append(('G4', e(I['G4']), mv, '0', _fmt(al['shift_len'] if al.get('applied') else pos.get('offset'), um), P['diag1'].format(v=_fmt(0.01 * dg, um)), _judge(r, ('OFFSET', 'ALIGN_SHIFT'))))
    ps = r.get('part_shift') or []
    if ps:
        w = max(ps, key=lambda p: p['pct_part'])
        out.append(('G5', e(I['G5']) + f" <span class=s>'{e(str(w['name']))}'</span>", _fmt(w['shift'], um) + f" <span class=s>({w['pct_part']:.1f}%)</span>", '0', '+' + _fmt(w['shift'], um), P['part2'], _judge(r, ('PART_SHIFT',))))
    tp = r.get('topology')
    if tp:
        a_, b_ = tp['orig']['tunnels'], tp['result']['tunnels']; c_, n_ = int(tp.get('closed') or 0), int(tp.get('new') or 0)
                                                                                            
        mv = e(P['g6meas'].format(c=c_, n=n_)) + f"<br><span class=s>{e(P['g6vis'].format(a=a_, b=b_))}</span>"
        out.append(('G6', e(I['G6']), mv, '0 · 0', f'+{c_ + n_}' if c_ + n_ else '0', '0', _judge(r, ('HOLE_CLOSED', 'HOLE_NEW'))))
    sp = (r.get('structure') or {}).get('parts')
    psf = next((f for f in r['flags'] if f['code'] in ('PART_SPLIT', 'PART_MERGE')), None)                                                           
    if psf:
        a7, b7 = psf['args']['orig'], psf['args']['result']
        out.append(('G7', e(I['G7']), f'{b7:,}', f'{a7:,}', f'{b7 - a7:+,d}', '0', 'warn'))
    elif sp:
        out.append(('G7', e(I['G7']), str(sp[1]), str(sp[0]), f'{sp[1] - sp[0]:+d}', '0', 'fail' if any(f['code'] == 'MISSING' for f in r['flags']) else ('pass_' if sp[0] == sp[1] else 'ref')))
    cl = r.get('clearance') or {}                                                                                                                            
    if cl and any(f['code'] == 'CLEARANCE' for f in r['flags']):
        from .core import CLEARANCE_FAIL_PCT
        j8 = _judge(r, ('CLEARANCE',)) if r.get('preset') == 'simulation' else 'ref'
        out.append(('G8', e(I['G8']), e(P['g8meas'].format(a=f"{cl['closer_pct']:.1f}", b=f"{cl['wider_pct']:.1f}", c=f"{cl['new_contact_pct']:.1f}")), '0%',
                    _z(f"+{cl['closer_pct']:.1f}%"), (P['g8tol'].format(f=CLEARANCE_FAIL_PCT) if r.get('preset') == 'simulation' else P['g8ref']), j8))
    inf = r.get('info')
    if inf and inf.get('score') is not None:
        out.append(('I1', e(I['I1']), f"{inf['score']:.1f}", '100', _z(f"{inf['score'] - 100:+.1f}"), '≥ 95', {'합격': 'pass_', '검토': 'warn', '불합격': 'fail'}.get(inf.get('verdict'), 'ref')))
    ms = r.get('mass')
    if ms and not ms.get('skipped_open') and ms.get('closed_orig') and ms.get('closed_result'):
        j = _judge(r, ('MASS_PROPS',)); mv = _z(f"{ms['volume_change_pct']:+.2f}%")                                                                  
        if r.get('preset') != 'simulation':
            j = 'ref'; mv += f"<br><span class=s>{e(P['m1ref'])}</span>"
        out.append(('M1', e(I['M1']), mv, '0%', _z(f"{ms['volume_change_pct']:+.2f}%"), '±2.00%', j))
    for rid, key, code in (('V1', '6_shape_visual', 'LOW_SHAPE_VISUAL'), ('C1', '7_texture_visual', 'LOW_TEXTURE_VISUAL')):                                   
        d = m.get(key)
        if d and d.get('score') is not None:
            out.append((rid, e(I[rid]), f"{d['score']:.1f}", '100', _z(f"{d['score'] - 100:+.1f}"), '—', _judge(r, (code,))))
    if r.get('physics'):                                                                                        
        from . import physcheck as PC
        out += PC.rows(r['physics'], lg, e)
    mc = r.get('max_check')
    if mc:
        out.append(('X1', e(I['X1']), _fmt(mc['value'], um) + f"<br><span class=s>{e(P['same'])}: {_fmt(mc['at_main'], um)}</span>", _fmt(mc['main'], um),
                    ('−' if mc['diff'] >= 0 else '+') + _fmt(abs(mc['diff']), um), '±' + _fmt(mc['tol'], um), 'pass_' if mc['agree'] else 'warn'))
    return out


def flag_order(flags):
    """판정 이유 목록 순서(묶음 17): 진짜 원인(derived 아님)·심한 것 먼저 최대 3개 + 나머지. views.py '고칠 곳' 표도 이 순서를 씀"""
    fs = sorted(flags, key=lambda f: (bool(f.get('derived')), {'치명': 0, '주의': 1}.get(f['level'], 2)))
    top = [f for f in fs if not f.get('derived')][:3] or fs[:3]
    ids = {id(f) for f in top}
    return top, [f for f in fs if id(f) not in ids]


def score_text(P, r, lg):
    """Score line of page 1. A fully missing part has no surface left to score, so the line says the score leaves it out."""
    t = P['score'].format(s=r['fidelity'])
    n = sum(1 for c in (r.get('collapsed_parts') or {}).values() if c.get('kind') == '사라짐')
    if not n: return t
    note = {'ko': f'(겉면이 맞는 정도 — 빠진 부품 {n}개는 이 점수에 들어 있지 않음. 판정이 우선)',
            'ja': f'（表面の一致度 — なくなった部品{n}個はこのスコアに含まれません。判定を優先）'}.get(
            lg, f'(surface match only — {n} missing part{"s are" if n > 1 else " is"} not in this score; the verdict decides)')
    return t[:t.index('/ 100') + 5] + ' ' + note


def red_text(t, lg, o, z, pct):
    """Face count change. A few faces out of many rounds to 0.0%, so show the number instead of "no change"."""
    n = o - z
    if n <= 0 or round(pct, 1) != 0: return t["red"].format(p=pct)
    return {'ko': f'면 {n:,}개 감소', 'ja': f'{n:,}面削減'}.get(lg, f'{n:,} fewer face{"s" if n > 1 else ""}')


def verdict_reason(r, lg):
    P = P1[lg]
    for lv in ('치명', '주의'):
        f = next((f for f in r['flags'] if f['level'] == lv), None)
        if f:
            return flag_text_r(f, lg, r)
    if r['fidelity'] < 75: return P['sfail'].format(s=r['fidelity'])
    if r['fidelity'] < 90: return P['swarn'].format(s=r['fidelity'])
    return P['ok']


def scenes(r, k=3, size=320):                                             
    """문제 장면(11/13 차이큰샘플의 '같은 카메라 원본 | 결과' 방식을 엔진 안으로): 가장 많이 다른 곳마다 같은 카메라·같은 확대.
    회색 음영 + 상대 표면과 다른 곳을 빨강으로(그곳 차이의 40%부터 진해짐). Open3D 광선(CPU), 외부 프로그램 없음."""
    import open3d as o3d
    e = r['_err']; hs = (r.get('hotspots') or [])[:k]
    if not hs: return []
    def scene(V, F):
        s = o3d.t.geometry.RaycastingScene(); s.add_triangles(o3d.core.Tensor(V.astype(np.float32)), o3d.core.Tensor(F.astype(np.uint32))); return s
    sA, sB = e.get('scA'), e.get('scB')                                                                      
    if sA is None: sA = scene(e['VA'], e['FA'])
    if sB is None: sB = scene(e['VB'], e['FB'])
    VA, FA = e['VA'], e['FA']; tree = cKDTree(VA[FA].mean(1)); out = []; diag = e['diag']
    for h in hs:
        p = np.asarray(h['pos'], float); f0 = FA[tree.query(p)[1]]; n = np.cross(VA[f0[1]] - VA[f0[0]], VA[f0[2]] - VA[f0[0]]); n = n / (np.linalg.norm(n) or 1)
        w = max(0.04 * diag, 6 * h['dist'])
                                                                               
        from .render import DIRS
        cands = [n + 0.35 * np.array([0.3, -0.5, 0.6])] + [np.asarray(v, float) for v in DIRS]
        best = None
        for ci, c_ in enumerate(cands):
            c_ = c_ / np.linalg.norm(c_); ray = o3d.core.Tensor(np.r_[p + c_ * 3 * w, -c_][None].astype(np.float32))
            th = float(sA.cast_rays(ray)['t_hit'].numpy()[0])
            if np.isfinite(th) and abs(th - 3 * w) < 0.05 * w:
                sc_ = abs(float(n @ c_)) + (0.2 if ci == 0 else 0)
                if best is None or sc_ > best[0]: best = (sc_, c_)
        d = best[1] if best else cands[0] / np.linalg.norm(cands[0])
        up = np.array([0, 1.0, 0]) if abs(d[1]) < 0.9 else np.array([0, 0, 1.0]); x = np.cross(up, d); x /= np.linalg.norm(x); y = np.cross(d, x)   # 0.2.1 I-211: y was missing since 0.1.0, so problem-scene pictures never rendered                                                                            
        g = (np.arange(size) + .5) / size * 2 - 1; gx, gy = np.meshgrid(g * w, -g * w)
        O = p + d * 3 * w + gx[..., None] * x + gy[..., None] * y; O2 = O.reshape(-1, 3)
        rays = o3d.core.Tensor(np.concatenate([O2, np.broadcast_to(-d, O2.shape)], -1).astype(np.float32))
        imgs = []
        for S, other in ((sA, sB), (sB, sA)):
            hit = S.cast_rays(rays); t = hit['t_hit'].numpy(); ok = np.isfinite(t)
            nn = hit['primitive_normals'].numpy(); sh = 0.72 + 0.28 * np.abs(nn @ d)
            dist = np.zeros(len(t))
            if ok.any(): dist[ok] = other.compute_distance(o3d.core.Tensor((O2[ok] - d * t[ok, None]).astype(np.float32))).numpy()
            a = np.clip((dist / max(h['dist'], 1e-12) - 0.4) / 0.6, 0, 1)
            col = np.stack([200 + 30 * a, 203 - 160 * a, 208 - 168 * a], 1) * sh[:, None]
            img = np.full((size * size, 3), 246.0); img[ok] = col[ok]; img = img.reshape(size, size, 3).astype(np.uint8)
            c = size // 2; rr = max(6, int(size * 0.08)); yy, xx = np.ogrid[:size, :size]
            img[np.abs(np.hypot(yy - c, xx - c) - rr) < 1.3] = (37, 52, 138); imgs.append(img)
        out.append((np.hstack([imgs[0], np.full((size, 6, 3), 255, np.uint8), imgs[1]]), h))
    return out


def page1(r, lg, sc):
    """첫 장 HTML(표지 바로 아래). sc = scenes() 결과."""
    P = P1[lg]; e = lambda s: html.escape(str(s)); um = r.get('unit_m')
    vk = {'합격': 'pass_', '검토': 'warn', '불합격': 'fail'}[r['verdict']]; vt = P['J'][vk]
    JC = dict(pass_='pass', warn='warn', fail='fail', ref='ref')                                                   
    trs = ''.join(f"<tr class=j-{JC[j]}><td class=om-id>{e(i)}</td><td>{n}</td><td class=num>{m}</td><td class=num>{e(nom)}</td><td class=num>{e(dv)}</td><td class=num>{e(tl)}</td>"
                  f"<td><b class='om-j om-j--{JC[j]}'>{e(P['J'][j])}</b></td></tr>" for i, n, m, nom, dv, tl, j in rows(r, lg))
    al = r.get('alignment') or {}
    aline = ''
    if al.get('applied'):
        aline = f"<p class=s>{e(P['align'].format(v=_fmt(al['shift_len'], um), ax=P['axis'].get(al.get('axis'), al.get('axis')), u=format(al.get('unit_scale', 1), 'g'), r=_fmt(al.get('residual'), um)))}</p>"
    mth = P['method'].get(r['metrics']['2_max_shape_error'].get('method'), '')
    if sc:
        figs = ''.join(f"<figure><img src=\"data:image/png;base64,{_b64(im)}\"><figcaption>{e(P['cap'].format(i=i + 1, v=_fmt(h['dist'], um)))}</figcaption></figure>" for i, (im, h) in enumerate(sc))
    else:
        mx = r['metrics']['2_max_shape_error']; figs = f"<p><b>{e(P[('novis_miss' if any(c.get('kind') == '사라짐' for c in r['collapsed_parts'].values()) else 'novis_coll') if r.get('collapsed_parts') else ('novis' if r.get('verdict') == '합격' else 'novis_rev')].format(v=_fmt(mx['value'], um), p=mx['pct_part']))}</b></p>"
    rp = r.get('repro') or {}
    return (f"<section class=p1><h3>{e(P['pg'])}</h3><div id=verdict-line class='vline v-{JC[vk]}'><b class=vword>{e(vt)}</b><span class=vreason>{e(verdict_tag(r, lg).strip(' ()（）') + ' · ' if verdict_tag(r, lg) else '')}{e(verdict_reason(r, lg))}</span></div>"
            f"<p class=s>{e(score_text(P, r, lg))}</p>"
            f"<table class=ind><tr>{''.join(f'<th class=num>{e(x)}</th>' if 2 <= i_ <= 5 else f'<th>{e(x)}</th>' for i_, x in enumerate(P['head']))}</tr>{trs}</table>"
            f"<p class=s>{e(mth)}</p>{aline}"
            f"<h3 id=problem-scenes>{e(P['scenes'])}</h3>{figs}"
            f"<p class=s>{e(P['fp'])}: <b>{e(rp.get('id', '—'))}</b> · {e(P['fpn'])}</p></section><div id=page1-end class=pgbrk></div>")


                                                                           
_WH = {'ko': (('왼쪽', '', '오른쪽'), ('아래', '', '위'), ('뒤', '', '앞'), '모델 {w}', '모델 가운데', '{p} 근처'),
       'en': (('left', '', 'right'), ('lower', '', 'upper'), ('back', '', 'front'), '{w} of the model', 'middle of the model', 'near {p}'),
       'ja': (('左', '', '右'), ('下', '', '上'), ('奥', '', '手前'), 'モデルの{w}', 'モデルの中央', '{p} の近く')}


def where_html(v, lg, e=html.escape):
    W = _WH[lg]; b = v.get('box')
    if not b: return e(str(v.get('center', '—')))
    t3 = lambda x: 0 if x < 0.34 else (2 if x > 0.66 else 1)
    ws = [W[i][t3(b[k])] for i, k in ((1, 1), (0, 0), (2, 2))]; ws = [w for w in ws if w]
    sep = '·' if lg != 'en' else ' '
    txt = W[3].format(w=sep.join(ws)) if ws else W[4]
    svg = (f"<svg width=40 height=28 viewBox='0 0 40 28' style='vertical-align:middle;margin-right:4px'><rect x=1 y=1 width=38 height=26 fill='none' stroke='#9aa3b2' stroke-dasharray='2 2'/>"
           f"<circle cx='{1 + 38 * b[0]:.1f}' cy='{27 - 26 * b[1]:.1f}' r=3.2 fill='#b3261e'/></svg>")
    extra = f"<br><span class=s>{e(W[5].format(p=v['near']))}</span>" if v.get('near') else ''
    return f"{svg}{e(txt)}{extra}"


def web_page1(r, langs=('ko', 'en', 'ja')):
    """rd7: 웹 리포트(인터랙티브)가 PDF 첫 장과 같은 표를 그리도록 — 언어별 판정 줄·표·측정 방법·정렬 줄 + 표 줄마다 3D 위치(있을 때).
    표 칸은 rows()가 이미 이스케이프한 HTML 조각(사용자 글자는 글자로만). 계산식(가중치·곡선)은 넣지 않음."""
    um = r.get('unit_m'); hot = r.get('hotspots') or []; ps = r.get('part_shift') or []
    pos = {}
    if hot: pos['G1'] = pos['X1'] = hot[0]['pos']
    if ps: pos['G5'] = max(ps, key=lambda p: p['pct_part'])['center']
    miss = [v for v in (r.get('collapsed_parts') or {}).values() if v.get('kind') == '사라짐']                            
    if miss: pos['G7'] = miss[0]['center']
    out = {}
    for lg in langs:
        P = P1[lg]; al = r.get('alignment') or {}
        aline = P['align'].format(v=_fmt(al['shift_len'], um), ax=P['axis'].get(al.get('axis'), al.get('axis')), u=format(al.get('unit_scale', 1), 'g'), r=_fmt(al.get('residual'), um)) if al.get('applied') else ''
        mx = r['metrics']['2_max_shape_error']
        out[lg] = dict(head=P['head'], J=P['J'], reason=verdict_reason(r, lg), score=score_text(P, r, lg),
                       method=P['method'].get(mx.get('method'), ''), align=aline, fp=P['fp'], fpn=P['fpn'], scenes=P['scenes'],
                       novis=P[('novis_miss' if any(c.get('kind') == '사라짐' for c in r['collapsed_parts'].values()) else 'novis_coll') if r.get('collapsed_parts') else ('novis' if r.get('verdict') == '합격' else 'novis_rev')].format(v=_fmt(mx['value'], um), p=mx['pct_part']),
                       cap=[P['cap'].format(i=i + 1, v=_fmt(h['dist'], um)) for i, h in enumerate(hot[:3])],
                       rows=[dict(id=i, item=n, meas=m, nom=nom, dev=dv, tol=tl, j=j) for i, n, m, nom, dv, tl, j in rows(r, lg)])
    return dict(lang=out, pos=pos, repro=(r.get('repro') or {}).get('id'),
                parts=[dict(name=str(p['name']), mm=None if um is None else round(1000 * p['shift'] * um, 4), pct=round(p['pct_part'], 2), center=p['center']) for p in ps[:50]])


def write(r, outdir, work='', no='OM-DRAFT', langs=('ko',), sample_id=None, setting=None):
    """work: 'PM AutoTwin Studio 경량화 결과' 처럼 제품 결과 이름(단독 검증이면 빈칸). no: 납품 때 brand.issue() 번호.
    langs: 'ko' → report.html, 'en' → report_en.html, 'ja' → report_ja.html (2.9.7). 돌려주는 값 = 첫 언어 파일 경로."""
    os.makedirs(outdir, exist_ok=True)
    pub = {k: v for k, v in r.items() if not k.startswith('_')}
    json.dump(pub, open(os.path.join(outdir, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    if 'en' in langs:   # 0.2.1: English values (verdict, levels, flag sentences) for English users; report.json stays the checked original (fingerprint)
        from omnimetric.cli import en_view
        json.dump(en_view(r), open(os.path.join(outdir, 'report_en.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    hm = heatmap(r['_err']); Image.fromarray(hm).save(os.path.join(outdir, 'heatmap.png'))
    try: sc = scenes(r)                                                                           
    except Exception: sc = []
    for i, (im, _) in enumerate(sc): Image.fromarray(im).save(os.path.join(outdir, f'scene_{i + 1}.png'))
    paths = []
    for lg in langs:
        p = os.path.join(outdir, 'report.html' if lg == 'ko' else f'report_{lg}.html')
        open(p, 'w', encoding='utf-8').write(_page(r, lg, hm, work, no, sc, sample_id, setting)); paths.append(p)
    return paths[0] if paths else None


HERO_T = {'ko': '동그라미: {p} · 주황 = 결과에서 없어지거나 달라진 곳 · 아래: 같은 자리 {z}배 확대',
          'en': 'Circled: {p} · orange = missing or changed in the result · bottom: the same spot enlarged {z}x',
          'ja': '丸印：{p}・オレンジ＝結果で欠落・変化した箇所・下：同じ位置を{z}倍に拡大'}


def _phys_section(r, lg):
    if not r.get('physics'): return ''
    from . import physcheck as PC
    return PC.section(r['physics'], lg)


_SHA = {}


def _sha_full(path, short):
    """PM OmniMetric"""
    if (path, short) not in _SHA:
        full = short
        try:
            h = hashlib.sha1()
            with open(path, 'rb') as f:
                for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
            full = h.hexdigest() if h.hexdigest().startswith(str(short)) else short
        except OSError: pass
        _SHA[(path, short)] = full
    v = _SHA[(path, short)]
    return html.escape(v[:20]) + '<wbr>' + html.escape(v[20:]) if len(v) > 20 else html.escape(str(v))


def _note_text(n, um=None, hd=None):
    """'표면 전체를 빠짐없이 재서'가 G1 '상한 미확정'과 반대로 읽히던 것 — 실측 최대라는 뜻만 남기고 G1 줄을 가리킨다."""
    head = '최대 오차: 표면 전체를 빠짐없이 재서 '
    mm = (lambda m: _fmt(float(m.group(1)), um)) if um else None                                                        
    if n.startswith(head):
        body = n[len(head):]
        if mm:                                                                           
            body = re.sub(r'(-?\d+(?:\.\d+)?(?:e[-+]?\d+)?)', lambda m: _fmt(hd, um) if hd and abs(float(m.group(1)) - hd) <= 1e-3 * hd else mm(m), body)
        return '최대 오차: 표본 밖 지점까지 더 재서 찾은 측정 최대 ' + body + ' — 계산 상한 설명은 부록 · G1 범위(검수형 3쪽, 엔지니어 보기 판정 표 아래)'
    if mm and n.startswith('자동 맞춤 적용:'): n = re.sub(r'위치 이동 (-?\d+(?:\.\d+)?(?:e[-+]?\d+)?)\(원본 단위\)', lambda m: '위치 이동 ' + mm(m), n)
    return n


def _unit_box(r, lg, e):
    """0.1.1: 고른 단위로 읽은 크기가 말이 안 되면 맨 위 노란 칸(모든 보기 탭에 보임). 판정·report.json 그대로."""
    box = lambda h, b: (f"<div class=om-unitchk role=alert style=\"margin:12px 0;padding:10px 14px;background:#fff4d6;border-left:5px solid #b45309;border-radius:4px\">"
                        f"<b>{e(h)}</b> — {e(b)}</div>\n")
    t = unit_check_text(unit_check(r), lg); o = order_text(r, lg)
    jb = judge_text(r, lg)
    jbox = (f"<div class=om-judge role=note style=\"margin:12px 0;padding:10px 14px;background:#e8f5e9;border-left:5px solid #1a7f37;border-radius:4px\"><b>{e(jb[0])}</b> — {e(jb[1])}</div>\n") if jb else ''
    return jbox + (box(*t) if t else '') + (box(*o) if o else '')


JUDGE_T = {'en': ('Pass (by your tolerance)', 'You asked to judge by your tolerance of {tol:g} mm. Nothing critical was found and every measured point is within it (largest {mx:.3f} mm), so this is a pass even though the overall score is {fid:.1f} (by score alone: {vs}). Check in the report that only the places you meant to change moved.',
                   'not applied', 'You asked to judge by your tolerance of {tol:g} mm, but it could not decide the verdict ({why}); the usual rule was used.'),
           'ko': ('합격(허용 오차 기준)', '허용 오차 {tol:g} mm 기준으로 판정해 달라고 하셨습니다. 치명 문제가 없고 잰 점이 모두 그 안이라(최대 {mx:.3f} mm), 전체 점수가 {fid:.1f}점이어도 합격입니다(점수만으로는 {vs}). 바꾸려던 곳만 움직였는지 리포트에서 확인하세요.',
                  '적용 안 됨', '허용 오차 {tol:g} mm 기준 판정을 요청하셨지만 적용할 수 없어({why}) 기본 규칙으로 판정했습니다.'),
           'ja': ('合格（許容差基準）', '許容差 {tol:g} mm で判定する指定です。重大な問題がなく、測った点がすべてその範囲内（最大 {mx:.3f} mm）のため、総合点が {fid:.1f} でも合格です（点数だけなら {vs}）。変えるつもりの箇所だけが動いたか、レポートで確認してください。',
                  '適用されず', '許容差 {tol:g} mm での判定が指定されましたが、適用できなかったため（{why}）通常の規則で判定しました。')}
JUDGE_WHY = {'en': dict(outside='some points are outside the tolerance', border='the largest distance could not be confirmed within it', critical='a critical problem was found', no_unit='the files have no unit', no_tolerance='no tolerance was given'),
             'ko': dict(outside='허용 오차를 넘는 점이 있음', border='가장 큰 차이를 허용 오차 안으로 확정하지 못함', critical='치명 문제가 있음', no_unit='파일에 단위가 없음', no_tolerance='허용 오차가 없음'),
             'ja': dict(outside='許容差を超える点がある', border='最大差を許容差内と確定できない', critical='重大な問題がある', no_unit='ファイルに単位がない', no_tolerance='許容差の指定がない')}
VS_T = {'en': {'합격': 'pass', '검토': 'review', '불합격': 'fail'}, 'ko': {'합격': '합격', '검토': '검토', '불합격': '불합격'}, 'ja': {'합격': '合格', '검토': '要確認', '불합격': '不合格'}}


def judge_text(r, lg):
    """0.2 (B, 대표님 12/16): --judge-by-tol 결과 칸(켰을 때만)."""
    j = r.get('judge'); tl = r.get('tolerance') or {}
    if not j: return None
    T = JUDGE_T.get(lg, JUDGE_T['en'])
    if j.get('applied'):
        return T[0], T[1].format(tol=tl.get('tol_mm') or 0, mx=tl.get('max_mm') or 0, fid=r.get('fidelity') or 0, vs=VS_T.get(lg, VS_T['en']).get(j.get('verdict_by_score'), ''))
    return T[2], T[3].format(tol=tl.get('tol_mm') or 0, why=JUDGE_WHY.get(lg, JUDGE_WHY['en']).get(j.get('reason'), j.get('reason')))


STUDIO_T = {'ko': '고쳐야 하거나, 고객 규모 파일을 확인해야 하나요?', 'en': 'Need to fix it, or check customer-scale files?',
            'ja': '修正が必要、または顧客規模のファイルを確認したいですか？'}
STUDIO_URL = 'https://studio.pmautotwin.com'


def studio_line(r, lg):
    """0.2.1: one closing line with a link, only when the verdict is review or fail (never on pass). HTML only; report.json unchanged."""
    if r.get('verdict') not in ('검토', '불합격'):
        return ''
    return (f"<p class=om-studio style='margin:14px 0 6px;font-size:var(--om-fs-sm,13px)'>{html.escape(STUDIO_T.get(lg, STUDIO_T['en']))} "
            f"<a href='{STUDIO_URL}' target=_blank rel=noopener>PM AutoTwin Studio → {STUDIO_URL}</a></p>")


def verdict_tag(r, lg):
    """판정 글자 뒤 꼬리표: 합격(허용 오차 기준)."""
    if not (r.get('judge') or {}).get('applied'): return ''
    return {'ko': ' (허용 오차 기준)', 'ja': '（許容差基準）'}.get(lg, ' (by your tolerance)')


ORDER_T = {'en': ('Are the files in the right order?', 'The result has more parts than the original ({a} → {b}) and no part is missing. If the two files were swapped, put the complete original first and check again.'),
           'ko': ('파일 순서를 확인하세요', '결과 쪽 부품이 원본보다 많고({a} → {b}) 빠진 부품은 없습니다. 두 파일을 바꿔 넣으셨다면 부품이 다 있는 원본을 첫 번째(왼쪽)에 넣고 다시 확인하세요.'),
           'ja': ('ファイルの順序を確認してください', '結果の部品数が元モデルより多く（{a} → {b}）、欠けた部品はありません。2つのファイルを逆に入れた場合は、部品がそろった元モデルを先（左）にして再確認してください。')}


def order_text(r, lg):
    """0.1.1: 결과 쪽 부품이 더 많고 사라진 부품이 없으면 두 파일을 바꿔 넣었을 수 있음(화면 알림 전용, 판정 그대로)."""
    p = (r.get('structure') or {}).get('parts') or [None, None]
    miss = any(c.get('kind') == '사라짐' for c in (r.get('collapsed_parts') or {}).values())
    extra = any(f.get('code') == 'EXTRA' for f in r.get('flags') or [])   # shapes added, not only meshes split
    if not (isinstance(p[0], int) and isinstance(p[1], int) and p[1] > p[0]) or miss or not extra: return None
    h, b = ORDER_T.get(lg, ORDER_T['en'])
    return h, b.format(a=p[0], b=p[1])


def _page(r, lg, hm, work, no, scn=(), sample_id=None, setting=None):
    from . import brand as BR
    e = lambda s: html.escape(str(s))
    t = TX[lg]; ko = lg == 'ko'; I = None if ko else _i18n()
    P = (lambda k, d='': d) if ko else (lambda k, d='': I['page'][lg].get(k, d))
    R = None if ko else I['run'][lg]
    m = r['metrics']; W = r['weights_used']; um = r.get('unit_m')
    rows = []
    for (key, sk, nm, _), ex in zip(NAMES, t['ex']):
        nm = nm if ko else P('m.' + sk, nm)
        d = m.get(key)
        if d is None:
            rows.append(f'<tr><td>{e(nm)}</td><td colspan=2 class=na>{e(t["na"] if ko else t["na"].format(na=R["na"]))}</td><td>{e(ex)}</td></tr>'); continue
        sc = d['score']; w = W.get(sk, 0)
        U = (lambda x: _fmt(x, um)) if um else (lambda x: f"{x:.4g} {t['unit']}")                                   
        if key == '1_mean_shape_error': val = f"{d['pct_part']:.4f}% <span class=s>({U(d['value'])})</span>"
        elif key == '2_max_shape_error':
            val = f"{d['pct_part']:.3f}% <span class=s>({U(d['value'])}" + (f" · {t['p95']} {U(d['p95'])}" if d.get('p95') is not None else '') + ")</span>"
            if unit_note(r, lg): val += f"<br><span class=s>{e(unit_note(r, lg, d['value']))}</span>"
        elif key in ('3_points_within_tol', '4_f1'): val = ' / '.join(f'{e(k)}: {v:.2f}%' for k, v in d.items() if k != 'score')
        elif key == '5_normal':
            ep = '—' if d['edge_preservation'] is None else f"{d['edge_preservation']:.2f}%"
            val = t['normal'].format(s=d['similarity'], a=d['mean_angle_deg'], h=d['pnwe_pct'], e=ep, f=d['flipped_pct'])
        elif key == '6_shape_visual': val = t['sv'].format(s=d['ssim'], i=d['iou'] * 100, v=d['views'])
        else: val = t['tv'].format(m=d['mean_deltaE'], p=d['p95_deltaE'], j=d['pct_over_JND'])
        bar = f'<div class=bar><i style="width:{max(0,min(100,sc)):.1f}%"></i></div>'
        rows.append(f'<tr><td><b>{e(nm)}</b></td><td>{val}</td><td class=num>{sc:.1f}{bar}</td><td>{e(ex)}</td></tr>')
    lvl = (lambda f: f['level']) if ko else (lambda f: R['level'].get(LEVEL_KEY.get(f['level']), f['level']))
    def _li(f):
        d = f' <span class=s>({e(MORE_T.get(lg, MORE_T["en"])[1])})</span>' if f.get('derived') else ''
        return f'<li><span class=lv style="background:{LEVEL_COL.get(f["level"], "#1a56db")}">{e(lvl(f))}</span> {e(flag_text_r(f, lg, r))}{d}</li>'
    _top, _rest = flag_order(r['flags'])
    flags = (''.join(_li(f) for f in _top) + (f'<li class=more><details><summary>{e(MORE_T.get(lg, MORE_T["en"])[0].format(n=len(_rest)))}</summary><ul>'
             + ''.join(_li(f) for f in _rest) + '</ul></details></li>' if _rest else '')) or f'<li>{e(t["none"])}</li>'
    kind = (lambda k: k) if ko else (lambda k: R['kind'].get(KIND_KEY.get(k), k))
    parts = ''.join(f'<tr><td>{e(v.get("part") or "#" + str(c))}</td><td>{e(kind(v.get("kind","")))}</td><td>{e(v["pct_of_part"])}%</td><td>{_fmt(v["max_err"], um)}</td><td>{_fmt(v["local_size"], um)}</td><td>{_fmt(v["part_size"], um)}</td><td>{where_html(v, lg, e)}</td></tr>'
                    for c, v in r['collapsed_parts'].items())
    shapes = r['_imgs'].get('shape', [])
    if shapes:
        sv = m['6_shape_visual']; order = sorted(range(len(shapes)), key=lambda i: (-int((np.abs(shapes[i][0].astype(int) - shapes[i][1].astype(int)).max(2) > 12).sum()), -int((shapes[i][0].min(2) < 240).sum())))   # 0.2.1 I-211: view where the change shows most, then the biggest (view 0 was a tall arm seen from the top)
        pick = order[:2] + ([sv['worst_view']] if sv['worst_view'] not in order[:2] else [])
        hv = hero_view(r) or {}; bi = hv.get('i', pick[0])                                                            
        if bi != pick[0]: pick = list(dict.fromkeys([bi, sv['worst_view']] + order[:2]))[:3]
        img = lambda i: hv['pair'] if (i == bi and hv.get('pair') is not None) else np.hstack([shapes[i][0], shapes[i][1]])
        views = ''.join(f'<figure><img src="data:image/png;base64,{_b64(img(i))}"><figcaption>{e(t["view"].format(i=i+1))}</figcaption></figure>' for i in pick)
        if hv.get('hero') is not None:
            nm = [x for x in hv['names'] if x]; ks = {kind(k) for k in hv['kinds'] if k}
            who = ', '.join(nm[:3]) + (f' +{len(nm) - 3}' if len(nm) > 3 else '') + (f" ({', '.join(sorted(ks))})" if ks else '')
            cap = HERO_T.get(lg, HERO_T['en']).format(p=who, z=f"{hv['zoom']:.0f}")
            if hv.get('cut'): cap += {'ko': ' · 가까이 가린 벽은 빼고 그림', 'ja': '・手前を遮る面は省略'}.get(lg, ' · surfaces in front of it are left out')
            views = f'<!--om-hero data:image/png;base64,{_b64(hv["hero"])} {e(cap)}-->' + views                              
    else: views = f'<p class=na>{e(t["noview"])}</p>'
    inp = r['inputs']; vc = {'합격': 'var(--om-pass)', '검토': 'var(--om-warn)', '불합격': 'var(--om-fail)'}[r['verdict']]
    vtxt = r['verdict'] if ko else R['verdict'][VERDICT_KEY[r['verdict']]]
    vtxt += verdict_tag(r, lg)
    hd_ = m['2_max_shape_error']['value']
    notes = ''.join(f'<li>{e(_note_text(n, um, hd_))}</li>' for n in r['notes']) or f'<li>{e(t["none"])}</li>'
    O, Z = inp['original'], inp['optimized']
    inst = lambda x: x.get('tris_unique') is not None and x['tris_unique'] < x.get('tris_file', x['tris'])                                            
    uq = lambda x: f'<br><span class=s>{e(t["uq"].format(n=x["tris_unique"]))}</span>' if inst(x) else ''
    preset = {'general': '일반', 'simulation': '시뮬레이션', 'visual': '시각'}.get(r['preset'], r['preset']) if ko else R['preset'].get(r['preset'], r['preset'])                           
    sub = t['sub'].format(p=preset) if ko else t['sub'].format(p=preset, same=R['same'])
    cover_title = P1[lg]['cover']                                                                                                
    comp, smp, why, mtr, mapt = (t['comp'], t['smp'], t['why'], t['metrics'], t['map']) if ko else (R['meta'][3], R['samples'], t['why'], P('rep.metrics', '8 metrics'), t['map'])
    orig_l, res_l = (t['orig'], t['res']) if ko else (R['meta'][0], R['meta'][1])
    imp = r['importance']
    wko = (work.get('ko') or '') if isinstance(work, dict) else (work or '')
    wk = (work.get(lg) or wko) if isinstance(work, dict) else (wko if ko else WORK_TX.get(wko, {}).get(lg, wko))
    wbase = wko.split(' 결과')[0].rsplit(' ', 1)[0] if wko else ''
    foot = (({'ko': '작업 ', 'en': 'Work ', 'ja': '作業 '}[lg] + wbase) if wbase else '')
    TOK = tokens_css(); BRCSS = BR.CSS
    yn = lambda b: {'ko': ('있음', '없음'), 'en': ('yes', 'no'), 'ja': ('あり', 'なし')}[lg][0 if b else 1]
    page = f'''<!doctype html><html lang={t["lang"]}><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>{e(cover_title)}</title>
<style>{TOK}
body{{font-family:var(--om-font);font-size:var(--om-fs-base);line-height:var(--om-lh);margin:0;background:var(--om-bg);color:var(--om-text);word-break:keep-all;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
html[lang=ja] body{{font-family:var(--om-font-ja)}}
main{{padding:var(--om-s5) var(--om-s6) var(--om-s6);max-width:1080px;margin:0 auto}}
section{{background:var(--om-surface);border:1px solid var(--om-line);border-radius:var(--om-r3);padding:var(--om-s5);margin-bottom:var(--om-s4)}}
h3{{font-size:var(--om-fs-md);margin:0 0 var(--om-s3);letter-spacing:-.01em}}
table{{border-collapse:collapse;width:100%;font-size:var(--om-fs-sm)}}td,th{{border-bottom:1px solid var(--om-line);padding:7px 8px;text-align:left;vertical-align:top}}
th{{color:var(--om-text-3);font-weight:600;font-size:var(--om-fs-xs)}}
.num{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}.bar{{height:4px;background:var(--om-sunken);border-radius:2px;margin-top:4px}}.bar i{{display:block;height:4px;background:var(--om-chart-1);border-radius:2px}}
.s{{color:var(--om-text-3);font-size:var(--om-fs-xs)}}.na{{color:var(--om-text-3)}}.lv{{color:#fff;border-radius:3px;padding:1px 6px;font-size:var(--om-fs-xs);margin-right:6px}}li.more{{list-style:none;margin-top:4px}}li.more summary{{cursor:pointer;color:var(--om-text-3);font-size:var(--om-fs-xs)}}
figure{{display:inline-block;margin:6px}}figure img{{max-width:520px;border:1px solid var(--om-line);border-radius:var(--om-r2)}}figcaption{{font-size:var(--om-fs-xs);color:var(--om-text-3)}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;font-size:var(--om-fs-sm)}}.grid b{{font-variant-numeric:tabular-nums}}
.om-cover{{background:var(--om-surface);padding:18px 32px 6px;border-bottom:1px solid var(--om-line)}}.om-cover>div{{max-width:1016px;margin:0 auto}}{BRCSS}
.p1{{border-top:3px solid var(--om-navy)}}.views figure{{width:32%;margin:0 0 6px;vertical-align:top}}.views figure img{{width:100%;max-width:100%}}
.vline{{display:flex;align-items:baseline;gap:12px;font-size:var(--om-fs-md);margin:2px 0 4px;padding:12px 14px;border-radius:var(--om-r2);background:var(--om-sunken)}}
.vword{{font-size:var(--om-fs-xl);line-height:1;font-weight:800;letter-spacing:-.02em}}.vreason{{color:var(--om-text-2)}}
.v-pass{{background:var(--om-pass-bg)}}.v-pass .vword{{color:var(--om-pass)}}.v-warn{{background:var(--om-warn-bg)}}.v-warn .vword{{color:var(--om-warn)}}.v-fail{{background:var(--om-fail-bg)}}.v-fail .vword{{color:var(--om-fail)}}
.ind{{margin-top:var(--om-s3)}}.ind th{{border-bottom:2px solid var(--om-navy);white-space:nowrap;color:var(--om-text-2)}}.ind td.om-id{{font-weight:700;color:var(--om-navy)}}
.ind tr.j-fail td{{background:var(--om-fail-bg)}}.ind tr.j-warn td{{background:var(--om-warn-bg)}}
.p1 figure{{display:inline-block;width:49%;margin:0 0 6px;vertical-align:top}}.p1 figure img{{width:100%;max-width:100%}}
@media print{{@page{{size:A4;margin:12mm}}.pgbrk{{page-break-after:always}}body{{background:#fff}}main{{padding:0}}.om-cover{{padding:0 0 4px;border:none}}section{{border:none;padding:6px 0;margin-bottom:8px}}.p1{{border-top:none}}tr,figure{{break-inside:avoid}}}}
</style>
<div class=om-cover><div>{BR.cover(lg.upper(), cover_title, sub, wk, no, r['verdict'] == '합격')}</div></div><main>
{_unit_box(r, lg, e)}{page1(r, lg, scn)}
<section><h3>{e(P1[lg]['head'][-1])}: <span style="color:{vc}">{e(vtxt)}</span> · {r["fidelity"]:.2f} / 100</h3>
<p class=s>{e(t["rule"])}</p>
<div class=grid><div>{e(t["of"])}<br><b>{O["tris"]:,}</b>{uq(O)}</div><div>{e(t["rf"])}<br><b>{Z["tris"]:,}</b> ({e(red_text(t, lg, O["tris"], Z["tris"], inp["tri_reduction_pct"]))}){uq(Z)}</div>
<div>{e(comp)}<br><b>{r["importance"]["components"]:,}</b></div><div>{e(smp)}<br><b>{r["run"]["samples"]:,}</b> {e(t["dirs"])}</div></div>
{f'<p class=s>{e(t["uqn"])}</p>' if inst(O) or inst(Z) else ''}</section>
{_phys_section(r, lg)}
<section><h3>{e(why)}</h3><ul>{flags}</ul>
{(lambda tb: (f"<details><summary class=s>{e(MORE_T.get(lg, MORE_T['en'])[2])}</summary>{tb}</details>" if any(f.get("derived") and f["code"] in ("MISSING", "COLLAPSE") for f in r["flags"]) else tb))("<table><tr>" + "".join(f"<th>{e(x)}</th>" for x in t["ph"]) + "</tr>" + parts + "</table>") if parts else ""}</section>
<section><h3>{e(mtr)}</h3><table><tr>{"".join(f"<th>{e(x)}</th>" for x in t["th"])}</tr>{"".join(rows)}
<tr><td><b>{e(t["total"])}</b></td><td colspan=2 class=num><b>{r["fidelity"]:.2f}</b></td><td>{e(t["total_ex"])}</td></tr></table>
<p class=s>{e(t["basis"])}<br>
{e(t["imp"].format(v=imp["visible_pct"]))}</p></section>
<section><h3>{e(mapt)}</h3><img src="data:image/png;base64,{_b64(hm)}" style="max-width:100%"><p class=s>{e(t["mapn"])}</p>{_mapmiss(r, t)}</section>
<section><h3>{e(t["same"])}</h3><div class=views>{views}</div></section>
<section><h3>{e(t["repro"])}</h3><table>
<tr><td>{e(orig_l)}</td><td>{e(os.path.basename(O["path"]))} · SHA-1 {_sha_full(O["path"], O["sha1"])} · {t["faces"]} {O["tris"]:,} · {t["open"]} {O["open_edges"]:,} · {t["color"]} {yn(O["color"])} · {t["tex"]} {yn(O["texture"])}</td></tr>
<tr><td>{e(res_l)}</td><td>{e(os.path.basename(Z["path"]))} · SHA-1 {_sha_full(Z["path"], Z["sha1"])} · {t["faces"]} {Z["tris"]:,} · {t["open"]} {Z["open_edges"]:,} · {t["color"]} {yn(Z["color"])} · {t["tex"]} {yn(Z["texture"])}</td></tr>
<tr><td>{e(t["set"])}</td><td>{e(t["setv"].format(n=r["run"]["samples"], s=r["run"]["seed"], w=W, t=r["run"]["sec"]))}</td></tr>
<tr><td>{e(P1[lg]["fp"])}</td><td><b>{e((r.get("repro") or {}).get("id", "—"))}</b> · {e(P1[lg]["fpn"])} · <span class=s>{e({"ko": "엔진 빌드", "en": "engine build", "ja": "エンジンビルド"}[lg])} {e(r.get("tool", "").replace("PM OmniMetric ", ""))}</span></td></tr>
{f'<tr><td>{e(t["notes"])}</td><td><ul>{notes}</ul></td></tr>' if ko else ''}</table></section>
{studio_line(r, lg)}
{BR.footer(foot)}</main></html>'''
    from . import design                                                                                               
    from . import views                                                                                                       
    return views.apply(design.apply(page, lg), r, lg, sample_id=sample_id, setting=setting, unset=P1[lg]['unset'])
