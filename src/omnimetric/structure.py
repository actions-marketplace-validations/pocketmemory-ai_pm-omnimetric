"""정보·구조 보존(형상 점수와 따로): 부품 이름·계층·속성·UV·재질·인스턴스가 결과에 남았는지.
지원: GLB/GLTF(원문 JSON), USD(pxr), STEP(load.py가 CAD 변환기로 GLB를 만든 뒤 그 GLB). 이름 정보가 없는 STL·PLY는 '해당 없음'."""
import os, re, json, struct
from collections import Counter

ITEMS = ('names', 'hierarchy', 'attributes', 'uv', 'materials', 'instances')



def _orig_name(p):
    """PM OmniMetric"""
    try:
        v = p.GetCustomDataByKey('pm:originalName')
        if v:
            return str(v)
        if hasattr(p, 'GetDisplayName') and p.HasAuthoredDisplayName():
            return p.GetDisplayName()
    except Exception:
        pass
    return p.GetName()

def norm(s):
    """이름 비교용: 대소문자·공백 무시, 인스턴스 번호(':1', '_2', '.003')는 떼고 비교(도구마다 붙이는 방식이 달라서)."""
    s = (s or '').strip().lower().replace(':', '_')
    if re.fullmatch(r'(node_?)?\d{1,6}', s): return ''                                                                 
    return re.sub(r'([_.\- ]\d{1,4})+$', '', s)


def _glb_json(p):
    if p.lower().endswith('.gltf'): return json.load(open(p, encoding='utf-8'))
    b = open(p, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; return json.loads(b[20:20 + n])


def _from_gltf(p):
    g = _glb_json(p); nodes = g.get('nodes', []); meshes = g.get('meshes', []); mats = g.get('materials', [])
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get('children', []): parent[c] = i
    use = Counter(n['mesh'] for n in nodes if 'mesh' in n)
    out = []
    for i, n in enumerate(nodes):
        m = meshes[n['mesh']] if 'mesh' in n and n['mesh'] < len(meshes) else None
        prims = m['primitives'] if m else []
        out.append(dict(name=n.get('name') or (m or {}).get('name') or '', parent=nodes[parent[i]].get('name', '') if i in parent else None,
                        mesh=m is not None, uv=any('TEXCOORD_0' in p_.get('attributes', {}) for p_ in prims),
                        materials=sorted({mats[p_['material']].get('name', f'mat{p_["material"]}') for p_ in prims if 'material' in p_ and p_['material'] < len(mats)}),
                        attrs={k: (v if isinstance(v, str) else json.dumps(v, sort_keys=True)) for k, v in {**(n.get('extras') or {}), **((m or {}).get('extras') or {})}.items()},
                        instanced=m is not None and use[n['mesh']] > 1))
    return out


def _from_usd(p):
    from pxr import Usd, UsdShade, UsdGeom
    st = Usd.Stage.Open(p); out = []; proto = Counter()
    prims = [x for x in Usd.PrimRange(st.GetPseudoRoot(), Usd.TraverseInstanceProxies()) if x.GetPath() != '/']                                              
    for x in prims:
        if x.IsInstance(): proto[str(x.GetPrototype().GetPath())] += 1
    for x in prims:
        is_mesh = x.IsA(UsdGeom.Mesh) or (x.IsInstance() and not any(c.IsA(UsdGeom.Mesh) for c in Usd.PrimRange(x, Usd.TraverseInstanceProxies())))
        mat = UsdShade.MaterialBindingAPI(x).ComputeBoundMaterial()[0] if is_mesh else None
        attrs = {(('extras:' + a.GetDisplayName()) if a.GetName().startswith('extras:') and a.GetDisplayName() else a.GetName()): str(a.Get())
                 for a in x.GetAttributes() if a.IsCustom() and not a.GetName().startswith('primvars:')}                                        
        attrs.update({f'cd:{k}': str(v) for k, v in (x.GetCustomData() or {}).items()})
                                                                                                 
        for k_ in [k for k in attrs if k.startswith('extras:')]:
            if k_[7:] not in attrs: attrs[k_[7:]] = attrs.pop(k_)
                                                                                                                        
        bim = any(k.startswith('ifc:') for k in attrs)
        for k_, t_ in (('ifc:globalId', 'GlobalId'), ('ifc:ifcClass', 'type')):
            if k_ in attrs and t_ not in attrs: attrs[t_] = attrs.pop(k_)
        # BIM property sets and quantities written by the IFC converter: the same key form as on the IFC side
        for k_ in [k for k in attrs if k.startswith(('ifc:psets:', 'ifc:qtos:'))]:
            ps_, _, key_ = k_.split(':', 2)[2].partition(':')
            if key_ and key_ != 'globalId': attrs[f'pset:{ps_}.{key_}'] = attrs.pop(k_)
                                                                                                              
        cont_ = attrs.get('ifc:container:name') or attrs.get('ifc:container:ifcClass')
        ifc_mats = list(x.GetAttribute('ifc:materials').Get() or []) if x.HasAttribute('ifc:materials') else []
        out.append(dict(name=_orig_name(x), parent=cont_ if cont_ else _orig_name(x.GetParent()) if x.GetParent() and str(x.GetParent().GetPath()) != '/' else None,
                        mesh=is_mesh, uv=x.IsA(UsdGeom.Mesh) and any(pv.GetPrimvarName() in ('st', 'UVMap', 'st0') for pv in UsdGeom.PrimvarsAPI(x).GetPrimvars()),
                        materials=([_orig_name(mat.GetPrim())] if mat else []) + sorted(set(ifc_mats)), attrs=attrs, bim=bim,
                        instanced=x.IsInstance() and proto[str(x.GetPrototype().GetPath())] > 1))
    return out


def _from_ifc(p):
    """IFC: 요소 이름·담긴 층(계층)·GlobalId·종류(속성)·재질."""
    import ifcopenshell, ifcopenshell.util.element as E
    f = ifcopenshell.open(p); out = []
    for el in f.by_type('IfcProduct'):
        if not getattr(el, 'Representation', None): continue
        if el.is_a('IfcFeatureElementSubtraction'): continue   # openings and voids are already cut into the wall; they are not parts
        cont = E.get_container(el); mats = E.get_materials(el) or []
        out.append(dict(name=el.Name or el.is_a(), parent=(cont.Name or cont.is_a()) if cont else None, mesh=True, uv=False,
                        materials=sorted({m.Name for m in mats if getattr(m, 'Name', None)}),
                        attrs={'GlobalId': el.GlobalId, 'type': el.is_a(), **_ifc_psets(E, el)}, instanced=False))
    return out


def _ifc_psets(E, el):
    """PM OmniMetric"""
    out = {}
    for ps, props in (E.get_psets(el) or {}).items():
        for k, v in props.items():
            if k == 'id' or v is None or isinstance(v, (list, dict)): continue
            out[f'pset:{ps}.{k}'] = str(v)
    return out


def _from_glb_ifcnames(p):
    """IFC를 GLB로 바꾼 결과: 노드 이름이 '이름#GlobalId' 이면 나눠서 속성 비교에 씀."""
    out = _from_gltf(p)
    for n in out:
        if '#' in n['name']:
            nm, gid = n['name'].rsplit('#', 1); n['name'] = nm; n['attrs']['GlobalId'] = gid
    return out


def _from_obj(p):
                                                                                                           
    o, g = [], []
    with open(p, 'rb') as f:
        for ln in f:
            if ln[:2] in (b'o ', b'g '):
                nm = ln[2:].strip().decode('utf-8', 'replace')
                lst = o if ln[:1] == b'o' else g
                if nm and nm not in lst: lst.append(nm)
    names = o or g
    if names:
        return [dict(name=n, parent=None, mesh=True, uv=False, materials=[], attrs={}, instanced=False) for n in names]
    return [dict(name='', parent=None, mesh=True, uv=False, materials=[], attrs={}, instanced=False)]


def extract(path, glb=None):
    """path 확장자로 판단. glb = STEP·FBX를 변환한 GLB 경로(있으면 그걸 읽음)."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in ('.glb', '.gltf'): return _from_glb_ifcnames(path)
        if ext == '.ifc': return _from_ifc(path)
        if ext == '.obj': return _from_obj(path)
        if ext in ('.usd', '.usda', '.usdc', '.usdz'): return _from_usd(path)
        if ext in ('.step', '.stp', '.fbx') and glb: return _from_gltf(glb)
    except Exception:
        return None
    return None                                                                  


def _ms(a, b):
    """다중 집합 일치율(원본 기준)."""
    ca, cb = Counter(a), Counter(b)
    tot = sum(ca.values()); return None if tot == 0 else sum(min(v, cb[k]) for k, v in ca.items()) / tot


ID_KEYS = ('GlobalId', 'BIM:Instance:ElementId', 'ElementId', 'UniqueId', 'ifc:GlobalId')


def _owner(n):
    """속성의 주인: 요소 번호(GlobalId·ElementId 등)가 있으면 그것, 없으면 이름 — 이름만 바뀐 요소의 속성을 '사라짐'으로 세지 않게(2.9.3)"""
    for k in ID_KEYS:
        v = n['attrs'].get(k)
        if v not in (None, ''): return 'id:' + str(v)
    return norm(n['name'])


def _pset_kv(k, v):
    """BIM property in a form that survives USD naming rules: 'Rebar Cover - Top' = 'Rebar_Cover___Top', 30.1416 = 30.14160000001."""
    try: v = '%.6g' % float(v)
    except (TypeError, ValueError): v = str(v).strip()
    ps, _, key = k[5:].partition('.')
    return 'pset:' + '.'.join(re.sub(r'\W+|_+', '_', re.sub(r'\W+', '_', x)).strip('_').lower() for x in (ps, key)), v


def _attr_rows(nodes, pset_ok):
    out = []
    for n in nodes:
        o = _owner(n); seen = Counter()
        for k, v in n['attrs'].items():
            if _is_tool_meta(n, k, v): continue
            if k.startswith('pset:'):
                if not pset_ok: continue
                k, v = _pset_kv(k, v); seen[k] += 1
                if seen[k] > 1: k = f'{k}_{seen[k]}'   # 'Line No' and 'Line No.' in one set: numbered like the converter does
            out.append((o, k, v))
    return out


GENERIC_MESH = {'mesh', 'geom', 'geometry', 'shape', 'primitive', 'surface', 'body'}


def _mat_owner(n):
    """재질의 주인 부품: USD 변환은 재질을 부품 아래 'Mesh' 자식에 붙이므로 그때는 부모 이름(2.9.7-rd3)"""
    nm = norm(n['name']).lower()
    if nm in GENERIC_MESH and n['parent'] is not None: return norm(n['parent'])
                                                                                      
    if n['parent'] is not None and re.fullmatch(re.escape(n['parent']) + r'_[0-9A-Za-z]{6}', n['name'] or ''): return norm(n['parent'])
    return norm(n['name'])


                                                                                                
                                                                                
TOOL_META_ALWAYS = {'header', 'file_name', 'file_path'}
                                                                                          
                                                                                 
TOOL_META_TRIMESH = {'units', 'from_gltf_primitive', 'processed', 'shape', 'height', 'radius', 'extents', 'transform', 'sections'}
TOOL_META_USD_DOC = {'cd:userDocBrief', 'cd:userDoc'}
TOOL_META_IF_FILE = {'name', 'node'}                                                                
MESH_EXT = ('.stl', '.obj', '.ply', '.dae', '.glb', '.gltf', '.fbx', '.3ds', '.off')


def _is_tool_meta(n, k, v):
    if k in TOOL_META_ALWAYS: return True
    if k in TOOL_META_USD_DOC: return True
    if k in TOOL_META_TRIMESH and 'from_gltf_primitive' in (n.get('attrs') or {}): return True
    if k in TOOL_META_IF_FILE:
        sv = str(v).strip().lower()
        return sv.endswith(MESH_EXT) or norm(sv) == norm(n.get('name') or '')
    return False


                                                                          
                                                                     
ITEM_W = dict(names=3.0, hierarchy=3.0, attributes=2.0, uv=1.0, materials=1.0, instances=1.0)
FEW_N = 10


def compare(A, B):
    """A=원본, B=결과 구조 → 항목별 유지율(0~1, 원본에 없으면 None)과 원본·결과 수."""
    if A is None: return None
    if B is None: B = []
    root_a = {n['name'] for n in A if n['parent'] is None}
    root_b = {n['name'] for n in B if n['parent'] is None}
    root_renamed = None
    if len(root_a) == 1 and len(root_b) == 1 and root_a != root_b and len(A) > 1 and len(B) > 1:
        ra, rb = next(iter(root_a)), next(iter(root_b))   # 최상위 조립 이름만 바뀜 → 같은 것으로 본다(0.2.1)
        B = [dict(n, name=ra if n['name'] == rb else n['name'], parent=ra if n['parent'] == rb else n['parent']) for n in B]
        root_renamed = dict(orig=ra, result=rb)
                                                                                             
    nA = [norm(n['name']) for n in A if n['name'] and not _is_frag(n)]; nB = [norm(n['name']) for n in B if n['name'] and not _is_frag(n)]
    hA = [(norm(n['parent']), norm(n['name'])) for n in A if n['parent'] is not None and not _is_frag(n)]
    hB = [(norm(n['parent']), norm(n['name'])) for n in B if n['parent'] is not None and not _is_frag(n)]
                                                                                             
    pset_ok = any(n.get('bim') or any(k.startswith('pset:') for k in n['attrs']) for n in B)   # the result carries BIM data, so missing property sets count as lost
    aA, aB = _attr_rows(A, pset_ok), _attr_rows(B, True)
    idb = {n['attrs'].get('GlobalId') for n in B} - {None, ''}   # elements known by their IFC GlobalId that are not in the result at all
    gone_el = [n['name'] for n in A if n['attrs'].get('GlobalId') and n['attrs']['GlobalId'] not in idb and n['attrs'].get('type') != 'IfcSpace'] if len(idb) > 1 else []
    pset_absent = 0 if pset_ok else sum(k.startswith('pset:') for n in A for k in n['attrs'])   # not compared: the result format has none
    tool_meta = sum(_is_tool_meta(n, k, v) for n in A for k, v in n['attrs'].items())
    uA, uB = _uv_parts(A), _uv_parts(B)
    mA = [(_mat_owner(n), m) for n in A for m in n['materials']]; mB = [(_mat_owner(n), m) for n in B for m in n['materials']]
    iA = sum(n['instanced'] for n in A); iB = sum(n['instanced'] for n in B)
    items = dict(
        names=dict(keep=_ms(nA, nB), orig=len(nA), result=len(nB)),
        hierarchy=dict(keep=_ms(hA, hB), orig=len(hA), result=len(hB)),
        attributes=dict(keep=_ms(aA, aB), orig=len(aA), result=len(aB)),
        uv=dict(keep=sum(min(v, uB[k]) for k, v in uA.items()) / sum(uA.values()) if uA else None, orig=round(sum(uA.values())), result=round(sum(uB.values()))),
        materials=dict(keep=_ms(mA, mB), orig=len(mA), result=len(mB)),
        instances=dict(keep=None if iA == 0 else min(1.0, iB / iA), orig=iA, result=iB))
    used = [(ITEM_W[k] * min(1.0, v['orig'] / FEW_N), v['keep']) for k, v in items.items() if v['keep'] is not None]
    for k, v in items.items(): v['weight'] = None if v['keep'] is None else round(ITEM_W[k] * min(1.0, v['orig'] / FEW_N), 3)
    score = None if not used else 100 * sum(w * x for w, x in used) / sum(w for w, _ in used)
                                                                              
    gone = Counter(x for x in aA if x[1].startswith('pset:')) - Counter(aB)
    bval = {(o, k): v for o, k, v in aB if k.startswith('pset:')}; nm = {_owner(n): n['name'] for n in A}
    pset_diff = dict(n=sum(gone.values()), ex=[dict(el=nm.get(o, o), id=o, key=k[5:], orig=v, result=bval.get((o, k))) for (o, k, v) in sorted(gone)[:20]])
    return dict(score=score, items=items, tool_meta_excluded=tool_meta, pset_diff=pset_diff, pset_absent=pset_absent, elements_gone=gone_el[:200], elements_gone_n=len(gone_el), **({'root_renamed': root_renamed} if root_renamed else {}), method='가중 평균(이름·계층 3, 속성 2, UV·재질·인스턴스 1, 원본 10개 미만이면 개수 비율만큼 가볍게)', parts=[part_count(A), part_count(B)], parts_raw=[sum(n['mesh'] for n in A), sum(n['mesh'] for n in B)], nodes=[len(A), len(B)])


def _uv_parts(nodes):
    """UV per part name. A part split into pieces (one per material) is still one part: its pieces count together, by the share that has UVs."""
    c, fr, names = Counter(), {}, Counter(norm(n['name']) for n in nodes if n['name'])
    for n in nodes:
        if _is_frag(n):
            h = fr.setdefault(norm(n['parent']), [0, 0]); h[0] += bool(n['uv']); h[1] += 1
        elif n['uv']: c[norm(n['name'])] += 1
    for o, (u, t) in fr.items():
        if u: c[o] += max(1, names[o]) * u / t
    return c


def _is_frag(n):
    """조각 노드인가: 부모 이름 + '_' + 6글자(trimesh 펼침) 또는 일반 이름('Mesh'·'geom' 등)인 메시 자식."""
    return bool(n.get('mesh') and n['parent'] is not None and (_mat_owner(n) != norm(n['name'])))


def part_count(nodes):
    """원본 부품 기준 부품 수: 메시 노드의 주인(조각이면 부모) 종류 수."""
                                                                                                                       
    return len({'frag:' + n['parent'] if _is_frag(n) else norm(n['name']) + '#' + str(i) for i, n in enumerate(nodes) if n['mesh']}) if nodes else 0
