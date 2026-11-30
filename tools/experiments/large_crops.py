"""Paid-reader crops of large buildings, cut from the map's photo tiles.

src/vision_roof.py `prep` cuts its crops from a region's photo mosaic, which
only the machine that built the region holds. This cuts the same crop
(vision_roof.CROP_PX across the surveyed outline plus PAD_M, with the grid
and the outline drawn) from the map's photo tiles (register_imagery._Tiles,
cached under the region's display_tiles), so a reading traced on it is in
the map photo's frame with no shift. Buildings wider than --min-span metres
with no hand drawing, no stored reading and not held back; a seeded sample
of --n.

    large_crops.py <region> <work dir> --n 35 [--min-span 35] [--exclude <work dir> ...]

Then `python src/vision_roof.py batch-submit <work dir> --max-usd N`.
Measured on 21 hand-drawn larger roofs (30 Nov): US$0.49 a roof at full
price, more than the 0.17 batch_submit assumes for a home.
"""
import argparse, json, os, random, sys
from pathlib import Path
sys.path.insert(0, '.')
import numpy as np
from PIL import Image, ImageDraw
import src.vision_roof as VR, src.point_roof as PR, src.register_imagery as RI
from src.region_build import area_paths

ap = argparse.ArgumentParser(); ap.add_argument('region'); ap.add_argument('work')
ap.add_argument('--n', type=int, default=35); ap.add_argument('--min-span', type=float, default=35.0)
ap.add_argument('--exclude', nargs='*', default=[], help='work dirs whose buildings are already cropped')
a = ap.parse_args()
hold = {int(h['id'] if isinstance(h, dict) else h) for h in json.load(open('data/roof_set.json'))['holdout']}
drawn = json.load(open('data/roof_labels.json'))['buildings']
O = PR.outlines(a.region)
seen = {int(k['id']) for w in a.exclude for k in json.load(open(f'{w}/key.json'))}
ids = sorted(b for b, g in O.items() if max(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) > a.min_span
             and b not in hold and b not in seen and str(b) not in drawn and not (VR.VISION_FACES_DIR / f'{b}.json').exists())
random.Random(7).shuffle(ids); ids = ids[:a.n]
assert not hold & set(ids)
tiles = RI._Tiles(area_paths(a.region)['dir'] / 'display_tiles')
out = Path(a.work); (out / 'img').mkdir(parents=True, exist_ok=True); (out / 'out').mkdir(exist_ok=True)
C, G = VR.CROP_PX, VR.GRID_PX


def grid(im):
    d = ImageDraw.Draw(im)
    for i in range(0, C, G):
        d.line([(i, 0), (i, C)], fill=(255, 255, 0), width=1); d.line([(0, i), (C, i)], fill=(255, 255, 0), width=1)
        d.text((i + 2, 2), str(i), fill=(255, 255, 0)); d.text((2, i + 2), str(i), fill=(255, 255, 0))
    return im


key = []
for n, bid in enumerate(ids, 1):
    g = O[bid]; x0, y0, x1, y1 = g.bounds
    s = max(x1 - x0, y1 - y0) + 2 * VR.PAD_M; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    b = (cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2)
    m = max(int(round(s / 0.1)), 8)                    # the tiles come on a 0.1 m grid
    base = Image.fromarray(np.moveaxis(np.asarray(tiles.window(b, m, m)), 0, -1)).resize((C, C), Image.LANCZOS)
    k = f'v{n:03d}'
    grid(base.copy()).save(out / 'img' / f'{k}_a.jpg', quality=88)
    t = base.copy(); d = ImageDraw.Draw(t)
    for p in (g.geoms if hasattr(g, 'geoms') else [g]):
        d.line([((x - b[0]) / s * C, (b[3] - y) / s * C) for x, y in p.exterior.coords], fill=(0, 255, 255), width=2)
    grid(t).save(out / 'img' / f'{k}_b.jpg', quality=88)
    key.append({'key': k, 'id': int(bid), 'bounds': b, 'm_per_px': s / C, 'region': a.region, 'frame': 'map photo'})
(out / 'key.json').write_text(json.dumps(key, indent=1))
print(f'{len(key)} crops -> {out}')
