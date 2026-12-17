"""STEP·IGES → GLB (OpenCASCADE, 부품 이름·계층 유지). 사용: python step2glb.py in.step out.glb <선 편차 비율> <각 편차(도)>
선 편차 비율 = 모델 대각선 대비(예: 0.001 = 0.1%). 무료 도구가 흔히 쓰는 '기본값 한 번 변환'과 아주 촘촘한 기준본을 만들 때 씀."""
import sys, math
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.IGESCAFControl import IGESCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString, TCollection_AsciiString
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.collections import Sequence_TDF_Label as TDF_LabelSequence, IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString as TColStd_IndexedDataMapOfStringString
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.RWGltf import RWGltf_CafWriter
from OCP.Message import Message_ProgressRange
from OCP.RWMesh import RWMesh_CoordinateSystem

src, out, rel, ang = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
props_out = sys.argv[5] if len(sys.argv) > 5 else None                                           
props_only = len(sys.argv) > 6 and sys.argv[6] == '--props-only'
doc = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
r = IGESCAFControl_Reader() if src.lower().endswith(('.igs', '.iges')) else STEPCAFControl_Reader(); r.SetNameMode(True); r.SetColorMode(True)
assert r.ReadFile(src) == 1, 'CAD 읽기 실패'
r.Transfer(doc)
st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()); labs = TDF_LabelSequence(); st.GetFreeShapes(labs)
box = Bnd_Box()
for i in range(1, labs.Length() + 1): BRepBndLib.Add_s(st.GetShape_s(labs.Value(i)), box)
p0, p1 = box.CornerMin(), box.CornerMax(); diag = p0.Distance(p1)
if props_out:
                                                                                                
                                                                                      
    import json
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.TopoDS import TopoDS_Compound
    from OCP.BRep import BRep_Builder
    comp = TopoDS_Compound(); bb = BRep_Builder(); bb.MakeCompound(comp)
    for i in range(1, labs.Length() + 1): bb.Add(comp, st.GetShape_s(labs.Value(i)))
    gv, gs = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(comp, gv); BRepGProp.SurfaceProperties_s(comp, gs)
    c = gv.CentreOfMass() if gv.Mass() > 0 else gs.CentreOfMass()
    json.dump(dict(volume_mm3=gv.Mass(), area_mm2=gs.Mass(), com_mm=[c.X(), c.Y(), c.Z()],
                   volume_m3=gv.Mass() * 1e-9, area_m2=gs.Mass() * 1e-6, com_m_yup=[c.X() * 1e-3, c.Z() * 1e-3, -c.Y() * 1e-3]), open(props_out, 'w'))
    if props_only: print('props', props_out); sys.exit(0)
for i in range(1, labs.Length() + 1):
    BRepMesh_IncrementalMesh(st.GetShape_s(labs.Value(i)), diag * rel, False, math.radians(ang), True)
w = RWGltf_CafWriter(TCollection_AsciiString(out), True)
w.SetMergeFaces(True)  # 0.2.1: 부품마다 메시 하나(면 조각으로 나뉘면 부품별 질량이 '열린 부품'으로 빠짐)
cs = RWMesh_CoordinateSystem.RWMesh_CoordinateSystem_Zup
w.ChangeCoordinateSystemConverter().SetInputCoordinateSystem(cs)
w.ChangeCoordinateSystemConverter().SetInputLengthUnit(0.001)                      
w.Perform(doc, TColStd_IndexedDataMapOfStringString(), Message_ProgressRange())
print('ok', out, f'diag={diag:.1f}', 'defl', diag * rel)
