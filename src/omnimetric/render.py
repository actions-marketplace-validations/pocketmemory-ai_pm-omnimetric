"""렌더 기반 시각 점수: 같은 카메라 14방향(평행 투영, 원본 bbox 기준)에서 원본·결과를 그려 비교.
형상: 회색 음영 SSIM + 실루엣 IoU. 텍스처: GLB 그대로(재질·색) 그려 색 SSIM + 평균 색차.
렌더가 한 장도 안 나오면 점수를 만들지 않고 '실패'로 돌려준다."""
import os, sys, subprocess
import numpy as np
from scipy.ndimage import gaussian_filter

pv = None                                                                                       
_GL = None


def _pv():
    global pv
    if pv is None:
        import pyvista as _p; _p.OFF_SCREEN = True; pv = _p
    return pv


def gl_ok():
    """이 PC에서 OpenGL 그리기가 되는지 — 별도 프로세스로 한 번만 확인(그래픽 없는 PC에선 그리다 프로세스가 죽으므로).
    OM_GL=1(된다)·0(안 된다)로 건너뛸 수 있음. 판정·점수는 이 값과 무관(그림만)."""
    global _GL
    if _GL is None:
        env = os.environ.get('OM_GL')
        if env in ('0', '1'): _GL = env == '1'
        else:
            code = ('import pyvista as pv; pv.OFF_SCREEN = True; p = pv.Plotter(off_screen=True, window_size=(32, 32)); '
                    'p.add_mesh(pv.Sphere()); p.screenshot(return_img=True); p.close()')
            try: _GL = subprocess.run([sys.executable, '-c', code], capture_output=True, timeout=120).returncode == 0
            except Exception: _GL = False
    return _GL
DIRS = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]] +
                [[x, y, z] for x in (1, -1) for y in (1, -1) for z in (1, -1)], float)
DIRS /= np.linalg.norm(DIRS, axis=1, keepdims=True)
BG = (255, 255, 255)


def ssim(a, b, sigma=1.5):
    a = a.astype(np.float64); b = b.astype(np.float64); C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ma, mb = gaussian_filter(a, sigma), gaussian_filter(b, sigma)
    va = gaussian_filter(a * a, sigma) - ma ** 2; vb = gaussian_filter(b * b, sigma) - mb ** 2; cab = gaussian_filter(a * b, sigma) - ma * mb
    return ((2 * ma * mb + C1) * (2 * cab + C2)) / ((ma ** 2 + mb ** 2 + C1) * (va + vb + C2))


def _cams(bounds):
    lo, hi = np.array(bounds[::2]), np.array(bounds[1::2]); c = (lo + hi) / 2; r = np.linalg.norm(hi - lo) / 2 or 1
    out = []
    for d in DIRS:
        up = (0, 0, 1) if abs(d[2]) < 0.9 else (0, 1, 0)
        out.append(([*(c + d * r * 3)], [*c], up, r))
    return out


def _shot(add, cam, size):
    pl = pv.Plotter(off_screen=True, window_size=(size, size)); pl.set_background(BG)
    add(pl)
    pos, foc, up, r = cam
    pl.camera_position = [pos, foc, up]; pl.camera.parallel_projection = True; pl.camera.parallel_scale = r * 1.05
    pl.camera.clipping_range = (r * 0.5, r * 6)
    img = pl.screenshot(return_img=True)
    try: dep = pl.get_image_depth(fill_value=np.nan)
    except Exception: dep = None
    pl.close()
    return img, dep


def _mask(img, dep):
    if dep is not None: return np.isfinite(dep)
    return np.any(img != np.array(BG, np.uint8), axis=2)


def _ray_img(scene, c, d, r, size, far=None):
    """CPU 광선(평행 투영)으로 그림: 실루엣 + 고정 조명 음영. GPU를 안 써서 늘 같은 결과.
    far: 카메라 거리 기준(확대 그림은 r만 작게, 카메라 자리는 전체 그림과 같게)."""
    up = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([0, 1.0, 0])
    x = np.cross(up, d); x /= np.linalg.norm(x); y = np.cross(d, x)
    g = (np.arange(size) + 0.5) / size * 2 - 1
    gx, gy = np.meshgrid(g * r * 1.05, -g * r * 1.05)
    O = c + d * (far or r) * 3 + gx[..., None] * x + gy[..., None] * y
    rays = np.concatenate([O, np.broadcast_to(-d, O.shape)], -1).reshape(-1, 6).astype(np.float32)
    import open3d as o3d
    h = scene.cast_rays(o3d.core.Tensor(rays))
    hit = np.isfinite(h['t_hit'].numpy()).reshape(size, size)
    n = h['primitive_normals'].numpy().reshape(size, size, 3)
    L1 = -d * 0.6 + y * 0.5 + x * 0.3; L1 /= np.linalg.norm(L1)
    shade = 0.25 + 0.75 * np.abs(n @ L1)                                  
    img = np.where(hit, shade * 255, 255.0)
    return np.round(img).astype(np.uint8), hit


def shape_visual(Vo, Fo, Vp, Fp, size=320):
    import open3d as o3d
    def scn(V, F):
        s = o3d.t.geometry.RaycastingScene(); s.add_triangles(o3d.core.Tensor(V.astype(np.float32)), o3d.core.Tensor(F.astype(np.uint32))); return s
    so, sp = scn(Vo, Fo), scn(Vp, Fp)
    lo, hi = Vo.min(0), Vo.max(0); c = (lo + hi) / 2; r = np.linalg.norm(hi - lo) / 2 or 1
    ss, ious, imgs, kept = [], [], [], []
    for k, d in enumerate(DIRS):
        io, mo = _ray_img(so, c, d, r, size); ip, mp = _ray_img(sp, c, d, r, size)
        if mo.sum() < 20: continue
        kept.append(k)
        u = mo | mp; ious.append(float((mo & mp).sum() / u.sum()))
        ss.append(float(ssim(io, ip)[u].mean())); imgs.append((np.repeat(io[..., None], 3, 2), np.repeat(ip[..., None], 3, 2)))
    if not ss: return None
    return dict(score=100 * (0.5 * np.mean(ss) + 0.5 * np.mean(ious)), ssim=float(np.mean(ss)), iou=float(np.mean(ious)),
                views=len(ss), worst_view=int(np.argmin(ss)), imgs=imgs, method='CPU 광선(평행 투영 14방향)',
                cam=dict(c=c, r=r, size=size, dirs=kept))                                             


def _basis(d):
    up = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([0, 1.0, 0])
    x = np.cross(up, d); x /= np.linalg.norm(x); return x, np.cross(d, x)


def project(cam, i, P):
    """shape_visual 그림 i(=imgs 순서)에서 점 P가 찍히는 픽셀(열, 행) — _ray_img 와 같은 평행 투영."""
    d = DIRS[cam['dirs'][i]]; x, y = _basis(d); R = cam['r'] * 1.05; q = np.asarray(P, float) - cam['c']; n = cam['size']
    return ((q @ x / R + 1) / 2 * n - 0.5, (1 - q @ y / R) / 2 * n - 0.5)


def crop_scenes(Vo, Fo, Vp, Fp):
    import open3d as o3d
    def scn(V, F):
        s = o3d.t.geometry.RaycastingScene(); s.add_triangles(o3d.core.Tensor(V.astype(np.float32)), o3d.core.Tensor(F.astype(np.uint32))); return s
    return scn(Vo, Fo), scn(Vp, Fp)


def crop_pair(sc, cam, i, P, h, size=320, cut=None):
    """그림 i와 같은 방향에서 점 P 둘레(반폭 h)만 크게 다시 그림(원본, 결과). 카메라 자리·조명은 전체 그림과 같음. sc = crop_scenes()."""
    d = DIRS[cam['dirs'][i]]; x, y = _basis(d); q = np.asarray(P, float) - cam['c']
    c2 = np.asarray(P, float) if cut else cam['c'] + (q @ x) * x + (q @ y) * y   # cut: start this far in front of P, leaving out walls between the camera and P
    io, _ = _ray_img(sc[0], c2, d, h / 1.05, size, far=cut / 3 if cut else cam['r']); ip, _ = _ray_img(sc[1], c2, d, h / 1.05, size, far=cut / 3 if cut else cam['r'])
    return np.repeat(io[..., None], 3, 2), np.repeat(ip[..., None], 3, 2)


def cut_pair(sc, cam, i, P, cut):
    """The whole model from view i, cut open this far in front of P (original, result)."""
    d = DIRS[cam['dirs'][i]]; c2 = cam['c'] + ((np.asarray(P, float) - cam['c']) @ d) * d
    io, _ = _ray_img(sc[0], c2, d, cam['r'], cam['size'], far=cut / 3); ip, _ = _ray_img(sc[1], c2, d, cam['r'], cam['size'], far=cut / 3)
    return np.repeat(io[..., None], 3, 2), np.repeat(ip[..., None], 3, 2)


def shape_visual_gpu(Vo, Fo, Vp, Fp, size=320):
    _pv()
    po = pv.PolyData(Vo, np.c_[np.full(len(Fo), 3), Fo].ravel()); pp = pv.PolyData(Vp, np.c_[np.full(len(Fp), 3), Fp].ravel())
    cams = _cams(po.bounds); ss, ious, imgs = [], [], []
    for cam in cams:
        io, do = _shot(lambda pl: pl.add_mesh(po, color='#b8bec8', smooth_shading=False), cam, size)
        ip, dp = _shot(lambda pl: pl.add_mesh(pp, color='#b8bec8', smooth_shading=False), cam, size)
        mo, mp = _mask(io, do), _mask(ip, dp)
        if mo.sum() < 20: continue                                                     
        u = (mo | mp); ious.append(round(float((mo & mp).sum() / u.sum()), 4))
        go, gp = io.mean(2), ip.mean(2); s = ssim(go, gp)
        ss.append(round(float(s[u].mean()), 4)); imgs.append((io, ip))
    if not ss: return None
    return dict(score=round(100 * (0.5 * np.mean(ss) + 0.5 * np.mean(ious)), 2), ssim=float(np.mean(ss)), iou=float(np.mean(ious)),
                views=len(ss), worst_view=int(np.argmin(ss)), imgs=imgs)


def _unlit(pl, path):
    """색·텍스처만 비교하도록 조명 끄고 그림(음영 차이는 형상 시각 점수 몫)."""
    pl.import_gltf(path)
    for a in pl.renderer.GetActors():
        p = a.GetProperty(); p.LightingOff(); p.SetInterpolationToFlat()


def texture_visual(path_o, path_p, bounds, size=320):
    if not gl_ok(): return None
    _pv()
    cams = _cams(bounds); ss, de, imgs = [], [], []
    for cam in cams:
        try:
            io, do = _shot(lambda pl: _unlit(pl, path_o), cam, size)
            ip, dp = _shot(lambda pl: _unlit(pl, path_p), cam, size)
        except Exception:
            continue
        mo = _mask(io, do)
        if mo.sum() < 20: continue
        s = np.mean([ssim(io[..., c], ip[..., c])[mo].mean() for c in range(3)])
        ss.append(float(s)); de.append(float(np.abs(io[mo].astype(float) - ip[mo].astype(float)).mean() / 255)); imgs.append((io, ip))
    if not ss: return None
    return dict(score=100 * (0.7 * np.mean(ss) + 0.3 * (1 - np.mean(de))), ssim=float(np.mean(ss)), color_diff=float(np.mean(de)),
                views=len(ss), imgs=imgs)
