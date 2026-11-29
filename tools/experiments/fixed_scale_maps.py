"""Read a large roof from a picture cut at the scale homes are read at.

Every roof is framed whole in 384 px, so a large building is read from a
coarser picture than any the reader trained on (training pictures: 99% under
0.132 m/px; larger buildings: median 0.143, a quarter beyond 0.3). This cuts
the same ground square again from the source photo (0.1 m) and the LiDAR on
a finer grid, SOLAR_FIX_TARGET metres a pixel, and runs the reader on the
whole of it at that size: the building stays whole and centred, unlike a
window (tools/experiments/windowed_maps.py). The maps are shrunk back to the
384 px picture, so scoring and every later step run unchanged.

The LiDAR channels are moved as the stored picture's were (`lidar_slide_px`)
plus the slide the 384 px reading found (`slide` in the base maps), both
scaled to the finer grid.

    fixed_scale_maps.py <model pattern {}> <base maps dir> <out dir> [id ...]

SOLAR_FIX_TARGET (0.08), SOLAR_FIX_MAX (3: largest enlargement),
SOLAR_FIX_MIN (1.25: below it the base maps are copied), SOLAR_FIX_CHECK=1
(rebuild at the picture's own scale and report the difference from the
stored picture, reading nothing).
"""
import sys, os, json, glob, numpy as np
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
import src.line_reader as LR
from align_lidar_channels import moved

pattern, base, out = sys.argv[1:4]; ids = sys.argv[4:]
SET = os.environ.get('SOLAR_LINES_SET', 'data/line_set/typed_set9')
TARGET = float(os.environ.get('SOLAR_FIX_TARGET', '0.08'))
MAX = float(os.environ.get('SOLAR_FIX_MAX', '3'))
MIN = float(os.environ.get('SOLAR_FIX_MIN', '1.25'))
CHECK = os.environ.get('SOLAR_FIX_CHECK') == '1'
_SRC = {}


def source(region):
    if region not in _SRC:
        import src.point_roof as PR, src.register_imagery as RI
        from src.region_build import area_paths
        _SRC[region] = (RI._Tiles(area_paths(region)['dir'] / 'display_tiles'), PR.pc())
    return _SRC[region]


def picture(b, n, shift, tiles, pc):
    """The channels of tools/export_roof_lines.py `sample` for ground square
    `b`, on an n x n grid."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter
    from scipy.spatial import cKDTree
    mpp = (b[2] - b[0]) / n
    m = max(int(round((b[2] - b[0]) / 0.1)), 8)
    arr = np.moveaxis(np.asarray(tiles.window(b, m, m)), 0, -1)
    rgb = np.asarray(Image.fromarray(arr).resize((n, n), Image.BILINEAR)).astype(np.float32) / 255.0
    sx, sy = shift
    pts = pc.points_in_bbox(b[0] - sx, b[1] - sy, b[2] - sx, b[3] - sy, building_only=True)
    z = np.full((n, n), np.nan, np.float32)
    if pts is not None and len(pts) >= 50:
        gx, gy = np.meshgrid(np.linspace(b[0] + mpp / 2, b[2] - mpp / 2, n), np.linspace(b[3] - mpp / 2, b[1] + mpp / 2, n))
        dist, idx = cKDTree(pts[:, :2] + [sx, sy]).query(np.c_[gx.ravel(), gy.ravel()], k=1)
        z = pts[idx, 2].reshape(n, n).astype(np.float32); z[dist.reshape(n, n) > 2.5] = np.nan
    zb = np.nanpercentile(z, 5) if np.isfinite(z).any() else 0.0
    zf = gaussian_filter(np.nan_to_num(z - zb, nan=0.0), max(2.0, 1.2 / mpp))
    dzy, dzx = np.gradient(zf, mpp)
    slope = np.degrees(np.arctan(np.hypot(dzx, dzy))); mag = np.hypot(dzx, dzy) + 1e-9
    ch = np.dstack([rgb, np.clip(zf / 10.0, 0, 1), np.clip(slope / 45.0, 0, 1), (-dzx / mag + 1) / 2, (dzy / mag + 1) / 2]
                   + (LR.sharp_channels(z, zb, mpp) if LR.SHARP else []))
    return (ch * 255).astype(np.uint8)


def maps(img):
    """LR.maps at the picture's own size (a multiple of the 14 px patch)."""
    import torch, torch.nn.functional as F
    from train_roof_lines import SIZE as RUN
    run = int(round(img.shape[0] * RUN / 384 / 14)) * 14
    x0 = img.astype(np.float32) / 255; acc = 0
    for k in range(8):
        x = torch.from_numpy(np.ascontiguousarray(LR._turned(x0, k))).permute(2, 0, 1)[None]
        with torch.no_grad():
            p = torch.sigmoid(LR.net()(F.interpolate(x, size=(run, run), mode='bilinear', align_corners=False)))
            p = F.interpolate(p, size=(384, 384), mode='area')[0].numpy()
        p = np.rot90(p, -(k % 4), axes=(1, 2))
        acc = acc + (p[:, :, ::-1] if k >= 4 else p)
    return np.ascontiguousarray(acc / 8)


folds = json.load(open(os.environ.get('SOLAR_LINES_FOLDS', 'data/line_set/folds.json')))
os.makedirs(out, exist_ok=True)
todo = ids or [os.path.basename(f)[:-4] for f in sorted(glob.glob(f'{base}/*.npz'))]
for fold in range(5):
    mine = [b for b in todo if folds.get(b) == fold]
    if not mine: continue
    if not CHECK:
        LR._NET.clear(); LR.MODEL = pattern.format(fold); LR.net()
        import torch; torch.set_num_threads(8)
    for bid in mine:
        d = np.load(f'{SET}/hand/{bid}.npz'); b0 = np.load(f'{base}/{bid}.npz'); meta = [float(v) for v in d['meta']]
        mpp, b, shift = meta[0], meta[1:5], meta[5:7]; s = min(MAX, mpp / TARGET)
        if s < MIN and not CHECK:
            np.savez_compressed(f'{out}/{bid}.npz', maps=b0['maps'], slide=b0['slide'], fold=fold); continue
        try:
            tiles, pc = source(str(d['region']))
            n = 384 if CHECK else int(round(384 * s))
            img = picture(b, n, shift, tiles, pc)
        except Exception as exc:
            print(bid, 'no source on this machine:', repr(exc)[:80], flush=True); continue
        pre = d['lidar_slide_px'] if 'lidar_slide_px' in d else np.zeros(2)      # the stored picture's own LiDAR move
        dx, dy = [int(round(float(v) * n / 384)) for v in (pre + (0 if CHECK else b0['slide']))]
        if dx or dy: img = moved(img, dx, dy)
        if CHECK:
            diff = np.abs(img.astype(int) - d['image'][..., :img.shape[-1]].astype(int)).mean((0, 1))
            print(bid, 'mean difference by channel', np.round(diff, 1), flush=True); continue
        p = maps(img)
        np.savez_compressed(f'{out}/{bid}.npz', maps=(p * 255).astype(np.uint8), slide=b0['slide'], fold=fold)
        print(bid, f'{mpp:.3f} m/px read at {mpp * 384 / n:.3f}, {n} px', flush=True)
