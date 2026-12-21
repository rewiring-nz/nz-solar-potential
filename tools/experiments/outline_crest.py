"""How far the crest of the reader's edge map lies from the drawn roof edge.

    outline_crest.py <heldout maps dir> <score.json from roof_compare.py score>

For each straight drawn outer edge 1 m or longer (roofs of the score file
only): the offset along the edge's normal, within 1.5 m, where the lightly
blurred edge map is strongest along it. An edge is "seen" when the map there
is 0.5 or more. A parallel edge of the same roof within 1.5 m can be taken
for the crest, so the shares off by 0.5 m or more are upper bounds. This is
the ceiling of any rule that moves an outline edge onto the edge map
(line_graph.fit_edges): the ledger's outline test wants 95% of the edge
within 0.5 m.
"""
import sys, os, json, glob, numpy as np
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
from shapely.geometry import Polygon
from shapely.ops import unary_union
from scipy.ndimage import gaussian_filter, map_coordinates
MAPS, SCORE = sys.argv[1:3]; scored = json.load(open(SCORE))
labels = json.load(open('data/roof_labels.json'))['buildings']
big = lambda g: max(g.geoms, key=lambda q: q.area) if g.geom_type == 'MultiPolygon' else g
rows = []; per = {}
for bid in scored:
    d = np.load(f"data/line_set/typed_sharp/hand/{bid}.npz"); p = np.load(f"{MAPS}/{bid}.npz")['maps'].astype(np.float32) / 255
    mpp, b0, b1, b2, b3, sx, sy = [float(v) for v in d['meta']]; size = d['weight'].shape[0]
    dx, dy = (sx, sy) if str(d['region']) == 'pilot' else (0.0, 0.0)
    px = lambda x, y: ((x + dx - b0) / (b2 - b0) * size, (1 - (y + dy - b1) / (b3 - b1)) * size)
    drawn = [Polygon([px(*c) for c in fc['ring']]).buffer(0) for fc in labels[bid]['faces'] if fc.get('ring') and len(fc['ring']) >= 3 and fc.get('usable', True)]
    drawn = [q for q in drawn if not q.is_empty]
    if not drawn: continue
    D = big(unary_union([q.buffer(0.3) for q in drawn]).buffer(-0.3)).simplify(0.5)
    es = gaussian_filter(p[5], 1.0); c = np.asarray(D.exterior.coords)[:-1]; n = len(c)
    offs = np.arange(-int(1.5 / mpp), int(1.5 / mpp) + 1, 0.5); r = []
    for i in range(n):
        a, b = c[i], c[(i + 1) % n]; L = float(np.hypot(*(b - a)))
        if L < 8: continue
        t = (b - a) / L; nm = np.array([t[1], -t[0]]); u = np.arange(2.0, L - 2.0 + 1e-6, 1.0); base = a[None] + u[:, None] * t[None]
        v = np.array([map_coordinates(es, [base[:, 1] + o * nm[1], base[:, 0] + o * nm[0]], order=1, mode="constant").mean() for o in offs])
        k = int(np.argmax(v)); r.append((L * mpp, offs[k] * mpp, v[k], v[len(offs) // 2]))
    rows += r; per[bid] = r
R = np.array(rows); L, off, vb, v0 = R.T
print('drawn edges 1 m or longer: %d on %d roofs, %.0f m' % (len(R), len(per), L.sum()))
seen = vb >= 0.5
print('edge map 0.5 or more somewhere within 1.5 m: %.0f%% of length' % (100 * L[seen].sum() / L.sum()))
for t in (0.25, 0.5, 0.75, 1.0):
    print('  crest %.2f m or more from the drawn edge: %.0f%% of seen length' % (t, 100 * L[seen & (np.abs(off) >= t)].sum() / L[seen].sum()))
print('  crest offset, seen edges: median |%.2f| m, mean signed %+.2f m (positive = outside)' % (np.median(np.abs(off[seen])), np.average(off[seen], weights=L[seen])))
bad = sum(1 for r in per.values() if any(x[2] >= 0.5 and abs(x[1]) >= 0.5 and x[0] >= 2 for x in r))
print('roofs with an edge 2 m or longer whose crest is 0.5 m or more off: %d of %d' % (bad, len(per)))
