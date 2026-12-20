"""Read a large roof at the scale homes are read at, in overlapping windows.

Every roof is framed whole in one 384 px picture, so the ground size of a
pixel grows with the building: homes are read at a median 0.075 m/px, larger
buildings at 0.143 m/px and a quarter of them beyond 0.3. On the unseen
larger buildings the reading falls with it (face IoU 0.75 at 0.10 to 0.15
m/px, 0.60 beyond 0.15; line F 0.76 and 0.56).

This enlarges such a picture until a pixel is TARGET metres, reads it in
384 px windows that overlap by a third, blends the windows' maps and shrinks
the result back to the picture, so every later step runs unchanged. The
LiDAR channels are moved by the slide the whole-picture reading found (the
`slide` saved in the base maps). MODE=lines takes only the line maps from
the windows and keeps the whole-picture outline and roof maps, since a
window does not show the whole building.

Result on four larger roofs (BACKLOG, 30 Nov): not a gain. With all maps
from the windows the roof map marks neighbouring buildings and faces
collapse; with MODE=lines face IoU rose on two roofs and fell on two and
line F fell on all four. The reader was trained on whole, centred buildings.

    windowed_maps.py <model pattern {}> <base maps dir> <out dir> [id ...]

SOLAR_WIN_TARGET (0.08 m/px), SOLAR_WIN_MAX (3: largest enlargement),
SOLAR_WIN_MIN (1.25: below this the base maps are copied), SOLAR_WIN_MODE
(all | lines).
"""
import sys, os, json, glob, numpy as np
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
import src.line_reader as LR
from align_lidar_channels import moved

pattern, base, out = sys.argv[1:4]; ids = sys.argv[4:]
SET = os.environ.get('SOLAR_LINES_SET', 'data/line_set/typed_sharp')
TARGET = float(os.environ.get('SOLAR_WIN_TARGET', '0.08'))
MAX = float(os.environ.get('SOLAR_WIN_MAX', '3'))
MIN = float(os.environ.get('SOLAR_WIN_MIN', '1.25'))
MODE = os.environ.get('SOLAR_WIN_MODE', 'all')
W = 384


def windowed(img, s):
    import torch, torch.nn.functional as F
    n = int(round(img.shape[0] * s))
    x = torch.from_numpy(img.astype(np.float32)).permute(2, 0, 1)[None]
    big = F.interpolate(x, size=(n, n), mode='bilinear', align_corners=False)[0].permute(1, 2, 0).numpy().clip(0, 255).astype(np.uint8)
    k = max(2, int(np.ceil((n - W) / (W * 2 / 3))) + 1)                # windows a side, overlapping by a third or more
    starts = np.round(np.linspace(0, n - W, k)).astype(int)
    ramp = np.minimum(np.arange(W) + 1, W - np.arange(W)).astype(np.float32); wt = np.minimum.outer(ramp, ramp)
    acc = 0; tot = np.zeros((n, n), np.float32)
    for y in starts:
        for x0 in starts:
            p = LR.maps(big[y:y + W, x0:x0 + W])
            if isinstance(acc, int): acc = np.zeros((p.shape[0], n, n), np.float32)
            acc[:, y:y + W, x0:x0 + W] += p * wt; tot[y:y + W, x0:x0 + W] += wt
    p = torch.from_numpy(acc / tot)[None]
    return F.interpolate(p, size=img.shape[:2], mode='area')[0].numpy(), k


folds = json.load(open(os.environ.get('SOLAR_LINES_FOLDS', 'data/line_set/folds.json')))
os.makedirs(out, exist_ok=True)
todo = ids or [os.path.basename(f)[:-4] for f in sorted(glob.glob(f'{base}/*.npz'))]
for fold in range(5):
    mine = [b for b in todo if folds.get(b) == fold]
    if not mine: continue
    LR._NET.clear(); LR.MODEL = pattern.format(fold); LR.net()
    import torch; torch.set_num_threads(8)
    for bid in mine:
        d = np.load(f'{SET}/hand/{bid}.npz'); b = np.load(f'{base}/{bid}.npz'); mpp = float(d['meta'][0])
        s = min(MAX, mpp / TARGET); p0 = b['maps']
        if s < MIN:
            np.savez_compressed(f'{out}/{bid}.npz', maps=p0, slide=b['slide'], fold=fold); continue
        dx, dy = [int(v) for v in b['slide']]
        img = moved(d['image'], dx, dy) if (dx or dy) else d['image']
        p, k = windowed(img, s); p = (p * 255).astype(np.uint8)
        if MODE == 'lines':
            p[5] = p0[5]; p[7] = p0[7]
        np.savez_compressed(f'{out}/{bid}.npz', maps=p, slide=b['slide'], fold=fold)
        print(bid, f'{mpp:.3f} m/px, enlarged {s:.2f}, {k}x{k} windows', flush=True)
