"""PM 숫자 장부 읽기(2.9.7-rd5, 0단계 2026-11-13). 밀도·URDF 문턱·MuJoCo 설정·임시 폴더를 한 파일에서 읽는다."""
import os, json

_HERE = os.path.dirname(os.path.abspath(__file__))
_CANDS = [os.environ.get('PM_CONSTANTS'), os.path.join(_HERE, 'pm_constants.json')]
PATH = next((p for p in _CANDS if p and os.path.exists(p)), None)
if PATH is None: raise FileNotFoundError('pm_constants.json 없음 — PM_CONSTANTS 환경 변수 또는 omnimetric/pm_constants.json')
C = json.load(open(PATH, encoding='utf-8'))

DENSITY = C['mass']['default_density_kg_m3']
MAX_COLL_TRIS = C['urdf']['max_collision_tris']
import tempfile
TMP = C['paths']['tmp'] or tempfile.gettempdir()


def mujoco_compiler(discardvisual=None):
    """URDF에 넣을 <mujoco><compiler .../></mujoco> 한 줄(속성 순서 고정)."""
    c = C['mujoco']['compiler']; dv = C['mujoco']['discardvisual_default'] if discardvisual is None else discardvisual
    return (f'<mujoco><compiler meshdir="{c["meshdir"]}" discardvisual="{dv}" balanceinertia="{c["balanceinertia"]}" '
            f'fusestatic="{c["fusestatic"]}" inertiafromgeom="{c["inertiafromgeom"]}"/></mujoco>')
