"""Why the roof edge is still wrong with the slid surveyed outline (ROOF100_EDGE=regions_fit).

    outline_causes.py <heldout maps dir> <score.json from roof_compare.py score ... regions_fit>

Per roof, the ledger's outline test (IoU 0.90, both edges 95% within 0.5 m of
each other) on: the surveyed outline as it lies, slid (line_graph.slide_outline),
at its best position (every shift within 4 m, by IoU with the drawn edge), and
the reader's own edge; and which of the two line_graph.best_edge takes. A roof
whose final outline is wrong is then one of: the chosen edge was right and a
later step moved it; the reader's own was kept and the slid survey was right;
the slid survey was taken and the reader's own was right; the survey is right
at its best position but neither edge is (slid to the wrong place); the survey
is wrong at any position (wrong shape), split by its area against the drawn roof.
Reads data/line_set/survey_outlines.geojson (tools/roof_benchmark.py survey).
"""
import sys, os, glob, json, numpy as np
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
from PIL import Image, ImageDraw
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union
from shapely.affinity import affine_transform, translate
from scipy.ndimage import distance_transform_edt
import src.line_graph as LG
import roof_ledger as RL
MAPS, SCORE = sys.argv[1:3]
labels = json.load(open('data/roof_labels.json'))['buildings']
notroof = {k: [f['ring'] for f in v.get('faces') or [] if f.get('ring') and len(f['ring']) >= 3 and not f.get('usable', True)] for k, v in labels.items()}
for k, rings in json.load(open('data/line_set/faces_joined_side.json')).items():
    if k in labels and rings: labels[k] = dict(labels[k], faces=[{'ring': r} for r in rings])
surv = {str(f['properties']['building_id']): shape(f['geometry']) for f in json.load(open('data/line_set/survey_outlines.geojson'))['features']}
base = json.load(open(SCORE))
big = lambda g: max(g.geoms, key=lambda q: q.area) if g.geom_type == 'MultiPolygon' else g
out = {}
for f in sorted(glob.glob(f'{MAPS}/*.npz')):
    bid = os.path.basename(f)[:-4]
    if bid not in base: continue
    d = np.load(f"data/line_set/typed_sharp/hand/{bid}.npz"); p = np.load(f)['maps'].astype(np.float32) / 255
    mpp, b0, b1, b2, b3, sx, sy = [float(v) for v in d['meta']]; size = d['weight'].shape[0]
    dx, dy = (sx, sy) if str(d['region']) == 'pilot' else (0.0, 0.0)
    px = lambda x, y: ((x + dx - b0) / (b2 - b0) * size, (1 - (y + dy - b1) / (b3 - b1)) * size)
    drawn = [Polygon([px(*c) for c in fc['ring']]).buffer(0) for fc in labels[bid]['faces'] if fc.get('ring') and len(fc['ring']) >= 3]
    drawn = [big(q) for q in drawn if not q.is_empty]; drawn = [q for q in drawn if q.area * mpp * mpp >= 1.0]
    if notroof.get(bid):
        off = unary_union([Polygon([px(*c) for c in r]).buffer(0) for r in notroof[bid]])
        drawn = [q for q in drawn if q.intersection(off).area < 0.5 * q.area]
    D = big(unary_union([q.buffer(0.3) for q in drawn]).buffer(-0.3))
    t5 = 0.5 / mpp
    def rim(g):
        im = Image.new('L', (size, size), 0); dr = ImageDraw.Draw(im)
        for q in getattr(g, 'geoms', [g]): dr.line(list(q.exterior.coords), fill=1, width=1)
        return np.array(im) > 0
    ob = rim(D); dob = distance_transform_edt(~ob)
    def test(P):
        if P is None or P.is_empty: return dict(ok=False, iou=0.0, found=0.0, real=0.0)
        rb = rim(P); iou = D.intersection(P).area / max(D.union(P).area, 1e-9)
        found = float((distance_transform_edt(~rb)[ob] <= t5).mean()); real = float((dob[rb] <= t5).mean()) if rb.any() else 0.0
        return dict(ok=bool(iou >= .90 and found >= .95 and real >= .95), iou=float(iou), found=found, real=real)
    own = LG.roof_outline(p[7], p[5]); own = own if own is not None and own.is_valid and own.area > 50 else None
    o = big(affine_transform(surv[bid], [size / (b2 - b0), 0, 0, -size / (b3 - b1), -b0 / (b2 - b0) * size, size + b1 / (b3 - b1) * size]).buffer(0))
    fit, fiou = LG.slide_outline(o, p[5], p[7], 2.5 / mpp, 0.25 / mpp)
    took = 'fit' if (own is None and fiou >= LG.EDGE_FIT_MIN_IOU) or (own is not None and fiou >= LG.EDGE_FIT_MIN_IOU and LG.edge_strength(fit, p[5]) >= LG.edge_strength(own, p[5]) - LG.EDGE_FIT_MARGIN) else 'own'
    # the surveyed outline at its best position: every shift within 4 m, by IoU with the drawn edge, then 1 px steps
    bx = by = 0; bi = -1; r = int(4 / mpp); st = max(1, int(0.25 / mpp))
    for ddx in range(-r, r + 1, st):
        for ddy in range(-r, r + 1, st):
            q = translate(o, ddx, ddy); i = D.intersection(q).area / D.union(q).area
            if i > bi: bi, bx, by = i, ddx, ddy
    cand = [translate(o, bx + a, by + b) for a in range(-st, st + 1) for b in range(-st, st + 1)]
    tb = max((test(q) for q in cand), key=lambda t: (t['ok'], t['iou']))
    fx, fy = fit.centroid.x - o.centroid.x, fit.centroid.y - o.centroid.y
    st_ = RL.state(base[bid])
    out[bid] = dict(cls=base[bid]['cls'], final=st_['outline'], took=took, own=test(own), fit=test(fit), lies=test(o), best=tb,
                    slide_err_m=float(np.hypot(fx - bx, fy - by) * mpp), lean_m=float(np.hypot(bx, by) * mpp), fit_roof_iou=float(fiou),
                    es_fit=LG.edge_strength(fit, p[5]), es_own=LG.edge_strength(own, p[5]) if own is not None else None,
                    area_ratio=float(o.area / D.area), drawn_m2=float(D.area * mpp * mpp), notroof=bool(notroof.get(bid)),
                    final_m=dict(iou=base[bid]['edge'], found=base[bid]['edge_found'], real=base[bid]['edge_real']))

import collections
D = out; r100 = {r['id'] for r in json.load(open('data/roof100.json'))['roofs']}
cnt = lambda ids: '%d (%d of the 99)' % (len(ids), sum(i in r100 for i in ids))
print('edge right on %d roofs: survey as it lies %d, reader\'s own %d, slid %d, best position %d, chosen %d, better of own and slid %d, final %d'
      % (len(D), *[sum(v[k]['ok'] for v in D.values()) for k in ('lies', 'own', 'fit', 'best')], sum(v[v['took']]['ok'] for v in D.values()),
         sum(v['own']['ok'] or v['fit']['ok'] for v in D.values()), sum(v['final'] for v in D.values())))
def cause(v):
    if v[v['took']]['ok']: return '1 chosen edge right, moved by a later step'
    if v['took'] == 'own' and v['fit']['ok']: return '2 reader\'s own kept, slid survey was right'
    if v['took'] == 'fit' and v['own']['ok']: return '3 slid survey taken, reader\'s own was right'
    if v['best']['ok']: return '4 slid to the wrong place'
    a = v['area_ratio']
    if a >= 1.08: return '5a survey wrong shape: larger by 8% or more'
    if a <= 0.92: return '5b survey wrong shape: smaller by 8% or more'
    if v['best']['iou'] >= 0.90 and min(v['best']['found'], v['best']['real']) >= 0.85: return '5c survey near miss: same area, 85-95% of the edge within 0.5 m'
    return '5d survey wrong shape: same area'
G = collections.defaultdict(list)
for i, v in D.items():
    if not v['final']: G[cause(v)].append(i)
print('outline wrong:', cnt([i for i, v in D.items() if not v['final']]))
for k in sorted(G):
    print('  %-70s %s  %s' % (k, cnt(G[k]), ' '.join(sorted(G[k], key=lambda i: -abs(D[i]['area_ratio'] - 1))[:6])))
if len(sys.argv) > 3:
    json.dump(out, open(sys.argv[3], 'w'), indent=1)
