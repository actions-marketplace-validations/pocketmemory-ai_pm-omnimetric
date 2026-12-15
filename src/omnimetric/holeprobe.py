"""M1 면적 셈: 고리 둘레 공 안의 원본 면적 - 결과 면적.  M2 점: 공 안 원본 면에 점을 촘촘히 찍어 결과 면에 '덮이지 않은' 점 비율 × 원본 면적."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from . import geom as G


def _tri(V, F):
    c = V[F].mean(1); a = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    return c, a


def probe(Vwa, openA, Vwb, openB, VA, FA, VB, FB, SB, diag, nmax=30, rmin=0.0):
    out = []
    if len(openB) == 0: return out
    a_, b_ = Vwb[openB[:, 0]], Vwb[openB[:, 1]]; mid = (a_ + b_) / 2
    new = np.ones(len(openB), bool)
    if len(openA): new = cKDTree(G.edge_samples(Vwa, openA, 0.0025 * diag)).query(mid, workers=-1)[0] > 0.005 * diag
    E = openB[new]
    if not len(E): return out
    u, inv = np.unique(E.ravel(), return_inverse=True); e2 = inv.reshape(-1, 2)
    nc, lab = connected_components(coo_matrix((np.ones(len(e2)), (e2[:, 0], e2[:, 1])), shape=(len(u), len(u))), directed=False)
    deg = np.bincount(e2.ravel(), minlength=len(u))
                                                                                          
    cand = []
    for c in range(nc):
        vs = np.where(lab == c)[0]
        if len(vs) < 3: continue
        P = Vwb[u[vs]]; ctr = P.mean(0); r = float(np.linalg.norm(P - ctr, axis=1).max())
        if r >= rmin * diag: cand.append((vs, ctr, r))
    if not cand: return out
    cA, aA = _tri(VA, FA); cB, aB = _tri(VB, FB); kA, kB = cKDTree(cA), cKDTree(cB)
    for vs, ctr, r in cand:
        R = 1.25 * r + 1e-4 * diag
        ia = kA.query_ball_point(ctr, R); ib = kB.query_ball_point(ctr, R)
        m1 = float(aA[ia].sum() - aB[ib].sum())
                                                              
        if not len(ia): continue
        Pq, fq, _, _ = G.sample(VA, FA[ia], 2000, seed=7)
        d, nb = SB.closest(Pq)
        na = G.face_normals(VA, FA[ia])[fq]
        unc = (d > 0.1 * r) | (np.abs((na * nb).sum(1)) < 0.9)
        m2 = float(unc.mean() * aA[ia].sum())
        out.append(dict(closed=bool((deg[vs] == 2).all()), n=len(vs), r_mm=r * 1000, m1_mm2=m1 * 1e6, m2_mm2=m2 * 1e6, local_mm2=float(aA[ia].sum()) * 1e6, frac=m1 / max(float(aA.sum()), 1e-30), frac2=m2 / max(float(aA.sum()), 1e-30), ctr=(ctr * 1000).round(1).tolist()))
    out.sort(key=lambda x: -x['m1_mm2'])
    return out[:nmax]
