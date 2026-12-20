"""Point-plane faces laid on the photo as a 3D shape: one slide plus one lean
(metres of photo displacement per metre of height) per roof, each corner moved
by its own height. Fitted to the reader's line maps, and to the drawn lines as
the upper bound. Simple measures at 0.5 m against the drawn faces.

    python tools/experiments/planes_on_photo.py <score.json> <out.json> <id> ...

<score.json> is a roof_compare.py score of the unseen roofs: an id outside it
is refused, so no held-back roof is read. Needs the LiDAR returns of each
roof's region in data/pointcloud."""
import sys, os, json, numpy as np
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
os.environ.setdefault('SOLAR_POINT_FACES_DIR', '/tmp/none')
from PIL import Image, ImageDraw
from shapely.geometry import Polygon, shape
from shapely.affinity import affine_transform, translate
from scipy.ndimage import distance_transform_edt, gaussian_filter
import src.line_graph as LG, src.point_roof as PR
scored = json.load(open(sys.argv[1]))
labels = json.load(open('data/roof_labels.json'))['buildings']
for k, rings in json.load(open('data/line_set/faces_joined_side.json')).items():
    if k in labels and rings: labels[k] = dict(labels[k], faces=[{'ring': r} for r in rings])
surv = {str(f['properties']['building_id']): shape(f['geometry']) for f in json.load(open('data/line_set/survey_outlines.geojson'))['features']}
big = lambda g: max(g.geoms, key=lambda q: q.area) if g.geom_type == 'MultiPolygon' else g
NAMES = ["line", "core", "ridge", "valley", "cliff", "outline", "join", "roof"]

def edges_img(polys, size):
    im = Image.new('L', (size, size), 0); dr = ImageDraw.Draw(im)
    for q in polys:
        if q.geom_type == 'Polygon' and not q.is_empty: dr.line(list(q.exterior.coords), fill=1, width=1)
    return np.array(im) > 0

def measures(read, drawn, size, mpp):
    tol = 0.5 / mpp; a, b = edges_img(read, size), edges_img(drawn, size)
    if not a.any(): return 0.0, 0.0, 0
    found = (distance_transform_edt(~a)[b] <= tol).mean(); real = (distance_transform_edt(~b)[a] <= tol).mean()
    lf = 2 * found * real / max(found + real, 1e-9)
    ious = [max((q.intersection(r).area / q.union(r).area for r in read), default=0) for q in drawn]
    w = [q.area for q in drawn]
    return float(np.average(ious, weights=w)), float(lf), int(sum(i >= 0.8 for i in ious))

def fit(verts3, rings, ev, mpp, size):
    """verts3: N x 3 (px x, px y, height m). Returns (sx, sy, lx, ly) in px and px per m maximising mean evidence on the edges."""
    P = []
    for r in rings:
        v = verts3[r]
        for p0, p1 in zip(v, np.roll(v, -1, 0)):
            n = max(2, int(np.hypot(*(p1 - p0)[:2]) / 2)); t = np.linspace(0, 1, n, endpoint=False)[:, None]; P.append(p0 + t * (p1 - p0))
    P = np.concatenate(P); best = (-1, 0, 0, 0, 0)
    sh = np.arange(-2.5, 2.51, 0.25) / mpp; ln = np.arange(-0.3, 0.301, 0.05) / mpp
    SX, SY = np.meshgrid(sh, sh)
    for lx in ln:
        for ly in ln:
            x = P[:, 0] + lx * P[:, 2]; y = P[:, 1] + ly * P[:, 2]
            xi = np.clip(np.rint(x[None, None] + SX[..., None]).astype(int), 0, size - 1); yi = np.clip(np.rint(y[None, None] + SY[..., None]).astype(int), 0, size - 1)
            sc = ev[yi, xi].mean(-1) - 0.02 * (np.hypot(SX, SY) * mpp / 2.5) - 0.02 * (np.hypot(lx, ly) * mpp / 0.3)
            i = np.unravel_index(sc.argmax(), sc.shape)
            if sc[i] > best[0]: best = (sc[i], SX[i], SY[i], lx, ly)
    return best

rows = {}; keep = {}
for bid in sys.argv[3:]:
    assert bid in scored, bid
    d = np.load(f"data/line_set/typed_sharp/hand/{bid}.npz"); p = np.load(f"data/line_set/heldout_J/{bid}.npz")['maps'].astype(np.float32) / 255
    mpp, b0, b1, b2, b3, sx, sy = [float(v) for v in d['meta']]; size = d['weight'].shape[0]
    dx, dy = (sx, sy) if str(d['region']) == 'pilot' else (0.0, 0.0)
    px = lambda x, y: ((x + dx - b0) / (b2 - b0) * size, (1 - (y + dy - b1) / (b3 - b1)) * size)
    drawn = [big(Polygon([px(*c) for c in fc['ring']]).buffer(0)) for fc in labels[bid]['faces'] if fc.get('ring') and len(fc['ring']) >= 3]
    drawn = [q for q in drawn if not q.is_empty and q.area * mpp * mpp >= 1.0]
    A = [size / (b2 - b0), 0, 0, -size / (b3 - b1), -b0 / (b2 - b0) * size, size + b1 / (b3 - b1) * size]
    o = big(affine_transform(surv[bid], A).buffer(0)); own = LG.roof_outline(p[7], p[5])
    edge = LG.best_edge(o, own, p[5], p[7], 1.0 / mpp) or own or o
    height = d['image'][..., 7].astype(np.float32) / 255 * 10.0
    read = [q for q in LG.faces_from_regions(p, NAMES, edge, height=height) if q.is_valid and q.geom_type == 'Polygon']
    try:
        rec = PR.reconstruct(int(bid), big(surv[bid]))
    except ValueError:
        print(bid, 'no LiDAR here'); continue
    if not rec['faces']: print(bid, 'no planes'); continue
    rdx, rdy = rec['shift']; c = translate(big(surv[bid]), rdx, rdy).centroid
    V, rings = [], []
    for f in rec['faces']:
        a_, b_, c_ = f['plane']; ring = []
        for X, Y in list(f['poly'].exterior.coords)[:-1]:
            u, v = affine_transform(shape({'type': 'Point', 'coordinates': (X + sx, Y + sy)}), A).coords[0]
            ring.append(len(V)); V.append((u, v, a_ * (X - c.x) + b_ * (Y - c.y) + c_))
        rings.append(ring)
    V = np.array(V); V[:, 2] -= np.percentile(V[:, 2], 5)          # heights above the eaves
    polys = lambda t: [Polygon(np.c_[V[r, 0] + t[0] + t[2] * V[r, 2], V[r, 1] + t[1] + t[3] * V[r, 2]]).buffer(0) for r in rings]
    polys_ = lambda t: [big(q) for q in polys(t) if not q.is_empty]
    ev_read = gaussian_filter(np.maximum(p[0], p[5]), 1.0)
    ev_draw = gaussian_filter(edges_img(drawn, size).astype(np.float32), 1.5); ev_draw /= ev_draw.max()
    t_r = fit(V, rings, ev_read, mpp, size)[1:]; t_d = fit(V, rings, ev_draw, mpp, size)[1:]
    r = {'reader': measures(read, drawn, size, mpp), 'planes': measures(polys_((0, 0, 0, 0)), drawn, size, mpp),
         'planes_fit': measures(polys_(t_r), drawn, size, mpp), 'planes_oracle': measures(polys_(t_d), drawn, size, mpp),
         'n': (len(drawn), len(read), len(rings)), 't_read': [float(t_r[0] * mpp), float(-t_r[1] * mpp), float(t_r[2] * mpp), float(-t_r[3] * mpp)],
         't_draw': [float(t_d[0] * mpp), float(-t_d[1] * mpp), float(t_d[2] * mpp), float(-t_d[3] * mpp)], 'cls': scored[bid]['cls']}
    rows[bid] = r; keep[bid] = dict(V=V, rings=rings, t_r=t_r, t_d=t_d)
    print(bid, r['cls'], 'drawn/read/planes', r['n'], ' '.join(f"{k} {r[k][0]:.2f}/{r[k][1]:.2f}/{r[k][2]}" for k in ('reader', 'planes', 'planes_fit', 'planes_oracle')), 'slide+lean', np.round(r['t_read'], 2), 'oracle', np.round(r['t_draw'], 2), flush=True)
json.dump(rows, open(sys.argv[2], 'w'))
