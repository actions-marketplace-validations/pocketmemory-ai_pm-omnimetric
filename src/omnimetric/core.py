"""OmniMetric 2 — 원본 대비 형상·시각 보존 평가(8개 지표 + 용도별 가중치 + 판정 관문).
같은 입력·같은 설정이면 같은 결과(고정 씨앗, 정확 거리, 고정 카메라)."""
import time, json, platform, os
import numpy as np
from scipy.spatial import cKDTree
from . import load as L, geom as G, render as R, structure as ST, surface as SF, par as _par

VERSION = '2.9.9-rd34'                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      

                                   
PRESETS = {
    'general':    dict(chamfer=20, hausdorff=10, smr=15, f1=15, normal=15, shape_visual=15, texture_visual=10),
    'simulation': dict(chamfer=20, hausdorff=20, smr=15, f1=15, normal=20, shape_visual=10, texture_visual=0),
    'visual':     dict(chamfer=10, hausdorff=5, smr=10, f1=10, normal=10, shape_visual=25, texture_visual=30),
}
COLLAPSE_SMALL_VIS_PCT = 5.0                                                                                    
PART_SPLIT_RATIO = 2.0                                                                                                                                        
CLEARANCE_FAIL_PCT = 5.0                                                                                  
X50 = dict(chamfer=0.005, hausdorff=0.03)                             
TOL = (0.01, 0.015)                                                          


def _s(x, x50): return 100.0 / (1.0 + (x / x50) ** 2)
def _wmean(x, w): return float((x * w).sum() / w.sum())


def _lab(c):
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    X = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / np.array([0.9505, 1.0, 1.089])
    f = np.where(X > 0.008856, np.cbrt(X), 7.787 * X + 16 / 116)
    return np.c_[116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])]


def _deltaE(a, b): return np.linalg.norm(_lab(a) - _lab(b), axis=1)


UNITS = [1.0, 0.001, 1000.0, 0.01, 100.0, 0.0254, 1 / 0.0254, 0.1, 10.0]
AXES = {'그대로': np.eye(3), 'Y위→Z위': np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),
        'Z위→Y위': np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)}


def auto_align(VA, VB):
    """단위·위쪽 축이 다른 흔한 경우만 맞춘다(크기 상자 비교). 회전·변형 같은 진짜 차이는 고치지 않음."""
    ea = VA.max(0) - VA.min(0); cands = []
    for an, R_ in AXES.items():
        Vr = VB @ R_.T; eb = Vr.max(0) - Vr.min(0)
        for u in UNITS:
            cands.append((float(np.abs(np.log((eb * u + 1e-12) / (ea + 1e-12))).max()), an, u, R_))
    e0 = min(c[0] for c in cands)
                                                                          
    tree = cKDTree(VA[np.linspace(0, len(VA) - 1, min(len(VA), 20000)).astype(int)])
    sub = np.linspace(0, len(VB) - 1, min(len(VB), 5000)).astype(int); best = None
    for err, an, u, R_ in cands:
        if err > e0 + 0.01: continue
        Vb = (VB @ R_.T) * u; sh = ((VA.min(0) + VA.max(0)) - (Vb.min(0) + Vb.max(0))) / 2
        d = float(tree.query(Vb[sub] + sh, workers=-1)[0].mean())
        if best is None or d < best[0] - 1e-12: best = (d, err, an, u, R_, sh)
    _, err, an, u, R_, shift = best
    Vb = (VB @ R_.T) * u
    return Vb, dict(axis=an, unit_scale=u, shift=shift.tolist(), bbox_mismatch=float(err))


                                                          
FORMAT_CANNOT = {'.stl': ('names', 'hierarchy', 'attributes', 'uv', 'materials', 'instances'),
                 '.ply': ('names', 'hierarchy', 'attributes', 'materials', 'instances'),
                 '.obj': ('hierarchy', 'attributes', 'instances')}
NO_COLOR_EXT = ('.stl',)
ONE_MESH_EXT = ('.stl', '.ply')


def evaluate(orig, opt, preset='general', n=200000, render=True, weights=None, align=False, info=True, tol_mm=None, total_kg=None, unit=None, judge='score'):
    """성공·실패·예외 모두 끝나면 지움(예전에는 %TEMP%/om2_* 가 남았음). 평가 값은 그대로."""
    import tempfile, shutil
    tmp = tempfile.mkdtemp(prefix='om2_')
    try: return _evaluate(orig, opt, preset, n, render, weights, align, info, tol_mm, total_kg, tmp, unit, judge)
    finally: shutil.rmtree(tmp, ignore_errors=True)


def _evaluate(orig, opt, preset, n, render, weights, align, info, tol_mm, total_kg, tmp, unit=None, judge='score'):
    t0 = time.time(); flags, notes = [], []
    A, B = L.load(orig, os.path.join(tmp, 'a')), L.load(opt, os.path.join(tmp, 'b'))                                   
    notes += [f'원본: {n_}' for n_ in A.notes] + [f'결과: {n_}' for n_ in B.notes]
    if unit:                                                            
        um_ = {'mm': 0.001, 'cm': 0.01, 'm': 1.0, 'in': 0.0254}[unit]
        for M_ in (A, B):
            if not getattr(M_, 'unit_authored', False) or getattr(M_, 'unit_m', None) is None: M_.unit_m = um_; M_.unit_user = True
        if any(getattr(M_, 'unit_user', False) for M_ in (A, B)): notes.append(f'단위: 사용자가 정한 대로 1단위 = {unit}')
        else: notes.append(f'단위: --unit {unit}은 쓰지 않음 — STEP·IGES·IFC·단위가 적힌 USD는 파일의 단위를 씀')
    ua, ub = getattr(A, 'unit_m', None), getattr(B, 'unit_m', None)
    if ua and ub and abs(ub / ua - 1) > 1e-6 and getattr(A, 'unit_authored', True) and getattr(B, 'unit_authored', True):                                                                                                         
        B.V = B.V * (ub / ua); B.render_path = None
        notes.append(f'단위 맞춤: 결과 {ub:g} m/단위 → 원본 {ua:g} m/단위(×{ub / ua:.6g})')
        flags.append(dict(level='정보', code='UNIT_CONVERTED', msg=f'두 파일의 단위가 달라(원본 {ua:g} m, 결과 {ub:g} m) 결과를 원본 단위로 바꾼 뒤 측정함'))
    alignment = dict(requested=bool(align), applied=False)
    if align:
        Vb, ainfo = auto_align(A.V, B.V)                                  
        diag0 = np.linalg.norm(A.V.max(0) - A.V.min(0)); sh_ = np.asarray(ainfo['shift']); sl_ = float(np.linalg.norm(sh_)); um_ = getattr(A, 'unit_m', None)
        alignment.update(axis=ainfo['axis'], unit_scale=ainfo['unit_scale'], shift=sh_.tolist(), shift_len=sl_, shift_pct_diag=100 * sl_ / diag0,
                         shift_mm=None if um_ is None else 1000 * sl_ * um_)
        if ainfo['axis'] != '그대로' or ainfo['unit_scale'] != 1.0 or sl_ > 0.01 * diag0:                                  
            B.V = Vb + sh_
            notes.append(f"자동 맞춤 적용: 축 {ainfo['axis']}, 단위 ×{ainfo['unit_scale']:g}, 위치 이동 {sl_:.4g}(원본 단위)")
            flags.append(dict(level='정보', code='ALIGNED', msg='결과 파일의 단위·축·위치를 원본에 맞춘 뒤 측정함(보정 내용은 메모)'))
            B.render_path = None
            res_ = float(np.linalg.norm((B.V.min(0) + B.V.max(0)) / 2 - (A.V.min(0) + A.V.max(0)) / 2))
            alignment.update(applied=True, residual=res_, residual_mm=None if um_ is None else 1000 * res_ * um_)
                                                                                          
            if ainfo['axis'] == '그대로' and ainfo['unit_scale'] == 1.0:
                amt = f"{alignment['shift_mm']:.3f}mm" if um_ is not None else f'{sl_:.4g}(원본 단위)'
                flags.append(dict(level='주의', code='ALIGN_SHIFT', args=dict(mm=alignment['shift_mm'], pct=100 * sl_ / diag0),
                                  msg=f'정렬로 감춰진 이동 — 결과 전체가 원본에서 {amt}(대각선의 {100 * sl_ / diag0:.2f}%) 떨어져 있어 옮겨 맞춘 뒤 잼. 형상 차이 숫자에는 이 이동이 들어 있지 않음(원점·배치 확인)'))
        else:
            notes.append(f'자동 맞춤 요청 — 축·단위가 같고 위치 차이({sl_:.4g}, 대각선의 {100 * sl_ / diag0:.2f}%)가 1% 미만이라 옮기지 않고 형상 차이로 그대로 잼')
    origin = (A.V.min(0) + A.V.max(0)) / 2
    if np.abs(origin).max() > 1e3 * max(np.linalg.norm(A.V.max(0) - A.V.min(0)), 1e-9) or np.abs(origin).max() > 1e4:
        notes.append(f'좌표가 원점에서 멂(중심 {np.round(origin, 2).tolist()}) → 계산 정밀도를 위해 두 파일을 같은 양만큼 옮긴 뒤 측정(결과에는 영향 없음)')
    A.V = A.V - origin; B.V = B.V - origin
    Fa, Fwa, inva, oka = G.clean(A.V, A.F); Fb, Fwb, invb, okb = G.clean(B.V, B.F)
    A.FP_clean, B.FP_clean = A.FP[oka], B.FP[okb]
    for M_, ok_ in ((A, oka), (B, okb)): M_.PI_clean = None if getattr(M_, 'PI', None) is None else M_.PI[ok_]   # I-257
    for M_, ok_ in ((A, oka), (B, okb)): M_.VNF_clean = None if getattr(M_, 'VNF', None) is None else M_.VNF[ok_]   # RND-OM-1
    if len(Fa) == 0 or len(Fb) == 0: raise ValueError('유효한 면이 없음')
    lo, hi = A.V.min(0), A.V.max(0); diag = float(np.linalg.norm(hi - lo))
    dB = float(np.linalg.norm(B.V.max(0) - B.V.min(0)))
                  
    ratio = dB / diag; size_ratio = float(ratio)
    if abs(ratio - 1) > 0.02:
        guess = min([0.001, 0.01, 0.0254, 0.1, 10, 39.37, 100, 1000], key=lambda u: abs(np.log(ratio / u)))
        unit_like = abs(np.log(ratio / guess)) < np.log(1.1)                                                         
        flags.append(dict(level='치명', code='SCALE', msg=f'크기가 다름(결과/원본 {ratio:.4f}배). ' + (f'단위 차이 의심(×{guess})' if unit_like else '단위 차이는 아님 — 일부 부품이 밖으로 나갔거나 돌아갔는지, 형상 변화 확인')))
    else:
        ax = (B.V.max(0) - B.V.min(0)) / np.maximum(hi - lo, 1e-12); big = (hi - lo) > 0.05 * diag
        if big.any() and np.ptp(ax[big]) < 0.003 and 0.003 < abs(ax[big].mean() - 1) <= 0.02:
            sc_ = float(ax[big].mean()); cB = (B.V.min(0) + B.V.max(0)) / 2
                                                                                                            
                                                                                                            
            SA = G.Surf(A.V, Fa); Pq = G.sample(B.V, Fb, 20000, seed=G.SEED + 7)[0]
            d_raw = float(SA.closest(Pq, exact=False)[0].mean()); d_sc = float(SA.closest((Pq - cB) / sc_ + (lo + hi) / 2, exact=False)[0].mean())                                         
            explains = d_sc < 0.5 * d_raw
            if explains and tol_mm is None:
                B.V = (B.V - cB) / sc_ + cB; dB = float(np.linalg.norm(B.V.max(0) - B.V.min(0)))                                        
                notes.append(f'결과가 모든 방향으로 {(sc_ - 1) * 100:+.2f}% 커서 크기를 맞춘 뒤 형상을 측정함(맞추면 평균 거리 {d_raw:.4g} → {d_sc:.4g})')
                flags.append(dict(level='주의', code='SCALE_SMALL', msg=f'전체 크기가 원본과 {(sc_ - 1) * 100:+.2f}% 다름(모든 방향 같은 비율) — 형상은 크기를 맞춘 뒤 측정함. 내보내기 배율·단위 확인'))
            elif explains:
                notes.append(f'결과가 모든 방향으로 {(sc_ - 1) * 100:+.2f}% 큼 — 고객 허용 오차 판정이라 크기를 맞추지 않고 그대로 잼')
                flags.append(dict(level='주의', code='SCALE_SMALL', msg=f'전체 크기가 원본과 {(sc_ - 1) * 100:+.2f}% 다름(모든 방향 같은 비율) — 허용 오차 판정을 위해 크기를 맞추지 않고 그대로 측정함. 내보내기 배율·단위 확인'))
            else:
                notes.append(f'결과 상자가 모든 방향으로 {(sc_ - 1) * 100:+.2f}% 크지만 배율로 설명되지 않음(크기를 맞춰도 평균 거리 {d_raw:.4g} → {d_sc:.4g}) — 표면이 고르게 밀린 것으로 보고 크기 보정 없이 그대로 잼')
    shift = float(np.linalg.norm((B.V.min(0) + B.V.max(0)) / 2 - (lo + hi) / 2)) / diag
    if shift > 0.01: flags.append(dict(level='치명', code='OFFSET', msg=f'위치가 어긋남(중심 이동 {shift*100:.2f}% of 대각선)'))
    _h = lambda x: __import__('hashlib').md5(np.ascontiguousarray(x).tobytes()).hexdigest()[:8]
    ichk = [_h(A.V), _h(Fa), _h(B.V), _h(Fb)]                                                                       
                       
    Pa, fia, area_a, bya = G.sample(A.V, Fa, n); Pb, fib, area_b, byb = G.sample(B.V, Fb, n, seed=G.SEED + 1)
    Na, Nb = G.face_normals(A.V, Fa)[fia], G.face_normals(B.V, Fb)[fib]
    SA, SB = G.Surf(A.V, Fa), G.Surf(B.V, Fb)
    gross = any(f['level'] == '치명' and f['code'] in ('SCALE', 'OFFSET') for f in flags)
                                                                                        
                                                 
    ix_early = None
    if not gross and os.environ.get('OM2_OVERLAP', '1') != '0':
        from . import indep as IX
        ix_early = IX.Early(A.V, Fa, B.V, Fb)
                                                                                              
                                                                    
    def _dedup(F, Fw):
        _, k, _ = _par.urows(np.sort(Fw, 1)); k = np.sort(k); return F[k], Fw[k], 1 - len(k) / max(len(F), 1)                                                   
    _mres = {}
    def _mesh_pre():
                                                                                                               
        j0 = _par.BgEach([('db', lambda: _dedup(Fb, Fwb))]); da = _dedup(Fa, Fwa); db = j0.get('db'); _mres['d'] = (da, db)
        Vwa = np.zeros((inva.max() + 1, 3)); Vwa[inva] = A.V; Vwb = np.zeros((invb.max() + 1, 3)); Vwb[invb] = B.V
        j = _par.BgEach([('fb', lambda: G.flipped_area(B.V, db[0], db[1])), ('ea', lambda: G.edges_info(Fwa, Vwa)), ('eb', lambda: G.edges_info(Fwb, Vwb)),
                         ('nm', lambda: [G.nonmanifold_edges(da[1]), G.nonmanifold_edges(db[1])])])
        fl = (G.flipped_area(A.V, da[0], da[1]), j.get('fb'))
        return da, db, fl, Vwa, Vwb, j.get('ea'), j.get('eb'), j.get('nm')
    sf_bg = mesh_bg = None
    if os.environ.get('OM2_OVERLAP', '1') != '0':
        def _mass_pre():                                                                                       
            import trimesh as _tm
            def f(V, F):
                mp = _tm.Trimesh(V, F, process=False).mass_properties
                return abs(float(mp['volume'])), np.asarray(mp['center_mass'], float), np.sort(np.linalg.eigvalsh(np.asarray(mp['inertia'], float) * np.sign(mp['volume'] or 1)))
            da, db = _mres['d']; return f(A.V, da[0]), f(B.V, db[0])
        mesh_bg = _par.Bg([('m', _mesh_pre), ('mp', _mass_pre)])
        sf_bg = _par.Bg([('iou', lambda: SF.voxel_iou(A.V, Fa, B.V, Fb, lo, hi, diag))])
                                                                                                        
                                                               
    pp_bg = None
    if os.environ.get('OM2_OVERLAP', '1') != '0':
        pp_bg = _par.Bg([
                         ('mpa', lambda: _mass_parts(A.V, Fa, Fwa, A.FP_clean, _part_keys(getattr(A, 'names', None), A.parts, getattr(A, 'chains', None)))),
                         ('mpb', lambda: _mass_parts(B.V, Fb, Fwb, B.FP_clean, _part_keys(getattr(B, 'names', None), B.parts, getattr(B, 'chains', None))))])
    if gross:                                                
        SA.exact_ok = SB.exact_ok = False; notes.append('크기·위치가 크게 달라 최대 오차 정밀 재계산은 생략(판정은 이미 불합격)')
                                                                                                             
    _cb = _par.Bg([('ba', lambda: SA.closest(Pb))]) if os.environ.get('OM2_OVERLAP', '1') != '0' else None
    dab, nab, pidb, byab = SB.closest(Pa, full=True); dba, _ = _cb.get('ba') if _cb is not None else SA.closest(Pb)
                                            
    wa, imp, loc = G.importance(Pa, Na, SA, Fwa, inva, A.V, Fa, fia, diag)
    nn = cKDTree(Pa).query(Pb, workers=-1, eps=0.5 if gross else 0)[1]; wb = wa[nn]                                                                     
                                                                         
                                                                    
                                                                                                            
                                                                                    
    Lc = loc['comp_diag']; part_basis = 'components'
    pdg = _named_part_diag(A, Fa)
    if pdg is not None and int(pdg[2].sum()) >= 2:
        named_ = np.array([not k.startswith('#') for k in sorted(set(_part_keys(A.names, A.parts, getattr(A, 'chains', None))))], bool)
        pk_s = pdg[0][fia]; use_ = named_[pk_s] & (pdg[1][pk_s] > 0)
        if use_.any(): Lc = np.where(use_, pdg[1][pk_s], Lc); part_basis = 'named_parts' if use_.all() else 'named_parts+components'
    La = np.clip(Lc, 0.01 * diag, diag); Lb_ = La[nn]
    # RND-OM-2: 결과 표본은 '자기 부품'의 원본 크기로 나눔. 가장 가까운 원본 표본의 부품을 쓰면 큰 부품의 차이를 옆에 붙은
    #   작은 부품 크기로 나눠 부풀렸음(배관 0.6%→3.4%, AGV 0.3%→1.05%). ① 이름 부품은 같은 이름의 원본 크기 ② 그 밖은 결과 덩어리의
    #   표본 과반이 가장 가까운 원본 부품의 크기. 크기가 2배 넘게 달라진 부품·과반이 없는 덩어리는 예전 방식. 원본 쪽(ea)은 그대로.
    if part_basis != 'named_parts':
        cb_, cdb_ = G.comp_diag(B.V, Fb, Fwb); cb_ = cb_[fib]
        ks_, kn_ = np.unique(np.column_stack([cb_, np.round(La[nn] / diag * 1e6)]).astype(np.int64), axis=0, return_counts=True)
        top_ = np.zeros(len(cdb_)); np.maximum.at(top_, ks_[:, 0], kn_)
        maj_ = np.zeros(len(cdb_)); w_ = (kn_ == top_[ks_[:, 0]]) & (kn_ > 0.5 * np.bincount(cb_, minlength=len(cdb_))[ks_[:, 0]])
        maj_[ks_[w_, 0]] = ks_[w_, 1] * 1e-6 * diag
        fl_ = np.clip(cdb_, 0.01 * diag, diag); maj_ = np.where((maj_ <= 2 * fl_) & (fl_ <= 2 * maj_), maj_, 0.0)[cb_]
        Lb_ = np.where(maj_ > 0, maj_, Lb_)
    if pdg is not None and part_basis != 'components':
        pdb_ = _named_part_diag(B, Fb)
        if pdb_ is not None:
            da_ = {k: pdg[1][i] for i, k in enumerate(sorted(set(_part_keys(A.names, A.parts, getattr(A, 'chains', None))))) if not k.startswith('#')}
            own_ = np.array([da_.get(k, 0.0) for k in sorted(set(_part_keys(B.names, B.parts, getattr(B, 'chains', None))))])
            own_ = np.where((own_ <= 2 * pdb_[1]) & (pdb_[1] <= 2 * own_), own_, 0.0)[pdb_[0][fib]]
            Lb_ = np.where(own_ > 0, np.clip(own_, 0.01 * diag, diag), Lb_)
    vis = G.visible(SA, Pa, Na, diag)                                             
                                                                           
    hid_c = [int(c) for c in np.unique(loc['comp']) if vis[loc['comp'] == c].mean() < 0.02]
    hid = np.isin(loc['comp'], hid_c); hidden_info = None
    if hid_c:
        thick0 = np.minimum(loc['thick'], loc['comp_diag'])
        chg = [c for c in hid_c if np.median(dab[loc['comp'] == c]) > 0.5 * np.median(thick0[loc['comp'] == c])]
        hidden_info = dict(parts=len(hid_c), changed=len(chg), pct_surface=round(100 * float(hid.mean()), 2), excluded=preset != 'simulation')
        if chg:
            flags.append(dict(level='정보' if preset != 'simulation' else '주의', code='HIDDEN',
                              msg=f'밖에서 보이지 않는 내부 부품 {len(chg)}개가 결과에서 빠지거나 달라짐(원본 표면의 {hidden_info["pct_surface"]:.1f}%) — '
                                  + ('일반·시각화 기준에서는 정상 최적화로 보고 점수에서 뺌' if preset != 'simulation' else '시뮬레이션 기준이라 점수에 포함')))
        if preset != 'simulation':
                                                                                                         
                                                          
            k_ = _par.topk(np.where(hid, 0.0, dab), G.REFINE); k_ = k_[(~hid[k_]) & (dab[k_] > 0)]
            if len(k_) and SB.exact_ok:
                done_ = np.zeros(len(dab), bool)
                for _ in range(5):
                    SB.exact(Pa, k_, dab, pidb, byab); done_[k_] = True
                    top_ = _par.topk(np.where(hid, 0.0, dab), G.EXACT); k_ = top_[~done_[top_] & ~hid[top_] & (dab[top_] > 0)]
                    if not len(k_): break
                nab = SB.N[pidb]
            wa = wa * ~hid; dab = np.where(hid, 0.0, dab)
            wb = wa[nn]
    ea, eb = dab / La, dba / Lb_
                                          
    cd_rel = 0.5 * (_wmean(ea, wa) + _wmean(eb, wb))
    cd = 0.5 * (_wmean(dab, wa) + _wmean(dba, wb)); cd_plain = 0.5 * (dab.mean() + dba.mean())
    hd = float(max(dab.max(), dba.max())); hd99 = float(max(np.quantile(dab, .999), np.quantile(dba, .999)))
    hd95 = float(max(np.quantile(dab, .95), np.quantile(dba, .95)))                                                                              
                                                                                                   
                                                                   
                                                                                           
                                                                                   
                                                                             
                                                                         
    keepA = None
    if preset != 'simulation' and hid.any():                                                         
        keepA = ~hid[cKDTree(Pa).query(A.V[Fa].mean(1), workers=-1)[1]]
    cert = None
    if ix_early is not None: ix_early.start_dab(keepA)
    if not gross:
        from . import certify as CT
        cert = CT.certified(A.V, Fa, B.V, Fb, SA, SB, keepA=keepA, abs_gap=1e-4 * diag,
                            tol=None if (tol_mm is None or getattr(A, 'unit_m', None) is None) else tol_mm / 1000 / A.unit_m)
        hd_dense = cert['lb'] if cert else 0.0
    else:
        def _dense_max(Vf, Ff, S):
            P_ = np.concatenate([Vf[np.unique(Ff)], Vf[Ff].mean(1)]); d_ = S.closest(P_)[0]
            return d_, P_
        dnA, PA_ = _dense_max(A.V, Fa, SB); dnB, PB_ = _dense_max(B.V, Fb, SA)                         
        if keepA is not None: dnA = np.where(hid[cKDTree(Pa).query(PA_, workers=-1)[1]], 0.0, dnA)
        hd_dense = float(max(dnA.max(), dnB.max()))
    if hd_dense > hd: notes.append(f'최대 오차: 표면 전체를 빠짐없이 재서 {hd_dense:.4g}(표본만으로는 {hd:.4g})'); hd = hd_dense
                                                                                        
    if cert:
        o2r_max, r2o_max = max(float(dab.max()), cert['a2b']['lb']), max(float(dba.max()), cert['b2a']['lb'])
                                                                                                                    
        if o2r_max > cert['a2b']['ub'] * (1 + 1e-9) or r2o_max > cert['b2a']['ub'] * (1 + 1e-9):
            notes.append(f"표본 최대({max(o2r_max, r2o_max):.4g})가 계산 상한({max(cert['a2b']['ub'], cert['b2a']['ub']):.4g})보다 커서 상한까지로 맞춤(표본 float32 근사 오차)")
            o2r_max, r2o_max = min(o2r_max, cert['a2b']['ub']), min(r2o_max, cert['b2a']['ub'])
        max_pts = [(cert['a2b']['lb_point'], 'A', cert['a2b']['lb']), (cert['b2a']['lb_point'], 'B', cert['b2a']['lb'])]
                                                                                                              
                                                                                                                 
        if o2r_max == float(dab.max()) and o2r_max > cert['a2b']['lb']: max_pts.append((Pa[int(np.argmax(dab))].tolist(), 'A', o2r_max))
        if r2o_max == float(dba.max()) and r2o_max > cert['b2a']['lb']: max_pts.append((Pb[int(np.argmax(dba))].tolist(), 'B', r2o_max))
        max_method = 'bounded'                                            
    elif not gross:                                                   
        o2r_max, r2o_max = float(dab.max()), float(dba.max())
        max_pts = [(Pa[int(np.argmax(dab))].tolist(), 'A', o2r_max), (Pb[int(np.argmax(dba))].tolist(), 'B', r2o_max)]
        max_method = 'sample'
    else:
        o2r_max, r2o_max = max(float(dab.max()), float(dnA.max())), max(float(dba.max()), float(dnB.max()))
        max_pts = [(PA_[int(np.argmax(dnA))].tolist(), 'A', float(dnA.max())), (PB_[int(np.argmax(dnB))].tolist(), 'B', float(dnB.max()))]
        max_method = 'dense'                                       
    hd = max(o2r_max, r2o_max)
    max_rng = [hd, max(hd, cert['ub'])] if cert else [hd, None]
                                                                                      
    mchk = None
    if not gross:
        try:
            from . import indep as IX
            pre = ix_early.result() if ix_early is not None else None
            mchk = IX.cross_check(A.V, Fa, B.V, Fb, main=hd, points=max_pts, lb=max_rng[0], ub=max_rng[1], diag=diag, keepA=keepA, pre=pre)
            if not mchk['agree']:
                flags.append(dict(level='주의', code='MAX_CHECK', args=dict(main=hd, value=mchk['value'], at=mchk['at_main']),
                                  msg=f"최대 거리 두 방법이 다름 — 주 계산 {hd:.4g}, 독립 재측정 {mchk['value']:.4g}(같은 지점 {mchk['at_main']:.4g}, 원본 단위). 숫자 확인 필요"))
        except Exception as e:
            notes.append(f'독립 재측정 실패: {type(e).__name__}')
    else:
        notes.append('크기·위치가 크게 달라 독립 재측정은 생략(판정은 이미 불합격)')
    hd_rel = float(max(ea.max(), eb.max())); worst_comp = int(loc['comp'][np.argmax(ea)])
                                                                                                     
    studio_tol = dict(limit_pct_part=0.5, max_pct_part=100 * hd_rel, within=bool(100 * hd_rel <= 0.5))
    if not studio_tol['within']:
                                                                                                            
        _ia, _ib = int(np.argmax(ea)), int(np.argmax(eb)); _um = getattr(A, 'unit_m', None)
        _d, _L = (dab[_ia], La[_ia]) if ea[_ia] >= eb[_ib] else (dba[_ib], Lb_[_ib])
        _q = f'{100 * hd_rel:.2f}'
        if _um:
            _dm, _Lm = f'{1000 * float(_d) * _um:.1f}', f'{1000 * float(_L) * _um:.0f}'
            _ms = {'ko': f'부품 크기 대비 비율이 가장 큰 부품(크기 {_Lm} mm)에서 차이 {_dm} mm = {_q}% — Studio 품질 중심 멈춤 기준(0.5%)보다 큼. 표지의 최대 편차는 가장 크게 벌어진 점의 부품 기준이라 숫자가 다름',
                   'en': f'Largest error relative to its own part: {_dm} mm on a part of size {_Lm} mm = {_q}% — above the Studio quality-mode stop limit (0.5%). The cover figure is the largest absolute deviation, measured against the part where it occurs, so the two percentages differ',
                   'ja': f'部品寸法比が最も大きい部品（寸法 {_Lm} mm）で差 {_dm} mm = {_q}% — Studio 品質優先の停止基準（0.5%）を超えています。表紙の最大偏差は最も大きく離れた点の部品基準のため数値が異なります'}
            flags.append(dict(level='정보', code='STUDIO_TOL', msg=_ms['ko'], msgs=_ms))
        else:
            flags.append(dict(level='정보', code='STUDIO_TOL', msg=f'최대 형상 오차가 부품 크기의 {_q}% — Studio 품질 중심 멈춤 기준(0.5%)보다 큼'))
                                            
    smr, f1 = {}, {}
    for t in TOL:
        rec = _wmean(ea <= t, wa); prec = _wmean(eb <= t, wb)
        smr[t] = 100 * 0.5 * (rec + prec); f1[t] = 100 * (2 * prec * rec / (prec + rec) if prec + rec else 0)
                   
    dots = np.einsum('ij,ij->i', Na, nab)
    wv = wa * vis if vis.any() else wa
    (Fa_u, Fwa_u, dup_a), (Fb_u, Fwb_u, dup_b), (flip_a, flip_b), Vwa, Vwb, eia, eib, nm_ab = mesh_bg.get('m') if mesh_bg is not None else _mesh_pre()
    if dup_b - dup_a > 0.005: flags.append(dict(level='주의', code='DUPLICATE', msg=f'같은 자리에 겹친 중복 면 {100 * (dup_b - dup_a):.1f}% — 깜빡임·용량 낭비 원인'))
    flip = max(0.0, flip_b - flip_a)                                     
    local0 = np.minimum(loc['thick'], loc['comp_diag'])
                                                                                 
                                                                                           
    near_ = (dab < 0.002 * diag) & (dab < 0.25 * local0)

    def _twin(sus):
        return np.zeros(len(sus), bool)
    close = vis &(dab < 0.002 * diag) & (dab < 0.25 * local0)                                      
    inv_ = close & (dots < -0.5)
    if close.sum() > 100 and inv_.any():                                                                                     
        k_ = np.where(inv_)[0]; inv_[k_[_twin(k_)]] = False                                                 
    inv_frac = _wmean(inv_[close], wa[close]) if close.sum() > 100 else 0.0

    if (flip_a <= 0.01 and inv_frac > 0.05) or inv_frac > 0.5:
        flip = max(flip, inv_frac)
        if inv_frac > 0.5: flags.append(dict(level='주의', code='INVERTED', msg=f'면 방향이 원본과 반대(보이는 표면의 {inv_frac*100:.1f}%) — 뷰어에 따라 검게 보이거나 안 보일 수 있음'))
    ang = np.degrees(np.arccos(np.clip(np.abs(dots), 0, 1)))
    nsim = _wmean(np.clip(np.abs(dots), 0, 1), wv)
    Ea, openA, sharp, _ = eia; Eb, openB, _, Lb = eib
    Oa, Ob = len(openA), len(openB)
    pnwe = 100 * G.new_open_length(Vwa, openA, Vwb, openB, diag) / Lb                               
    es = G.edge_samples(Vwa, sharp, 0.002 * diag)
    if len(es):
        if len(es) > 100000: es = es[np.linspace(0, len(es) - 1, 100000).astype(int)]
        ce = np.clip(loc['comp_diag'][cKDTree(Pa).query(es, workers=-1)[1]], 0.01 * diag, diag)
        edge_keep = 100 * float((SB.closest(es)[0] <= 0.005 * ce).mean())
    else:
        edge_keep = None; notes.append('날카로운 모서리 없음 → 모서리 보존은 계산 제외')
    normal_score = 100 * nsim * 0.55 + (edge_keep if edge_keep is not None else 100 * nsim) * 0.25 + max(0, 100 - pnwe * 5) * 0.20
    normal_score *= (1 - flip)
    if pnwe > 0.5: flags.append(dict(level='주의', code='HOLES',                                                                   
                                     msg=f'멀리서 보는 용도라면 대개 문제없습니다. 가까이 보거나 시뮬레이션에 쓰신다면 리포트에서 위치를 확인하세요 — 면이 이어지지 않은 틈이 생겼습니다(전체 모서리 길이 중 {pnwe:.1f}%).',
                                     msgs=dict(en=f'Usually fine if viewed from a distance. For close-up views or simulation, check where they are in the report — some faces no longer join up, leaving small gaps ({pnwe:.1f}% of all edge length).',
                                               ja=f'離れて見る用途なら、たいてい問題ありません。近くで見る用途やシミュレーションに使う場合は、レポートで場所をご確認ください — 面がつながっていないすき間ができました（辺の長さ全体の{pnwe:.1f}%）。')))
    if pnwe >= 5 and flags and flags[-1].get('code') == 'HOLES':                                                                              
        f_ = flags[-1]; mm_ = f_.get('msgs', {})
        f_['msg'] = f'면 사이에 벌어진 틈이 꽤 생겼습니다(모서리의 {pnwe:.1f}%). 가까이 보면 틈이 보일 수 있으니 리포트에서 위치를 보고 쓰세요.'                               
        if 'en' in mm_: mm_['en'] = f'Quite a few gaps opened between faces ({pnwe:.1f}% of edges). They may show up close, so check where they are in the report before use.'
        if 'ja' in mm_: mm_['ja'] = f'面と面の間にすき間がかなりできました（辺の{pnwe:.1f}%）。近くで見るとすき間が見えることがあるため、レポートで場所を確認してからお使いください。'
                                                                                                  
                                                                                
    hole_pt = np.zeros(len(Pa), bool); hole_pct = 0.0
    try:
        if len(openB):
            rimB = G.edge_samples(Vwb, openB, 0.002 * diag)
            if len(openA) and len(rimB): rimB = rimB[cKDTree(G.edge_samples(Vwa, openA, 0.0025 * diag)).query(rimB, workers=-1)[0] > 0.005 * diag]
            if len(rimB):
                far_ = dab > 0.0005 * diag
                if far_.any():
                    d_rim = np.full(len(Pa), np.inf); d_rim[far_] = cKDTree(rimB).query(Pa[far_], workers=-1)[0]
                    hole_pt = far_ & (d_rim <= 1.05 * dab + 0.002 * diag)
                    hole_pct = 100 * float(_wmean(hole_pt, wa))
        if pnwe <= 0.5 and int(hole_pt.sum()) >= 20 and hole_pct > 0.02:                                        
            flags.append(dict(level='주의', code='HOLES',                                                             
                              msg=f'줄인 결과에 구멍이 생겼습니다 — 원본 표면의 {hole_pct:.2f}%가 비었습니다. 많이 줄일수록 생기기 쉬우니, 구멍이 문제가 되는 용도라면 감소 수준을 낮춰 다시 해 보세요.',
                              msgs=dict(en=f'The result has new holes — {hole_pct:.2f}% of the original surface is missing. Holes appear more easily at high reduction; if they matter for your use, try again with a lower reduction level.',
                                        ja=f'削減後の結果に穴ができました — 原本表面の{hole_pct:.2f}%が欠けています。強く削減するほど起きやすいため、穴が問題になる用途では削減レベルを下げて再実行してください。')))
    except Exception as e:
        notes.append(f'구멍 면적 점검 실패: {type(e).__name__}')
                                                                                                    
                                                                                   
    if len(openB) and not any(f['code'] == 'HOLES' for f in flags):
        try:
            from . import holeprobe as _hp
            rg_ = [x for x in _hp.probe(Vwa, openA, Vwb, openB, A.V, Fa, B.V, Fb, SB, diag, rmin=1e-3)
                   if x['m1_mm2'] > 0 and x['m2_mm2'] > 0 and max(x['m1_mm2'], x['m2_mm2']) <= 2 * min(x['m1_mm2'], x['m2_mm2'])]
            if rg_:
                fr_ = 100 * max(x['frac'] for x in rg_)
                ar_ = max(min(x['m1_mm2'], x['m2_mm2']) for x in rg_)                                                                           
                fa_ = (f'{ar_/100:,.0f} cm²' if ar_ >= 10000 else f'{ar_:,.0f} mm²' if ar_ >= 100 else f'{ar_:.2g} mm²')                                                 
                lt_ = fr_ < 0.01; fp_ = '0.01%' if lt_ else f'{fr_:.2f}%'                                 
                flags.append(dict(level='주의', code='HOLES', soft=True, msg=f'대부분의 용도에는 문제없습니다. 3D 프린트처럼 빈틈 없이 닫힌 모양이 꼭 필요할 때만 리포트에서 위치를 확인하세요 — 전체 겉면의 {fp_}{" 미만" if lt_ else ""}인 작은 구멍 {len(rg_)}곳{f"(가장 큰 곳 약 {fa_})" if ar_ < 100 else ""}.',                                                   
                                  msgs=dict(en=f'Fine for most uses. Check the report only if you need a fully closed shape, as for 3D printing — {len(rg_)} small hole(s), {"under " if lt_ else ""}{fp_} of the whole surface{f" (largest about {fa_})" if ar_ < 100 else ""}.',
                                            ja=f'ほとんどの用途では問題ありません。3Dプリントのようにすき間なく閉じた形が必要な場合だけ、レポートで場所をご確認ください — 表面全体の{fp_}{"未満" if lt_ else ""}の小さな穴が{len(rg_)}箇所{f"（最大 約{fa_}）" if ar_ < 100 else ""}。'), small=True))
        except Exception as e:
            notes.append(f'작은 구멍 점검 실패: {type(e).__name__}')
    if flip > 0.01: flags.append(dict(level='주의', code='FLIP', msg=f'면 방향 뒤집힘 {flip*100:.2f}%'))
                                                                       
    mesh_q = dict(nonmanifold=nm_ab, self_x=None)
    nm_new = mesh_q['nonmanifold'][1] - mesh_q['nonmanifold'][0]
    if nm_new >= 10 and nm_new > 5e-5 * Eb:
        flags.append(dict(level='주의' if preset == 'simulation' else '정보', code='NONMANIFOLD',
                          msg=f'면 3개 이상이 붙은 모서리(비다양체) {nm_new}개 늘어남(원본 {mesh_q["nonmanifold"][0]} → 결과 {mesh_q["nonmanifold"][1]}) — 3D 프린트·물리 시뮬레이션 메시 오류 원인'))
    try:
        sxb = G.self_intersections(SB.sc, B.V, Fb, Fwb)
        need = sxb['area_pct'] > 0.25 and sxb['faces'] >= 10
        sxa = G.self_intersections(SA.sc, A.V, Fa, Fwa) if need else dict(faces=None, area_pct=None)                               
        mesh_q['self_x'] = [sxa, sxb]
        if need and sxb['area_pct'] - sxa['area_pct'] > 0.25 and sxb['faces'] - sxa['faces'] >= 10:
            flags.append(dict(level='주의' if preset == 'simulation' else '정보', code='SELF_INTERSECT',
                              msg=f'면끼리 뚫고 지나가는 곳(자기 교차) — 결과 표면의 {sxb["area_pct"]:.2f}%(원본 {sxa["area_pct"]:.2f}%) · 충돌·물리 시뮬레이션·3D 프린트에서 오류 원인'))
    except Exception as e:
        notes.append(f'자기 교차 검사 실패: {type(e).__name__}')
                                                                     
    shade = None
    try:
        shade = SF.shading_normals(A, B, Fa, Fb, fia, bya, *SF.same_side(B, Fb, SB, Pa, Na, dab, nab, pidb, byab, diag), wv)
        if shade and shade.get('bad_pct') is not None and shade['bad_pct'] > 2:
            flags.append(dict(level='주의' if preset == 'visual' else '정보', code='NORMAL_SHADING',
                              msg=f'꼭짓점 법선(음영) 어긋남 — 보이는 표면의 {shade["bad_pct"]:.1f}%에서 원본 음영 방향과 30° 넘게 다름(모양은 같아도 얼룩·검은 면으로 보일 수 있음)'))
        elif shade and shade.get('flat_src'): notes.append('원본 꼭짓점 법선이 면마다 각진 법선(면 방향과 같음) → 결과에 없어도 뷰어가 같은 음영으로 그림')
        elif shade and shade.get('lost'): notes.append('원본엔 꼭짓점 법선이 있는데 결과엔 없음 — 뷰어가 다시 계산(각진·매끈 음영이 원본과 다를 수 있음)')
        if shade and shade.get('lost'):                                                                 
            flags.append(dict(level='정보', code='NORMALS_LOST', msg='꼭짓점 법선(음영 정보)이 결과에서 모두 빠짐 — 뷰어가 다시 계산하므로 곡면이 각지거나 원본과 다른 음영으로 보일 수 있음. 모양·판정에는 영향 없음',
                              msgs=dict(en='Vertex normals (shading data) are missing in the result — viewers will recompute them, so curved surfaces may look faceted or shaded differently from the original. Shape and verdict are not affected.',
                                        ja='頂点法線（陰影情報）が結果ですべて失われています — ビューアが再計算するため、曲面が角ばって見えたり原本と異なる陰影になる場合があります。形状と判定には影響しません。')))
    except Exception as e:
        notes.append(f'법선(음영) 비교 실패: {type(e).__name__}')
                                                              
    thick = loc['thick']; local = np.minimum(thick, loc['comp_diag'])
    col = (dab > 0.5 * local) & (dab > 0.0005 * diag)
    comps = {}
    for c in np.unique(loc['comp'][col]):
        k = col & (loc['comp'] == c); tot = (loc['comp'] == c).sum(); kv = k & vis; tv_ = ((loc['comp'] == c) & vis).sum()
        if k.sum() >= max(20, 0.02 * tot):
            comps[int(c)] = dict(pct_of_part=round(100 * k.sum() / tot, 1), pct_visible=round(100 * kv.sum() / max(tv_, 1), 1),
                                 median_rel=float(np.median(dab[k]) / loc['comp_diag'][k][0]), max_err=float(dab[k].max()),
                                 local_size=float(np.median(local[k])), part_size=float(loc['comp_diag'][k][0]),
                                 center=Pa[k].mean(0).round(3).tolist())
    miss = {c: v for c, v in comps.items() if v['pct_visible'] >= 60 and v['median_rel'] > 0.15}
    coll = {c: v for c, v in comps.items() if c not in miss}
    for c in miss: comps[c]['kind'] = '사라짐'
    for c in coll: comps[c]['kind'] = '붕괴'
                                                                                                              
                                                                                         
    nvis_ = max(int(vis.sum()), 1)
    for c in coll: comps[c]['pct_model_visible'] = round(100 * float(((loc['comp'] == c) & vis).sum()) / nvis_, 2)
    small = {c for c in coll if preset != 'simulation' and comps[c]['pct_model_visible'] < COLLAPSE_SMALL_VIS_PCT}
    coll_f = {c: v for c, v in coll.items() if c not in small}
    if miss: flags.append(dict(level='치명', code='MISSING', msg=f'사라진 부품 의심 {len(miss)}개(그 부품의 보이는 표면 대부분이 결과에 없음)'))
    if coll_f: flags.append(dict(level='치명', code='COLLAPSE', msg=f'형태 붕괴 의심 부품 {len(coll_f)}개(오차가 그 부분 두께·크기의 절반 이상)'))
    if small:
        n_, p_ = len(small), max(comps[c]['pct_model_visible'] for c in small)
        flags.append(dict(level='주의', code='COLLAPSE', args=dict(n=n_, vis=p_, limit=COLLAPSE_SMALL_VIS_PCT),
                          msg=f'작은 부품 형태 붕괴 의심 {n_}개(오차가 그 부분 두께·크기의 절반 이상) — 모델의 보이는 표면 {p_:.1f}%로 {COLLAPSE_SMALL_VIS_PCT:g}% 미만이라 화면 보기 용도에서는 검토(시뮬레이션 용도는 불합격)',
                          msgs=dict(en=f'Small part(s) likely collapsed: {n_} (error is at least half of the local thickness or size) — {p_:.1f}% of the visible model surface, under {COLLAPSE_SMALL_VIS_PCT:g}%, so review for viewing use (fail for simulation)',
                                    ja=f'小さな部品の形状の崩れの疑い {n_}個（誤差がその部分の厚み・大きさの半分以上）— モデルの見える表面の{p_:.1f}%で{COLLAPSE_SMALL_VIS_PCT:g}%未満のため、表示用途では要確認（シミュレーション用途は不合格）')))
    if comps:                                                                                                           
        try:
            lo_, ext_ = Pa.min(0), np.maximum(Pa.max(0) - Pa.min(0), 1e-12); bad_ = np.isin(loc['comp'], list(comps))
            pk_ = _part_keys(A.names, A.parts, getattr(A, 'chains', None)) if getattr(A, 'names', None) else None
            for c, v in comps.items():
                v['box'] = np.clip((np.array(v['center']) - lo_) / ext_, 0, 1).round(2).tolist()
                if pk_ and hasattr(A, 'FP_clean'):
                    v['part'] = pk_[int(np.bincount(A.FP_clean[fia[loc['comp'] == c]]).argmax())]
                    if (~bad_).any():
                        j_ = int(np.argmin(((Pa[~bad_] - np.array(v['center'])) ** 2).sum(1))); v['near'] = pk_[int(A.FP_clean[fia[~bad_][j_]])]
        except Exception as e:
            notes.append(f'사라진 부품 자리 설명 실패: {type(e).__name__}')
                                                                        
                                                                                
    gapf = None if any(f['code'] in ('SCALE', 'OFFSET') for f in flags) else None
    if gapf and gapf['count'] > 0:
        flags.append(dict(level='주의', code='GAP_FILLED',
                          msg=f'작은 구멍·홈·틈 {gapf["count"]}곳이 메워진 것으로 보임(가장 좁은 틈 {gapf["min_gap"]:.4g}, 원본 단위) — 나사·핀 구멍·홈 확인'))
    if hole_pt.any():
        drop_h = []
        if comps and all(float(hole_pt[col & (loc['comp'] == c)].mean()) >= 0.8 for c in comps):
            drop_h += [f['code'] for f in flags if f['code'] in ('COLLAPSE', 'MISSING')]
        if gapf and gapf['count'] > 0:
            hp_ = cKDTree(Pa[hole_pt])
            if all(hp_.query(np.array(st['center']))[0] <= 0.005 * diag for st in gapf['sites']): drop_h.append('GAP_FILLED')
        if drop_h and any(f['code'] == 'HOLES' and not f.get('small') for f in flags):                                        
            flags[:] = [f for f in flags if f['code'] not in drop_h]
            notes.append(f'{", ".join(sorted(set(drop_h)))} 표시는 결과에 새로 뚫린 구멍(원본 표면 {hole_pct:.2f}%) 때문이라 뺌')
                                                                                                     
                                                                  
    if comps and any(f['code'] == 'MISSING' for f in flags) and getattr(A, 'names', None) and getattr(B, 'names', None):
        try:
            gone_ = set(_part_keys(A.names, A.parts, getattr(A, 'chains', None))) - set(_part_keys(B.names, B.parts, getattr(B, 'chains', None)))
            if gone_ and all(v.get('part') in gone_ for v in comps.values()):
                for v in comps.values(): v['kind'] = '사라짐'
                drop_g = ['COLLAPSE']
                if gapf and gapf['count'] > 0 and all(min(float(np.linalg.norm(np.array(st['center']) - np.array(v['center']))) for v in comps.values())
                                                      <= max(v['part_size'] for v in comps.values()) for st in gapf['sites']):
                    drop_g.append('GAP_FILLED')
                n0_ = len(flags); flags[:] = [f for f in flags if f['code'] not in drop_g]
                if len(flags) < n0_:
                    notes.append(f'{", ".join(drop_g)} 표시는 부품 통째 빠짐({", ".join(sorted(gone_))}) 때문이라 뺌 — 사라진 부품으로 함께 셈')
        except Exception as e:
            notes.append(f'부품 통째 빠짐 점검 실패: {type(e).__name__}')
                                                                                               
                                                                          
                                                                                                            
                                                                                                                            
                                                                                
    if (not any(f['code'] in ('SCALE', 'OFFSET', 'MIRROR', 'ROTATED') for f in flags) and A.parts >= 2
            and getattr(A, 'names', None) and getattr(B, 'names', None)):
        try:
            ka_s = _part_keys(A.names, A.parts, getattr(A, 'chains', None)); kb_s = set(_part_keys(B.names, B.parts, getattr(B, 'chains', None)))
            seen_ = {v.get('part') for v in comps.values() if v.get('kind') == '사라짐'}
            pp_ = A.FP_clean[fia]
            kpp_ = np.asarray(ka_s, dtype=object)[pp_]                                                                             
            hidp_ = {k for k in set(kpp_.tolist()) if hid[kpp_ == k].all()} if preset != 'simulation' else set()
            gone_s = sorted({k for k in ka_s if k not in kb_s} - seen_)
            kept_ = len(set(ka_s) & kb_s) / max(len(set(ka_s)), 1)
            small_ = []
            if gone_s and kept_ >= 0.5 and len(gone_s) <= 50:
                lo_s, ext_s = Pa.min(0), np.maximum(Pa.max(0) - Pa.min(0), 1e-12)
                for k in gone_s:
                    Fk = Fa[np.isin(A.FP_clean, [j for j, kk in enumerate(ka_s) if kk == k])]
                    if len(Fk) == 0: continue
                    Vk = A.V[np.unique(Fk)]; size_k = float(np.linalg.norm(Vk.max(0) - Vk.min(0)))
                    if size_k <= 0: continue
                    sel_k = np.isin(A.FP_clean, [j for j, kk in enumerate(ka_s) if kk == k])
                    if sel_k.all(): continue
                    eps_k = 0.0002 * diag   # not tied to the part size: a 5 m floor can sit 5 mm above the next panel
                    pk = G.sample(A.V, Fk, 300, seed=G.SEED + 11)[0]
                    do_ = G.Surf(A.V, Fa[~sel_k]).closest(pk)[0]; use_ = do_ > eps_k                          
                    if use_.sum() < 30: continue
                    pk, do_ = pk[use_], do_[use_]; dk = SB.closest(pk)[0]
                    far_k = float(np.mean(dk >= 0.8 * do_))
                    if far_k >= 0.9:
                        cen_k = pk.mean(0)
                        small_.append(dict(pct_of_part=round(100 * far_k, 1), pct_visible=round(100 * far_k, 1), median_rel=float(np.median(dk) / size_k),
                                           max_err=float(dk.max()), local_size=size_k, part_size=size_k, center=cen_k.round(3).tolist(), kind='사라짐', part=k, **({'hidden': True} if k in hidp_ else {}),
                                           box=np.clip((cen_k - lo_s) / ext_s, 0, 1).round(2).tolist(), method='name+part_samples'))
            hid_gone = [v for v in small_ if v.get('hidden')]; small_ = [v for v in small_ if not v.get('hidden')]
            if hid_gone:   # a whole named part is gone but nothing of it could be seen from outside: say so by name, review instead of fail
                base_ = max([int(c) for c in comps] + [-1]) + 1
                for j, v in enumerate(hid_gone): comps[base_ + j] = v
                nm_ = ', '.join(v['part'] for v in hid_gone[:5]) + (' …' if len(hid_gone) > 5 else '')
                flags[:] = [f for f in flags if f['code'] != 'HIDDEN']
                flags.append(dict(level='주의' if preset == 'general' else '정보', code='HIDDEN', args=dict(n=len(hid_gone)),
                                  msg=f'밖에서 보이지 않는 부품 {len(hid_gone)}개가 결과에 없음: {nm_} — 일부러 뺀 것이 맞는지 확인',
                                  msgs=dict(en=f'{len(hid_gone)} part(s) that cannot be seen from outside are not in the result: {nm_} — check that they were removed on purpose',
                                            ja=f'外から見えない部品 {len(hid_gone)}個が結果にありません: {nm_} — 意図して削除したものか確認してください')))
            if small_:
                base_ = max([int(c) for c in comps] + [-1]) + 1
                for j, v in enumerate(small_): comps[base_ + j] = v
                gone_now = {v['part'] for v in small_}
                dup_ = [c for c, v in comps.items() if v.get('kind') == '붕괴' and v.get('part') in gone_now]                                              
                for c in dup_: del comps[c]
                if dup_ and not any(v.get('kind') == '붕괴' for v in comps.values()):
                    flags[:] = [f for f in flags if f['code'] != 'COLLAPSE']
                n_m = sum(1 for v in comps.values() if v.get('kind') == '사라짐')
                flags[:] = [f for f in flags if f['code'] != 'MISSING']
                flags.append(dict(level='치명', code='MISSING', msg=f'사라진 부품 의심 {n_m}개(그 부품의 보이는 표면 대부분이 결과에 없음)'))
                notes.append(f'작은 부품 빠짐 {len(small_)}개({", ".join(v["part"] for v in small_)}) — 이름이 결과에 없고, 그 부품 표면 점 90% 이상의 자리에 결과엔 이웃 면만 남음(두 방법 일치)')
        except Exception as e:
            notes.append(f'작은 부품 빠짐 점검 실패: {type(e).__name__}')
                                                                                                    
                                                                             
    eb_c = dba / np.clip(loc['comp_diag'], 0.01 * diag, diag)[nn]
    far_b = (eb_c > 0.02) & (dba > 0.0005 * diag)
    extra_pct = 100 * float(far_b.mean())
    extra_info = None
    if extra_pct > 0.5:
        extra_info = dict(pct_of_result_surface=round(extra_pct, 2), max_dist=float(dba[far_b].max()), center=Pb[far_b].mean(0).round(3).tolist())
        flags.append(dict(level='치명' if extra_pct > 2 else '주의', code='EXTRA', msg=f'원본에 없는 형상이 결과에 있음(결과 표면의 {extra_pct:.2f}%, 원본에서 최대 {dba[far_b].max():.4g} 떨어짐)'))
    crit = wa >= np.quantile(wa, 0.9)
    crit_p99 = float(np.quantile(ea[crit], .99)) if crit.any() else 0
    if crit_p99 > 0.05: flags.append(dict(level='주의', code='CRITICAL_REGION', msg=f'중요 부위(모서리·얇은 벽·작은 부품) 오차 큼: 99% = 부품 크기의 {crit_p99*100:.2f}%'))
                                                                            
                                                                       
    xform = None
    off_only = gross and not any(f['code'] == 'SCALE' for f in flags)                                                       
    if (not gross and (any(f['code'] in ('COLLAPSE', 'MISSING', 'EXTRA') for f in flags) or cd_rel > 0.01)) or off_only:
        xform = G.mirror_rotation(Pa, Pb, diag, ca=(Pa.min(0) + Pa.max(0)) / 2 if off_only else None)
        if xform:
            drop = [f['code'] for f in flags if f['code'] in ('COLLAPSE', 'MISSING', 'EXTRA', 'CRITICAL_REGION') + (('INVERTED', 'FLIP') if xform['kind'] == 'MIRROR' else ()) + (('OFFSET',) if off_only else ())]
            flags[:] = [f for f in flags if f['code'] not in drop]
            what = (f"좌우가 뒤집힌 거울상({xform['axis']}축 기준)" if xform['kind'] == 'MIRROR' else f"{xform['axis']}축으로 {xform['deg']:g}° 돌아간 상태")
            flags.append(dict(level='치명', code=xform['kind'], msg=f'결과가 원본의 {what} — 되돌리면 원본과 맞음(평균 거리 {xform["fit"]:.3g} vs 지금 {xform["now"]:.3g}). 내보내기 축·좌표계 설정 확인'))
            if drop: notes.append(f'{", ".join(drop)} 표시는 {xform["kind"]} 때문이라 뺌')
                                                               
                                                                                             
    ia, ib = np.argsort(-dab)[:5000], np.argsort(-dba)[:5000]
    cand = sorted([(float(dab[i]), Pa[i], 'orig') for i in ia] + [(float(dba[i]), Pb[i], 'result') for i in ib], key=lambda x: -x[0])
    hot = []
    for dist, pos, side in cand:
        if dist <= 0.0005 * diag: break
        if all(np.linalg.norm(pos - h['pos_c']) > 0.03 * diag for h in hot):
            hot.append(dict(pos_c=pos, dist=dist, pct_diag=100 * dist / diag, side=side))
        if len(hot) >= 5: break
    unit_m = getattr(A, 'unit_m', None)
                                                                                                             
                                                                                 
    unit_info = None
    if unit and getattr(A, 'unit_user', False):
        unit_info = dict(source='user', read_as=f'1단위 = 1{unit}(사용자 지정)', suspect_mm=False)
    elif unit_m is not None and os.path.splitext(str(orig))[1].lower() in ('.glb', '.gltf'):
        pdg = _named_part_diag(A, Fa)
        if pdg is not None: med_part = float(np.median(pdg[1][pdg[2]]))
        else: _, ix_u = np.unique(loc['comp'], return_index=True); med_part = float(np.median(loc['comp_diag'][ix_u]))
                                                                                                            
        suspect = bool(diag >= 1000 or (diag >= 50 and med_part >= 5))
        unit_info = dict(source='gltf', read_as='1단위 = 1m(glTF 표준)', suspect_mm=suspect, diag_units=diag, median_part_units=med_part,
                         if_mm=dict(max_mm=hd, diag_mm=diag) if suspect else None)
        if suspect:
            flags.append(dict(level='정보', code='UNIT_SUSPECT', args=dict(diag=diag, part=med_part, mx=hd),
                              msg=f'단위 의심 — glTF 표준대로 1단위 = 1m로 읽었지만 크기(대각선 {diag:.4g}단위, 부품 가운데값 {med_part:.3g}단위)로 보아 mm로 만든 파일일 수 있음. '
                                  f'mm 파일이면 최대 형상 차이는 {hd:.4g} mm(리포트 mm 숫자 ÷ 1000). 판정·점수는 크기 비율로 정해 그대로'))
    hotspots =[dict(pos=[float(x) for x in h['pos_c']], dist=h['dist'], pct_diag=h['pct_diag'], side=h['side'], mm=None if unit_m is None else 1000 * h['dist'] * unit_m) for h in hot]
                                                                      
    pshift = []
    clear = None
                                                                                                  
    mass = None; _mold = False; _cp = None
    try:
        import trimesh as _tm
        def _mp(V, F):
            mp = _tm.Trimesh(V, F, process=False).mass_properties
            return abs(float(mp['volume'])), np.asarray(mp['center_mass'], float), np.sort(np.linalg.eigvalsh(np.asarray(mp['inertia'], float) * np.sign(mp['volume'] or 1)))
                                                                                           
        _mp0, _mpc = _mp, {}
        if mesh_bg is not None: _mpc[(id(A.V), id(Fa_u))], _mpc[(id(B.V), id(Fb_u))] = mesh_bg.get('mp')
        def _mp(V, F):
            if (id(V), id(F)) not in _mpc: _mpc[(id(V), id(F))] = _mp0(V, F)
            return _mpc[(id(V), id(F))]
                                                                                         
                                                                                                
                                                                                                
        _mold = _mp(A.V, Fa_u)[0] > 0                                                             
        pa_, oa_ = pp_bg.get('mpa') if pp_bg is not None else _mass_parts(A.V, Fa, Fwa, A.FP_clean, _part_keys(getattr(A, 'names', None), A.parts, getattr(A, 'chains', None)))
        pb_, ob_ = pp_bg.get('mpb') if pp_bg is not None else _mass_parts(B.V, Fb, Fwb, B.FP_clean, _part_keys(getattr(B, 'names', None), B.parts, getattr(B, 'chains', None)))
        use_ = sorted((set(pa_) | set(pb_)) - oa_ - ob_); ref_ = sorted(oa_ | ob_)
        va, ca, ia = _mass_total([pa_[k] for k in use_ if k in pa_]); vb, cb, ib = _mass_total([pb_[k] for k in use_ if k in pb_])
        if not ref_ and va > 0 and vb > 0: _cp = (va, np.asarray(ca, float), vb, np.asarray(cb, float))  # 0.2.1: 모든 부품이 닫혔으면 CAD 값 비교도 부품별 합계로(맞닿은 면이 중복으로 지워져 부피·무게중심이 틀어지던 것)
        if va > 0:
            dv = 100 * (vb - va) / va; dc = float(np.linalg.norm(cb - ca)); di = float(100 * np.max(np.abs(ib - ia) / np.maximum(np.abs(ia), 1e-30)))
            mass = dict(volume_orig=va, volume_result=vb, volume_change_pct=dv, com_shift=dc, com_shift_pct_diag=100 * dc / diag,
                        com_shift_mm=None if unit_m is None else 1000 * dc * unit_m, inertia_change_pct=di,
                        closed_orig=bool(Oa == 0), closed_result=bool(Ob == 0), open_edges=[int(Oa), int(Ob)],
                        method='closed_parts', parts_closed=len(use_),
                        open_parts_ref=dict(count=len(ref_), names=ref_[:20], note='참고(열림) — 열린 부품은 질량·관성 합계에서 뺌'))
            big = abs(dv) > 2 or 100 * dc / diag > 0.5 or di > 3
            if big and not (Oa == 0 and Ob == 0):
                                                                                                         
                notes.append(f'질량 특성: 원본·결과가 닫힌 모양이 아니라(열린 모서리 {int(Oa):,}·{int(Ob):,}) 부피 비교는 판정에서 뺌')
                mass['skipped_open'] = True
                big = False
            if big:
                flags.append(dict(level='주의' if preset == 'simulation' else '정보', code='MASS_PROPS',
                                  msg=f'질량 특성 변화 — 부피 {dv:+.2f}%, 무게중심 이동 대각선의 {100 * dc / diag:.2f}%, 회전 관성 최대 {di:.1f}% (밀도 같다고 볼 때)'))
    except Exception as e:
        notes.append(f'질량 특성 계산 실패: {type(e).__name__}')
                                                                                           
                                                                             
    stepc = None
    try:
        sp = getattr(A, 'step_props', None)
        if sp and sp.get('area_m2', 0) > 0 and unit_m is not None:
            def _area(V, F): return float(0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum())
            com_cad = np.asarray(sp['com_m_yup'], float) - origin
            vol_cad, area_cad = sp['volume_m3'], sp['area_m2']
            def _cmp(vol, area, com):
                return dict(volume_pct=None if not vol_cad else 100 * (vol - vol_cad) / vol_cad, area_pct=100 * (area - area_cad) / area_cad,
                            com_mm=1000 * float(np.linalg.norm(com - com_cad)) * unit_m)
            if _cp is not None:
                ra = _cmp(_cp[0], _area(A.V, Fa), _cp[1]); rb = _cmp(_cp[2], _area(B.V, Fb), _cp[3])
            else:
              ra = _cmp(_mp(A.V, Fa_u)[0] if _mold else 0, _area(A.V, Fa_u), np.asarray(_mp(A.V, Fa_u)[1]) if _mold else com_cad)                                    
              rb = _cmp(_mp(B.V, Fb_u)[0] if _mold else 0, _area(B.V, Fb_u), np.asarray(_mp(B.V, Fb_u)[1]) if _mold else com_cad)
            stepc = dict(cad=dict(volume_mm3=sp['volume_mm3'], area_mm2=sp['area_mm2']), orig_mesh=ra, result=rb)
            if (rb['volume_pct'] is not None and abs(rb['volume_pct']) > 2) or abs(rb['area_pct']) > 2 or rb['com_mm'] > 0.005 * diag * 1000 * unit_m:
                flags.append(dict(level='주의' if preset == 'simulation' else '정보', code='STEP_PROPS',
                                  msg=f"CAD 원본(STEP) 정확 값 대비 결과 — 부피 {rb['volume_pct'] if rb['volume_pct'] is not None else 0:+.2f}%, 겉넓이 {rb['area_pct']:+.2f}%, 무게중심 {rb['com_mm']:.3f}mm"))
    except Exception as e:
        notes.append(f'CAD 원본 값 비교 실패: {type(e).__name__}')
                                                                
    uvm = iou = tolr = None
    try:
        uvm = SF.uv_material(A, B, Fa, Fb, Pa, fia, bya, pidb, byab, wv)
        if uvm and uvm.get('uv'):
            u = uvm['uv']
            if u['lost']: flags.append(dict(level='주의', code='UV_LOST', msg=f'원본 표면의 {u["orig_pct"]:.0f}%에 있던 UV가 결과에 없음 — 텍스처를 붙일 수 없음'))
            elif u['shifted_pct'] is not None and u['shifted_pct'] > 2:
                flags.append(dict(level='주의' if preset == 'visual' else '정보', code='UV_SHIFT',
                                  msg=f'UV 어긋남 — 보이는 표면의 {u["shifted_pct"]:.1f}%에서 UV가 원본 자리에서 벗어남(이음선 찢어짐·늘어남). UV를 새로 편 결과(텍스처 다시 굽기)면 정상일 수 있음 → 텍스처·색 점수를 함께 보세요'))
        if uvm and uvm.get('material'):
            mt_ = uvm['material']
            if mt_['changed_pct'] > 1:
                flags.append(dict(level='주의' if preset == 'visual' else '정보', code='MATERIAL_EDGE',
                                  msg=f'재질 경계 변화 — 보이는 표면의 {mt_["changed_pct"]:.1f}%가 원본과 다른 재질(경계 근처 {0 if mt_["boundary_changed_pct"] is None else mt_["boundary_changed_pct"]:.1f}%)'))
    except Exception as e:
        notes.append(f'UV·재질 비교 실패: {type(e).__name__}')
    try:
        iou = sf_bg.get('iou') if sf_bg is not None else SF.voxel_iou(A.V, Fa, B.V, Fb, lo, hi, diag)
        if iou['iou'] < 95:
            flags.append(dict(level='주의' if preset == 'simulation' else '정보', code='COLLISION_IOU',
                              msg=f'충돌 형상 겹침률 {iou["iou"]:.1f}%(격자 대각선/{iou["res"]}) — 빠진 부피 {iou["missing_pct"]:.1f}%, 덧붙은 부피 {iou["extra_pct"]:.1f}%'))
    except Exception as e:
        notes.append(f'충돌 형상 겹침률 계산 실패: {type(e).__name__}')
    topo = None
    try:                                                                           
        if any(f['level'] == '치명' and f['code'] in ('SCALE', 'OFFSET') for f in flags): raise StopIteration                                   
    except StopIteration:
        pass
    except Exception as e:
        notes.append(f'관통 구멍 비교 실패: {type(e).__name__}')
    byp = None   # I-257: 같은 부품끼리 잰 최대 거리(옆 부품 면이 끼어들지 않음). 점수에는 안 씀, 허용 오차 판정에는 큰 쪽을 씀
    if not gross:
        try:
            from . import partdist as PD
            byp = PD.measure(A, Fa, B, Fb, _part_index, keepA=keepA, tol=None if (tol_mm is None or unit_m is None) else tol_mm / 1000 / unit_m)
            if byp:
                byp.update(whole=hd, unit_m=unit_m, larger=bool(byp['agree'] and byp['max'] > hd + max(1e-5 * diag, 5e-3 * hd)))
                if not byp['agree']: notes.append(f"부품끼리 잰 최대 거리는 두 방법이 달라 판정에 쓰지 않음({byp['max']:.4g} / {byp['check']:.4g})")
        except Exception as e:
            notes.append(f'부품끼리 최대 거리 계산 실패: {type(e).__name__}')
    try:
        pmax_ = byp['max'] if byp and byp['larger'] else 0.0; pub_ = byp['ub'] if byp and byp['larger'] else 0.0
        tolr = SF.tolerance(dab, dba, unit_m, tol_mm, clear, max_abs=max(hd, pmax_), ub_abs=max(cert['ub'], pub_) if cert else None)
        if tolr and tolr['verdict'] is None: notes.append(f'허용 오차 {tol_mm}mm 판정 불가 — 파일에 단위 정보가 없음(OBJ·STL·PLY)')
        elif tolr and tolr['verdict'] == '합격' and tolr.get('border'):                                           
            flags.append(dict(level='정보', code='TOLERANCE_BORDER', msg=f'고객 허용 오차 {tol_mm:g}mm — 실제로 잰 최대 {tolr["max_mm"]:.3f}mm는 안이지만 계산 상한 {tolr["ub_mm"]:.3f}mm까지는 좁히지 못해 전면 확인은 아직'))
        elif tolr and tolr['verdict'] == '불합격':
            flags.append(dict(level='주의', code='TOLERANCE', msg=f'고객 허용 오차 {tol_mm:g}mm 넘음 — 최대 형상 차이 {tolr["max_mm"]:.3f}mm' + ('' if tolr['gap_max_mm'] is None else f', 부품 간격 변화 최대 {tolr["gap_max_mm"]:.3f}mm')))
    except Exception as e:
        notes.append(f'허용 오차 판정 실패: {type(e).__name__}')
    dab_show = dab
    if byp and byp['larger']:   # 보여 주는 최대 = 부품끼리 잰 큰 쪽(두 방법 일치할 때만). 점수(hd_rel)는 그대로
        chk_ = byp['_chk']; max_rng = [byp['max'], max(byp['ub'], max_rng[1] or 0)]
        if mchk: mchk = dict(mchk, value=max(chk_['value'], mchk['value']), at_main=chk_['at_main'], main=byp['max'], range=max_rng, diff=byp['max'] - chk_['value'], tol=chk_['tol'])
        if byp['side'] == 'A': o2r_max = byp['max']
        else: r2o_max = byp['max']
        hotspots.insert(0, dict(pos=byp['point'], dist=byp['max'], pct_diag=100 * byp['max'] / diag, side='orig' if byp['side'] == 'A' else 'result', mm=None if unit_m is None else 1000 * byp['max'] * unit_m))
        hd = byp['max']
        own_ = np.flatnonzero(byp['_ia'][fia] == byp['_a'])   # 부품 표(표시용)에도 같은 값
        if len(own_): dab_show = dab.copy(); dab_show[own_[np.argmin(np.linalg.norm(Pa[own_] - np.asarray(byp['point']), axis=1))]] = hd
    if byp: [byp.pop(k_, None) for k_ in ('_chk', '_a', '_ia')]
    if byp and byp['part'] and byp['agree'] and byp['max'] >= 0.99 * hd and (byp['larger'] or (tolr and tolr['verdict'] == '불합격')):
        f_ = lambda x: f'{x:.4g}' if unit_m is None else f'{1000 * x * unit_m:.3f} mm'
        w_ = byp['larger']; a_, b_, n_ = f_(byp['max']), f_(byp['whole']), byp['part']
        flags.insert(next((i_ for i_, x_ in enumerate(flags) if x_['level'] == '정보'), len(flags)), dict(level='정보', code='PART_MAX', args=dict(part=n_, max=byp['max'], whole=byp['whole']),
                          msg=f"가장 큰 차이가 난 부품: '{n_}' ({a_})" + (f'. 옆 부품과 붙어 있어 모델 전체로는 {b_}로 작게 보이는 곳이라, 같은 부품끼리 다시 잰 값을 씀' if w_ else ''),
                          msgs=dict(ko=f"가장 큰 차이가 난 부품: '{n_}' ({a_})" + (f'. 옆 부품과 붙어 있어 모델 전체로는 {b_}로 작게 보이는 곳이라, 같은 부품끼리 다시 잰 값을 씀' if w_ else ''),
                                    en=f"Largest difference is on part '{n_}' ({a_})" + (f'. A neighbouring part sits so close that the whole model shows only {b_} here, so the value measured part against the same part is used' if w_ else ''),
                                    ja=f"最大差がある部品: '{n_}'（{a_}）" + (f'。隣の部品が近く、モデル全体では {b_} と小さく見えるため、同じ部品どうしで測った値を使用' if w_ else ''))))
                                 
    na_, nb_ = getattr(A, 'names', None), getattr(B, 'names', None)
    kept = None
    if na_ and nb_:
        import re as _re
        sa_ = set(na_); nb2 = {(_re.sub(r'_[0-9A-Za-z]{6}$', '', x) if _re.sub(r'_[0-9A-Za-z]{6}$', '', x) in sa_ else x) for x in nb_}                             
        kept = round(100 * len(sa_ & nb2) / max(len(sa_), 1), 1)
    if kept is not None and getattr(A, 'parts', 0) == 1 and getattr(B, 'parts', 0) == 1 and str(orig).lower().endswith('.obj') and str(opt).lower().endswith('.obj'):
        # I-216: 재질 없는 OBJ 는 trimesh 가 한 덩어리로 읽어 첫 이름만 남음 → 이름 유지 0% 오보. 파일 안 o/g 이름으로 셈(구조 칸과 같은 읽기)
        try:
            oa_ = {n['name'] for n in ST._from_obj(orig) if n['name']}; ob_ = {n['name'] for n in ST._from_obj(opt) if n['name']}
            if len(oa_) > 1: kept = round(100 * len(oa_ & ob_) / len(oa_), 1)
        except Exception: pass
    info_r = None; st_cmp = None
    try: st_cmp = ST.compare(ST.extract(getattr(A, 'struct_src', None) or orig), ST.extract(getattr(B, 'struct_src', None) or opt))
    except Exception as e: notes.append(f'정보·구조 비교 실패: {type(e).__name__}')
    if info: info_r = st_cmp
                                                                                                
                                                                           
    rext_ = os.path.splitext(str(opt))[1].lower()
    fmt_na_ = FORMAT_CANNOT.get(rext_, ())
    if info_r and fmt_na_:
        gone_ = [k for k in fmt_na_ if k in info_r['items'] and info_r['items'][k]['keep'] is not None]
        for k in gone_:
            info_r['items'][k].update(keep=None, weight=None, format_na=True)
        used_ = [(ST.ITEM_W[k] * min(1.0, v['orig'] / ST.FEW_N), v['keep']) for k, v in info_r['items'].items() if v['keep'] is not None]
        info_r['score'] = None if not used_ else 100 * sum(w * x for w, x in used_) / sum(w for w, _ in used_)
        if gone_:
            notes.append(f'결과 형식 {rext_[1:].upper()}는 ' + ', '.join({'names': '부품 이름', 'hierarchy': '계층', 'attributes': '속성', 'uv': 'UV', 'materials': '재질', 'instances': '인스턴스'}[k] for k in gone_)
                         + '을(를) 담을 수 없어 정보·구조 점수와 판정에서 뺐습니다(형식 한계).')
    src_parts = st_cmp['parts'] if st_cmp else [A.parts, B.parts]                                                   
                                                                                                   
    pd_ = (st_cmp or {}).get('pset_diff') or {}
    if info and pd_.get('n'):
        ex_ = '; '.join(f"{e['el']} {e['key']}: '{e['orig']}' → " + (f"'{e['result']}'" if e['result'] is not None else '없음') for e in pd_['ex'][:1])
        ex_en = '; '.join(f"{e['el']} {e['key']}: '{e['orig']}' → " + (f"'{e['result']}'" if e['result'] is not None else 'missing') for e in pd_['ex'][:1])
        ex_ja = '; '.join(f"{e['el']} {e['key']}: '{e['orig']}' → " + (f"'{e['result']}'" if e['result'] is not None else 'なし') for e in pd_['ex'][:1])
        flags.append(dict(level='주의', code='ATTR_VALUE', msg=f"속성 값 {pd_['n']:,}개가 원본과 다르거나 없음(장비 태그·번호 등 Pset) — 예: {ex_}" + (f" 외 {pd_['n'] - 1:,}개" if pd_['n'] > 1 else ''),
                          msgs=dict(en=f"{pd_['n']:,} property value(s) differ from the original or are missing (Pset values such as equipment tags) — e.g. {ex_en}" + (f" and {pd_['n'] - 1:,} more" if pd_['n'] > 1 else ''),
                                    ja=f"属性値 {pd_['n']:,}件が原本と異なるか欠落（機器タグなどPset）— 例: {ex_ja}" + (f" ほか{pd_['n'] - 1:,}件" if pd_['n'] > 1 else ''))))
    el_ = (st_cmp or {}).get('elements_gone') or []
    if info and el_:   # named BIM elements that are not in the result (matched by GlobalId)
        n_el = st_cmp['elements_gone_n']; nm_el = ', '.join(el_[:3]) + (' …' if n_el > 3 else '')
        flags.append(dict(level='주의', code='ATTR_VALUE', args=dict(n=n_el), msg=f'원본의 BIM 요소 {n_el:,}개가 결과에 없음(GlobalId로 확인): {nm_el}',
                          msgs=dict(en=f'{n_el:,} BIM element(s) of the original are not in the result (matched by GlobalId): {nm_el}',
                                    ja=f'原本のBIM要素 {n_el:,}件が結果にありません（GlobalIdで確認）: {nm_el}')))
    ab_ = (st_cmp or {}).get('pset_absent') or 0
    if info and ab_:
        flags.append(dict(level='정보', code='ATTR_VALUE', args=dict(n=ab_), msg=f'원본의 BIM 속성 값 {ab_:,}개가 결과 파일에 없음 — 점수에는 넣지 않음',
                          msgs=dict(en=f'{ab_:,} BIM property value(s) of the original are not in the result file; the score does not count them',
                                    ja=f'原本のBIM属性値 {ab_:,}件が結果ファイルにありません（点数には含めません）')))
    if info_r and info_r['score'] is not None:
        sc_i = info_r['score']; info_r['verdict'] = '합격' if sc_i >= 95 else ('검토' if sc_i >= 80 else '불합격')
        low = [k for k, v in info_r['items'].items() if v['keep'] is not None and v['keep'] < 0.95]
        if low:
            flags.append(dict(level='치명' if sc_i < 80 else ('주의' if sc_i < 95 else '정보'), code='INFO_LOSS',
                              msg=f'정보·구조 보존 {sc_i:.1f}점 — 덜 남은 것: ' + ', '.join(f"{ {'names': '부품 이름', 'hierarchy': '계층', 'attributes': '속성', 'uv': 'UV', 'materials': '재질', 'instances': '인스턴스'}[k]} {100 * info_r['items'][k]['keep']:.0f}%" for k in low)))
    elif src_parts[0] != src_parts[1] or (kept is not None and kept < 100):
        flags.append(dict(level='정보', code='STRUCTURE', msg=f'부품 {src_parts[0]} → {src_parts[1]}개' + ('' if kept is None else f', 원본 이름 {kept:.0f}% 유지') + ' — 형상 점수에는 넣지 않음'))
    elif A.parts != B.parts:
        notes.append(f'저장 노드 수 {A.parts} → {B.parts}개(같은 부품을 조각 노드로 나눠 저장) — 원본 부품 기준으로는 {src_parts[0]} → {src_parts[1]}개')
                                                                                                     
                                                                                                              
    if info and st_cmp and st_cmp.get('parts_raw'):
        ma_, mb_ = st_cmp['parts_raw']; nda_, ndb_ = st_cmp.get('nodes') or [None, None]
        pc_ = st_cmp.get('parts') or [None, None]   # I-217: 부품 주인 기준 수(조각은 부모 하나)가 기준 안이면 메시만 재질별로 나뉜 것(IFC→USD) → 묶음은 살아 있음
        grp_ok_ = bool(pc_[0] and pc_[1] and pc_[0] / PART_SPLIT_RATIO <= pc_[1] <= pc_[0] * PART_SPLIT_RATIO)
        if ma_ and mb_ and not grp_ok_ and (mb_ > PART_SPLIT_RATIO * ma_ or mb_ < ma_ / PART_SPLIT_RATIO):
            sp_ = mb_ > ma_; nd_ = '' if nda_ is None else f' · 노드 {nda_:,} → {ndb_:,}개'
            nde_ = '' if nda_ is None else f' · nodes {nda_:,} → {ndb_:,}'; ndj_ = '' if nda_ is None else f'・ノード {nda_:,} → {ndb_:,}個'
            flags.append(dict(level='정보' if (not sp_ and rext_ in ONE_MESH_EXT) else '주의', code='PART_SPLIT' if sp_ else 'PART_MERGE', args=dict(orig=ma_, result=mb_, nodes=[nda_, ndb_], ratio=PART_SPLIT_RATIO),                                                 
                msg=(f'부품이 {ma_:,}개에서 {mb_:,}개로 나뉨 — 원본 부품 묶음이 살아 있지 않음' if sp_ else f'부품 {ma_:,}개가 {mb_:,}개로 합쳐짐 — 원본 부품 묶음이 살아 있지 않음')
                    + f'(메시 수 {mb_ / ma_:.3g}배{nd_}, 기준 {PART_SPLIT_RATIO:g}배 넘게 늘거나 절반 밑으로 줄면 검토)',
                msgs=dict(en=(f'Parts split from {ma_:,} into {mb_:,} — the original part grouping is not kept' if sp_ else f'{ma_:,} parts merged into {mb_:,} — the original part grouping is not kept')
                              + f' (mesh count ×{mb_ / ma_:.3g}{nde_}; review when it grows over {PART_SPLIT_RATIO:g}× or drops below half)',
                          ja=(f'部品が{ma_:,}個から{mb_:,}個に分かれた — 元の部品のまとまりが保たれていない' if sp_ else f'{ma_:,}個の部品が{mb_:,}個にまとめられた — 元の部品のまとまりが保たれていない')
                              + f'（メッシュ数 {mb_ / ma_:.3g}倍{ndj_}、{PART_SPLIT_RATIO:g}倍を超えて増えるか半分未満に減ると要確認）')))
    hidden_x = None
    try:                                                                                    
        sb_ = np.arange(0, len(Pb), 4); vb_ = G.visible(SB, Pb[sb_], Nb[sb_], diag)
        hidden_x = dict(orig_pct=100 * float(1 - vis.mean()), result_pct=100 * float(1 - vb_.mean()))
        if hidden_x['result_pct'] - hidden_x['orig_pct'] > 5:
            flags.append(dict(level='주의' if preset == 'simulation' else '정보', code='HIDDEN_EXTRA',
                              msg=f'결과 표면 중 밖에서 안 보이는 면 {hidden_x["result_pct"]:.1f}%(원본 {hidden_x["orig_pct"]:.1f}%) — 안쪽 껍데기·묻힌 면이 늘어 면 수·용량 낭비, 시뮬레이션에서는 부피·충돌 오류 원인'))
    except Exception as e:
        notes.append(f'안 보이는 면 비교 실패: {type(e).__name__}')
    jA = (getattr(A, 'nF_file', len(Fa)) - len(Fa)) / max(getattr(A, 'nF_file', len(Fa)), 1); jB = (getattr(B, 'nF_file', len(Fb)) - len(Fb)) / max(getattr(B, 'nF_file', len(Fb)), 1)
    if jB - jA > 0.01:                                                             
        flags.append(dict(level='정보', code='DEGENERATE', msg=f'결과 파일 면 {B.nF_file:,}개 중 {100 * jB:.1f}%({B.nF_file - len(Fb):,}개)가 넓이 0·중복 면(원본 {100 * jA:.1f}%) — 화면엔 안 보이고 용량만 차지, 측정에서는 뺌'))
    if len(Fb) > 1.02 * len(Fa):                                                 
        flags.append(dict(level='정보', code='NO_REDUCTION', msg=f'결과 면 수가 원본보다 많음({len(Fa):,} → {len(Fb):,}, {100 * (len(Fb) / len(Fa) - 1):+.0f}%) — 형상 점수는 모양만 보며 경량화 정도는 따로 확인'))
            
    sv = tv = None; imgs = {}
    if render:
        try:
            sv = R.shape_visual(A.V, Fa, B.V, Fb)
        except Exception as e:
            notes.append(f'형상 렌더 실패: {type(e).__name__}')
        if sv is None: flags.append(dict(level='주의', code='RENDER', msg='형상 렌더가 한 장도 안 나옴 → 형상 시각 점수 제외(0점 처리하지 않음)'))
        else: imgs['shape'] = sv.pop('imgs'); imgs['shape_cam'] = sv.pop('cam', None)
        if A.has_texture or A.has_color:
            if not R.gl_ok(): notes.append('색 비교 그림 건너뜀 — 이 PC에서 OpenGL 그리기를 못 함(판정·점수 그대로)')                   
            try: tvr = None if B.render_path is None else R.texture_visual(A.render_path, B.render_path, (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]))
            except Exception as e: tvr = None; notes.append(f'텍스처 렌더(보고서 그림용) 실패: {type(e).__name__}')
            if tvr: imgs['texture'] = tvr.pop('imgs')
    if (A.has_texture or A.has_color) and rext_ in NO_COLOR_EXT:                                                     
        notes.append(f'결과 형식 {rext_[1:].upper()}는 색·텍스처를 담을 수 없어 텍스처 점수와 판정에서 뺐습니다(형식 한계, 가중치 재분배).')
    elif A.has_texture or A.has_color:
        ca = L.color_at(A, Fa, fia, bya); cb = L.color_at(B, Fb, pidb, byab)
        dE = _deltaE(ca, cb)
        tv = dict(score=_s(_wmean(dE, wv), 10.0), mean_deltaE=_wmean(dE, wv), p95_deltaE=float(np.quantile(dE, .95)),
                  pct_over_JND=100 * float((dE > 5).mean()), method='표면 색 직접 대조(Lab ΔE, 렌더러 영향 없음)')
        if not (B.has_texture or B.has_color): flags.append(dict(level='주의', code='TEX_LOST', msg='원본엔 색·텍스처가 있는데 결과엔 없음'))
    else: notes.append('원본에 색·텍스처가 없음 → 텍스처 점수 해당 없음(가중치 재분배)')
    if [_h(A.V), _h(Fa), _h(B.V), _h(Fb)] != ichk:                                            
        raise RuntimeError('계산 중 입력 메시가 바뀜(내부 오류) — 다시 실행해 주세요')
    phys = None                                                                                           
    try:
        from . import physcheck as _PC
        if _PC.has_physics(opt):
            phys = _PC.check(opt)
            if _PC.has_physics(orig): phys['orig_total_written_mass'] = _PC.check(orig)['total_written_mass']
            if total_kg: _PC.calibrate(phys, total_kg, dict(kind='person', ref='--total-kg'))                               
            flags += _PC.flags(phys)
    except Exception as e:
        notes.append(f'물리 값 대조 실패: {type(e).__name__}')
           
    S = dict(chamfer=_s(cd_rel, X50['chamfer']), hausdorff=_s(hd_rel, X50['hausdorff']),
             smr=float(np.mean(list(smr.values()))), f1=float(np.mean(list(f1.values()))), normal=float(normal_score),
             shape_visual=sv['score'] if sv else None, texture_visual=tv['score'] if tv else None)
    names = dict(chamfer='평균 형상 오차', hausdorff='최대 형상 오차', smr='허용 범위 내 비율', f1='F1', normal='법선·구멍·모서리',
                 shape_visual='형상 시각', texture_visual='텍스처·색')
    W = dict(weights or PRESETS[preset])
    for k, v in S.items():
        if v is not None and W.get(k, 0) > 0 and v < 60:
            m = f'{names[k]} 점수가 낮음({v:.1f})'
            if k == 'hausdorff':                                                                
                m += f' — 가장 큰 차이가 그 부품 크기의 {100 * hd_rel:.1f}%(기준: 부품 크기의 약 2.4% 넘으면 주의)'
                if tol_mm is not None and unit_m is not None:
                    _mm = hd * unit_m * 1000
                    if _mm <= tol_mm and judge != 'tolerance': m += f' · 고객 허용 오차 {tol_mm:g}mm 안({_mm:.2f}mm)이지만 부품 크기 대비로 커서 검토 — 둘 중 엄한 쪽을 따름'
                    elif _mm <= tol_mm: m += f' · 고객 허용 오차 {tol_mm:g}mm 안({_mm:.2f}mm) — 허용 오차 기준 판정이라 판정에는 쓰지 않음'
            flags.append(dict(level='주의', code='LOW_' + k.upper(), msg=m))
    used = {k: w for k, w in W.items() if w > 0 and S.get(k) is not None}
    fid = sum(S[k] * w for k, w in used.items()) / sum(used.values())
    root_ = [f['code'] for f in flags if f['code'] in ('SCALE', 'OFFSET', 'MIRROR', 'ROTATED')]
    if root_:                                                                                             
        for f in flags:
            if f['code'] not in root_ and f['code'] not in ('UNIT_SUSPECT', 'UNIT_CONVERTED', 'TOLERANCE'): f['derived'] = True
    crit_f = any(f['level'] == '치명' for f in flags)
    warn_f = any(f['level'] == '주의' for f in flags)
    verdict = '불합격' if (crit_f or fid < 75) else ('검토' if (fid < 90 or warn_f) else '합격')
    jdg = None
    if judge == 'tolerance':   # 0.2 B (대표님 12/16): 켰을 때만 — 치명 없음 + 모든 점이 허용 오차 안(경계 아님)이면 '합격(허용 오차 기준)'
        why = ('no_tolerance' if not tolr else 'no_unit' if tolr.get('verdict') is None else 'outside' if tolr['verdict'] != '합격'
               else 'border' if tolr.get('border') else 'critical' if crit_f else None)
        jdg = dict(asked='tolerance', applied=why is None, reason=why, verdict_by_score=verdict)
        if why is None: verdict = '합격'                                  
    out = dict(
        tool=f'PM OmniMetric {VERSION}', preset=preset, weights_used=used, fidelity=round(fid, 2) if verdict == '합격' else min(round(fid, 2), 99.99), verdict=verdict, verdict_code={'합격': 'pass', '검토': 'review', '불합격': 'fail'}[verdict], **({'judge': jdg} if jdg else {}), flags=[dict(f, level_code={'치명': 'critical', '주의': 'warning', '정보': 'info'}.get(f['level'], 'info')) for f in flags], notes=notes,
        metrics={
            '1_mean_shape_error': dict(value=cd, plain=float(cd_plain), pct_diag=100 * cd / diag, pct_part=100 * cd_rel, score=S['chamfer']),
            '2_max_shape_error': dict(value=hd, p999=hd99, p95=hd95, pct_diag=100 * hd / diag, pct_part=100 * hd_rel, worst_part=worst_comp, score=S['hausdorff'],
                                      method=max_method, range=max_rng, range_mm=None if unit_m is None else [None if x is None else 1000 * x * unit_m for x in max_rng]),
            '3_points_within_tol': {**{f'{int(t*1000)/10}%': v for t, v in smr.items()}, 'score': S['smr']},
            '4_f1': {**{f'{int(t*1000)/10}%': v for t, v in f1.items()}, 'score': S['f1']},
            '5_normal': dict(similarity=100 * nsim, mean_angle_deg=_wmean(ang, wv), flipped_pct=100 * flip, pnwe_pct=pnwe,
                             edge_preservation=edge_keep, sharp_edges=int(len(sharp)), score=S['normal']),
            '6_shape_visual': (dict(score=S['shape_visual'], **{k: v for k, v in sv.items() if k != 'score'}) if sv else None),
            '7_texture_visual': (dict(score=S['texture_visual'], **{k: v for k, v in tv.items() if k != 'score'}) if tv else None),
            '8_fidelity': fid},
        importance=dict(imp, visible_pct=100 * float(vis.mean()), part_basis=part_basis), hidden_parts=hidden_info, info=info_r, hotspots=hotspots, step_props=stepc, certified=None if not cert else dict(lb=cert['lb'], ub=cert['ub'], gap_pct=cert['gap_pct'], done=cert['done'],
            lb_mm=None if unit_m is None else 1000 * cert['lb'] * unit_m, ub_mm=None if unit_m is None else 1000 * cert['ub'] * unit_m), mass=mass, clearance=clear, uv_material=uvm, collision=iou, tolerance=tolr, by_part=byp, topology=topo, gap_filled=gapf, hidden_extra=hidden_x, mesh_quality=mesh_q, shading=shade, transform_check=xform, unit_m=unit_m, unit=unit_info, structure=dict(parts=src_parts, parts_raw=[A.parts, B.parts], names_kept_pct=kept),
        size_check=dict(ratio=size_ratio), position=dict(offset=shift * diag, pct_diag=100 * shift, mm=None if getattr(A, 'unit_m', None) is None else 1000 * shift * diag * A.unit_m),
        alignment=alignment, part_shift=pshift, max_check=None if not mchk else {k: v for k, v in mchk.items()},
        evidence=dict(orig_to_result=[float(np.quantile(dab[~hid] if (preset != 'simulation' and (~hid).any()) else dab, q)) for q in (.5, .9, .99)] + [o2r_max],
                      result_to_orig=[float(np.quantile(dba, q)) for q in (.5, .9, .99)] + [r2o_max], max_note='100% 칸 = 지표 최대와 같은 정밀 값', diag=diag, visible_pct=100 * float(vis.mean())), extra_geometry=extra_info, crit_region_p99_pct_part=100 * crit_p99, collapsed_parts=comps,
        inputs=dict(original=dict(path=orig, sha1=A.sha1, tris=int(len(Fa)), tris_file=int(getattr(A, 'nF_file', len(Fa))), tris_unique=getattr(A, 'nF_unique', None), parts=A.parts, open_edges=Oa, diag=diag, color=A.has_color, texture=A.has_texture),
                    optimized=dict(path=opt, sha1=B.sha1, tris=int(len(Fb)), tris_file=int(getattr(B, 'nF_file', len(Fb))), tris_unique=getattr(B, 'nF_unique', None), parts=B.parts, open_edges=Ob, diag=dB, color=B.has_color, texture=B.has_texture),
                    tri_reduction_pct=100 * (1 - len(Fb) / len(Fa)), reduction=_reduction(A, Fa, B, Fb, orig, opt), studio_tol=studio_tol),
        run=dict(samples=n, seed=G.SEED, sec=round(time.time() - t0, 1), certify_sec=None if not cert else cert['sec'], python=platform.python_version(),
                 input_check=[round(float(A.V.sum()), 6), round(float(B.V.sum()), 6), int(len(Fa)), int(len(Fb))] + ichk),                                               
        _imgs=imgs, _err=dict(Pa=Pa, dab=dab_show, diag=diag, VA=A.V, FA=Fa, VB=B.V, FB=Fb, La=La, comp=loc['comp'], max_pts=max_pts, keepA=keepA,
                   sev=np.maximum(ea / 0.02, np.where(dab > 0.0005 * diag, dab / (0.5 * local), 0))))
    out['_err']['scA'], out['_err']['scB'] = SA.sc, SB.sc                                                                               
    if phys: out['physics'] = phys                                                                                        
    out['repro'] = repro_fp(out, dict(engine=VERSION, preset=preset, align=bool(align), info=bool(info), tol_mm=tol_mm, samples=n, seed=G.SEED,
                                      weights=dict(sorted(W.items())), render=bool(render), **({'total_kg': float(total_kg)} if total_kg else {}), **({'unit': unit} if unit else {}), **({'judge': judge} if judge != 'score' else {})), A.sha1, B.sha1)
    return out


def fp_view(r):
    """결과 지문에 넣을 공개 결과: 실행 정보(run)·지문(repro)·내부 칸(_)을 빼고, 입력 파일 경로도 뺀다.
    (Studio 서버 임시 폴더 ≠ 사용자 PC → '같은 번호' 약속이 깨짐). 숫자·판정은 그대로, 지문만 경로와 무관."""
    pub = {k: v for k, v in r.items() if not k.startswith('_') and k not in ('run', 'repro')}
    ins = pub.get('inputs')
    if isinstance(ins, dict):
        pub['inputs'] = {k: ({kk: vv for kk, vv in v.items() if kk != 'path'} if k in ('original', 'optimized') and isinstance(v, dict) else v)
                         for k, v in ins.items()}
    return pub


def repro_fp(r, settings, sha_a, sha_b):
    """rd6 P0: 재현 지문 — 같은 입력 + 같은 설정 = 같은 지문. OMF-<입력 8>-<설정 8>-<결과 8>.
    결과 지문은 공개 결과(실행 시간 run·지문 자신 빼고)의 정렬된 JSON. 리포트 진위 확인 때 report.json에서 다시 계산해 대조."""
    import hashlib
    h = lambda x: hashlib.sha1(x.encode('utf-8')).hexdigest()[:8]
    s_fp = h(json.dumps(settings, sort_keys=True, ensure_ascii=False, default=float)); i_fp = h(f'{sha_a}|{sha_b}')
    r_fp = h(json.dumps(fp_view(r), sort_keys=True, ensure_ascii=False, default=float))
    return dict(id=f'OMF-{i_fp}-{s_fp}-{r_fp}', input_fp=i_fp, settings_fp=s_fp, result_fp=r_fp, settings=settings)

def _part_keys(names, n, chains=None):
    """부품 번호 → 짝 맞출 이름 키. 조각 노드('<부모>_<6자리>')는 부모 이름으로, 같은 이름이 여럿이면 나온 순서 번호를 붙임."""
    import re as _re
    base = [(names[i] if names and i < len(names) else f'#{i}') or f'#{i}' for i in range(n)]
    known = set(base); keys, seen = [], {}
    for i_, nm in enumerate(base):
        p_ = _re.sub(r'_[0-9A-Za-z]{6}$', '', nm)
        if p_ != nm and (p_ in known or (chains and i_ < len(chains) and chains[i_] and chains[i_][0] == p_)): keys.append(p_); continue                                 
        seen[nm] = seen.get(nm, 0) + 1; keys.append(nm if seen[nm] == 1 else f'{nm}#{seen[nm]}')
    return keys


def _part_index(M, F, level=0):
    """부품끼리 재기용. 돌려줌: (면마다 부품 번호, 부품마다 (짝 맞출 이름, 보여 줄 이름)) — 이름이 없으면 None.
    level 0 = 메시(노드) 이름, 1 = 바로 윗단 이름(USD 는 부품 이름이 윗단에 있고 메시 이름은 모두 같은 파일이 많음).
    USD 는 이름에 쓸 수 있는 글자가 적어 짝 맞출 때는 기호를 모두 _ 로 봄. 조각 노드는 부모 부품으로 묶음(_part_keys)."""
    import re as _re
    pn = getattr(M, 'PN', None)
    if pn is not None: raw, fp = [x[level] for x in pn], M.PI_clean
    elif getattr(M, 'names', None) and hasattr(M, 'FP_clean'):
        ch = getattr(M, 'chains', None) or []
        raw = list(M.names) if level == 0 else [(ch[i][0] if i < len(ch) and ch[i] else n) for i, n in enumerate(M.names)]; fp = M.FP_clean
    else: return None
    nrm = [_re.sub(r'\W', '_', str(x)) for x in raw]; show = dict(zip(nrm[::-1], raw[::-1]))
    ch = [[_re.sub(r'\W', '_', str(c[0]))] if c else [] for c in (getattr(M, 'chains', None) or [])] if level == 0 else None
    keys = _part_keys(nrm, len(nrm), ch); uk = sorted(set(keys)); idx = {k: i for i, k in enumerate(uk)}
    lab = [(k.split('#')[0], show.get(k.split('#')[0], k.split('#')[0])) for k in uk]
    if pn is not None and level == 0:   # USD 메시 이름은 'Mesh' 처럼 되풀이됨 → 보여 줄 때만 윗단 이름을 붙임
        up = {k: pn[i][1] for i, k in reversed(list(enumerate(keys)))}; many = {n for n, c in zip(*np.unique(nrm, return_counts=True)) if c > 1}
        lab = [(a, f'{up[k]}/{b}' if a in many else b) for k, (a, b) in zip(uk, lab)]
    return np.array([idx[k] for k in keys], np.int64)[fp], lab


def _tmin(T): return np.minimum(np.minimum(T[:, 0], T[:, 1]), T[:, 2])                                                   
def _tmax(T): return np.maximum(np.maximum(T[:, 0], T[:, 1]), T[:, 2])


def _named_part_diag(M, F):
    """돌려줌: (면마다 부품 번호, 부품마다 대각선(면 없는 부품은 0), 면 있는 부품 표시) — 이름이 없으면(STL·PLY) None."""
    if not getattr(M, 'names', None) or not hasattr(M, 'FP_clean'): return None
    keys = _part_keys(M.names, M.parts, getattr(M, 'chains', None)); uk = sorted(set(keys)); idx = {k: i for i, k in enumerate(uk)}
    kid = np.array([idx[k] for k in keys], np.int64)[M.FP_clean]; T = M.V[F]
    mn = np.full((len(uk), 3), np.inf); mx = np.full((len(uk), 3), -np.inf); np.minimum.at(mn, kid, _tmin(T)); np.maximum.at(mx, kid, _tmax(T))
    has = np.bincount(kid, minlength=len(uk)) > 0
    d = np.zeros(len(uk)); d[has] = np.linalg.norm(mx[has] - mn[has], axis=1)
    return kid, d, has


_urows = _par.urows                                                                      


def _mass_parts(V, F, Fw, FP, keys):
    """닫힌(모서리마다 양방향 면 수가 같음) 부품만 적분. 반환: ({키: (부피, 1차 모멘트, 2차 모멘트 3x3)}, 열린 부품 키 집합)"""
    uk = sorted(set(keys)); idx = {k: i for i, k in enumerate(uk)}; kid = np.array([idx[k] for k in keys], np.int64)[FP]
    _, k, _ = _urows(np.column_stack([kid, np.sort(Fw, 1)])); k = np.sort(k)
    F, Fw, kid = F[k], Fw[k], kid[k]
    d = np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]); dk = np.concatenate([kid, kid, kid])
    _, _, inv = _urows(np.column_stack([dk, np.sort(d, 1)]))                                          
    bal = np.bincount(inv, np.where(d[:, 0] < d[:, 1], 1.0, -1.0))
    bad = np.zeros(len(uk), bool); bad[dk[bal[inv] != 0]] = True
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]; s = a + b + c
    vol = np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0
    nk = len(uk); W = lambda w: np.bincount(kid, w, nk)
    pv = W(vol); m1 = np.stack([W(vol * s[:, j] / 4.0) for j in range(3)], 1)
    C = np.zeros((nk, 3, 3))
    for i in range(3):
        for j in range(i, 3):
            C[:, i, j] = C[:, j, i] = W(vol / 20.0 * (a[:, i] * a[:, j] + b[:, i] * b[:, j] + c[:, i] * c[:, j] + s[:, i] * s[:, j]))
    has = np.bincount(kid, minlength=nk) > 0
    return {uk[i]: (pv[i], m1[i], C[i]) for i in range(nk) if has[i] and not bad[i]}, {uk[i] for i in range(nk) if has[i] and bad[i]}


def _mass_total(parts):
    """PM OmniMetric"""
    if not parts: return 0.0, np.zeros(3), np.zeros(3)
    sg = [np.sign(v) or 1.0 for v, _, _ in parts]
    v = sum(g * x[0] for g, x in zip(sg, parts)); m1 = sum(g * x[1] for g, x in zip(sg, parts)); C = sum(g * x[2] for g, x in zip(sg, parts))
    if v <= 0: return 0.0, np.zeros(3), np.zeros(3)
    com = m1 / v; Cc = C - v * np.outer(com, com)
    return float(v), com, np.sort(np.linalg.eigvalsh(np.trace(Cc) * np.eye(3) - Cc))


def _part_shift(A, Fa, B, Fb, diag, hidden_parts=(), part_dmax=None, rigid_pts=None):
    return []


def _reduction(A, Fa, B, Fb, orig, opt):
    """PM OmniMetric"""
    pct = lambda a, b: None if not a else round(100 * (a - b) / a, 1)
    v, f = pct(len(A.V), len(B.V)), pct(len(Fa), len(Fb))
    try:
        same = os.path.splitext(str(orig))[1].lower() == os.path.splitext(str(opt))[1].lower()
        fs = pct(os.path.getsize(orig), os.path.getsize(opt)) if same else None                                        
    except OSError:
        fs = None
    parts = [x for x in (v, f, fs) if x is not None]
    return dict(verts_pct=v, tris_pct=f, file_pct=fs, perf_like_pct=round(sum(parts) / len(parts)) if len(parts) == 3 else None,
                note='Studio Performance %와 같은 식(감축률 평균) — 렌더링 성능을 잰 값이 아님')
