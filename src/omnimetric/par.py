"""행마다 같은 식을 그대로 계산하므로 답은 한 번에 계산한 것과 한 자리까지 같음(묶음 크기·스레드 수와 무관).
묶음으로 나누면 한 번에 만드는 임시 배열이 작아져 메모리도 덜 씀.
스레드 수: 환경 변수 OM2_THREADS(기본 = CPU 수, 최대 8). 1이면 예전처럼 한 줄로 차례대로."""
import os
from concurrent.futures import ThreadPoolExecutor

try:
    NT = max(1, int(os.environ.get('OM2_THREADS', '0')) or min(8, os.cpu_count() or 1))
except ValueError:
    NT = min(8, os.cpu_count() or 1)
_POOL = None


def rows(fn, n, size=65536):
    """fn(s, e)를 행 구간 [s, e)마다 실행해 순서대로 돌려줌. fn 안에서는 rows를 다시 부르지 말 것(같은 스레드 묶음을 기다리며 멈출 수 있음)."""
    global _POOL
    rs = [(s, min(n, s + size)) for s in range(0, n, size)]
    if len(rs) <= 1 or NT == 1: return [fn(s, e) for s, e in rs]
    if _POOL is None: _POOL = ThreadPoolExecutor(NT, thread_name_prefix='om2par')
    return list(_POOL.map(lambda r: fn(*r), rs))


def topk(x, k):
    """순서는 묶음 안에서 큰 값부터(같은 값끼리 순서는 다를 수 있음 — 부르는 곳은 순서를 쓰지 않음).
    경계(k번째 값)에 같은 값이 걸쳐 있거나 NaN이 끼면 예전 방식(전체 정렬)으로 계산해 묶음이 절대 달라지지 않게 함."""
    import numpy as np
    n = len(x)
    if k <= 0 or k >= n: return np.argsort(-x)[:k]
    nx = -x
    v = nx[np.argpartition(nx, k - 1)[:k]].max()
    strict = np.flatnonzero(nx < v); eq = np.flatnonzero(nx == v)
    if len(strict) + len(eq) != k: return np.argsort(nx)[:k]
    sel = np.concatenate([strict, eq])
    return sel[np.argsort(nx[sel])]


def urows(M):
    """np.unique(axis=0)은 행을 묶음 자료형으로 바꿔 정렬해 수백만 행에서 느림. 돌려줌: (서로 다른 행(사전순), 묶음마다 처음 나온 행 번호, 행마다 묶음 번호).
    실수 행렬도 같은 묶음(-0.0과 0.0은 같은 값으로 봄 — np.unique와 같음). NaN이 있으면 쓰지 말 것(부르는 곳에서 확인)."""
    import numpy as np
    n = len(M)
    if n == 0: return M[:0], np.zeros(0, np.int64), np.zeros(0, np.int64)
    o = np.lexsort(M.T[::-1])                                                                                            
    Ms = M[o]; new = np.r_[True, (Ms[1:] != Ms[:-1]).any(1)]
    inv = np.empty(n, np.int64); inv[o] = np.cumsum(new) - 1
    return Ms[new], o[new], inv


class Bg:
    """스레드는 아무것도 기다리지 않고 끝나므로 엔진이 중간에 멈춰도 남지 않음."""
    def __init__(self, jobs):
        import threading
        self.box = {}
        def run():
            for name, fn in jobs:
                try: self.box[name] = (True, fn())
                except Exception as e: self.box[name] = (False, e)
        self.th = threading.Thread(target=run, name='om-bg', daemon=True); self.th.start()

    def get(self, name):
        self.th.join(); ok, v = self.box.pop(name)
        if not ok: raise v
        return v


class BgEach:
    """같은 함수·같은 입력 → 같은 값(계산은 시작 전에 정해진 입력만 읽음)."""
    def __init__(self, jobs): self.b = {name: Bg([(name, fn)]) for name, fn in jobs}

    def get(self, name): return self.b[name].get(name)
