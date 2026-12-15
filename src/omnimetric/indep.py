"""두 번째 독립 최대 거리(2.9.7-rd6, P0) — 주 계산(geom.Surf·Open3D·certify.closest_pt_tri)과 코드를 나누지 않는 별도 구현.

- 점→삼각형 거리: 평면에 내린 발이 삼각형 안이면 평면 거리, 밖이면 세 모서리 선분 거리 중 최소(주 계산의 Ericson 영역 판정과 다른 식).
- 후보 삼각형: 상대 표면을 '덮개 점'(삼각형을 k² 칸으로 나눈 칸 중심, 덮개 반지름 r)으로 덮고
  KD-트리로 가장 가까운 덮개 점 거리 u(= 진짜 거리의 상한)를 구한 뒤, 반지름 u + r 안 덮개 점의 주인 삼각형만 정확히 잼(빠짐없음).
- 재는 점: 자기 표본(주 계산과 다른 씨앗·다른 뽑기) + 꼭짓점 + 주 계산이 최대라고 지목한 지점.
표본 기반이라 독립 최대 ≤ 진짜 최대. 확인 기준: ① 주 계산의 최대 지점을 다시 재면 같은 값 ② 독립 최대가 주 계산 상한을 넘지 않음."""
import itertools
import numpy as np
from scipy.spatial import cKDTree
from . import par as _par                                                              

SEED = 20261114


def _seg(P, A, B):
    ab = B - A; t = np.clip(((P - A) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-300), 0, 1)
    return np.linalg.norm(P - (A + t[:, None] * ab), axis=1)


def pt_tri(P, A, B, C):
    """PM OmniMetric"""
    if not len(P): return np.zeros(0)
    return np.concatenate(_par.rows(lambda s, e: _pt_tri(P[s:e], A[s:e], B[s:e], C[s:e]), len(P)))


def _pt_tri(P, A, B, C):
    n = np.cross(B - A, C - A); nn = (n * n).sum(1); ok = nn > 1e-300
    t = np.where(ok, ((P - A) * n).sum(1) / np.where(ok, nn, 1), 0)
    Q = P - t[:, None] * n
    v0, v1, v2 = B - A, C - A, Q - A
    d00, d01, d11, d20, d21 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1), (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01; den = np.where(np.abs(den) > 1e-300, den, 1)
    v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
    inside = ok & (v >= 0) & (w >= 0) & (v + w <= 1)
    edge = np.minimum(np.minimum(_seg(P, A, B), _seg(P, B, C)), _seg(P, C, A))
    return np.where(inside, np.abs(t) * np.sqrt(np.where(ok, nn, 0)), edge)


class Cover:
    """상대 표면의 덮개 점 + 주인 삼각형. 삼각형마다 k = ceil(중심→꼭짓점 / r0)로 나눈 k² 칸의 중심(덮개 반지름 = 중심→꼭짓점/k ≤ r0, 점 수 300만 안),
    반지름이 비슷한 점끼리(2배 간격) 묶어 묶음마다 KD-트리 — 길고 가는 삼각형 몇 개 때문에 모든 점의 탐색 반경이 커지지 않게."""
    def __init__(self, V, F, max_pts=3_000_000):
        T = V[F]
        R = np.linalg.norm(T - T.mean(1)[:, None], axis=2).max(1)                                    
                                                                  
        lo, hi = float(np.quantile(R, 0.5)) or 1e-300, float(R.max()) or 1.0
        for _ in range(40):
            mid = np.sqrt(lo * hi)
            if (np.ceil(R / mid) ** 2).sum() > max_pts: lo = mid
            else: hi = mid
        k = np.maximum(np.ceil(R / hi).astype(np.int64), 1); rad = np.maximum(R / k, 1e-300)
        pts, own = [], []
        for kk in np.unique(k):
            ids = np.where(k == kk)[0]
                                                                             
            up = [((i + 1 / 3) / kk, (j + 1 / 3) / kk) for i in range(kk) for j in range(kk - i)]
            dn = [((i + 2 / 3) / kk, (j + 2 / 3) / kk) for i in range(kk) for j in range(kk - i - 1)]
            b = np.array(up + dn); bc = np.c_[1 - b.sum(1), b]
            for s0 in range(0, len(ids), 200000):
                ii = ids[s0:s0 + 200000]; pts.append(np.einsum('qk,tkd->tqd', bc, T[ii]).reshape(-1, 3)); own.append(np.repeat(ii, len(bc)))
        P, own = np.concatenate(pts), np.concatenate(own); del pts
        lv = np.floor(np.log2(rad[own] / rad.min())).astype(int)
        self.bins = []
        for l_ in np.unique(lv):
            sel = np.where(lv == l_)[0]; self.bins.append((cKDTree(P[sel]), own[sel], float(rad[own[sel]].max())))
        self.V, self.F, self.h = V, F, float(rad.max()); self.npts = len(P); self.bmin = self.bmax = None

    def _cand(self, Q, u):
        """점마다 후보 삼각형 (점 번호, 삼각형) — 묶음마다 반지름 u + r 안 덮개 점 전부.
        이제 점마다 자기 반지름으로 한 번에 찾음(scipy query_ball_point, 반지름 안 덮개 점 전부 = 같은 후보 묶음, 겹침 없음).
        묶음마다 따로라 여러 스레드로 동시에."""
        def one(j0, j1):
            out = []
            for t, own, rb in self.bins[j0:j1]:
                L_ = t.query_ball_point(Q, u + rb + 1e-12, workers=-1, return_sorted=False)
                n_ = np.fromiter((len(x) for x in L_), np.int64, len(L_))
                out.append((np.repeat(np.arange(len(Q)), n_), own[np.fromiter(itertools.chain.from_iterable(L_), np.int64, int(n_.sum()))]))
            return out
        o = [x for part in _par.rows(one, len(self.bins), size=1) for x in part]
        return np.concatenate([a for a, _ in o]), np.concatenate([b for _, b in o])

    def dist(self, Q, chunk=25000):
        out = np.full(len(Q), np.inf)
        for s0 in range(0, len(Q), chunk):
            q = Q[s0:s0 + chunk]; ar = np.arange(len(q))
            res = [t.query(q, workers=-1) for t, _, _ in self.bins]
            D = np.array([r_[0] for r_ in res]); b = np.argmin(D, 0); u = D[b, ar]                    
                                                                                                
                                                                                           
            I = np.array([r_[1] for r_ in res])[b, ar]; own0 = np.empty(len(q), np.int64)
            for bi, (_, own, _) in enumerate(self.bins):
                m = b == bi; own0[m] = own[I[m]]
            T0 = self.V[self.F[own0]]; u = np.minimum(u, pt_tri(q, T0[:, 0], T0[:, 1], T0[:, 2]))
            row, tri = self._cand(q, u)
            key = np.unique(row * len(self.F) + tri); row, tri = key // len(self.F), key % len(self.F)
                                                                                                   
                                                                          
            if self.bmin is None: T_ = self.V[self.F]; self.bmin, self.bmax = T_.min(1), T_.max(1); del T_
            def _keep(s, e):
                rr, tt = row[s:e], tri[s:e]; p_ = q[rr]
                bd = np.linalg.norm(np.maximum(np.maximum(self.bmin[tt] - p_, p_ - self.bmax[tt]), 0), axis=1)
                return bd <= u[rr] * (1 + 1e-9) + 1e-12
            k_ = np.concatenate(_par.rows(_keep, len(row), size=262144)) if len(row) else np.zeros(0, bool)
            row, tri = row[k_], tri[k_]
            best = np.full(len(q), np.inf)
            for c0 in range(0, len(row), 1_000_000):
                rr, tt = row[c0:c0 + 1_000_000], tri[c0:c0 + 1_000_000]
                T = self.V[self.F[tt]]; np.minimum.at(best, rr, pt_tri(q[rr], T[:, 0], T[:, 1], T[:, 2]))
            out[s0:s0 + chunk] = best
        return out


def _own_points(V, F, n, seed, max_v=30_000):
    A = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    rng = np.random.default_rng(seed); fi = rng.choice(len(F), n, p=A / A.sum())
    u, v = rng.random(n), rng.random(n); fl = u + v > 1; u[fl], v[fl] = 1 - u[fl], 1 - v[fl]                                       
    T = V[F[fi]]; S = T[:, 0] + u[:, None] * (T[:, 1] - T[:, 0]) + v[:, None] * (T[:, 2] - T[:, 0])
    uv = np.unique(F); Vv = V[uv[np.linspace(0, len(uv) - 1, min(len(uv), max_v)).astype(int)]]
    return np.vstack([S, Vv])


def prepare(VA, FA, VB, FB, keepA=None, n=40000):
    """주 계산 결과가 필요 없는 무거운 부분(덮개 점 만들기 + 자기 표본 거리). 계산 내용은 예전 cross_check 안의 것과 같음."""
    FA_ = FA if keepA is None else FA[keepA]
    cA, cB = _covers(VA, FA, VB, FB)
    dab = cB.dist(_own_points(VA, FA_, n, SEED)); dba = cA.dist(_own_points(VB, FB, n, SEED + 1))
    return cA, cB, dab, dba


def _covers(VA, FA, VB, FB):
    """덮개 점 두 개를 동시에(KD-트리 만들기는 파이썬 잠금을 풀고 돎). 각각 Cover(V, F)와 같음."""
    import threading
    box = {}
    def b():
        try: box['B'] = Cover(VB, FB)
        except Exception as e: box['e'] = e
    th = threading.Thread(target=b, name='om-cover-b', daemon=True); th.start()
    try: cA = Cover(VA, FA)
    finally: th.join()
    if 'e' in box: raise box['e']
    return cA, box['B']


class Early:
    """① 파일을 읽은 직후: 덮개 점 두 개 + 결과 쪽 자기 표본 거리(숨은 부품 정보가 필요 없음)
    ② 숨은 부품(keepA)이 정해진 뒤: 원본 쪽 자기 표본 거리. 같은 함수·같은 입력이라 값은 prepare()와 같음.
    스레드는 아무것도 기다리지 않고 끝나므로, 엔진이 중간에 오류로 멈춰도 남아 있지 않음."""
    def __init__(self, VA, FA, VB, FB, n=40000):
        import threading
        self.args, self.n, self.box, self.t2 = (VA, FA, VB, FB), n, {}, None
        def run1():
            try: cA, cB = _covers(VA, FA, VB, FB); self.box['s1'] = (cA, cB, cA.dist(_own_points(VB, FB, n, SEED + 1)))
            except Exception as e: self.box['e'] = e
        self.t1 = threading.Thread(target=run1, name='om-indep-1', daemon=True); self.t1.start()

    def start_dab(self, keepA=None):
        import threading
        VA, FA = self.args[0], self.args[1]
        def run2():
            self.t1.join()
            if 'e' in self.box: return
            try: self.box['dab'] = self.box['s1'][1].dist(_own_points(VA, FA if keepA is None else FA[keepA], self.n, SEED))
            except Exception as e: self.box['e'] = e
        self.t2 = threading.Thread(target=run2, name='om-indep-2', daemon=True); self.t2.start()

    def result(self):
        (self.t2 or self.t1).join()
        if 'e' in self.box: raise self.box['e']
        cA, cB, dba = self.box.pop('s1'); return cA, cB, self.box.pop('dab'), dba


def cross_check(VA, FA, VB, FB, main, points, lb, ub, diag, keepA=None, n=40000, pre=None):
    """main = 주 계산 최대(하한 lb와 같음), points = [(지점 xyz, 'A'|'B', 그 지점의 주 계산 거리)], [lb, ub] = 주 계산 범위.
    돌려줌: value(독립 최대) · at_main(주 계산 최대 지점을 독립으로 다시 잰 값) · agree · tol.
    pre = prepare()가 미리 낸 값(없으면 여기서 계산)."""
    cA, cB, dab, dba = pre if pre is not None else prepare(VA, FA, VB, FB, keepA=keepA, n=n)
    value = float(max(dab.max(), dba.max()))
    at = []
    for p, side, dm in points:
        d = float((cB if side == 'A' else cA).dist(np.asarray(p, float)[None])[0]); at.append((d, dm)); value = max(value, d)
    tol = max(1e-5 * diag, 5e-3 * main)                                                                             
    k = int(np.argmax([dm for _, dm in at])) if at else None
    at_main = at[k][0] if at else None; main_pt = at[k][1] if at else main
    agree = (at_main is None or abs(at_main - main_pt) <= tol) and value <= ub + tol and abs(main_pt - main) <= tol
    if max(main, value) <= 5e-5 * diag: agree = True                                                                                                  
    return dict(method='독립 재측정(덮개 점 KD + 평면·모서리 거리, float64)', value=value, at_main=at_main, main=main, range=[lb, ub],
                diff=main - value, tol=tol, agree=bool(agree), points=int(2 * n + len(points)), cover_pts=[cA.npts, cB.npts])
