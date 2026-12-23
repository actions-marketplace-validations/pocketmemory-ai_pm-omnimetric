"""Every finding code the engine can write has a plain-word meaning, and every meaning belongs to a real code.
Usage: python tests/check_codes.py"""
import os, re, sys
src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src', 'omnimetric')
sys.path.insert(0, os.path.dirname(src))
from omnimetric.codes import MEANING, _FIX
t = open(os.path.join(src, 'core.py'), encoding='utf-8').read()
used = set(re.findall(r"code='([A-Z][A-Z_0-9]+)'", t)) - {'LOW_'}
used |= {'PART_MERGE', 'MIRROR', 'ROTATED'}   # written through a variable in core.py
names = re.search(r"names = dict\((chamfer=.*?)\)\n", t, re.S).group(1)
used |= {'LOW_' + k.upper() for k in re.findall(r"(\w+)='", names)}
no_meaning, not_used = sorted(used - set(MEANING)), sorted((set(MEANING) | set(_FIX)) - used)
print(f"{len(used)} codes; without meaning: {no_meaning or 'none'}; meaning without code: {not_used or 'none'}")
sys.exit(1 if no_meaning or not_used else 0)
