"""Roof faces from planes fitted together, with the reader's lines in the same sum (experiment; not in the build).

src/point_roof.py already fits planes to the returns and labels an arrangement of their meeting lines by graph
cut. This differs in three things, each of which can be tried there: the LiDAR is first moved onto the photo
(move_by_outline, then move_by_lines); the reader's line map lowers the price of a boundary; every plane in use
has a price (MU), and planes fitted to the reader's regions are among the candidates.

All planes are fitted at once: every grid cell of the roof takes one plane (or "none"), paying its returns'
distance to that plane, a price for every neighbour on another plane (less where the reader sees a line) and a
price per plane in use. Where two neighbouring planes meet in a crease the boundary IS their meeting line.
The LiDAR is first moved onto the photo (one move per roof).
"""
import os
import numpy as np
import shapely
from shapely.geometry import Polygon, shape
from shapely.affinity import translate
from shapely.ops import unary_union
import common as F

CELL = 0.25
SIGMA, CAP = 0.05, 4.0           # residual scale (m) and cap (in sigmas): 0.2 m and beyond all cost the same
NONE_COST = 3.0                  # per return on no plane
LAMBDA = float(os.environ.get("FL_LAMBDA", "2.0"))
LINE_CUT = float(os.environ.get("FL_LINE_CUT", "0.8"))     # share of the neighbour price a full line takes off
MU = float(os.environ.get("FL_MU", "100"))                  # price per plane in use
RANSAC_TOL, RANSAC_MIN = 0.08, 20
MAX_SLOPE = 2.75                 # 70 degrees
MIN_FACE_M2 = 1.5
CREASE_MIN_G = 0.10              # planes whose gradients differ by less are a step or one plane
CREASE_NEAR_M = 0.6
RIM_M = 0.3
STEP_FIT_M = 0.3           # a boundary that is no crease is made straight when 90% of it lies this close to one line
AXIS_DEG = 12.0            # ... and that line is turned onto the roof's own directions when within this of one


# ---------------------------------------------------------------- the move
def above_ground(R, P, k=8):
    """Height of each return above the ground returns nearest it (median of k); inf where the crop has no ground."""
    from scipy.spatial import cKDTree
    g = R["pts"][R["cls"] == 2]
    if len(g) < k:
        return np.full(len(P), np.inf)
    _, idx = cKDTree(g[:, :2]).query(P[:, :2], k=k)
    return P[:, 2] - np.median(g[idx, 2], axis=1)


def move_by_outline(R, P, reach=1.5, step=0.1):
    """The move (dx, dy) of the LiDAR that puts most roof-high returns inside the outline and fewest in the 1.5 m
    band outside it."""
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from scipy.ndimage import uniform_filter
    x0, y0, x1, y1 = R["od"].buffer(reach + 2).bounds
    c = step
    W, H = int((x1 - x0) / c) + 1, int((y1 - y0) / c) + 1
    tr = from_origin(x0, y1, c, c)
    ins = rasterize([(R["od"], 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(np.float32)
    band = rasterize([(R["od"].buffer(1.5).difference(R["od"]), 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(np.float32)
    val = ins - band
    best = (-1e9, 0.0, 0.0)
    n = int(reach / step)
    px, py = (P[:, 0] - x0) / c, (y1 - P[:, 1]) / c
    out = np.zeros((2 * n + 1, 2 * n + 1))
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            xi = np.clip((px + ix).astype(int), 0, W - 1); yi = np.clip((py - iy).astype(int), 0, H - 1)
            out[iy + n, ix + n] = val[yi, xi].sum()
    # a move is small (median 0.66 m, 39 roofs): each metre squared of it costs 2% of the best score, so an
    # outline that does not say (one unit of a row, a roof under trees) leaves the LiDAR where it is
    iy, ix = np.mgrid[-n:n + 1, -n:n + 1]
    out = out - 0.08 * max(float(ins[np.clip(py.astype(int), 0, H - 1), np.clip(px.astype(int), 0, W - 1)].sum()), 0.25 * len(P), 1.0) * ((ix * step) ** 2 + (iy * step) ** 2)
    # the top is flat (any move that keeps the roof inside): take the centre of the moves within 0.5% of the best
    top = out >= out.max() - 0.005 * max(abs(out.max()), 0.25 * len(P))
    iy, ix = np.nonzero(top)
    return np.array([(ix.mean() - n) * step, (iy.mean() - n) * step]), out


# ---------------------------------------------------------------- planes
def fit_plane(p):
    A = np.c_[p[:, 0], p[:, 1], np.ones(len(p))]
    k, *_ = np.linalg.lstsq(A, p[:, 2], rcond=None)
    r = np.abs(A @ k - p[:, 2]); keep = r <= max(0.04, 2.5 * np.median(r))
    if keep.sum() >= 8 and keep.sum() < len(p):
        k, *_ = np.linalg.lstsq(A[keep], p[keep, 2], rcond=None)
    return k


def ransac_planes(P, rng, tries=256, max_planes=24):
    """Candidate planes: the best-supported first, its returns set aside, and again. Each try is a plane through
    three returns within 1.5 m of each other; `tries` are scored at once."""
    from scipy.spatial import cKDTree
    if len(P) > 9000:
        P = P[rng.choice(len(P), 9000, replace=False)]
    tree = cKDTree(P[:, :2])
    _, nn = tree.query(P[:, :2], k=min(24, len(P)))
    left = np.ones(len(P), bool); out = []
    A = np.c_[P[:, 0], P[:, 1], np.ones(len(P))]
    while left.sum() >= RANSAC_MIN and len(out) < max_planes:
        idx = np.nonzero(left)[0]
        s0 = rng.choice(idx, tries)
        s1 = nn[s0, rng.integers(4, nn.shape[1], tries)]; s2 = nn[s0, rng.integers(4, nn.shape[1], tries)]
        v1, v2 = P[s1] - P[s0], P[s2] - P[s0]
        nrm = np.cross(v1, v2)
        ok = (np.abs(nrm[:, 2]) > 1e-6) & left[s1] & left[s2] & (s1 != s2)
        nz = np.where(ok, nrm[:, 2], 1.0)
        ka, kb = -nrm[:, 0] / nz, -nrm[:, 1] / nz
        kc = P[s0, 2] - ka * P[s0, 0] - kb * P[s0, 1]
        ok &= np.hypot(ka, kb) <= MAX_SLOPE
        # triangles too thin give wild planes
        ok &= np.linalg.norm(nrm, axis=1) > 0.15
        if not ok.any():
            break
        K = np.c_[ka, kb, kc][ok]
        Pl = P[left]
        r = np.abs(K[:, :1] * Pl[:, 0][None] + K[:, 1:2] * Pl[:, 1][None] + K[:, 2:3] - Pl[:, 2][None]) <= RANSAC_TOL
        cnt = r.sum(1); j = int(np.argmax(cnt))
        if cnt[j] < RANSAC_MIN:
            break
        inl = np.zeros(len(P), bool); inl[idx[r[j]]] = True
        k = fit_plane(P[inl])
        inl = left & (np.abs(A @ k - P[:, 2]) <= RANSAC_TOL)
        if inl.sum() < RANSAC_MIN:
            break
        out.append(k); left &= ~inl
    return out


# ---------------------------------------------------------------- the labelling
class Grid:
    def __init__(self, od, P, cell=CELL):
        from rasterio.features import rasterize
        from rasterio.transform import from_origin
        x0, y0, x1, y1 = od.buffer(0.5).bounds
        self.x0, self.y1, self.c = x0, y1, cell
        self.W, self.H = int(np.ceil((x1 - x0) / cell)), int(np.ceil((y1 - y0) / cell))
        self.tr = from_origin(x0, y1, cell, cell)
        self.inside = rasterize([(od, 1)], out_shape=(self.H, self.W), transform=self.tr, fill=0, dtype="uint8", all_touched=False).astype(bool)
        ix = ((P[:, 0] - x0) / cell).astype(int); iy = ((y1 - P[:, 1]) / cell).astype(int)
        ok = (ix >= 0) & (ix < self.W) & (iy >= 0) & (iy < self.H)
        ok[ok] &= self.inside[iy[ok], ix[ok]]
        # returns within RIM_M of the roof edge take no part: the edge is known to a few tenths of a metre, and
        # a wall, a gutter or the neighbour's roof just inside it is not this roof's surface
        ok &= shapely.contains_xy(od.buffer(-RIM_M), P[:, 0], P[:, 1]) if od.buffer(-RIM_M).area > 0.5 * od.area else True
        self.P, self.pc = P[ok], iy[ok] * self.W + ix[ok]
        self.cx = x0 + (np.arange(self.W) + 0.5) * cell; self.cy = y1 - (np.arange(self.H) + 0.5) * cell

    def data(self, planes):
        """(H, W, K+1) cost of each cell on each plane; the last label is "none"."""
        P = self.P
        D = np.zeros((self.H * self.W, len(planes) + 1))
        for k, pl in enumerate(planes):
            r = np.minimum(np.abs(pl[0] * P[:, 0] + pl[1] * P[:, 1] + pl[2] - P[:, 2]) / SIGMA, CAP)
            D[:, k] = np.bincount(self.pc, weights=r, minlength=self.H * self.W)
        D[:, -1] = NONE_COST * np.bincount(self.pc, minlength=self.H * self.W)
        D = D.reshape(self.H, self.W, -1)
        D[~self.inside] = 0
        return D


def expand(D, wts, lab, alpha):
    """One alpha-expansion move on the 8-neighbour grid. wts: {(dy, dx): (H, W) weight of the edge to that neighbour}."""
    import maxflow
    H, W, _ = D.shape
    g = maxflow.Graph[float]()
    ids = g.add_grid_nodes((H, W))
    yy, xx = np.mgrid[:H, :W]
    U0 = D[yy, xx, lab].copy(); U1 = D[..., alpha].copy()
    for (dy, dx), w in wts.items():
        # p = (y, x), q = (y + dy, x + dx)
        lp = lab; lq = np.roll(lab, (-dy, -dx), (0, 1))
        valid = np.ones((H, W), bool)
        if dy > 0: valid[-dy:, :] = False
        if dx > 0: valid[:, -dx:] = False
        if dx < 0: valid[:, :-dx] = False
        A = w * (lp != lq); B = w * (lp != alpha); C = w * (lq != alpha)
        A, B, C = [np.where(valid, v, 0.0) for v in (A, B, C)]
        # E = A + (C - A) xp + (0 - C) xq + (B + C - A)(1 - xp) xq
        U1 += C - A
        U1 += np.roll(-C, (dy, dx), (0, 1))
        st = np.zeros((3, 3)); st[1 + dy, 1 + dx] = 1
        g.add_grid_edges(ids, weights=np.maximum(B + C - A, 0), structure=st, symmetric=False)
    m = min(U0.min(), U1.min())
    g.add_grid_tedges(ids, U1 - m, U0 - m)
    g.maxflow()
    take = g.get_grid_segments(ids)
    return np.where(take, alpha, lab)


def energy(D, wts, lab):
    H, W, _ = D.shape
    yy, xx = np.mgrid[:H, :W]
    e = D[yy, xx, lab].sum()
    for (dy, dx), w in wts.items():
        lq = np.roll(lab, (-dy, -dx), (0, 1))
        valid = np.ones((H, W), bool)
        if dy > 0: valid[-dy:, :] = False
        if dx > 0: valid[:, -dx:] = False
        if dx < 0: valid[:, :-dx] = False
        e += (w * (lab != lq))[valid].sum()
    return float(e)


def solve(D, wts, lab=None, allowed=None, rounds=4):
    K = D.shape[2]
    allowed = list(range(K)) if allowed is None else allowed
    if lab is None:
        lab = np.array(allowed)[np.argmin(D[..., allowed], axis=2)]
    e = energy(D, wts, lab)
    for _ in range(rounds):
        moved = False
        for a in allowed:
            new = expand(D, wts, lab, a)
            en = energy(D, wts, new)
            if en < e - 1e-6:
                lab, e, moved = new, en, True
        if not moved:
            break
    return lab, e


def weights(G, line):
    """Neighbour prices: LAMBDA, less where the line map (sampled per cell, 0..1) is high on either cell."""
    w = {}
    for (dy, dx) in ((0, 1), (1, 0), (1, 1), (1, -1)):
        ln = np.maximum(line, np.roll(line, (-dy, -dx), (0, 1)))
        base = LAMBDA * (1.0 if dy == 0 or dx == 0 else 0.7071) * 0.5       # 8 neighbours: half the price each way round
        v = base * (1 - LINE_CUT * ln)
        both = G.inside & np.roll(G.inside, (-dy, -dx), (0, 1))
        w[(dy, dx)] = np.where(both, v, 0.0)
    return w


def fit_labels(G, planes, line, log=None):
    """PEARL: label, refit each plane to its cells' returns, drop planes that do not pay for themselves."""
    planes = list(planes)
    wts = weights(G, line)
    lab = None
    for it in range(4):
        D = G.data(planes)
        K = len(planes)
        allowed = list(range(K + 1))
        lab, e = solve(D, wts, None if lab is None else lab, allowed)
        # drop planes that cost more than they save, least used first
        while True:
            used = [k for k in range(K) if (lab == k).any() and k in allowed]
            dropped = False
            for k in sorted(used, key=lambda k: (lab == k).sum()):
                al = [a for a in allowed if a != k]
                start = lab.copy()
                alt = np.array(al)[np.argmin(D[..., al], axis=2)]
                start[lab == k] = alt[lab == k]
                e2 = energy(D, wts, start)
                if e2 - e > 4 * MU:          # far from paying: the moves below gain little on a plain hand-over
                    continue
                l2 = start
                if e2 - e >= MU:
                    l2, e2 = solve(D, wts, start, al, rounds=2)
                if e2 + MU * (len(used) - 1) < e + MU * len(used):
                    lab, e, allowed, dropped = l2, e2, al, True
                    break
            if not dropped:
                break
        used = [k for k in range(K) if (lab == k).any()]
        if log is not None:
            log.append((it, len(planes), len(used), round(e, 1)))
        # refit
        new, remap = [], {}
        cell_lab = lab.ravel()[G.pc]
        for k in used:
            pk = G.P[cell_lab == k]
            remap[k] = len(new)
            new.append(fit_plane(pk) if len(pk) >= 8 else planes[k])
        lut = np.full(K + 1, len(new));
        for k, v in remap.items(): lut[k] = v
        lab = lut[lab]; planes = new
    return lab, planes


# ---------------------------------------------------------------- faces
def tidy(lab, inside, cell, n_none):
    """Connected pieces; pieces under MIN_FACE_M2 and "none" cells go to the neighbour they touch most."""
    from scipy.ndimage import label as cc
    comp = np.zeros(lab.shape, int); plane_of = {}
    nxt = 1
    for k in np.unique(lab[inside]):
        c, n = cc((lab == k) & inside)
        for j in range(1, n + 1):
            comp[c == j] = nxt; plane_of[nxt] = int(k); nxt += 1
    minpx = MIN_FACE_M2 / cell ** 2
    for _ in range(200):
        sizes = np.bincount(comp.ravel(), minlength=nxt)
        cand = [j for j in range(1, nxt) if sizes[j] > 0 and (sizes[j] < minpx or plane_of[j] == n_none)]
        if not cand:
            break
        j = min(cand, key=lambda j: sizes[j])
        m = comp == j
        from scipy.ndimage import binary_dilation
        ring = binary_dilation(m) & ~m & inside
        nb = comp[ring]; nb = nb[nb > 0]
        if len(nb) == 0:
            if plane_of[j] == n_none:
                plane_of[j] = -1      # a roof with no plane at all
                if not [x for x in cand if x != j]:
                    break
                # leave it; avoid looping on it
                sizes[j] = 10 ** 9; plane_of[j] = -2
                continue
            break
        # prefer a neighbour that is a real plane
        vals, cnt = np.unique(nb, return_counts=True)
        real = [(c, v) for v, c in zip(vals, cnt) if plane_of[v] != n_none]
        tgt = max(real)[1] if real else vals[np.argmax(cnt)]
        comp[m] = tgt
    return comp, plane_of


def crease_snap(comp, plane_of, planes, G, up=4):
    """Upsample the pieces and make each boundary between two of them straight: the planes' meeting line where
    they meet in a crease there, else the line through the boundary itself when it is straight (a step)."""
    from scipy.ndimage import binary_dilation
    big = np.kron(comp, np.ones((up, up), int))
    c = G.c / up
    H, W = big.shape
    X = G.x0 + (np.arange(W) + 0.5) * c; Y = G.y1 - (np.arange(H) + 0.5) * c
    XX, YY = np.meshgrid(X, Y)
    ids = [j for j in np.unique(big) if j > 0]
    info = []
    for a_i, a in enumerate(ids):
        for b in ids[a_i + 1:]:
            ma, mb = big == a, big == b
            edge = binary_dilation(ma, iterations=1) & mb
            if edge.sum() * c < 1.0:               # under a metre shared
                continue
            pa, pb = plane_of.get(a, -1), plane_of.get(b, -1)
            sd = None
            if 0 <= pa < len(planes) and 0 <= pb < len(planes) and pa != pb:
                d = planes[pa] - planes[pb]; g = np.hypot(d[0], d[1])
                if g >= CREASE_MIN_G:
                    s_ = (d[0] * XX + d[1] * YY + d[2]) / g       # signed distance to the meeting line
                    if np.median(np.abs(s_[edge])) <= CREASE_NEAR_M:
                        sd, band = s_, 0.75
            if sd is None:
                ex, ey = XX[edge], YY[edge]
                if len(ex) * c < 1.5:
                    continue
                m = np.array([ex.mean(), ey.mean()]); q = np.c_[ex, ey] - m
                w, v = np.linalg.eigh(q.T @ q)
                u = v[:, 1]                               # along the boundary
                ang = np.degrees(np.arctan2(u[1], u[0])) % 90.0
                if min(ang, 90 - ang) <= AXIS_DEG:        # the grid is turned to the roof's own directions
                    u = np.array([1.0, 0.0]) if abs(u[0]) > abs(u[1]) else np.array([0.0, 1.0])
                n = np.array([-u[1], u[0]])
                off = q @ n
                off0 = np.median(off)
                if np.percentile(np.abs(off - off0), 90) > STEP_FIT_M:
                    continue
                sd, band = (XX - m[0]) * n[0] + (YY - m[1]) * n[1] - off0, 0.5
            near = binary_dilation(edge, iterations=int(round(band / c)))
            if not (ma & near).any():
                continue
            sa = np.sign(np.median(sd[ma & near])) or 1.0
            info.append((a, b, near & (ma | mb), sd * sa))
    out = big.copy()
    for a, b, zone, s_ in info:
        out[zone & (s_ > 0)] = a; out[zone & (s_ <= 0)] = b
    return out, c


EXT_M = float(os.environ.get("FL_EXT", "2.0"))
VECTOR = int(os.environ.get("FL_VECTOR", "1"))


def vector_faces(comp, plane_of, planes, G, od):
    """The pieces as polygons with straight shared edges and clean junctions.

    Every boundary between two pieces becomes one straight segment: the planes' meeting line where they meet
    in a crease there, else the line through the boundary when it is straight (a step), carried EXT_M past
    each end so that lines reach the junctions they belong to. A boundary that is neither keeps its own shape.
    The roof edge and these lines cut the roof into cells; each cell goes to the piece that covers most of
    it, and a piece's cells are its face. A carried end that divides nothing leaves no trace."""
    from scipy.ndimage import binary_dilation
    from rasterio.features import shapes
    from rasterio.transform import from_origin
    from shapely.geometry import LineString
    from shapely.ops import polygonize
    XX, YY = np.meshgrid(G.cx, G.cy)
    ids = [int(j) for j in np.unique(comp) if j > 0]
    tr = from_origin(G.x0, G.y1, G.c, G.c)
    rast = {}
    for geom, v in shapes(comp.astype(np.int32), mask=comp > 0, transform=tr):
        rast.setdefault(int(v), []).append(shape(geom))
    rast = {k: unary_union(v) for k, v in rast.items()}
    if len(ids) < 2:
        return [od]
    lines = []
    for a_i, a in enumerate(ids):
        for b in ids[a_i + 1:]:
            ma, mb = comp == a, comp == b
            edge = (binary_dilation(ma) & mb) | (binary_dilation(mb) & ma)
            if edge.sum() < 2:
                continue
            ex, ey = XX[edge], YY[edge]
            run = edge.sum() * G.c / 2
            p0 = u = None
            pa, pb = plane_of.get(a, -1), plane_of.get(b, -1)
            if run >= 1.0 and 0 <= pa < len(planes) and 0 <= pb < len(planes) and pa != pb:
                d = planes[pa] - planes[pb]; g = np.hypot(d[0], d[1])
                if g >= CREASE_MIN_G:
                    sd = (d[0] * ex + d[1] * ey + d[2]) / g
                    if np.median(np.abs(sd)) <= CREASE_NEAR_M and np.percentile(np.abs(sd), 90) <= 2 * CREASE_NEAR_M:
                        n = d[:2] / g; u = np.array([-n[1], n[0]]); p0 = -d[2] / g * n
            if u is None and run >= 1.5:
                m = np.array([ex.mean(), ey.mean()]); q = np.c_[ex, ey] - m
                w, v = np.linalg.eigh(q.T @ q)
                uu = v[:, 1]
                ang = np.degrees(np.arctan2(uu[1], uu[0])) % 90.0
                if min(ang, 90 - ang) <= AXIS_DEG:
                    uu = np.array([1.0, 0.0]) if abs(uu[0]) > abs(uu[1]) else np.array([0.0, 1.0])
                n = np.array([-uu[1], uu[0]]); off = q @ n; off0 = np.median(off)
                if np.percentile(np.abs(off - off0), 90) <= STEP_FIT_M:
                    u, p0 = uu, m + off0 * n
            if u is not None:
                t = (np.c_[ex, ey] - p0) @ u
                lines.append(LineString([p0 + (t.min() - EXT_M) * u, p0 + (t.max() + EXT_M) * u]))
            else:
                sh = rast[a].boundary.intersection(rast[b].boundary)
                for gline in getattr(sh, "geoms", [sh]):
                    if gline.geom_type in ("LineString", "MultiLineString") and gline.length > 0:
                        for q in getattr(gline, "geoms", [gline]):
                            q = q.simplify(0.3); c = np.asarray(q.coords)
                            if len(c) >= 2:                      # carried on a metre at each end, as the straight ones are
                                d0 = c[0] - c[1]; d1 = c[-1] - c[-2]
                                c = np.vstack([c[0] + d0 / max(np.hypot(*d0), 1e-9), c, c[-1] + d1 / max(np.hypot(*d1), 1e-9)])
                            lines.append(LineString(c))
    if not lines:
        return [od]
    net = unary_union([LineString(od.exterior.coords)] + [LineString(r.coords) for r in od.interiors] + [ln.intersection(od.buffer(0.05)) for ln in lines])
    cells = [c for c in polygonize(net) if od.buffer(0.05).contains(c.representative_point()) and c.area > 1e-4]
    by = {}
    for c in cells:
        best, bv = None, 0.0
        for k, g in rast.items():
            if not g.intersects(c):
                continue
            v = g.intersection(c).area
            if v > bv:
                best, bv = k, v
        if best is not None:
            by.setdefault(best, []).append(c)
    out = []
    for k, g in rast.items():
        cs = by.get(k)
        if not cs:
            if g.area >= 2.0:
                return None                 # a piece lost: its lines did not close
            continue
        u = unary_union([c.buffer(1e-6) for c in cs]).buffer(-1e-6)
        if g.area >= 2.0 and u.intersection(g).area / max(u.union(g).area, 1e-9) < 0.6:
            return None                     # a piece badly changed: lines that did not close let two pieces run together
        out.extend([q for q in getattr(u, "geoms", [u]) if q.geom_type == "Polygon" and q.area >= 0.5])
    return out or [od]


def polygons(big, c, G, od, tol=0.2):
    from rasterio.features import shapes
    from rasterio.transform import from_origin
    tr = from_origin(G.x0, G.y1, c, c)
    by = {}
    for geom, v in shapes(big.astype(np.int32), mask=big > 0, transform=tr):
        by.setdefault(int(v), []).append(shape(geom))
    regs = []
    for v, gs in by.items():
        u = unary_union(gs)
        regs.extend([q for q in getattr(u, "geoms", [u]) if q.area >= 0.3])
    if len(regs) > 1:
        regs = list(shapely.coverage_simplify(regs, tol))
    return [r for r in regs if not r.is_empty]


def main_angle(od):
    """The roof's own direction, degrees in 0..90: the length-weighted peak of its edges' directions."""
    c = np.asarray(od.exterior.coords); d = np.diff(c, axis=0); ln = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90.0
    hist = np.zeros(90); np.add.at(hist, ang.astype(int) % 90, ln)
    sm = sum(np.roll(hist, k) for k in (-2, -1, 0, 1, 2)); k = int(np.argmax(sm))
    j = np.arange(-2, 3); w = hist[(k + j) % 90]
    return float((k + (w * j).sum() / max(w.sum(), 1e-9) + 0.5) % 90.0)


class Frame:
    """The roof's own frame: origin at the outline's centre, x along its main direction."""
    def __init__(self, od):
        self.c = np.array([od.centroid.x, od.centroid.y]); self.deg = main_angle(od)
        t = np.radians(self.deg); self.M = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])     # drawn -> own

    def pts(self, P):
        out = P.copy(); out[:, :2] = (P[:, :2] - self.c) @ self.M.T
        return out

    def vec(self, v):
        return self.M @ np.asarray(v, float)

    def back_xy(self, x, y):
        q = np.c_[np.ravel(x), np.ravel(y)] @ self.M + self.c
        return q[:, 0].reshape(np.shape(x)), q[:, 1].reshape(np.shape(y))

    def geom(self, g):
        from shapely.affinity import affine_transform
        M = self.M
        return affine_transform(g, [M[0, 0], M[0, 1], M[1, 0], M[1, 1], -(M[0] @ self.c), -(M[1] @ self.c)])

    def geom_back(self, g):
        from shapely.affinity import affine_transform
        M = self.M.T
        return affine_transform(g, [M[0, 0], M[0, 1], M[1, 0], M[1, 1], self.c[0], self.c[1]])


def line_map(R):
    m = R["maps"]
    return np.maximum.reduce([m[F.NAMES.index(k)] for k in ("line", "ridge", "valley", "cliff")])


def sample_px(R, arr, x, y, order=1):
    """A map sampled at drawn-frame points."""
    from scipy.ndimage import map_coordinates
    b, mpp = R["b"], R["mpp"]
    px = (x - R["shift"][0] - b[0]) / mpp; py = (b[3] - (y - R["shift"][1])) / mpp
    return map_coordinates(arr, [py - 0.5, px - 0.5], order=order, mode="constant", cval=0.0)


def reader_regions(R):
    """The reader's own cut of the roof at every crest of its line maps (line_graph._basins with no joining
    back): far more regions than faces. Labels on the map's pixel grid, 0 outside the outline."""
    from rasterio import features
    from src import line_graph as LG
    edge = F.to_px(R["od"], R)
    n = R["maps"].shape[1]
    inside = features.rasterize([edge], out_shape=(n, n)).astype(bool)
    barrier = line_map(R)
    try:
        barrier = LG.complete_lines(barrier, inside)
    except Exception:
        pass
    lab = LG._basins(barrier, inside, merge_at=0.0)
    return lab if lab is not None else inside.astype(int)


def region_planes(R, FR, Pd, Po, regions, min_pts=12):
    """A candidate plane for each reader region: fitted to the returns in it. Pd: returns in the drawn frame
    (moved), Po: the same returns in the roof's own frame."""
    rid = sample_px(R, regions.astype(np.float32), Pd[:, 0], Pd[:, 1], order=0).astype(int)
    out = []
    for j in np.unique(rid[rid > 0]):
        q = Po[rid == j]
        if len(q) < min_pts:
            continue
        k = fit_plane(q)
        if np.hypot(k[0], k[1]) > MAX_SLOPE or np.median(np.abs(q[:, 0] * k[0] + q[:, 1] * k[1] + k[2] - q[:, 2])) > 0.08:
            continue
        out.append(k)
    return out


def creases(comp, plane_of, planes, G):
    """Segments (the roof's own frame) where two neighbouring pieces meet on their planes' meeting line."""
    from scipy.ndimage import binary_dilation
    XX, YY = np.meshgrid(G.cx, G.cy)
    ids = [j for j in np.unique(comp) if j > 0]
    out = []
    for a_i, a in enumerate(ids):
        for b in ids[a_i + 1:]:
            pa, pb = plane_of.get(a, -1), plane_of.get(b, -1)
            if pa < 0 or pb < 0 or pa >= len(planes) or pb >= len(planes) or pa == pb:
                continue
            edge = binary_dilation(comp == a) & (comp == b)
            if edge.sum() * G.c < 1.0:
                continue
            d = planes[pa] - planes[pb]; g = np.hypot(d[0], d[1])
            if g < CREASE_MIN_G:
                continue
            sd = (d[0] * XX + d[1] * YY + d[2]) / g
            if np.median(np.abs(sd[edge])) > CREASE_NEAR_M:
                continue
            n = d[:2] / g; u = np.array([-n[1], n[0]])
            t = XX[edge] * u[0] + YY[edge] * u[1]
            base = -d[2] / g * n
            out.append((base + np.percentile(t, 2) * u, base + np.percentile(t, 98) * u))
    return out


def move_by_lines(R, FR, segs, reach=0.6, step=0.05):
    """The further move (drawn frame) that puts the creases on the reader's lines: the mean line map along
    them, less a little for the size of the move."""
    if not segs:
        return np.zeros(2), 0.0
    line = line_map(R)
    xs, ys = [], []
    for p, q in segs:
        n = max(int(np.hypot(*(q - p)) / 0.1), 2)
        xs.append(np.linspace(p[0], q[0], n)); ys.append(np.linspace(p[1], q[1], n))
    xs, ys = FR.back_xy(np.concatenate(xs), np.concatenate(ys))
    n = int(round(reach / step)); grid = np.zeros((2 * n + 1, 2 * n + 1))
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            dx, dy = ix * step, iy * step
            grid[iy + n, ix + n] = float(sample_px(R, line, xs + dx, ys + dy).mean()) - 0.03 * np.hypot(dx, dy)
    iy, ix = np.unravel_index(np.argmax(grid), grid.shape)
    return np.array([(ix - n) * step, (iy - n) * step]), float(grid[iy, ix] - grid[n, n])


STRONG = float(os.environ.get("FL_STRONG", "0.6"))
ISLAND_M2 = float(os.environ.get("FL_ISLAND", "3.0"))
NARROW_M = float(os.environ.get("FL_NARROW", "1.2"))


def islands(comp, plane_of, inside, cell):
    """Pieces that are a bump on a face, not a face: under ISLAND_M2 and with one neighbour only (a skylight, a
    plant box, a chimney stands inside one face; so does a notch at the roof edge). They go to that neighbour.
    Returns (comp, the bumps as a list of masks)."""
    from scipy.ndimage import binary_dilation
    bumps = []
    for _ in range(100):
        sizes = np.bincount(comp.ravel()); done = True
        for j in np.argsort(sizes):
            if j == 0 or sizes[j] == 0 or sizes[j] * cell * cell >= ISLAND_M2:
                continue
            m = comp == j
            nb = np.unique(comp[binary_dilation(m, iterations=1) & ~m & inside]); nb = nb[nb > 0]
            if len(nb) == 1:
                bumps.append(m.copy()); comp[m] = nb[0]; done = False
                break
        if done:
            break
    # a strip too narrow for a panel is no face either (a parapet top, the wall band at a step between two
    # levels, a gutter): a piece that vanishes when NARROW_M / 2 is taken off all round goes to the neighbour
    # it shares most boundary with
    from scipy.ndimage import binary_erosion
    it = max(1, int(round(NARROW_M / 2 / cell)))
    for _ in range(100):
        done = True
        for j in [j for j in np.unique(comp) if j > 0]:
            m = comp == j
            if binary_erosion(m, iterations=it).any():
                continue
            nb = comp[binary_dilation(m, iterations=1) & ~m & inside]; nb = nb[nb > 0]
            if len(nb) == 0:
                continue
            vals, cnt = np.unique(nb, return_counts=True)
            comp[m] = vals[np.argmax(cnt)]; done = False
            break
        if done:
            break
    return comp, bumps


def strong_split(R, FR, G, comp, plane_of):
    """Pieces cut again along the lines the reader is sure of. A drawn line is not always a change of plane (two
    units under one slope, a change of roofing): the reader's cut of the roof, joined back across every
    boundary whose line is under STRONG, is laid over the pieces, and a piece falls into the parts that cut
    makes of it. Parts under MIN_FACE_M2 stay with the piece's largest part."""
    from rasterio import features
    from src import line_graph as LG
    edge = F.to_px(R["od"], R); n = R["maps"].shape[1]
    inside = features.rasterize([edge], out_shape=(n, n)).astype(bool)
    barrier = line_map(R)
    try:
        barrier = LG.complete_lines(barrier, inside)
    except Exception:
        pass
    sl = LG._basins(barrier, inside, merge_at=STRONG)
    if sl is None:
        return comp, plane_of
    xd, yd = FR.back_xy(*np.meshgrid(G.cx, G.cy))
    s_ = sample_px(R, sl.astype(np.float32), xd, yd, order=0).astype(int)
    out = comp.copy(); po = dict(plane_of); nxt = comp.max() + 1
    minpx = MIN_FACE_M2 / G.c ** 2
    for j in [j for j in np.unique(comp) if j > 0]:
        m = comp == j
        vals, cnt = np.unique(s_[m], return_counts=True)
        keep = [(c, v) for v, c in zip(vals, cnt) if c >= minpx and v > 0]
        if len(keep) < 2:
            continue
        keep.sort(reverse=True)
        for c, v in keep[1:]:
            out[m & (s_ == v)] = nxt; po[nxt] = plane_of[j]; nxt += 1
    # each part must be one connected piece
    from scipy.ndimage import label as cc
    final = np.zeros_like(out); pf = {}; k = 1
    for j in [j for j in np.unique(out) if j > 0]:
        lab, nn = cc(out == j)
        sizes = np.bincount(lab.ravel())[1:]
        for q in range(1, nn + 1):
            final[lab == q] = k; pf[k] = po[j]; k += 1
    return tidy_small(final, pf, G.inside, minpx)


def tidy_small(comp, plane_of, inside, minpx):
    from scipy.ndimage import binary_dilation
    for _ in range(300):
        sizes = np.bincount(comp.ravel()); sizes[0] = 10 ** 9
        small = [j for j in range(1, len(sizes)) if 0 < sizes[j] < minpx]
        if not small:
            break
        j = min(small, key=lambda j: sizes[j]); m = comp == j
        nb = comp[binary_dilation(m) & ~m & inside]; nb = nb[nb > 0]
        if len(nb) == 0:
            comp[m] = 0; continue
        vals, cnt = np.unique(nb, return_counts=True)
        same = [(c, v) for v, c in zip(vals, cnt) if plane_of.get(v) == plane_of.get(j)]
        comp[m] = max(same)[1] if same else vals[np.argmax(cnt)]
    return comp, plane_of


def fit_roof(R, move=None, seed=0, detail=False, refine=True, regions=True, move_only=False):
    """Faces (drawn frame). `move`: the LiDAR's move onto the photo; found from the outline and the lines when None.
    `move_only`: the move alone (zeros where there is too little to find one), no faces."""
    rng = np.random.default_rng(seed)
    fail = lambda note, mv=np.zeros(2): np.array(mv, float) if move_only else (([R["od"]], dict(move=mv, planes=[], note=note)) if detail else [R["od"]])
    near = shapely.contains_xy(R["od"].buffer(3.0), R["pts"][:, 0], R["pts"][:, 1]) & (R["cls"] != 2)
    Pall = R["pts"][near].copy()
    if len(Pall) < 60:
        return fail("few returns")
    FR = Frame(R["od"]); od = FR.geom(R["od"])
    Q = FR.pts(Pall)
    high = above_ground(R, Pall) > 1.5
    cand = ransac_planes(Q, rng, max_planes=40)
    if not cand:
        return fail("no plane")
    planar = np.zeros(len(Q), bool)
    for k in cand:
        planar |= np.abs(k[0] * Q[:, 0] + k[1] * Q[:, 1] + k[2] - Q[:, 2]) <= RANSAC_TOL
    find = move is None
    if find:
        move, _ = move_by_outline(R, Pall[planar & high]) if (planar & high).sum() > 50 else (np.zeros(2), None)
    move = np.array(move, float)
    extra = np.zeros(2)
    reg = reader_regions(R) if regions else None
    for rnd in range(2 if (find and refine) else 1):
        mo = FR.vec(move)
        P = Q.copy(); P[:, :2] += mo
        G = Grid(od, P, cell=max(CELL, float(np.sqrt(od.area / 40000.0))))
        if len(G.P) < 60:
            return fail("few returns", move)
        xd, yd = FR.back_xy(*np.meshgrid(G.cx, G.cy))
        line = sample_px(R, line_map(R), xd, yd)
        start = [np.array([k[0], k[1], k[2] - k[0] * mo[0] - k[1] * mo[1]]) for k in cand]   # the planes, moved with the returns
        if reg is not None:
            Pd = Pall.copy(); Pd[:, :2] += move
            start += region_planes(R, FR, Pd, P, reg)
        log = []
        lab, planes = fit_labels(G, start, line, log)
        comp, plane_of = tidy(lab, G.inside, G.c, len(planes))
        if rnd == 0 and find and refine:
            extra, gain = move_by_lines(R, FR, creases(comp, plane_of, planes, G))
            if np.hypot(*extra) < 0.075:
                break
            move = move + extra
    if move_only:
        return move
    if STRONG > 0:
        comp, plane_of = strong_split(R, FR, G, comp, plane_of)
    if ISLAND_M2 > 0:
        comp, bumps = islands(comp, plane_of, G.inside, G.c)
    vec = vector_faces(comp, plane_of, planes, G, od) if VECTOR else None
    if vec is not None:
        polys = [FR.geom_back(p) for p in vec]
    else:
        big, c = crease_snap(comp, plane_of, planes, G)
        polys = [FR.geom_back(p) for p in polygons(big, c, G, od)]
    from src.line_reader import fill_edge
    faces = fill_edge(polys, R["od"], step=0.1) if polys else [R["od"]]
    if detail:
        cl = lab.ravel()[G.pc]; ok = np.zeros(len(cl), bool); sl = np.zeros(len(cl))
        for k, p in enumerate(planes):
            m = cl == k
            ok[m] = np.abs(p[0] * G.P[m, 0] + p[1] * G.P[m, 1] + p[2] - G.P[m, 2]) <= 0.10
            sl[m] = np.degrees(np.arctan(np.hypot(p[0], p[1])))
        feats = dict(fit=float(ok.mean()), slope=float(np.median(sl[cl < len(planes)])) if (cl < len(planes)).any() else 0.0,
                     density=float(len(G.P) / max(od.area, 1.0)), pieces=int(len(np.unique(comp[comp > 0]))))
        return faces, dict(feats=feats, vector=vec is not None, move=move, extra=extra, planes=planes, cand=len(start), log=log, lab=lab, G=G, FR=FR, line=line, comp=comp)
    return faces
