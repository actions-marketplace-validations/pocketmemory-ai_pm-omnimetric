"""Show the pieces of one part as one part (display only; report.json and its ID are not changed).

STEP and some other exports split one solid into several meshes named <part>_<n> (screw_4_6, screw_4_8, ...).
When two or more such pieces with the same base name and the same kind sit at one place, they are shown as
one part: "screw_4 (3 pieces)". Parts that only share a name pattern but sit apart (screw_1 ... screw_4) stay separate.
"""
import math
import re

_TAIL = re.compile(r"^(.+)_\d+$")


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def group(parts):
    """parts: collapsed_parts values (dicts with part, kind, part_size, center). Returns a new list in which
    the pieces of one part are merged into the largest piece, with 'part' = base name and '_pieces' = piece names."""
    parts = [dict(c) for c in parts if c.get("part")]
    cand = {}
    for i, c in enumerate(parts):
        m = _TAIL.match(str(c["part"]))
        if m and c.get("center"):
            cand.setdefault((m.group(1), c.get("kind")), []).append(i)
    drop, out_extra = set(), {}
    for (base, kind), idx in cand.items():
        if len(idx) < 2:
            continue
        big = max(idx, key=lambda i: parts[i].get("part_size") or 0)
        reach = max(parts[i].get("part_size") or 0 for i in idx)
        near = [i for i in idx if _dist(parts[i]["center"], parts[big]["center"]) <= reach]
        if len(near) < 2:
            continue
        rep = dict(parts[big], part=base, _pieces=sorted(str(parts[i]["part"]) for i in near))
        out_extra[big] = rep
        drop.update(near)
    out = []
    for i, c in enumerate(parts):
        if i in out_extra:
            out.append(out_extra[i])
        elif i not in drop:
            out.append(c)
    return out


def label(c):
    """'screw_4 (3 pieces)' for a merged part, else the part name."""
    n = len(c.get("_pieces") or [])
    return f"{c['part']} ({n} pieces)" if n > 1 else str(c["part"])
