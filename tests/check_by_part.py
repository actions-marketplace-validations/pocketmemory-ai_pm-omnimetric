"""A bolt inside a hole must not hide a change of the hole (I-257).
Hole 23 -> 19 mm with a 20 mm bolt in it: the hole wall moved 2.0 mm, but the nearest surface of the whole model is the bolt (1.5 mm).
Usage: python tests/check_by_part.py   (exit 1 on failure)"""
import os, sys, tempfile
import trimesh
from omnimetric import core


def assembly(path, hole_r):
    s = trimesh.Scene()
    s.add_geometry(trimesh.creation.annulus(r_min=hole_r / 1000, r_max=0.04, height=0.02, sections=128), node_name='FLANGE', geom_name='FLANGE')
    s.add_geometry(trimesh.creation.cylinder(radius=0.010, height=0.06, sections=128), node_name='BOLT', geom_name='BOLT')
    s.export(path); return path


d = tempfile.mkdtemp(prefix='om_bypart_'); bad = 0
a, b = assembly(os.path.join(d, 'a.glb'), 11.5), assembly(os.path.join(d, 'b.glb'), 9.5)
for tol, want in ((1.8, '불합격'), (3.0, '합격')):
    r = core.evaluate(a, b, render=False, tol_mm=tol); bp, t = r['by_part'], r['tolerance']
    ok = abs(1000 * bp['max'] - 2.0) < 0.02 and bp['part'] == 'FLANGE' and bp['agree'] and t['verdict'] == want and abs(t['max_mm'] - 2.0) < 0.02
    print('ok  ' if ok else 'FAIL', f"tolerance {tol} mm: {'within' if t['verdict'] == '합격' else 'over'} (want {'within' if want == '합격' else 'over'}), max {t['max_mm']:.3f} mm, whole model {1000 * bp['whole']:.3f} mm, part {bp['part']}"); bad += not ok
r = core.evaluate(a, a, render=False, tol_mm=1.8); ok = r['by_part']['max'] == 0 and r['verdict'] == '합격'
print('ok  ' if ok else 'FAIL', 'same file: 0 mm'); bad += not ok
sys.exit(1 if bad else 0)
