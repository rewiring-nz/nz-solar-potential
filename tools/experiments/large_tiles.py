"""Training pictures for the reader from paid readings of large buildings.

The reader's training readings hold almost no large building (2 of 716 are
pictured coarser than 0.15 m/px), so it reads them worst. This turns the
readings of tools/experiments/large_crops.py (and `vision_roof.py prep`
crops of the pilot, traced on the photo mosaic) into samples in the form
the reader trains on: the picture of tools/export_roof_lines.py `sample`,
the typed targets of tools/line_targets.py for a paid reading, and the
LiDAR channels slid onto the label (tools/align_lidar_channels.py).

A reading rated under vision_roof.MIN_CONFIDENCE is not used. A held-back
roof or a hand-drawn one is refused. The readings are not written to
data/vision_faces, which the build reads.

    large_tiles.py <out set dir> <work dir> [<work dir> ...]
        writes <out set dir>/vision/<id>.npz
"""
import json, sys
from pathlib import Path
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, gaussian_filter
from scipy.spatial import cKDTree
from shapely.affinity import translate
from shapely.geometry import Polygon
from shapely.ops import unary_union
import src.vision_roof as VR, src.point_roof as PR, src.register_imagery as RI, src.line_reader as LR
from src.region_build import area_paths
import line_targets as LT, align_lidar_channels as AL

SIZE, FILL_PX, BOUNDARY_PX, CORE_ERODE_PX, EAVE_ERASE_PX = 384, 304, 3, 5, 6   # tools/export_roof_lines.py


def sample(faces, tiles, pc, shift):
    """tools/export_roof_lines.py `sample`: faces in the map photo's frame, the LiDAR read `shift` back."""
    roof = unary_union([f.buffer(0.02) for f in faces]).buffer(-0.02)
    if roof.is_empty: return None
    minx, miny, maxx, maxy = roof.bounds; span = max(maxx - minx, maxy - miny)
    if span < 4: return None
    mpp = span / FILL_PX; half = SIZE / 2 * mpp; cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    b = (cx - half, cy - half, cx + half, cy + half)
    n = max(int(round((b[2] - b[0]) / 0.1)), 8)
    arr = np.moveaxis(np.asarray(tiles.window(b, n, n)), 0, -1)
    rgb = np.asarray(Image.fromarray(arr).resize((SIZE, SIZE), Image.BILINEAR)).astype(np.float32) / 255.0
    sx, sy = shift
    pts = pc.points_in_bbox(b[0] - sx, b[1] - sy, b[2] - sx, b[3] - sy, building_only=True)
    z = np.full((SIZE, SIZE), np.nan, np.float32)
    if pts is not None and len(pts) >= 50:
        gx, gy = np.meshgrid(np.linspace(b[0] + mpp / 2, b[2] - mpp / 2, SIZE), np.linspace(b[3] - mpp / 2, b[1] + mpp / 2, SIZE))
        dist, idx = cKDTree(pts[:, :2] + [sx, sy]).query(np.c_[gx.ravel(), gy.ravel()], k=1)
        z = pts[idx, 2].reshape(SIZE, SIZE).astype(np.float32); z[dist.reshape(SIZE, SIZE) > 2.5] = np.nan
    base = np.nanpercentile(z, 5) if np.isfinite(z).any() else 0.0
    zf = gaussian_filter(np.nan_to_num(z - base, nan=0.0), max(2.0, 1.2 / mpp))
    dzy, dzx = np.gradient(zf, mpp); slope = np.degrees(np.arctan(np.hypot(dzx, dzy))); mag = np.hypot(dzx, dzy) + 1e-9
    chans = np.dstack([rgb, np.clip(zf / 10.0, 0, 1), np.clip(slope / 45.0, 0, 1), (-dzx / mag + 1) / 2, (dzy / mag + 1) / 2]
                      + (LR.sharp_channels(z, base, mpp) if LR.SHARP else []))
    px = lambda x, y: ((x - b[0]) / (b[2] - b[0]) * SIZE, (1 - (y - b[1]) / (b[3] - b[1])) * SIZE)
    wim = Image.new('L', (SIZE, SIZE), 0); wd = ImageDraw.Draw(wim); bim = Image.new('L', (SIZE, SIZE), 0); bd = ImageDraw.Draw(bim)
    for f in faces:
        for g in getattr(f, 'geoms', [f]):
            ring = [px(x, y) for x, y in g.exterior.coords]
            wd.polygon(ring, fill=255); bd.line(ring + [ring[0]], fill=255, width=BOUNDARY_PX)
    for g in getattr(roof, 'geoms', [roof]):
        fr = [px(x, y) for x, y in g.exterior.coords]; bd.line(fr + [fr[0]], fill=0, width=BOUNDARY_PX + EAVE_ERASE_PX)
    weight = np.array(wim) > 0
    if weight.sum() < 900: return None
    boundary = np.array(bim) > 0
    core = binary_erosion(weight & ~boundary, np.ones((3, 3), bool), iterations=CORE_ERODE_PX)
    return (chans * 255).astype(np.uint8), np.dstack([boundary, core]), weight, mpp, b


out = Path(sys.argv[1]) / 'vision'; out.mkdir(parents=True, exist_ok=True)
hold = {int(h['id'] if isinstance(h, dict) else h) for h in json.load(open('data/roof_set.json'))['holdout']}
drawn = json.load(open('data/roof_labels.json'))['buildings']
pc = PR.pc(); src = {}
used = unsure = empty = 0; mpps = []
for work in sys.argv[2:]:
    work = Path(work)
    for k in json.loads((work / 'key.json').read_text()):
        f = work / 'out' / f"{k['key']}.json"
        if not f.exists(): continue
        bid = int(k['id']); assert bid not in hold and str(bid) not in drawn, bid
        reading = json.loads(f.read_text())
        if float(reading.get('confidence') or 0) < VR.MIN_CONFIDENCE:
            unsure += 1; continue
        doc = VR.to_doc(reading, k['bounds'], k['m_per_px'], register=False)
        if doc is None:
            empty += 1; continue
        region = k.get('region', 'pilot')
        if region not in src:
            d = area_paths(region)['dir']; src[region] = (RI._Tiles(d / 'display_tiles'), RI.drawing_shifts(d))
        tiles, sh = src[region]
        s = tuple((sh.get(str(bid)) or [0.0, 0.0])[:2])
        faces = [Polygon(r).buffer(0) for r in doc['faces'] if len(r) >= 3]
        if k.get('frame') != 'map photo':              # traced on the mosaic: the map's photo is the drawing shift away
            faces = [translate(g, *s) for g in faces]
        r = sample(faces, tiles, pc, s)
        if r is None:
            empty += 1; continue
        img, tgt, w, mpp, b = r
        d = {'image': img, 'target': tgt, 'weight': w, 'meta': np.array([mpp, *b, *s]), 'region': region}
        t, known, near = LT.typed(d, None)
        d.update(target=t, known=known, near=near)
        dx, dy, _ = AL.best_slide(d)
        if dx or dy: d['image'] = AL.moved(d['image'], dx, dy)
        d['lidar_slide_px'] = np.array([dx, dy])
        np.savez_compressed(out / f'{bid}.npz', **d); used += 1; mpps.append(mpp)
m = np.array(mpps)
print(f'{used} samples -> {out}; {unsure} readings under confidence {VR.MIN_CONFIDENCE}; {empty} empty')
if used: print(f'm/px: median {np.median(m):.3f}, over 0.10: {(m > 0.10).sum()}, over 0.15: {(m > 0.15).sum()}, over 0.25: {(m > 0.25).sum()}')
