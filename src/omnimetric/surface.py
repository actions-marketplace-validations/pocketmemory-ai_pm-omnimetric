"""2.6 보강(업체 요구): UV·재질 경계 유지, 충돌 형상 겹침률(복셀 IoU), 고객 허용 오차 판정.
모두 이미 구한 표본(원본 표본 Pa → 결과 표면의 가장 가까운 점)을 다시 써서 계산 — 같은 파일이면 변화 0."""
import os
import numpy as np
from scipy import ndimage

UV_TOL = 0.005                                                   


def _interp(attr, F, fi, bary):
    return (attr[F[fi]] * bary[:, :, None]).sum(1)


def uv_material(A, B, Fa, Fb, Pa, fia, bya, pidb, byab, w):
    """원본 표본 자리의 UV·재질이 결과의 같은 자리에서도 같은가. w = 표본 가중치(보이는 표면 중심)."""
    out = {}
    pa, pb = A.FP_clean[fia], B.FP_clean[pidb]
    huv_a, huv_b = getattr(A, 'HUV', None), getattr(B, 'HUV', None)
    if huv_a is not None and huv_a.any():
        has = huv_a[pa]
        if huv_b is None or not huv_b.any():
            out['uv'] = dict(orig_pct=100 * float(has.mean()), kept_pct=0.0, shifted_pct=None, p95=None, lost=True)
        else:
            both = has & huv_b[pb]
            ua = _interp(A.UV, Fa, fia, bya); ub = _interp(B.UV, Fb, pidb, byab)
            d = ua - ub; d = np.abs(d - np.round(d)).max(1)                                
            ww = w[both]; dd = d[both]
            out['uv'] = dict(orig_pct=100 * float(has.mean()), kept_pct=100 * float(both.sum() / max(has.sum(), 1)),
                             shifted_pct=None if not both.any() else 100 * float((ww * (dd > UV_TOL)).sum() / max(ww.sum(), 1e-30)),
                             p95=None if not both.any() else float(np.quantile(dd, .95)), lost=False)
    ma, mb = getattr(A, 'MAT', None), getattr(B, 'MAT', None)
    if ma and len(set(m for m in ma if m)) >= 2 and mb:
        na = np.array([m.strip().lower() for m in ma], object)[pa]; nb = np.array([m.strip().lower() for m in mb], object)[pb]
        diff = na != nb
                                                        
        from scipy.spatial import cKDTree
        dd_, jj = cKDTree(Pa).query(Pa, k=8, workers=-1)
        near_b = (na[jj] != na[:, None]).any(1)
        out['material'] = dict(count=len(set(m for m in ma if m)), changed_pct=100 * float((w * diff).sum() / max(w.sum(), 1e-30)),
                               boundary_changed_pct=None if not near_b.any() else 100 * float(diff[near_b].mean()),
                               names_kept_pct=100 * len(set(ma) & set(mb)) / max(len(set(ma)), 1))
    return out or None


def _surface_cells(V, F, o, h, n):
    """표면이 지나는 칸: 고정 씨앗 면적 비례 표본(칸 하나에 평균 8점) → 같은 메시는 늘 같은 칸, 빠짐은 한 칸 넓히기로 막음."""
    from .geom import sample
    area = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum()
    k = int(np.clip(8 * area / h ** 2, 300000, 3000000))
    P = np.concatenate([sample(V, F, k)[0], V[np.unique(F)]])
    g = np.zeros(n, bool); ix = np.clip(((P - o) / h).astype(int), 0, n - 1); g[ix[:, 0], ix[:, 1], ix[:, 2]] = True
    return g


def voxel_iou(VA, FA, VB, FB, lo, hi, diag, res=128):
    """충돌 형상 겹침률: 두 표면을 같은 격자(대각선/res)에 찍고 안을 채운 뒤 겹친 부피 / 합친 부피.
    표면 틈은 한 칸 넓혀 막고 채움(닫히지 않은 메시도 비교 가능). 같은 파일 = 100%."""
    h = diag / res; o = lo - 2 * h; n = np.ceil((hi - lo) / h).astype(int) + 5
    def occ(V, F): return ndimage.binary_fill_holes(ndimage.binary_dilation(_surface_cells(V, F, o, h, n)))
    a, b = occ(VA, FA), occ(VB, FB)
    inter, uni = int((a & b).sum()), int((a | b).sum())
    return dict(iou=100.0 * inter / max(uni, 1), cell=h, res=res, missing_pct=100.0 * int((a & ~b).sum()) / max(int(a.sum()), 1),
                extra_pct=100.0 * int((b & ~a).sum()) / max(int(a.sum()), 1))


def _euler(g):
    raise NotImplementedError


def _tunnels(g):
    raise NotImplementedError


def _culprits(D, base, count, more, budget=400):
    raise NotImplementedError


def topology(VA, FA, VB, FB, lo, hi, diag, res=256):
    raise NotImplementedError


def tolerance(dab, dba, unit_m, tol_mm, clear=None, max_abs=None, ub_abs=None):
    """고객이 정한 허용 오차(mm) 안에 드는가. 형상: 양방향 최대 거리. 간격: 부품 사이 간격 변화 최대값.
    2.9: ub_abs = 보장 상한(certify) — 상한까지 허용 오차 안이면 '보장 합격', 실측 최대가 넘으면 '불합격',
         그 사이(실측은 안인데 상한이 넘음)는 '경계'로 따로 표시(판정은 안전하게 불합격 쪽 — 보증은 상한으로만)."""
    if tol_mm is None or tol_mm <= 0: return None
    if unit_m is None: return dict(tol_mm=tol_mm, verdict=None, reason='unit')
    a = dab * unit_m * 1000; b = dba * unit_m * 1000
    mx = float(max(a.max(), b.max(), 0 if max_abs is None else max_abs * unit_m * 1000));                                     
    within = 100 * float(0.5 * ((a <= tol_mm).mean() + (b <= tol_mm).mean()))
    gap = None
    if clear and clear.get('max_closer_mm') is not None:
        gap = float(max(clear['max_closer_mm'] or 0, clear['max_wider_mm'] or 0))
    ub = None if ub_abs is None else max(mx, ub_abs * unit_m * 1000)
    gap_ok = gap is None or gap <= tol_mm
    ok = mx <= tol_mm and gap_ok                                                        
    certified_ok = ok and ub is not None and ub <= tol_mm                                 
    border = ok and ub is not None and ub > tol_mm                                           
    return dict(tol_mm=tol_mm, max_mm=mx, ub_mm=ub, certified=certified_ok, border=border, p999_mm=float(max(np.quantile(a, .999), np.quantile(b, .999))), within_pct=within,
                gap_max_mm=gap, verdict='합격' if ok else '불합격')


def same_side(B, Fb, SB, P, Na, d, nab, pid, by, diag):
    """RND-OM-1: 맞붙은 벽처럼 같은 자리에 반대 방향 면이 둘 있으면 최근접이 반대쪽 면을 고를 수 있음(같은 파일끼리도 180°) → 같은 거리에 같은 방향 면이 있으면 그 면으로."""
    from . import geom as G
    opp = np.where(np.einsum('ij,ij->i', Na, nab) < 0)[0]
    if not len(opp): return pid, by, Na, nab
    nab, pid, by = nab.copy(), pid.copy(), by.copy(); ax = np.abs(Na[opp]).argmax(1); sg = np.sign(Na[opp, ax])
    for a in range(3):
        for s in (1, -1):
            k = opp[(ax == a) & (sg == s)]; ids = np.where(SB.N[:, a] * s > 0.3)[0]
            if not len(k) or not len(ids): continue
            d2, n2, p2, b2 = G.Surf(B.V, Fb[ids]).closest(P[k], full=True)
            g = (d2 <= d[k] + 1e-6 * diag) & (np.einsum('ij,ij->i', Na[k], n2) > 0); k = k[g]
            nab[k], pid[k], by[k] = n2[g], ids[p2[g]], b2[g]
    return pid, by, Na, nab


def shading_normals(A, B, Fa, Fb, fia, bya, pidb, byab, Na, nab, w, deg=30.0):
    """꼭짓점 법선(파일에 적힌 음영 방향) 비교(2.8): 원본 표본 자리의 법선 vs 결과의 같은 자리 법선.
    두 파일 모두 그 부품에 법선이 있을 때만. 면 방향 자체가 달라진 곳(모서리 건너편 등, 면 법선 20° 넘게 차이)은 형상 지표 몫이라 뺌."""
    ha, hb = getattr(A, 'HVN', None), getattr(B, 'HVN', None)
    if ha is None or not ha.any(): return None
    if hb is None or not hb.any():
        try:   # I-218: 원본 법선이 면마다 각진 법선(면 법선과 0.5° 안)이면 빠져도 뷰어가 같은 음영으로 그림
            F_ = np.asarray(A.F); T_ = getattr(A, 'VNF', None); T_ = np.asarray(A.VN, float)[F_] if T_ is None else T_   # RND-OM-1: 모서리마다 법선이 있으면 그것으로
            T_ = T_ / np.maximum(np.linalg.norm(T_, axis=2, keepdims=True), 1e-30)
            ok = ha[np.asarray(A.FP)] & (np.abs(T_[:, 0]).sum(1) > 0); c_ = np.cos(np.radians(0.5))   # 면의 세 꼭짓점 법선이 같으면 각진 법선
            same = (np.einsum('ij,ij->i', T_[:, 0], T_[:, 1]) > c_) & (np.einsum('ij,ij->i', T_[:, 0], T_[:, 2]) > c_)
            if ok.sum() >= 100 and float(same[ok].mean()) >= 0.95:
                return dict(lost=False, bad_pct=None, flat_src=True)
        except Exception: pass
        return dict(lost=True, bad_pct=None)
    pa, pb = A.FP_clean[fia], B.FP_clean[pidb]
    def _vn(M, F, fi, by):   # RND-OM-1: 모서리마다 법선이 있으면 그것으로
        c = getattr(M, 'VNF_clean', None)
        return _interp(M.VN, F, fi, by) if c is None else (c[fi] * by[:, :, None]).sum(1)
    na = _vn(A, Fa, fia, bya); nb = _vn(B, Fb, pidb, byab)
    la, lb = np.linalg.norm(na, axis=1), np.linalg.norm(nb, axis=1)
    ok = ha[pa] & hb[pb] & (la > 1e-9) & (lb > 1e-9) & (np.abs(np.einsum('ij,ij->i', Na, nab)) > np.cos(np.radians(20)))
    if ok.sum() < 100: return dict(lost=False, bad_pct=None, compared_pct=100 * float(ok.mean()))
    c = np.einsum('ij,ij->i', na[ok] / la[ok, None], nb[ok] / lb[ok, None])
    ang = np.degrees(np.arccos(np.clip(c, -1, 1))); ww = w[ok]
    return dict(lost=False, compared_pct=100 * float(ok.mean()), bad_pct=100 * float((ww * (ang > deg)).sum() / max(ww.sum(), 1e-30)),
                mean_deg=float((ww * ang).sum() / max(ww.sum(), 1e-30)), p95_deg=float(np.quantile(ang, .95)))
