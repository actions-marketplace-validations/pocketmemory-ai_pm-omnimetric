"""Largest distance measured part against the same part (I-257).

The whole-model maximum takes the nearest surface of the whole result. In an assembly that surface can belong to a neighbour
(a bolt inside a hole), so the distance comes out smaller than the real change of the part.
Here parts are paired by name, every pair is moved to its own cell far from the others, and the same two methods
(certify = main, indep = independent) measure that spread-out model. A neighbour can then never be the nearest surface."""
import numpy as np
from scipy.spatial import cKDTree


def _boxes(V, F, kid, n):
    T = V[F]; mn = np.full((n, 3), np.inf); mx = np.full((n, 3), -np.inf)
    np.minimum.at(mn, kid, T.min(1)); np.maximum.at(mx, kid, T.max(1))
    return mn, mx


def pair_parts(ka, kb, ba, bb):
    """Pairs (index in A, index in B). One name on each side: paired by name, unless the centre moved by more than half the part size. Repeated names: only when the counts match and the two
    are each other's nearest and closer than a quarter of the part size. Anything unsure is left out (the whole-model maximum still covers it)."""
    ga, gb = {}, {}
    for g, keys, box in ((ga, ka, ba), (gb, kb, bb)):
        for i, k in enumerate(keys):
            if np.isfinite(box[0][i, 0]): g.setdefault(k[0], []).append(i)
    out = []
    for nm, ia in ga.items():
        ib = gb.get(nm)
        if not ib or len(ia) != len(ib): continue
        if len(ia) == 1:   # same name but far away = moved, or two names were swapped: that is not a shape difference of this part
            a, b = ia[0], ib[0]; c = (bb[0][b] + bb[1][b] - ba[0][a] - ba[1][a]) / 2
            if np.linalg.norm(c) <= 0.5 * np.linalg.norm(ba[1][a] - ba[0][a]): out.append((a, b))
            continue
        ia, ib = np.array(ia), np.array(ib); ca, cb = (ba[0][ia] + ba[1][ia]) / 2, (bb[0][ib] + bb[1][ib]) / 2
        d, j = cKDTree(cb).query(ca); _, back = cKDTree(ca).query(cb)
        ok = (back[j] == np.arange(len(ia))) & (d < 0.25 * np.linalg.norm(ba[1][ia] - ba[0][ia], axis=1))
        out += [(int(ia[q]), int(ib[j[q]])) for q in np.flatnonzero(ok)]
    return out


def _spread(V, F, kid, move, use):
    """Every used part gets its own copy of its vertices, moved to its cell."""
    keep = use[kid]; F, kid = F[keep], kid[keep]
    u, inv = np.unique(np.column_stack([np.repeat(kid, 3), F.reshape(-1)]), axis=0, return_inverse=True)
    return V[u[:, 1]] + move[u[:, 0]], inv.reshape(-1, 3), keep


def measure(A, Fa, B, Fb, part_index, keepA=None, tol=None):
    """part_index(M, F, level) -> (part number per face, [(name to pair by, name to show)] per part) or None. Lengths in file units.
    Returns None when there are not at least two paired parts."""
    side = []
    for M, F in ((A, Fa), (B, Fb)):
        s = []
        for level in (0, 1):   # mesh names or the names one level up, whichever pairs more parts
            r = part_index(M, F, level)
            if r is not None: s.append((r[0], r[1], _boxes(M.V, F, r[0], len(r[1]))))
        side.append(s)
    best = None
    for x in side[0]:
        for y in side[1]:
            q = pair_parts(x[1], y[1], x[2], y[2])
            rank = (len(q), len({k[0] for k in x[1]}))   # same number of pairs: the level with more different names (USD meshes are often all called 'Mesh')
            if best is None or rank > best_rank: best, best_rank = (q, x, y), rank
    if best is None: return None
    pairs, (ia, ka, ba), (ib, kb, bb) = best; total = int(np.isfinite(ba[0][:, 0]).sum())
    if len(pairs) < 2: return None
    changed = _changed(A.V, Fa, ia, len(ka), B.V, Fb, ib, len(kb), pairs)
    base = dict(max=0.0, ub=0.0, part=None, side=None, point=None, agree=True, check=0.0, paired=len(pairs), parts=total, changed=len(changed), sec=0.0, _ia=ia)
    if not changed: return base
    p = np.array(changed); mn, mx = np.minimum(ba[0][p[:, 0]], bb[0][p[:, 1]]), np.maximum(ba[1][p[:, 0]], bb[1][p[:, 1]])
    size = np.linalg.norm(mx - mn, axis=1); size = np.maximum(size, 1e-12 * size.max())
    group = np.floor(np.log(size.max() / size) / np.log(8)).astype(int)   # similar sizes together: small parts keep their float32 precision
    for g in np.unique(group):
        q = group == g; r = _run(A, Fa, ia, B, Fb, ib, p[q], mn[q], mx[q], len(ka), len(kb), keepA, tol)
        if r is None: continue
        if r['max'] > base['max']: base.update({k: r[k] for k in ('max', 'side', 'point', '_chk')}, part=ka[r['a']][1], _a=r['a'])
        base.update(ub=max(base['ub'], r['ub']), check=max(base['check'], r['check']), agree=base['agree'] and r['agree'], sec=base['sec'] + r['sec'])
    return base


def _changed(VA, FA, ia, na, VB, FB, ib, nb, pairs):
    """Pairs whose triangles are not exactly the same set (the same set has distance 0)."""
    oa, ob = np.argsort(ia, kind='stable'), np.argsort(ib, kind='stable')
    sa, sb = np.r_[0, np.cumsum(np.bincount(ia, minlength=na))], np.r_[0, np.cumsum(np.bincount(ib, minlength=nb))]
    def tri(V, F): t = V[F].reshape(-1, 9); return t[np.lexsort(t.T)]
    return [(a, b) for a, b in pairs if sa[a + 1] - sa[a] != sb[b + 1] - sb[b]
            or not np.array_equal(tri(VA, FA[oa[sa[a]:sa[a + 1]]]), tri(VB, FB[ob[sb[b]:sb[b + 1]]]))]


def _run(A, Fa, ia, B, Fb, ib, p, mn, mx, na, nb, keepA, tol):
    from . import certify as CT, indep as IX, geom as G
    diag = float(np.linalg.norm(mx - mn, axis=1).max()); cell = 2.0 * diag   # gap to a neighbour cell >= the largest distance inside a cell
    side = int(np.ceil(len(p) ** (1 / 3) - 1e-9)); k = np.arange(len(p))
    at = (np.column_stack([k % side, k // side % side, k // side ** 2]) - (side - 1) / 2) * cell - (mn + mx) / 2
    def spread(M, F, i, col, n):
        use = np.zeros(n, bool); use[p[:, col]] = True; mv = np.zeros((n, 3)); mv[p[:, col]] = at
        return _spread(M.V, F, i, mv, use)
    (VA, FA, ua), (VB, FB, _) = spread(A, Fa, ia, 0, na), spread(B, Fb, ib, 1, nb)
    kA = None if keepA is None else keepA[ua]
    if kA is not None and not kA.any(): return None
    c = CT.certified(VA, FA, VB, FB, G.Surf(VA, FA), G.Surf(VB, FB), keepA=kA, abs_gap=1e-4 * diag, tol=tol)
    if c is None: return None
    pts = [(c['a2b']['lb_point'], 'A', c['a2b']['lb']), (c['b2a']['lb_point'], 'B', c['b2a']['lb'])]
    chk = IX.cross_check(VA, FA, VB, FB, main=c['lb'], points=pts, lb=c['lb'], ub=c['ub'], diag=diag, keepA=kA)
    s = 0 if pts[0][2] >= pts[1][2] else 1; pt = np.asarray(pts[s][0], float)
    q = int(np.argmin(np.abs(pt - (at + (mn + mx) / 2)).max(1)))
    return dict(max=c['lb'], ub=max(c['lb'], c['ub']), a=int(p[q, 0]), side='AB'[s], point=(pt - at[q]).tolist(), agree=chk['agree'], check=chk['value'], sec=c['sec'], _chk=chk)
