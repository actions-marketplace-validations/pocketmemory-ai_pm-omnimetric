"""UVs of a part that was split per material must count as one part, and a real UV loss must still be found."""
import sys
from omnimetric.structure import compare


def node(name, parent=None, mesh=True, uv=True):
    return dict(name=name, parent=parent, mesh=mesh, uv=uv, attrs={}, materials=[], instanced=False)


names = [f'Part{i}' for i in range(12)]
orig = [node(n) for n in names]
split = [x for n in names for x in (node(n, mesh=False, uv=False), node(f'{n}_3aec72', n), node(f'{n}_84fdcd', n))]
one_piece = [dict(x) for x in split]; one_piece[1]['uv'] = False
cases = [('same', orig, orig, 1.0), ('split per material', orig, split, 1.0), ('split, all UVs lost', orig, [dict(x, uv=False) for x in split], 0.0),
         ('split, one piece lost its UVs', orig, one_piece, 11.5 / 12), ('one part lost its UVs', orig, [node(names[0], uv=False)] + orig[1:], 11 / 12),
         ('merged back', split, orig, 1.0)]
bad = 0
for label, a, b, want in cases:
    got = compare(a, b)['items']['uv']['keep']; ok = abs(got - want) < 1e-9; bad += not ok
    print('ok  ' if ok else 'FAIL', f'{label}: {got:.3f} (want {want:.3f})')
sys.exit(bool(bad))
