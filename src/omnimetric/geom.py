"""형상 계산: 결정적 표본 추출, 정확 점-면 거리, 정점 중요도(PM 규칙 v1), 구멍(열린 모서리)·날카로운 모서리.
모든 길이는 원본 bbox 대각선(diag) 대비로도 함께 낸다."""
import itertools, os
import numpy as np, open3d as o3d
from scipy.spatial import cKDTree

SEED = 20261107
EXACT = 200                                                        
HEAVY = 20000                                             
REFINE = 5000                                                            


def clean(V, F):
    """퇴화 삼각형 제거 + 위치 기준 용접(색·UV 때문에 갈라진 정점을 하나로) → 위상 계산용."""
    d = np.linalg.norm(V.max(0) - V.min(0)) or 1.0
                                                  
    import scipy.sparse as sp, scipy.sparse.csgraph as cg
                                                                                             
    if np.isfinite(V).all(): U, _, uinv = _par.urows(V)                                                                                                   
    else: U, uinv = np.unique(V, axis=0, return_inverse=True)
    uinv = uinv.ravel()
    pr = cKDTree(U).query_pairs(d * 1e-7, output_type='ndarray')
    g = sp.coo_matrix((np.ones(len(pr)), (pr[:, 0], pr[:, 1])), shape=(len(U), len(U))) if len(pr) else sp.coo_matrix((len(U), len(U)))
    _, lab = cg.connected_components(g, directed=False); lab = lab[uinv]
    _, first = np.unique(lab, return_index=True); rank = np.empty(len(first), np.int64); rank[np.argsort(first)] = np.arange(len(first))
    inv = rank[lab].astype(np.int32)                                                            
    Fw = inv[F]
    ok = (Fw[:, 0] != Fw[:, 1]) & (Fw[:, 1] != Fw[:, 2]) & (Fw[:, 0] != Fw[:, 2])
    A = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    ok &= A > (d * 1e-9) ** 2
    return F[ok], Fw[ok], inv, ok


def face_normals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    l = np.linalg.norm(n, axis=1, keepdims=True); l[l == 0] = 1
    return n / l


def sample(V, F, n, seed=SEED):
    """면적 비례 표본(고정 씨앗) → 같은 파일이면 항상 같은 점."""
    A = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    rng = np.random.default_rng(seed)
    fi = rng.choice(len(F), n, p=A / A.sum())
    r1, r2 = rng.random(n), rng.random(n); s = np.sqrt(r1)
    a, b, c = V[F[fi, 0]], V[F[fi, 1]], V[F[fi, 2]]
    bary = np.c_[1 - s, s * (1 - r2), s * r2]
    P = bary[:, :1] * a + bary[:, 1:2] * b + bary[:, 2:] * c
    return P, fi, A.sum(), bary


from . import par as _par
from .certify import closest_pt_tri                                         

class Surf:
    """정확 최근접(점→삼각형) 질의."""
    def __init__(self, V, F):
        self.N = face_normals(V, F); self.V, self.F, self.tm = V, F, None; self.bmin = self.bmax = None; self.exact_ok = True
        self.sc = o3d.t.geometry.RaycastingScene()
        self.sc.add_triangles(o3d.core.Tensor(V.astype(np.float32)), o3d.core.Tensor(F.astype(np.uint32)))

    def _index(self):
        """정확 확인용 색인(한 번만): 삼각형 중심 KD-트리 + 아주 큰 삼각형(반지름 상위 1%)은 따로."""
        if self.bmin is None:
                                                                                    
                                                                        
            T = self.V[self.F]; self.bmin, self.bmax = T.min(1), T.max(1)
            cen = T.mean(1); rad = np.linalg.norm(T - cen[:, None], axis=2).max(1)
            lv = np.floor(np.log2(np.maximum(rad, 1e-300) / max(float(rad[rad > 0].min()) if (rad > 0).any() else 1.0, 1e-300))).astype(int)
            self.bins = []
            for l_ in np.unique(lv):
                ids = np.where(lv == l_)[0]; self.bins.append((ids, cKDTree(cen[ids]), float(rad[ids].max())))

    def exact(self, P, idx, d, pid, bary, chunk=2_000_000):
        """idx 점들의 정확 최근접(완전 탐색과 같은 답, 2.8). 후보 = 지금 거리 d 안에 들 수 있는 삼각형만
        (반지름 묶음별 KD-트리 → 상자 거리 ≤ d로 한 번 더 거름). 같은 거리면 번호가 작은 삼각형(옛 방식과 같음)."""
        import trimesh
        self._index()
        if not len(idx): return
        cnt = np.zeros(len(idx), np.int64); wk = -1 if len(idx) > 20000 else 1                                                  
        pre = None
        if wk == 1:                                                                                                                          
            pre = [kd.query_ball_point(P[idx], d[idx] + rb + 1e-12, workers=1) for ids, kd, rb in self.bins]
            for L_ in pre: cnt += np.fromiter((len(x) for x in L_), np.int64, len(L_))
        else:
            for ids, kd, rb in self.bins: cnt += kd.query_ball_point(P[idx], d[idx] + rb + 1e-12, workers=wk, return_length=True)
        light = cnt <= HEAVY; pos = np.nonzero(light)[0]
        heavy = idx[~light]; idx = idx[light]                                                          
        if len(heavy): self._heavy(P, heavy, d, pid, bary)
        if not len(idx): return
        PT, TR = [], []
        grp = np.cumsum(cnt[light]) // chunk                                         
        for g_ in np.unique(grp):
            gm = grp == g_; sub = idx[gm]; pts, tri = [], []
            for bi, (ids, kd, rb) in enumerate(self.bins):
                L_ = pre[bi][pos[gm]] if pre is not None else kd.query_ball_point(P[sub], d[sub] + rb + 1e-12, workers=wk)
                n_ = np.fromiter((len(x) for x in L_), np.int64, len(L_))
                if n_.sum(): pts.append(np.repeat(sub, n_)); tri.append(ids[np.fromiter(itertools.chain.from_iterable(L_), np.int64, int(n_.sum()))])                                             
            if not pts: continue
            pts, tri = np.concatenate(pts), np.concatenate(tri)
            p_ = P[pts]; bd = np.linalg.norm(np.maximum(np.maximum(self.bmin[tri] - p_, p_ - self.bmax[tri]), 0), axis=1)
            k = bd <= d[pts] + 1e-12; PT.append(pts[k]); TR.append(tri[k])
        if not PT: return
        pts, tri = np.concatenate(PT), np.concatenate(TR)
        if not len(pts): return
        dd = np.empty(len(pts)); Q = np.empty((len(pts), 3))
        for s0 in range(0, len(pts), chunk):
            sl = slice(s0, s0 + chunk); T_ = self.V[self.F[tri[sl]]]
            Q[sl] = closest_pt_tri(P[pts[sl]], T_[:, 0], T_[:, 1], T_[:, 2]); dd[sl] = np.linalg.norm(Q[sl] - P[pts[sl]], axis=1)                               
        o = np.lexsort((tri, dd, pts)); first = o[np.r_[True, pts[o][1:] != pts[o][:-1]]]
        bp, bt, bdd, bq = pts[first], tri[first], dd[first], Q[first]
        better = bdd < d[bp] - 1e-12
        if better.any():
            bp, bt, bq = bp[better], bt[better], bq[better]
            d[bp] = bdd[better]; pid[bp] = bt; bary[bp] = trimesh.triangles.points_to_barycentric(self.V[self.F[bt]], bq)

    def _heavy(self, P, idx, d, pid, bary):
        """후보가 많은 점: 맨 위(EXACT 안)는 점마다 상자 거리로 거른 완전 탐색(2.7.1 방식), 나머지는 trimesh(2.6.1 방식)."""
        import trimesh
        top = set(_par.topk(d, EXACT).tolist())
        rest = np.array([i for i in idx if i not in top], np.int64)
        if len(rest):
            if self.tm is None: self.tm = trimesh.Trimesh(self.V, self.F, process=False)
            Q2, d2, t2 = trimesh.proximity.closest_point(self.tm, P[rest]); better = d2 < d[rest] - 1e-12; kk = rest[better]
            if len(kk): d[kk] = d2[better]; pid[kk] = t2[better]; bary[kk] = trimesh.triangles.points_to_barycentric(self.V[self.F[t2[better]]], Q2[better])
        for i in [i for i in idx if i in top]:
            p = P[i]; bd = np.linalg.norm(np.maximum(np.maximum(self.bmin - p, p - self.bmax), 0), axis=1)
            c = np.where(bd <= d[i] + 1e-12)[0]
            if len(c):
                T_ = self.V[self.F[c]]; q = closest_pt_tri(np.repeat(p[None], len(c), 0), T_[:, 0], T_[:, 1], T_[:, 2]); dd = np.linalg.norm(q - p, axis=1); k = int(np.argmin(dd))
                if dd[k] < d[i] - 1e-12: d[i] = dd[k]; pid[i] = c[k]; bary[i] = trimesh.triangles.points_to_barycentric(self.V[self.F[c[k]]][None], q[k][None])[0]

    def closest(self, P, full=False, exact=None):
        r = self.sc.compute_closest_points(o3d.core.Tensor(P.astype(np.float32)))
        Q = r['points'].numpy().astype(np.float64); pid = r['primitive_ids'].numpy().astype(np.int64)
        d = np.linalg.norm(P - Q, axis=1)
        uv = r['primitive_uvs'].numpy().astype(np.float64); bary = np.c_[1 - uv.sum(1), uv[:, 0], uv[:, 1]]
                                                                                              
                                                             
                                                                                       
                                                             
                                                                                 
        if (self.exact_ok if exact is None else exact) and len(self.F) and len(d):
            done = np.zeros(len(d), bool)
            k = _par.topk(d, REFINE); k = k[d[k] > 0]                                           
            for _ in range(5):
                if len(k): self.exact(P, k, d, pid, bary); done[k] = True
                top = _par.topk(d, EXACT); k = top[~done[top] & (d[top] > 0)]
                if not len(k): break
        if not full: return d, self.N[pid]
        return d, self.N[pid], pid, bary

    def ray_dist(self, P, D):
        rays = np.hstack([P, D]).astype(np.float32)
        return self.sc.cast_rays(o3d.core.Tensor(rays))['t_hit'].numpy().astype(np.float64)


def edges_info(Fw, Vw_pos, sharp_deg=30.0):
    """용접된 면 기준: 전체 모서리 수, 열린(경계) 모서리 수, 날카로운 모서리 목록."""
    E = np.sort(np.vstack([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), axis=1)
    fid = np.tile(np.arange(len(Fw)), 3)
    key = E[:, 0] * (Fw.max() + 1) + E[:, 1]
    o = np.argsort(key, kind='stable'); key, E, fid = key[o], E[o], fid[o]
    uniq, start, cnt = np.unique(key, return_index=True, return_counts=True)
    open_edges = E[start[cnt == 1]]
    two = start[cnt == 2]
    N = face_normals(Vw_pos, Fw)
    dots = np.einsum('ij,ij->i', N[fid[two]], N[fid[two + 1]])
    sharp = E[two][dots < np.cos(np.radians(sharp_deg))]
    total_len = float(np.linalg.norm(Vw_pos[E[start, 0]] - Vw_pos[E[start, 1]], axis=1).sum())
    return len(uniq), open_edges, sharp, total_len


def new_open_length(VwA, openA, VwB, openB, diag, tol=0.005):
    """결과에 새로 생긴 열린 모서리 길이(원본의 열린 모서리 근처가 아닌 것만)."""
    if len(openB) == 0: return 0.0
    a, b = VwB[openB[:, 0]], VwB[openB[:, 1]]; L = np.linalg.norm(b - a, axis=1)
    if len(openA) == 0: return float(L.sum())
    ref = edge_samples(VwA, openA, tol * diag * 0.5)
    d = cKDTree(ref).query((a + b) / 2, workers=-1)[0]
    return float(L[d > tol * diag].sum())


def edge_samples(Vpos, sharp, step):
    """날카로운 모서리를 일정 간격으로 점 찍기(결정적)."""
    if len(sharp) == 0: return np.zeros((0, 3))
    a, b = Vpos[sharp[:, 0]], Vpos[sharp[:, 1]]; L = np.linalg.norm(b - a, axis=1)
    k = np.maximum(1, np.ceil(L / step)).astype(int)
    rep = np.repeat(np.arange(len(sharp)), k)
    t = (np.concatenate([np.arange(n) for n in k]) + 0.5) / np.repeat(k, k)
    return a[rep] + (b[rep] - a[rep]) * t[:, None]


def comp_diag(V, F, Fw):
    """RND-OM-2: 용접 기준 연결 덩어리 — (면마다 덩어리 번호, 덩어리마다 상자 대각선). importance()의 부품 크기와 같은 방법."""
    import scipy.sparse as sp, scipy.sparse.csgraph as cg
    nv = int(Fw.max()) + 1
    g = sp.coo_matrix((np.ones(len(Fw) * 2), (np.r_[Fw[:, 0], Fw[:, 1]], np.r_[Fw[:, 1], Fw[:, 2]])), shape=(nv, nv))
    lab = np.unique(cg.connected_components(g, directed=False)[1][Fw[:, 0]], return_inverse=True)[1]
    T = V[F]; k = lab.max() + 1; mn = np.full((k, 3), np.inf); mx = np.full((k, 3), -np.inf)
    np.minimum.at(mn, lab, T.min(1)); np.maximum.at(mx, lab, T.max(1))
    return lab, np.linalg.norm(mx - mn, axis=1)


def importance(P, Nrm, surf, Fw, inv, V, F, fi, diag, k=16):
    """부품 덩어리·두께(공개판: 측정 가중치는 모두 같음)."""
    eps = diag * 1e-5
    t = surf.ray_dist(P - Nrm * eps, -Nrm)
                             
    import scipy.sparse as sp, scipy.sparse.csgraph as cg
    nv = inv.max() + 1
    g = sp.coo_matrix((np.ones(len(Fw) * 2), (np.r_[Fw[:, 0], Fw[:, 1]], np.r_[Fw[:, 1], Fw[:, 2]])), shape=(nv, nv))
    _, lab = cg.connected_components(g, directed=False)
    Vw = np.zeros((nv, 3)); Vw[inv] = V
    fl = lab[Fw[:, 0]]
    mn = np.full((lab.max() + 1, 3), np.inf); mx = np.full((lab.max() + 1, 3), -np.inf)
    np.minimum.at(mn, lab, Vw); np.maximum.at(mx, lab, Vw)
    cd = np.linalg.norm(mx - mn, axis=1)
    w = np.ones(len(P))
                                                                                       
    local = dict(comp=fl[fi], comp_diag=cd[fl[fi]], thick=np.where(np.isfinite(t), t, np.inf))
    return w / w.mean(), dict(components=int(lab.max() + 1), weighted=False), local


def gap_filled(surf, P, Nrm, dab, diag, comp, exclude=None, min_pts=12, surf_b=None):
    return dict(count=0, min_gap=None, points=0, sites=[])


def mirror_rotation(Pa, Pb, diag, m=10000, ca=None):
    """결과 표본을 축마다 거울로 뒤집거나 90°·180°·270° 돌려(중심 기준) 원본 표본과 가장 잘 맞는 것을 찾음(2.8).
    지금보다 4배 넘게 잘 맞고 대각선의 0.2% 안이면 그 변환을 돌려줌. 같은 거리면 거울상을 먼저 봄."""
    sub = Pb[np.linspace(0, len(Pb) - 1, min(m, len(Pb))).astype(int)]
    tree = cKDTree(Pa); c = (Pb.min(0) + Pb.max(0)) / 2
    now = float(tree.query(sub, workers=-1)[0].mean()); best = None; ax = 'XYZ'
    to = c if ca is None else ca                                               
    if ca is not None:
        moved = float(tree.query(sub - c + ca, workers=-1)[0].mean())
        now = min(now, moved)                                                         
    cand = []
    for k in range(3):
        M = np.eye(3); M[k, k] = -1; cand.append(('MIRROR', ax[k], 0, M))
    for k in range(3):
        for deg in (90, 180, 270):
            t = np.radians(deg); i, j = [q for q in range(3) if q != k]; R = np.eye(3)
            R[i, i] = R[j, j] = np.cos(t); R[i, j] = -np.sin(t); R[j, i] = np.sin(t); cand.append(('ROTATED', ax[k], deg, np.round(R)))
    for kind, a, deg, M in cand:
        d = float(tree.query((sub - c) @ M.T + to, workers=-1)[0].mean())
        if best is None or d < best[0] - 1e-12: best = (d, kind, a, deg)
    d, kind, a, deg = best
    if d < 0.25 * now and d < 0.002 * diag:
        return dict(kind=kind, axis=a, deg=(360 - deg) % 360 if kind == 'ROTATED' else 0, fit=d, now=now)
    if ca is not None: return None                                               
                                                            
    X = sub.copy(); Racc = np.eye(3)
    for _ in range(30):
        dd, j = tree.query(X, workers=-1); Y = Pa[j]; k = dd <= 3 * np.median(dd) + 1e-15
        mx, my = X[k].mean(0), Y[k].mean(0); U, _, Vt = np.linalg.svd((X[k] - mx).T @ (Y[k] - my))
        R = (U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt).T
        X = (X - mx) @ R.T + my; Racc = R @ Racc
    fit = float(tree.query(X, workers=-1)[0].mean())
    ang = float(np.degrees(np.arccos(np.clip((np.trace(Racc) - 1) / 2, -1, 1))))
    if fit < 0.25 * now and fit < 0.002 * diag and ang > 0.3:
        w_, v_ = np.linalg.eig(Racc); axv = np.real(v_[:, np.argmin(np.abs(w_ - 1))]); axv /= np.linalg.norm(axv)
        a = ax[int(np.argmax(np.abs(axv)))] if np.abs(axv).max() > 0.9 else '비스듬한'
        return dict(kind='ROTATED', axis=a, deg=round(ang, 1), fit=fit, now=now, icp=True)
    return None


def nonmanifold_edges(Fw):
    """용접된 면 기준: 면 3개 이상이 붙은 모서리 수(3D 프린트·시뮬레이션 메시 오류)."""
    E = np.sort(np.vstack([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), axis=1)
    _, c = np.unique(E[:, 0].astype(np.int64) * (int(Fw.max()) + 1) + E[:, 1], return_counts=True)
    return int((c > 2).sum())


def self_intersections(sc, V, F, Fw):
    """같은 덩어리(용접 기준 연결된 면) 안에서 모서리가 다른 면을 뚫고 지나가는 곳(2.8).
    모든 모서리를 광선으로 쏴서(Open3D, 모든 교차) 그 모서리 길이 안에서 맞은 면 중 모서리 끝점을 공유하지 않는 같은 덩어리 면을 셈.
    결과: 교차에 걸린 면의 면적 비율. 서로 다른 부품끼리 닿는 것(조립)은 세지 않음."""
    import scipy.sparse as sp, scipy.sparse.csgraph as cg
    nv = int(Fw.max()) + 1
    g = sp.coo_matrix((np.ones(len(Fw) * 2), (np.r_[Fw[:, 0], Fw[:, 1]], np.r_[Fw[:, 1], Fw[:, 2]])), shape=(nv, nv))
    _, lab = cg.connected_components(g, directed=False); fcomp = lab[Fw[:, 0]]
    Eall = np.vstack([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]); Pall = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    key = np.sort(Eall, 1); _, u = np.unique(key[:, 0].astype(np.int64) * nv + key[:, 1], return_index=True)
    E, Pe = Eall[u], Pall[u]
    a, b = V[Pe[:, 0]], V[Pe[:, 1]]
    hit_faces = np.zeros(len(F), bool)
    for s in range(0, len(E), 500000):
        rays = np.hstack([a[s:s + 500000], b[s:s + 500000] - a[s:s + 500000]]).astype(np.float32)
        r = sc.list_intersections(o3d.core.Tensor(rays))
        spl = r['ray_splits'].numpy(); t = r['t_hit'].numpy(); pid = r['primitive_ids'].numpy().astype(np.int64)
        rid = np.repeat(np.arange(len(spl) - 1), np.diff(spl)) + s
        k = (t > 1e-3) & (t < 1 - 1e-3); rid, pid = rid[k], pid[k]
        fw = Fw[pid]; e0, e1 = E[rid, 0], E[rid, 1]
        share = (fw == e0[:, None]).any(1) | (fw == e1[:, None]).any(1)
        k = ~share & (fcomp[pid] == lab[e0])
        hit_faces[pid[k]] = True
    area = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    return dict(faces=int(hit_faces.sum()), area_pct=100 * float(area[hit_faces].sum() / max(area.sum(), 1e-30)))


def visible(surf, P, Nrm, diag, ndir=14):
    """표본 점이 밖에서 보이는가(여러 방향 중 하나라도 막히지 않고 나가면 보임). 안쪽에 묻힌 면·붙은 면은 제외."""
    from .render import DIRS
    vis = np.zeros(len(P), bool); eps = diag * 1e-5
    for d in DIRS[:ndir]:
        dd = np.broadcast_to(d, P.shape)
        side = np.sign(np.einsum('ij,j->i', Nrm, d)); side[side == 0] = 1
        o = P + Nrm * side[:, None] * eps * 3
        t = surf.ray_dist(o, dd)
        vis |= ~np.isfinite(t)
    return vis


def flipped_area(V, F, Fw):
    return 0.0


def winding_consistency(Fw):
    """내부 모서리 중 이웃 면이 같은 방향으로 지나는(=면 방향이 어긋난) 비율."""
    E = np.vstack([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]])
    key_dir = E[:, 0] * (Fw.max() + 1) + E[:, 1]
    _, c = np.unique(key_dir, return_counts=True)
    und = np.sort(E, axis=1); key = und[:, 0] * (Fw.max() + 1) + und[:, 1]
    _, cu = np.unique(key, return_counts=True)
    interior = int((cu == 2).sum())
    return float((c >= 2).sum()) / max(interior, 1)
