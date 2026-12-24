"""IFC original against a USD result that carries BIM data: openings are not parts, property values are really
compared (Korean names too), and an element that is gone is named. Needs ifcopenshell and usd-core.
Usage: python tests/check_bim.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
import ifcopenshell, ifcopenshell.guid
from pxr import Sdf, Usd, UsdGeom
from omnimetric import structure as S

PSETS = {'Pset_WallCommon': {'FireRating': '2HR', 'Rebar Cover - Top': 30.1416}, '벽체_정보': {'내화등급': '2시간', '시공업체': 'A'}}


def make_ifc(path):
    f = ifcopenshell.file(schema='IFC4')
    ctx = f.createIfcGeometricRepresentationContext(None, 'Model', 3, 1e-5, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0., 0., 0.))))
    rep = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(ctx, 'Body', 'Brep', [f.createIfcCartesianPoint((0., 0., 0.))])])
    new = ifcopenshell.guid.new
    walls = [f.createIfcWall(new(), None, n, None, None, None, rep) for n in ('Wall A', 'Wall B', '벽 C')]
    f.createIfcRelVoidsElement(new(), None, None, None, walls[0], f.createIfcOpeningElement(new(), None, 'Opening 1', None, None, None, rep))
    for w in walls:
        for ps, kv in PSETS.items():
            props = [f.createIfcPropertySingleValue(k, None, f.createIfcReal(v) if isinstance(v, float) else f.createIfcLabel(v)) for k, v in kv.items()]
            f.createIfcRelDefinesByProperties(new(), None, None, None, [w], f.createIfcPropertySet(new(), None, ps, None, props))
    f.write(path)
    return walls


def make_usd(path, walls, psets=True, change=False):
    st = Usd.Stage.CreateNew(path)
    root = UsdGeom.Xform.Define(st, '/Model')
    for i, w in enumerate(walls):
        p = UsdGeom.Mesh.Define(st, f'/Model/Wall_{i}').GetPrim()
        p.SetDisplayName(w.Name)
        put = lambda k, v: p.CreateAttribute(k, Sdf.ValueTypeNames.String, custom=True).Set(str(v))
        put('ifc:globalId', w.GlobalId); put('ifc:ifcClass', w.is_a())
        for ps, kv in (PSETS if psets else {}).items():
            for k, v in kv.items(): put('ifc:psets:' + ps + ':' + k.replace(' ', '_').replace('-', '_'), 'X' if change and i == 0 and k == '내화등급' else v)
    st.SetDefaultPrim(root.GetPrim()); st.Save()


d = tempfile.mkdtemp(); ifc = os.path.join(d, 'a.ifc'); W = make_ifc(ifc); A = S.extract(ifc); bad = 0
def case(name, want, **kw):
    global bad
    walls = kw.pop('walls', W); u = os.path.join(d, name + '.usda'); make_usd(u, walls, **kw); r = S.compare(A, S.extract(u))
    got = (r['items']['names']['orig'], round(r['items']['attributes']['keep'], 3), r['pset_diff']['n'], r['elements_gone'])
    ok = got == want; bad += not ok
    print('ok  ' if ok else 'FAIL', name, ascii(got), '' if ok else 'expected ' + ascii(want))

n = 3 * (2 + 4)   # per wall: GlobalId, type and four property values
case('same', (3, 1.0, 0, []))
case('one_value_changed', (3, round((n - 1) / n, 3), 1, []), change=True)
case('all_properties_gone', (3, round(6 / n, 3), 12, []), psets=False)
case('one_wall_gone', (3, round(12 / n, 3), 4, ['벽 C']), walls=W[:2])
sys.exit(1 if bad else 0)
