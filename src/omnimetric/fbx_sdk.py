"""FBX 읽기: Autodesk FBX SDK(파이썬 `fbx` 모듈)로 바로 읽음 — 외부 변환기(FBX2glTF·Blender) 없이.
결과는 trimesh 장면 → 작업 폴더의 GLB 한 개(렌더·구조 비교가 그대로 GLB를 씀).

  - 노드 계층·이름 유지(부품 맞춤·구조 비교용), 같은 메시를 쓰는 노드 = 인스턴스(형상 1개)
  - 재질이 여럿인 메시는 재질마다 primitive로 나눔(이름 '<노드>#mat<N>')
  - UV·꼭짓점 색·법선(파일에 있으면)·재질 기본색·텍스처(찾으면)
  - 단위 = 파일의 SystemUnit → 미터, 위쪽 축 → Y(glTF와 같게). FBX2glTF·Blender 변환과 같은 기준
  - 지오메트릭 변환(피벗 오프셋)까지 적용. 스킨·블렌드셰이프는 바인드 자세 그대로(변형 안 함)

`fbx` 모듈이 없으면 available() = False → load.py가 예전처럼 FBX2glTF/Blender를 씀.
"""
import os
import numpy as np
import trimesh

try:
    import fbx
except ImportError:                             
    fbx = None


def available():
    return fbx is not None


def _enum(owner, scoped, name):
    """SDK 버전별 enum(2020.2+ 범위형 / 예전 평면형)."""
    s = getattr(owner, scoped, None)
    return getattr(s, name) if s is not None and hasattr(s, name) else getattr(owner, name)


def _mm(n): return _enum(fbx.FbxLayerElement, 'EMappingMode', n)
def _rm(n): return _enum(fbx.FbxLayerElement, 'EReferenceMode', n)


def _np44(m):
    """FbxAMatrix(행벡터) → numpy 열벡터 4x4."""
    return np.array([[m.Get(r, c) for c in range(4)] for r in range(4)], np.float64).T


def _load(path):
    man = fbx.FbxManager.Create()
    man.SetIOSettings(fbx.FbxIOSettings.Create(man, fbx.IOSROOT))
    imp = fbx.FbxImporter.Create(man, '')
    if not imp.Initialize(str(path), -1, man.GetIOSettings()):
        err = imp.GetStatus().GetErrorString(); imp.Destroy(); man.Destroy()
        raise ValueError(f'FBX 파일을 읽지 못함 — 깨졌거나 형식이 맞지 않음({err})')
    sc = fbx.FbxScene.Create(man, 'scene')
    ok = imp.Import(sc); imp.Destroy()
    if not ok:
        man.Destroy(); raise ValueError('FBX 파일을 읽지 못함(가져오기 실패)')
    return man, sc


def _walk(node):
    yield node
    for i in range(node.GetChildCount()): yield from _walk(node.GetChild(i))


def _corner(elem, flat, getter, dim):
    """레이어 요소 값 → 면 모서리(corner) 순서 배열 (len(flat), dim). 못 읽으면 None."""
    d = elem.GetDirectArray()
    vals = np.array([getter(d.GetAt(i)) for i in range(d.GetCount())], np.float64).reshape(-1, dim)
    if elem.GetReferenceMode() != _rm('eDirect'):
        ia = elem.GetIndexArray(); idx = np.array([ia.GetAt(i) for i in range(ia.GetCount())], np.int64)
        if len(idx) == 0 or idx.max() >= len(vals) or idx.min() < 0: return None
        vals = vals[idx]
    if len(vals) == 0: return None
    mm = elem.GetMappingMode()
    if mm == _mm('eByControlPoint'):
        return vals[flat] if flat.max() < len(vals) else None
    if mm == _mm('eByPolygonVertex'):
        return vals[:len(flat)] if len(vals) >= len(flat) else None
    if mm == _mm('eAllSame'):
        return np.tile(vals[0], (len(flat), 1))
    if mm == _mm('eByPolygon'):                                       
        n = len(flat) // 3
        return np.repeat(vals[:n], 3, axis=0) if len(vals) >= n else None
    return None


def _mat_ids(mesh, nf):
    if mesh.GetElementMaterialCount() == 0: return None
    e = mesh.GetElementMaterial(0); ia = e.GetIndexArray(); n = ia.GetCount()
    if n == 0: return None
    if e.GetMappingMode() == _mm('eAllSame') or n == 1: return np.full(nf, max(int(ia.GetAt(0)), 0), np.int64)
    if e.GetMappingMode() == _mm('eByPolygon'):
        ids = np.zeros(nf, np.int64); k = min(n, nf); ids[:k] = [max(int(ia.GetAt(i)), 0) for i in range(k)]
        return ids
    return None


def _arrays(mesh):
    """삼각형화된 FbxMesh → 정점·면·모서리별 UV/색/법선·면별 재질 번호."""
    V = np.array([[p[0], p[1], p[2]] for p in mesh.GetControlPoints()], np.float64).reshape(-1, 3)
    flat = np.asarray(mesh.GetPolygonVertices(), np.int64)
    if len(flat) % 3 or any(mesh.GetPolygonSize(i) != 3 for i in range(mesh.GetPolygonCount())):
        flat = np.array([mesh.GetPolygonVertex(i, j) for i in range(mesh.GetPolygonCount())
                         if mesh.GetPolygonSize(i) == 3 for j in range(3)], np.int64)                  
    if len(flat) == 0 or len(V) == 0: return None
    uv = _corner(mesh.GetElementUV(0), flat, lambda v: (v[0], v[1]), 2) if mesh.GetElementUVCount() else None
    col = (_corner(mesh.GetElementVertexColor(0), flat, lambda c: (c.mRed, c.mGreen, c.mBlue, c.mAlpha), 4)
           if mesh.GetElementVertexColorCount() else None)
    nrm = _corner(mesh.GetElementNormal(0), flat, lambda v: (v[0], v[1], v[2]), 3) if mesh.GetElementNormalCount() else None
    return dict(V=V, F=flat.reshape(-1, 3), uv=uv, col=col, nrm=nrm, mat=_mat_ids(mesh, len(flat) // 3))


def _indexed(V, F, uv, col, nrm):
    """모서리 값 → 꼭짓점 색인 메시: (원래 정점, UV, 색, 법선)이 같은 모서리를 한 정점으로."""
    flat = F.reshape(-1); keys = [flat[:, None]]
    if uv is not None: keys.append(np.round(uv * 1e7).astype(np.int64))
    if col is not None: keys.append(np.round(col * 255.0).astype(np.int64))
    if nrm is not None: keys.append(np.round(nrm * 1e6).astype(np.int64))
    _, first, inv = np.unique(np.concatenate(keys, axis=1), axis=0, return_index=True, return_inverse=True)
    pick = lambda a: None if a is None else a[first]
    return V[flat[first]], inv.reshape(-1, 3), pick(uv), pick(col), pick(nrm)


def _material(node, mid, base_dir):
    """FBX 재질 → PBR(기본색 + 디퓨즈 텍스처). metallic 0 / roughness 1(glTF 기본 금속=1이면 검게 보임)."""
    PBR = trimesh.visual.material.PBRMaterial
    if node.GetMaterialCount() == 0: return PBR(name='default', baseColorFactor=[1.0, 1.0, 1.0, 1.0], metallicFactor=0.0, roughnessFactor=1.0)
    fm = node.GetMaterial(min(max(mid, 0), node.GetMaterialCount() - 1))
    name = fm.GetName() or 'material'; color = [1.0, 1.0, 1.0, 1.0]; img = None
    try:
        if fm.GetClassId().Is(fbx.FbxSurfaceLambert.ClassId):
            d = fm.Diffuse.Get(); f = fm.DiffuseFactor.Get()
            color = [float(d[0]) * f, float(d[1]) * f, float(d[2]) * f, 1.0]
    except Exception: pass
    try:
        crit = fbx.FbxCriteria.ObjectType(fbx.FbxFileTexture.ClassId)
        for pn in ('DiffuseColor', 'Maya|baseColor', 'baseColor', 'BaseColor', 'Maya|TEX_color_map'):
            pr = fm.FindProperty(pn)
            if not pr.IsValid(): continue
            for ti in range(pr.GetSrcObjectCount(crit)):
                t = pr.GetSrcObject(crit, ti); rel = t.GetRelativeFileName(); ab = t.GetFileName()
                for c in (ab, os.path.join(base_dir, rel) if rel else '', os.path.join(base_dir, os.path.basename(ab or rel or ''))):
                    if c and os.path.isfile(c):
                        from PIL import Image
                        img = Image.open(c).convert('RGBA'); break
                if img is not None: break
            if img is not None: break
    except Exception: img = None
    if img is not None:                                                        
        return PBR(name=name, baseColorFactor=[1.0, 1.0, 1.0, 1.0], baseColorTexture=img, metallicFactor=0.0, roughnessFactor=1.0)
    return PBR(name=name, baseColorFactor=color, metallicFactor=0.0, roughnessFactor=1.0)


def to_scene(path):
    """FBX → (trimesh.Scene, 메모 목록). 좌표 = 미터·Y-up."""
    if fbx is None: raise RuntimeError('FBX SDK(fbx 모듈)가 없음')
    base_dir = os.path.dirname(os.path.abspath(path)); notes = []
    man, fs = _load(path)
    try:
        gs = fs.GetGlobalSettings(); up, _ = gs.GetAxisSystem().GetUpVector()
        up_name = {_enum(fbx.FbxAxisSystem, 'EUpVector', 'eXAxis'): 'X', _enum(fbx.FbxAxisSystem, 'EUpVector', 'eYAxis'): 'Y',
                   _enum(fbx.FbxAxisSystem, 'EUpVector', 'eZAxis'): 'Z'}.get(up, '?')
        tgt = fbx.FbxAxisSystem.MayaYUp                                                                     
        if gs.GetAxisSystem() != tgt: tgt.ConvertScene(fs)                                 
        cm = float(gs.GetSystemUnit().GetScaleFactor())                       
        notes.append(f'FBX(FBX SDK로 바로 읽음) 단위 1={cm:g}cm → 미터, 위쪽 축 {up_name}' + ('' if up_name == 'Y' else '→Y'))
        conv = fbx.FbxGeometryConverter(man); e_mesh = _enum(fbx.FbxNodeAttribute, 'EType', 'eMesh')
        seen = set()                                                                                          
        for node in list(_walk(fs.GetRootNode())):
            a = node.GetNodeAttribute()
            if a is None or a.GetAttributeType() != e_mesh or a.GetUniqueID() in seen: continue
            seen.add(a.GetUniqueID())
            if not node.GetMesh().IsTriangleMesh(): conv.Triangulate(a, True)
        S = np.diag([cm / 100.0] * 3 + [1.0])                                         
        piv = _enum(fbx.FbxNode, 'EPivotSet', 'eSourcePivot')

        sc = trimesh.Scene(); root = sc.graph.base_frame; names = {}; W = {}
        cache = {}; n_skin = 0
        def uniq(n):
            n = n or 'node'; k = names.get(n, 0); names[n] = k + 1
            return n if k == 0 else f'{n}.{k}'
        for node in _walk(fs.GetRootNode()):
            if node == fs.GetRootNode(): W[node.GetUniqueID()] = (root, np.eye(4)); continue
            pf, pW = W[node.GetParent().GetUniqueID()]
            Wn = S @ _np44(node.EvaluateGlobalTransform())
            fr = uniq(node.GetName()); W[node.GetUniqueID()] = (fr, Wn)
            sc.graph.update(frame_from=pf, frame_to=fr, matrix=np.linalg.solve(pW, Wn))
            a = node.GetNodeAttribute()
            if a is None or a.GetAttributeType() != e_mesh: continue
            mesh = node.GetMesh()
            if mesh is None: continue
            n_skin += mesh.GetDeformerCount() > 0
            uid = mesh.GetUniqueID()
            if uid not in cache:                                                            
                arr = _arrays(mesh); subs = []
                if arr is not None:
                    mids = [0] if arr['mat'] is None else np.unique(arr['mat']).tolist()
                    for mid in mids:
                        fi = np.arange(len(arr['F'])) if arr['mat'] is None else np.where(arr['mat'] == mid)[0]
                        cut = lambda c: None if c is None else c.reshape(len(arr['F']), 3, -1)[fi].reshape(-1, c.shape[1])
                        v, f, uv, col, nrm = _indexed(arr['V'], arr['F'][fi], cut(arr['uv']), cut(arr['col']), cut(arr['nrm']))
                        mat = _material(node, int(mid), base_dir)
                        vis = trimesh.visual.TextureVisuals(uv=uv, material=mat)
                        g = trimesh.Trimesh(v, f, visual=vis, process=False)
                        if col is not None:
                            c8 = np.rint(np.clip(col, 0, 1) * 255).astype(np.uint8)
                            if uv is None: g.visual = trimesh.visual.ColorVisuals(g, vertex_colors=c8)
                            else: g.visual.vertex_attributes['color'] = c8
                        if nrm is not None:
                            ln = np.linalg.norm(nrm, axis=1, keepdims=True)
                            if np.all(ln > 1e-12): g.vertex_normals = nrm / ln
                        subs.append((int(mid), g))
                cache[uid] = (fr, subs)
            first, subs = cache[uid]
            gT = _np44(fbx.FbxAMatrix(node.GetGeometricTranslation(piv), node.GetGeometricRotation(piv), node.GetGeometricScaling(piv)))
            baked = not np.allclose(gT, np.eye(4))                                                                     
            for mid, g in subs:
                gname = (f'{first}#mat{mid}' if len(subs) > 1 else first) + (f'@{fr}' if baked else '')
                if gname not in sc.geometry:
                    if baked: g = g.copy(); g.apply_transform(gT)
                    sc.geometry[gname] = g
                if len(subs) == 1:
                    sc.graph.update(frame_from=pf, frame_to=fr, matrix=np.linalg.solve(pW, Wn), geometry=gname)
                else:                                                                                     
                    sc.graph.update(frame_from=fr, frame_to=uniq(f'{fr}#mat{mid}'), matrix=np.eye(4), geometry=gname)
        if not sc.geometry: raise ValueError('면(삼각형)이 없는 파일 — 점군·선만 있음')
        if n_skin: notes.append(f'스킨·블렌드셰이프가 붙은 메시 {n_skin}개 — 바인드 자세(변형 전) 그대로 측정')
        return sc, notes
    finally:
        man.Destroy()


def to_glb(path, out):
    """FBX → GLB 파일(out). 반환: 메모 목록."""
    sc, notes = to_scene(path)
    sc.export(out)
    return notes
