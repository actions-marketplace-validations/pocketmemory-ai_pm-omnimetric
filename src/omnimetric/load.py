"""입력 읽기: GLB/GLTF/OBJ/STL/PLY(트라이앵글) + USD(usda/usdc/usdz).
FBX는 FBX SDK(fbx 모듈)로 바로 읽음(fbx_sdk.py) — 없으면 FBX2glTF → Blender로 GLB 변환.
결과: Mesh(V, F, parts, has_color, has_texture, src_glb) — 월드 좌표, 인스턴스는 펼침."""
import os, sys, subprocess, tempfile, hashlib, json
from dataclasses import dataclass, field
import numpy as np, trimesh

                                                                       
CAD_PY = os.environ.get('OM2_CAD_PY') or sys.executable
NODE = os.environ.get('OM2_NODE') or 'node'                                                                
NODE_DIR = os.environ.get('OMNIMETRIC_NODE_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools_node')
CAD_EXT = ('.step', '.stp', '.igs', '.iges')
BLENDER = os.environ.get('OM2_BLENDER') or r'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'                                        


@dataclass
class Mesh:
    V: np.ndarray
    F: np.ndarray
    parts: int
    has_color: bool
    has_texture: bool
    render_path: str                                    
    sha1: str
    notes: list = field(default_factory=list)


def _sha1(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()[:12]


def _from_usd(path, tmpdir):
    from pxr import Usd, UsdGeom
    st = Usd.Stage.Open(path)
    cache = UsdGeom.XformCache()
    Vs, Fs, cols, off, parts = [], [], [], 0, 0
    Ns, has_n = [], True   # 0.2.3: USD 법선을 읽는다(전엔 안 읽어 USD 결과마다 NORMALS_LOST 오경보)
    Nc, any_fv = [], False   # RND-OM-1: 삼각형 모서리마다의 법선(faceVarying) — 꼭짓점 하나로 평균 내면 각진 상자 음영이 45°쯤 기운 것으로 읽힘
    has_c = False
    uniq = {}; PN, PI = [], []   # I-257: 부품 이름(메시, 윗단)과 면마다의 부품 번호 — 부품끼리 재기에만 씀(점수·구조 비교에는 안 씀)
    for p in st.Traverse():                                       
        pass
    it = iter(Usd.PrimRange(st.GetPseudoRoot(), Usd.TraverseInstanceProxies()))
    for p in it:
        if not p.IsA(UsdGeom.Mesh): continue
        im = UsdGeom.Imageable(p)
        if im.ComputeVisibility() == UsdGeom.Tokens.invisible: continue
        m = UsdGeom.Mesh(p)
        pts = m.GetPointsAttr().Get(); cnt = m.GetFaceVertexCountsAttr().Get(); idx = m.GetFaceVertexIndicesAttr().Get()
        if not pts or not cnt: continue
        pts = np.asarray(pts, np.float64); cnt = np.asarray(cnt); idx = np.asarray(idx)
        M = np.asarray(cache.GetLocalToWorldTransform(p), np.float64)           
        pts = (np.c_[pts, np.ones(len(pts))] @ M)[:, :3]
        cor, s = [], 0
        for c in cnt:                                             
            for k in range(1, c - 1): cor.append((s, s + k, s + k + 1))
            s += c
        cor = np.asarray(cor, np.int64).reshape(-1, 3); tris = idx[cor].astype(np.int64)
        uniq[str(p.GetPrimInPrototype().GetPath()) if p.IsInstanceProxy() else str(p.GetPath())] = int(len(tris))
        Vs.append(pts); Fs.append(tris + off); off += len(pts); parts += 1
        PN.append((p.GetName(), p.GetParent().GetName() or p.GetName())); PI.append(np.full(len(tris), len(PN) - 1))
        nv = fv = None
        if has_n:
            na = UsdGeom.PrimvarsAPI(p).GetPrimvar('normals')
            if na and na.HasValue():
                nval, interp, nidx = na.Get(), na.GetInterpolation(), na.GetIndices()
            else:
                nval, interp, nidx = m.GetNormalsAttr().Get(), m.GetNormalsInterpolation(), None
            if nval is not None and len(nval):
                nval = np.asarray(nval, np.float64)
                if nidx is not None and len(nidx): nval = nval[np.asarray(nidx)]
                if interp in ('vertex', 'varying') and len(nval) == len(pts):
                    nv = nval
                elif interp == 'faceVarying' and len(nval) == len(idx):
                    nv = np.zeros((len(pts), 3)); np.add.at(nv, idx, nval); fv = nval[cor]; any_fv = True
            if nv is None:
                has_n = False
            else:
                nv = nv @ M[:3, :3]
                ln = np.linalg.norm(nv, axis=1, keepdims=True); nv = np.divide(nv, ln, out=np.zeros_like(nv), where=ln > 0)
                Ns.append(nv)
                if fv is None: fv = nv[tris]
                else:
                    fv = fv @ M[:3, :3]; ln = np.linalg.norm(fv, axis=2, keepdims=True); fv = np.divide(fv, ln, out=np.zeros_like(fv), where=ln > 0)
                Nc.append(fv)
        dc = UsdGeom.PrimvarsAPI(p).GetPrimvar('displayColor')
        c = dc.Get() if dc and dc.HasValue() else None
        if c is not None and len(c): has_c = True
        if c is not None and len(c) == len(pts) and dc.GetInterpolation() in ('vertex', 'varying'):
            cols.append(np.asarray(c, np.float64))                             
        else:
            cols.append(np.tile(np.asarray(c[0] if c is not None and len(c) else (0.7, 0.7, 0.7)), (len(pts), 1)))
    up = UsdGeom.GetStageUpAxis(st); mpu = UsdGeom.GetStageMetersPerUnit(st)
    V = np.vstack(Vs); F = np.vstack(Fs); C = np.vstack(cols)
    N = np.vstack(Ns) if has_n and Ns else None
    NF = np.concatenate(Nc) if has_n and any_fv else None
    if up == 'Z':                                                  
        V = V[:, [0, 2, 1]] * np.array([1, 1, -1])
        if N is not None: N = N[:, [0, 2, 1]] * np.array([1, 1, -1])
        if NF is not None: NF = NF[:, :, [0, 2, 1]] * np.array([1, 1, -1])
    tm = trimesh.Trimesh(V, F, vertex_colors=(np.clip(C, 0, 1) * 255).astype(np.uint8), vertex_normals=N, process=False)
    out = os.path.join(tmpdir, os.path.basename(path) + '.glb'); tm.export(out)
    _from_usd.last_colors = np.clip(C, 0, 1)
    _from_usd.last_parts = (PN, np.concatenate(PI))
    _from_usd.last_normals = N; _from_usd.last_corner_normals = NF
    return V, F, parts, out, int(sum(uniq.values())), has_c, [f'USD upAxis={up}, metersPerUnit={mpu}' + ('' if UsdGeom.StageHasAuthoredMetersPerUnit(st) else ' (파일에 없음 — 기본값)')]


def _ifc_to_glb(path, out):
    """IFC → GLB: 요소(벽·문·배관 …)마다 메시 하나, 이름 = 요소 이름(없으면 종류). 세계 좌표."""
    import ifcopenshell, ifcopenshell.geom
    f = ifcopenshell.open(path); st = ifcopenshell.geom.settings(); st.set('use-world-coords', True)
    sc = trimesh.Scene(); it = ifcopenshell.geom.iterator(st, f)
    if it.initialize():
        while True:
            sh = it.get(); g = sh.geometry
            V = np.asarray(g.verts, float).reshape(-1, 3); F = np.asarray(g.faces, int).reshape(-1, 3)
            V = V[:, [0, 2, 1]] * np.array([1.0, 1.0, -1.0])   # I-217: IFC 는 Z 위 → 다른 형식(GLB·USD Y 위로 맞춤)과 같은 Y 위로(빠진 축 바꿈으로 IFC↔USD 거짓 불합격)
            if len(F) and sh.type not in ('IfcSpace', 'IfcOpeningElement'):   # I-217: 방 부피·구멍 자리는 실제 형상이 아님(변환기도 숨김)
                el = f.by_id(sh.id); nm = (el.Name or el.is_a()) if el else sh.type
                sc.add_geometry(trimesh.Trimesh(V, F, process=False), node_name=f'{nm}#{sh.guid}', geom_name=sh.guid)
            if not it.next(): break
    if not sc.geometry: raise ValueError('IFC에 형상이 없음')
    sc.export(out)


def load_scene(p):
    """trimesh.load(장면) — 결정적으로(2.8.1).
    trimesh는 한 노드에 primitive가 여럿이면 노드 이름 뒤에 '무작위' 6자리 꼬리(util.unique_id)를 붙이는데,
    같은 노드 안에서 꼬리가 겹치면 그 primitive 하나가 장면에서 사라짐(CAD 변환 GLB: 한 부품 = 면 수백 개 primitive → 실행 10번 중 1번꼴).
    → 불러오는 동안만 꼬리를 차례 번호(000001, 000002 …)로 바꿔 겹침·실행마다 다름을 없앰."""
    import trimesh.util as _tu
    orig = _tu.unique_id; n = [0]
    def _seq(length=12):
        n[0] += 1; return f'{n[0]:0{length}x}'[-length:]
    _tu.unique_id = _seq
    try: return trimesh.load(p, force='scene', process=False)
    finally: _tu.unique_id = orig


def _chain(sc, node):
    """노드의 윗단(부모들) 이름."""
    par = getattr(sc.graph.transforms, 'parents', {}) or {}
    out, n = [], node
    while n in par and len(out) < 64: n = par[n]; out.append(str(n))
    return out


CAD_CACHE_HOURS = 24


def _cad_cache_dir():
    """켜져 있으면 24시간 지난 파일을 먼저 지움(고객 형상이 서버·설치형 PC에 오래 남지 않게)."""
    v = (os.environ.get('OM2_CACHE') or '').strip()
    if v.lower() in ('', '0', 'off', 'false', 'no'): return None
    d = os.path.join(tempfile.gettempdir(), 'om2_cad_cache') if v.lower() in ('1', 'on', 'true', 'yes') else v
    if os.path.isdir(d):
        import time as _t
        old = _t.time() - CAD_CACHE_HOURS * 3600
        for f in os.listdir(d):
            p = os.path.join(d, f)
            try:
                if os.path.isfile(p) and os.path.getmtime(p) < old: os.remove(p)
            except OSError: pass
    return d



def _sniff_kind(path):
    """파일 앞부분으로 실제 형식 짐작(이름과 내용이 다를 때 안내용) → (이름, 확장자) 또는 None"""
    try:
        with open(path, 'rb') as fh: h = fh.read(512); size = os.path.getsize(path)
    except Exception: return None
    t = h.lstrip()
    if t[:5].lower() == b'solid': return ('ASCII STL', '.stl')
    if len(h) >= 84 and size == 84 + 50 * int.from_bytes(h[80:84], 'little'): return ('STL', '.stl')
    if t[:3] == b'ply': return ('PLY', '.ply')
    if t[:1] == b'{' and b'"asset"' in h: return ('glTF JSON', '.gltf')
    if h[:18] == b'Kaydara FBX Binary' or b'FBXHeaderExtension' in h: return ('FBX', '.fbx')
    if t[:10] == b'ISO-10303-': return ('STEP', '.step')
    if h[:4] == b'PK' + bytes([3, 4]): return ('zip (USDZ)', '.usdz')
    if h[:8] == b'PXR-USDC' or t[:5] == b'#usda': return ('USD', '.usd')
    if any(l.strip()[:2] in (b'v ', b'f ', b'o ', b'g ') for l in h.splitlines()[:20]): return ('OBJ', '.obj')
    return None

def load(path, tmpdir=None):
                                                                                                                       
    if tmpdir: os.makedirs(tmpdir, exist_ok=True)
    else: tmpdir = tempfile.mkdtemp(prefix='om2_')
    ext = os.path.splitext(path)[1].lower(); notes = []
    if not os.path.exists(path): raise FileNotFoundError(f'파일 없음: {path}')
    if os.path.getsize(path) == 0: raise ValueError('빈 파일(0바이트)')
    src = path; struct_src = path; ext_in = ext
    if ext in CAD_EXT:
        if not os.path.exists(CAD_PY): raise RuntimeError('CAD(STEP·IGES)를 읽는 변환기가 없음(GLB로 바꿔 넣어 주세요)')
                                                  
                                                                                         
                                                                                         
        cache = _cad_cache_dir() or tmpdir; os.makedirs(cache, exist_ok=True)
        out = os.path.join(cache, _sha1(path) + '_5e-5_5_m.glb')
        if os.path.exists(out): notes.append('CAD 변환 재사용(같은 파일 지문)')
        else:
            tmp_out = out + f'.{os.getpid()}.part.glb'                                                       
            subprocess.run([CAD_PY, '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cad_step2glb.py'), path, tmp_out, '0.00005', '5', out[:-4] + '.props.json'], capture_output=True, timeout=1800)
            if os.path.exists(tmp_out):
                try: os.replace(tmp_out, out)
                except OSError: out = tmp_out                                             
        if not os.path.exists(out): raise RuntimeError('CAD 변환 실패')
        pj = out[:-4] + '.props.json'                                                             
        if not os.path.exists(pj):
            subprocess.run([CAD_PY, '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cad_step2glb.py'), path, out, '0.00005', '5', pj, '--props-only'], capture_output=True, timeout=1800)
        step_props = json.load(open(pj)) if os.path.exists(pj) else None
        src = out; struct_src = out; ext = '.glb'; notes.append(f'{os.path.splitext(path)[1][1:].upper()} → 촘촘한 메시(OpenCASCADE, 대각선의 0.005%) 변환 후 측정 — 원본 곡면 기준')
    if ext == '.ifc':
        out = os.path.join(tmpdir, os.path.basename(path) + '.glb'); _ifc_to_glb(path, out)
        src = out; ext = '.glb'; notes.append('IFC → 메시(IfcOpenShell, 요소마다 이름 유지) 변환 후 측정')                                    
    if ext == '.fbx' and os.environ.get('OM2_FBX_SDK', '1') != '0':
        from . import fbx_sdk                                                                               
        if fbx_sdk.available():
            out = os.path.join(tmpdir, os.path.basename(path) + '.glb')
            notes += fbx_sdk.to_glb(path, out)                                                    
            src = out; struct_src = out; ext = '.glb'
    FBX2 = os.environ.get('OM2_FBX2GLTF') or os.path.join(NODE_DIR, 'node_modules', 'fbx2gltf', 'bin', 'Windows_NT' if os.name == 'nt' else 'Linux', 'FBX2glTF.exe' if os.name == 'nt' else 'FBX2glTF')
    if ext == '.fbx' and os.path.exists(FBX2):                                                 
        base = os.path.join(tmpdir, os.path.splitext(os.path.basename(path))[0])
        subprocess.run([FBX2, '--binary', '--input', os.path.abspath(path), '--output', base], capture_output=True, timeout=900)
        if os.path.exists(base + '.glb'):
            src = base + '.glb'; struct_src = src; ext = '.glb'; notes.append('FBX → GLB(FBX2glTF) 변환 후 측정')
    if ext == '.fbx':
        if not os.path.exists(BLENDER): raise RuntimeError('FBX는 FBX SDK(파이썬 fbx 모듈)나 변환기(FBX2glTF 또는 Blender)가 있어야 읽음(GLB로 바꿔 넣어 주세요)')
        out = os.path.join(tmpdir, os.path.basename(path) + '.glb')
        code = ("import bpy;bpy.ops.wm.read_factory_settings(use_empty=True);"
                f"bpy.ops.import_scene.fbx(filepath=r'{path}');bpy.ops.export_scene.gltf(filepath=r'{out}',export_format='GLB')")
        subprocess.run([BLENDER, '-b', '--factory-startup', '--python-expr', code], capture_output=True, timeout=600)
        if not os.path.exists(out):
            out = os.path.join(tmpdir, os.path.basename(path) + '.obj')
            code = ("import bpy;bpy.ops.wm.read_factory_settings(use_empty=True);"
                    f"bpy.ops.import_scene.fbx(filepath=r'{path}');bpy.ops.wm.obj_export(filepath=r'{out}',export_materials=False)")
            subprocess.run([BLENDER, '-b', '--factory-startup', '--python-expr', code], capture_output=True, timeout=600)
        if not os.path.exists(out): raise RuntimeError('FBX 변환 실패')
        src = out; struct_src = out; ext = os.path.splitext(out)[1]; notes.append(f'FBX → {ext[1:].upper()}(Blender) 변환 후 측정')
    if ext in ('.usd', '.usda', '.usdc', '.usdz'):
        V, F, parts, rp, nu, hc, n = _from_usd(path, tmpdir); notes += n
        m = Mesh(V, F, parts, hc, False, rp, _sha1(path), notes)
        m.VC, m.UV, m.FP, m.TEX, m.FAC = (_from_usd.last_colors if hc else np.full((len(V), 3), 0.7)), np.zeros((len(V), 2)), np.zeros(len(F), int), [None], [np.ones(3)]
        _N = getattr(_from_usd, 'last_normals', None)   # 0.2.3: USD 법선(없으면 예전처럼 '없음')
        m.VN = _N if _N is not None else np.zeros((len(V), 3)); m.HVN = np.array([_N is not None], bool)
        m.VNF = getattr(_from_usd, 'last_corner_normals', None)   # RND-OM-1
        m.PN, m.PI = _from_usd.last_parts
        m.struct_src = path; m.unit_m = float(n[0].split('metersPerUnit=')[1].split()[0]) if 'metersPerUnit=' in n[0] else None
        m.unit_authored = '기본값' not in n[0]
        m.nF_unique = nu
        return _sanitize(m)
    if ext == '.glb':
        import struct, json as _j
        try:
            with open(src, 'rb') as fh:
                head = fh.read(20); n = struct.unpack('<I', head[12:16])[0]; js = _j.loads(fh.read(n))
            if head[:4] != b'glTF': raise ValueError('glTF 머리말 없음')
        except ValueError as e:
            with open(src, 'rb') as fh: _h4 = fh.read(4)
            if _h4 == b'glTF': raise ValueError(f'GLB 파일이 깨졌거나 잘림 — 다시 내보내 주세요({type(e).__name__})') from None
            kind = _sniff_kind(src)                                                      
            if kind: raise ValueError(f'GLB 파일이 아님 — 내용은 {kind[0]} 파일로 보임(확장자를 {kind[1]}로 바꿔 넣어 주세요)') from None
            raise ValueError(f'GLB 파일이 깨졌거나 잘림 — 다시 내보내 주세요(ValueError)') from None
        except Exception as e:                                
            raise ValueError(f'GLB 파일이 깨졌거나 잘림 — 다시 내보내 주세요({type(e).__name__})') from None
        req = set(js.get('extensionsRequired', []))
        comp = req & {'KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression'}
        if comp:
            out = os.path.join(tmpdir, 'decompressed_' + os.path.basename(src))
            try: subprocess.run([NODE, os.path.join(NODE_DIR, 'decompress.mjs'), os.path.abspath(src), os.path.abspath(out)], capture_output=True, timeout=600, cwd=NODE_DIR)
            except Exception: pass
            if not os.path.exists(out): raise ValueError(f'압축 GLB({", ".join(sorted(comp))})를 풀지 못함 — 압축을 푼 GLB로 넣어 주세요')
            notes.append(f'압축 GLB({", ".join(sorted(comp))}) → 압축을 푼 뒤 측정'); src = out; struct_src = out
        if 'KHR_mesh_quantization' in set(js.get('extensionsUsed', [])):
                                                                                                                
                                                                                      
            norm_pos = any(js['accessors'][p_['attributes']['POSITION']].get('normalized') for m_ in js.get('meshes', []) for p_ in m_.get('primitives', []) if 'POSITION' in p_.get('attributes', {}))
            if norm_pos:
                out = os.path.join(tmpdir, 'dequantized_' + os.path.basename(src))
                try: subprocess.run([NODE, os.path.join(NODE_DIR, 'node_modules', '@gltf-transform', 'cli', 'bin', 'cli.js'), 'dequantize', os.path.abspath(src), os.path.abspath(out)], capture_output=True, timeout=600, cwd=NODE_DIR)
                except Exception: pass
                if not os.path.exists(out): raise ValueError('정규화 양자화 GLB(KHR_mesh_quantization)를 풀지 못함 — 양자화를 푼 GLB로 넣어 주세요')
                src = out; struct_src = out; notes.append('정규화 양자화 GLB → 좌표를 풀어(dequantize) 측정')
            else:
                notes.append('양자화 GLB(KHR_mesh_quantization) — 좌표 복원 후 측정')
    try: sc = load_scene(src)
    except Exception as e:
        raise ValueError(f'{os.path.splitext(path)[1][1:].upper()} 파일을 읽지 못함 — 깨졌거나 형식이 맞지 않음({type(e).__name__}: {str(e)[:80]})') from None
    Vs, Fs, off, parts, has_c, has_t = [], [], 0, 0, False, False
    uniq = {}                                                                                                          
    VC, UV, FP, TEX, FAC, NM, CH, MAT, HUV, VN, HVN = [], [], [], [], [], [], [], [], [], [], []
    for node in sc.graph.nodes_geometry:                              
        T, g = sc.graph.get(node); geo = sc.geometry[g]
        if not isinstance(geo, trimesh.Trimesh) or len(geo.faces) == 0: continue
        uniq[g] = int(len(geo.faces))
        used = np.unique(geo.faces)
        if len(used) < 0.5 * len(geo.vertices):
                                                                                                                 
            vn0 = geo._cache.cache.get('vertex_normals') if hasattr(geo, '_cache') else None
            vn0 = None if vn0 is None or len(vn0) != len(geo.vertices) else np.asarray(vn0)[used]
            geo = geo.copy(); geo.remove_unreferenced_vertices()
            if vn0 is not None and len(vn0) == len(geo.vertices): geo._cache.cache['vertex_normals'] = vn0
        NM.append(str(node))
        try: CH.append(_chain(sc, node))
        except Exception: CH.append([])
        nv = len(geo.vertices)
                                                                
        vn = geo._cache.cache.get('vertex_normals') if hasattr(geo, '_cache') else None
        if vn is not None and len(vn) == nv:
            Ri = np.linalg.inv(T[:3, :3]).T; vn = np.asarray(vn, float) @ Ri.T; vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
        else: vn = None
        VN.append(vn if vn is not None else np.zeros((nv, 3))); HVN.append(vn is not None)
        Vs.append(trimesh.transform_points(geo.vertices, T)); Fs.append(np.asarray(geo.faces) + off); off += nv
        vis = geo.visual; vc = None; uv = None; tex = None; fac = np.ones(3)
        mat0 = getattr(vis, 'material', None); MAT.append(str(getattr(mat0, 'name', '') or ''))                     
        uv_any = getattr(vis, 'uv', None) if getattr(vis, 'kind', None) == 'texture' else None
        if uv_any is not None and len(uv_any) != nv: uv_any = None
        if getattr(vis, 'kind', None) == 'vertex':
            vc = np.asarray(vis.vertex_colors)[:, :3] / 255.0
        elif getattr(vis, 'kind', None) == 'texture' or hasattr(vis, 'material'):
            mat = getattr(vis, 'material', None)
            if mat is not None:
                f = getattr(mat, 'baseColorFactor', None)
                if f is not None: fac = np.asarray(f[:3], float) / (255.0 if np.max(f) > 1 else 1.0)
                img = getattr(mat, 'baseColorTexture', None)
                img = img if img is not None else getattr(mat, 'image', None)
                if img is not None and getattr(vis, 'uv', None) is not None and len(vis.uv) == nv:
                    tex = np.asarray(img.convert('RGB'), np.float32) / 255.0; uv = np.asarray(vis.uv, float)
            col = getattr(vis, 'vertex_attributes', {}).get('color') if hasattr(vis, 'vertex_attributes') else None
            if col is not None and len(col) == nv: vc = np.asarray(col)[:, :3] / (255.0 if np.max(col) > 1 else 1.0)
        has_c |= vc is not None; has_t |= tex is not None
        if uv is None and uv_any is not None: uv = np.asarray(uv_any, float)                               
        HUV.append(uv is not None)
        VC.append(vc if vc is not None else np.ones((nv, 3)) * fac); UV.append(uv if uv is not None else np.zeros((nv, 2)))
        FP.append(np.full(len(geo.faces), parts)); TEX.append(tex); FAC.append(fac if vc is None else np.ones(3)); parts += 1
    if not Vs: raise ValueError('면(삼각형)이 없는 파일 — 점군·선만 있음')
    rp = src if ext in ('.glb', '.gltf') else os.path.join(tmpdir, os.path.basename(path) + '.glb')
    if rp != src: sc.export(rp)
    m = Mesh(np.vstack(Vs).astype(np.float64), np.vstack(Fs).astype(np.int64), parts, has_c, has_t, rp, _sha1(path), notes)
    m.VC, m.UV, m.FP, m.TEX, m.FAC = np.vstack(VC), np.vstack(UV), np.concatenate(FP), TEX, FAC
    m.struct_src = struct_src; m.MAT = MAT; m.HUV = np.array(HUV, bool); m.VN = np.vstack(VN); m.HVN = np.array(HVN, bool)
    m.chains = None if ext in ('.stl', '.ply') else CH                               
    m.unit_m = 1.0 if ext in ('.glb', '.gltf') else None                                                                          
    if ext_in in CAD_EXT or ext_in == '.ifc': m.unit_authored = True   # 0.2.1: STEP/IGES/IFC are converted to metres from their own unit; a user unit must not rescale them
    m.names = None if ext in ('.stl', '.ply') else NM                                                             
    m.nF_unique = int(sum(uniq.values()))
    m.step_props = locals().get('step_props')                                                    
    return _sanitize(m)


def _sanitize(m):
    """깨진 숫자(NaN·무한) 정점을 쓰는 면과 완전히 같은 중복 면을 뺀다(메모에 남김)."""
    m.nF_file = int(len(m.F))                                                                     
    bad = ~np.isfinite(m.V).all(1)
    if bad.any():
        keep = ~bad[m.F].any(1); m.notes.append(f'깨진 숫자(NaN 등) 정점 {int(bad.sum())}개 → 그 정점을 쓰는 면 {int((~keep).sum())}개 제외')
        if getattr(m, 'VNF', None) is not None: m.VNF = m.VNF[keep]
        if getattr(m, 'PI', None) is not None: m.PI = m.PI[keep]
        m.F, m.FP = m.F[keep], m.FP[keep]; m.V = np.where(bad[:, None], 0.0, m.V)
    key = np.sort(m.F, axis=1)
    from .par import urows as _urows
    _, first, _ = _urows(key)                                                                                                                         
    if len(first) < len(m.F):
        first = np.sort(first); m.notes.append(f'완전히 겹친 중복 면 {len(m.F) - len(first)}개 제거')
        if getattr(m, 'VNF', None) is not None: m.VNF = m.VNF[first]
        if getattr(m, 'PI', None) is not None: m.PI = m.PI[first]
        m.F, m.FP = m.F[first], m.FP[first]
    if len(m.F) == 0: raise ValueError('쓸 수 있는 면이 없음(정점이 모두 깨짐)')
    return m


def color_at(m, F, fi, bary):
    """표면 점의 색(꼭짓점 색 보간 또는 UV→텍스처 쌍선형 조회) × 재질 기본색. bary = (w0,w1,w2)."""
    if not hasattr(m, 'VC'): return None
    f = F[fi]; c = (m.VC[f] * bary[:, :, None]).sum(1)
    uv = (m.UV[f] * bary[:, :, None]).sum(1); part = m.FP_clean[fi] if hasattr(m, 'FP_clean') else m.FP[fi]
    for p in np.unique(part):
        tex = m.TEX[p]
        if tex is None: continue
        k = part == p; h, w = tex.shape[:2]
        x = (uv[k, 0] % 1.0) * (w - 1); y = (1 - (uv[k, 1] % 1.0)) * (h - 1)
        x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int); x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
        ax, ay = (x - x0)[:, None], (y - y0)[:, None]
        t = tex[y0, x0] * (1 - ax) * (1 - ay) + tex[y0, x1] * ax * (1 - ay) + tex[y1, x0] * (1 - ax) * ay + tex[y1, x1] * ax * ay
        c[k] = t * m.FAC[p]
    return np.clip(c, 0, 1)
