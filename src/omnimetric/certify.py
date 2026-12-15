"""지금 최대 오차는 점(표본·꼭짓점·면 중심)으로 재서 '안 찍은 곳에 더 큰 차이가 없다'는 보장이 없음.
여기서는 한쪽 표면(A)의 모든 삼각형에 대해 '이 삼각형 안 어느 점도 B에서 이 거리보다 멀 수 없다'는 상한을 구해
   하한 LB = 실제로 잰 거리 중 최대(진짜 최대는 이보다 작을 수 없음)
   상한 UB = 모든 삼각형 상한 중 최대(진짜 최대는 이보다 클 수 없음)
을 함께 낸다. LB ≤ 진짜 최대 ≤ UB.

상한 원리: B의 삼각형 t 하나까지의 거리 d(p, t)는 p에 대해 볼록 함수(볼록 집합까지 거리) → 삼각형 T 위 최대는 T의 꼭짓점에서.
그래서 d(p, B) ≤ d(p, t) ≤ max_i d(v_i, t)  (T 안의 모든 p, B의 아무 삼각형 t).  t 후보 = T의 꼭짓점·중심에서 가장 가까운 B 삼각형.
상한이 하한보다 (허용 틈 이상) 큰 삼각형만 4조각으로 나눠 다시 잼(가지치기) — 대부분 삼각형은 처음에 바로 끝남.
점→삼각형 거리는 float64로 직접 계산(Open3D float32 오차와 무관)."""
import time
import numpy as np
from . import par as _par


def pt_tri(P, A, B, C):
    """점 P(n,3)에서 삼각형 ABC(n,3 각각)까지 거리(float64)."""
    if not len(P): return np.zeros(0)
    return np.concatenate(_par.rows(lambda s, e: _pt_tri(P[s:e], A[s:e], B[s:e], C[s:e]), len(P)))


def _pt_tri(P, A, B, C):
    return np.linalg.norm(P - _closest(P, A, B, C), axis=1)


def closest_pt_tri(P, A, B, C):
    """점 P(n,3)에서 삼각형 ABC 위 가장 가까운 점(float64, Ericson 방식 영역 판정).
    2.9: trimesh.triangles.closest_point가 아주 가는 삼각형(42mm × 0.026mm)에서 1.47mm를 냄(실제 0.0027mm,
    점 200만 개로 확인) → 엔진의 정밀 보정(geom.Surf.exact)도 이 함수로 바꿈."""
    if not len(P): return np.empty_like(P)
    return np.concatenate(_par.rows(lambda s, e: _closest(P[s:e], A[s:e], B[s:e], C[s:e]), len(P)))


def _closest(P, A, B, C):
    """이제 영역마다 그 영역에 드는 점만 계산(같은 식·같은 계산 순서라 값은 한 자리까지 같음, 영역 우선순위도 예전과 같음)."""
    ab, ac, ap = B - A, C - A, P - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = P - B; d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = P - C; d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    Q = np.empty_like(P); todo = np.ones(len(P), bool)
    def take(m):
        i = np.flatnonzero(m & todo); todo[i] = False; return i
    i = take((d1 <= 0) & (d2 <= 0)); Q[i] = A[i]
    i = take((d3 >= 0) & (d4 <= d3)); Q[i] = B[i]
    i = take((d6 >= 0) & (d5 <= d6)); Q[i] = C[i]
    with np.errstate(divide='ignore', invalid='ignore'):
        i = take((vc <= 0) & (d1 >= 0) & (d3 <= 0))
        v = np.nan_to_num(d1[i] / (d1[i] - d3[i])); Q[i] = A[i] + v[:, None] * ab[i]
        i = take((vb <= 0) & (d2 >= 0) & (d6 <= 0))
        w = np.nan_to_num(d2[i] / (d2[i] - d6[i])); Q[i] = A[i] + w[:, None] * ac[i]
        i = take((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0))
        w2 = np.nan_to_num((d4[i] - d3[i]) / ((d4[i] - d3[i]) + (d5[i] - d6[i]))); Q[i] = B[i] + w2[:, None] * (C[i] - B[i])
        i = np.flatnonzero(todo)
        den = va[i] + vb[i] + vc[i]; v_ = np.nan_to_num(vb[i] / den); w_ = np.nan_to_num(vc[i] / den)
    Q[i] = A[i] + v_[:, None] * ab[i] + w_[:, None] * ac[i]
    return Q


def _pid(S, P, top=256):
    """B 표면에서 가장 가까운 삼각형 번호와 거리.
    2.9.1 속도: 전부 정밀 보정(상위 5,000점)하지 않고, Open3D 값 그대로 쓰되 **가장 먼 점들만** 정밀 보정.
    - 하한은 '실제로 있는 거리'여야 함 → 하한이 될 수 있는 맨 위 점들만 정확하면 됨(정밀 보정 뒤 맨 위가 바뀌면 다시).
    - Open3D가 거리를 작게 낸 점은 하한을 낮출 뿐 틀리게 하지 않음. 후보 삼각형(pid)이 조금 틀려도 상한은 여전히 맞음(어떤 삼각형이든 상한 성립)."""
    d, _, pid, bary = S.closest(P, full=True, exact=False)
    done = np.zeros(len(d), bool)
    for _ in range(6):
        k = _par.topk(d, top); k = k[~done[k] & (d[k] > 0)]                                           
        if not len(k): break
        S.exact(P, k, d, pid, bary); done[k] = True
    return d, pid


def _ub(T, cand, VB, FB):
    """삼각형들 T(m,3,3)의 상한: 후보 B 삼각형(m,k) 각각에 대해 꼭짓점 거리 최대 → 후보 중 최소.
    2.9.1 속도: 한 줄 안에서 같은 후보가 겹치면(꼭짓점 셋이 같은 삼각형에 가까운 경우가 대부분) 한 번만 계산."""
    def part(s, e):
        cs = np.sort(cand[s:e], 1); keep = np.ones_like(cs, bool); keep[:, 1:] = cs[:, 1:] != cs[:, :-1]
        row, col = np.nonzero(keep); t = FB[cs[row, col]]; a, b, c = VB[t[:, 0]], VB[t[:, 1]], VB[t[:, 2]]
        Tr = T[s:e][row]; mx = np.maximum.reduce([_pt_tri(Tr[:, i], a, b, c) for i in range(3)])
        best = np.full(e - s, np.inf); np.minimum.at(best, row, mx)
        return best
    if not len(T): return np.full(0, np.inf)
    return np.concatenate(_par.rows(part, len(T), size=16384))


def one_side(VA, FA, VB, FB, SB, keep=None, rel_gap=0.02, abs_gap=0.0, tol=None, max_pts=None, max_depth=16, time_budget=None):
    """A 표면 → B 표면 방향 최대 거리의 [하한, 상한]. keep = 볼 A 삼각형(불리언, 숨은 내부 부품 제외 등).
    목표 틈 = max(하한의 rel_gap, abs_gap) — 차이가 아주 작은 좋은 결과(0.09mm)에서 '하한의 2%'까지 좁히려면 삼각형 수십만 개를 나눠야 해서
    abs_gap(엔진은 모델 대각선의 0.01%)을 둠. 예산(점 수·시간)이 모자라면 상한이 큰 삼각형부터 나눔(상한을 가장 많이 낮춤)."""
    t0 = time.time()
                                                                                         
    max_auto = max_pts is None
    if time_budget is None: time_budget = float('inf')
    if keep is not None: FA = FA[keep]
    if not len(FA) or not len(FB): return None
    T = VA[FA].astype(np.float64)                                             
                                 
    m = len(T); uv, inv = np.unique(FA, return_inverse=True); nv = len(uv)
                                                                                                      
                                                                                       
    if max_auto: max_pts = max(8_000_000 if tol is not None else 3_000_000, 2 * (nv + m))
    P = np.concatenate([VA[uv], T.mean(1)])                                                        
    d, pid = _pid(SB, P); used = len(P)
    lb = float(d.max()); lb_p = P[int(np.argmax(d))].copy()                            
    cand = np.c_[pid[:nv][inv.reshape(m, 3)], pid[nv:]]
    lb_pts = (d, P)                                                                                        
    ub = _ub(T, cand, VB, FB)
    retired_ub = 0.0; depth = 0; refined = 0
    while True:
        thr = max(lb * (1 + rel_gap), lb + min(abs_gap, 0.5 * lb)) + 1e-12
        if tol is not None and lb < tol: thr = max(lb * (1 + rel_gap), tol) + 1e-12                                             
        act = ub > thr
        if act.any() == False:
            break
        retired_ub = max(retired_ub, float(ub[~act].max()) if (~act).any() else 0.0)
        T, cand_p = T[act], cand[act]
        ub_a = ub[act]
        if depth >= max_depth or time.time() - t0 > time_budget or used + 7 > max_pts:
            retired_ub = max(retired_ub, float(ub_a.max())); T = T[:0]; break
        room = (max_pts - used) // 7
        if len(T) > room:                                                               
            o = np.argsort(-ub_a); retired_ub = max(retired_ub, float(ub_a[o[room:]].max())); T, cand_p = T[o[:room]], cand_p[o[:room]]
                           
        a, b, c = T[:, 0], T[:, 1], T[:, 2]; ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        kids = np.stack([np.stack([a, ab, ca], 1), np.stack([ab, b, bc], 1), np.stack([ca, bc, c], 1), np.stack([ab, bc, ca], 1)], 1).reshape(-1, 3, 3)
        Pm = np.concatenate([ab, bc, ca, kids.mean(1)]); dm, pm = _pid(SB, Pm); used += len(Pm); refined += len(T)
        if float(dm.max()) > lb: lb = float(dm.max()); lb_p = Pm[int(np.argmax(dm))].copy()
        n = len(T); p_ab, p_bc, p_ca, p_cen = pm[:n], pm[n:2 * n], pm[2 * n:3 * n], pm[3 * n:].reshape(n, 4)
                                                             
        pa, pb, pc, pcen = cand_p[:, 0], cand_p[:, 1], cand_p[:, 2], cand_p[:, 3]
        cand = np.stack([np.c_[pa, p_ab, p_ca, p_cen[:, 0], pcen], np.c_[p_ab, pb, p_bc, p_cen[:, 1], pcen],
                         np.c_[p_ca, p_bc, pc, p_cen[:, 2], pcen], np.c_[p_ab, p_bc, p_ca, p_cen[:, 3], pcen]], 1).reshape(-1, 5)
        T = kids; ub = _ub(T, cand, VB, FB); depth += 1
                                                  
        cand = cand[:, [0, 1, 2, 3]]
    up = max(lb, retired_ub, float(ub.max()) if len(T) and len(ub) == len(T) else 0.0)
    return dict(lb=lb, ub=up, gap_pct=0.0 if lb <= 0 else 100 * (up - lb) / lb, depth=depth, refined=refined, points=used,
                done=bool(up <= ((max(lb * (1 + rel_gap), tol) if (tol is not None and lb < tol) else max(lb * (1 + rel_gap), lb + min(abs_gap, 0.5 * lb))) + 1e-12)), sec=round(time.time() - t0, 1), dense_max=float(lb_pts[0].max()), lb_point=lb_p.tolist())


def certified(VA, FA, VB, FB, SA, SB, keepA=None, **kw):
    """양방향 최대 오차의 [하한, 상한](모델 단위). 진짜 최대(Hausdorff) = 두 방향 중 큰 쪽."""
                                                                                             
                                                              
    import threading
    box = {}
    def _ab():
        try: box['ab'] = one_side(VA, FA, VB, FB, SB, keep=keepA, **kw)
        except Exception as e: box['e'] = e
    th = threading.Thread(target=_ab, name='om-cert-ab', daemon=True); th.start()
    try: ba = one_side(VB, FB, VA, FA, SA, **kw)
    finally: th.join()
    if 'e' in box: raise box['e']
    ab = box['ab']
    if ab is None or ba is None: return None
    lb, ub = max(ab['lb'], ba['lb']), max(ab['ub'], ba['ub'])
    return dict(lb=lb, ub=ub, gap_pct=0.0 if lb <= 0 else 100 * (ub - lb) / lb, a2b=ab, b2a=ba, done=ab['done'] and ba['done'],
                sec=round(ab['sec'] + ba['sec'], 1))
