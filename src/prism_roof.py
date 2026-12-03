"""A roof read from its section: faces from the profile of the LiDAR returns.

THE RULE. Many roofs are prisms: one section, carried along the building.
Seen along the ridges, every return of such a roof falls on one broken line,
and the breaks of that line are the roof's ridges, valleys and steps. So the
returns are projected onto the axis across the building, the broken line
that explains them is fitted (the fewest straight pieces that leave no
metre-wide strip misfitted by PEN_M), and each piece becomes a face: the
strip of the outline under it, with the piece's own slope as its plane. The
line between two faces is where their two pieces meet, so it is placed by
every return of both faces, not by the pixels of a photo or a 1 m surface.

THE MEASUREMENT (4 Dec 2026). Steep roofs are where the line reader fails:
of 346 roofs with half their faces at 45 degrees or more, 151 (44%) have 40%
or more of the roof off the survey (tools/roof_fit.py), against 10% of the
other 38,442. On a face at 57 degrees a seam drawn 0.5 m to one side is 0.77
m off the roof in height, and the teeth of 25 Stanley Street (#5371147: five
gabled bays, each slope 2 m wide in plan) are narrower than the reader's and
the 1 m surface's resolution: two of its five ridges were missed and panels
were laid across them. Its 740 returns, 4.6 a square metre, draw the section
cleanly: every ridge and valley is a sharp corner of the profile.

THE REASON it is a second reading and not a repair of the first: the
section either explains the roof or it does not, and that is measured, on
the returns, for both readings. The profile's faces replace the reader's
only when the roof is a prism (MIN_SHARE of the returns within TOL_M of the
profile), steep (STEEP_SHARE of it at 27 degrees or more) and the reader's
faces, each with its best plane, explain clearly fewer of the returns
(GAIN). A hip roof, an L-shaped one or one with dormers is not a prism and
keeps the reader's faces; so does a shallow or flat roof.

SOLAR_PRISM_ROOF=1 turns it on (tools/line_reader_faces.py); off by default.
"""
import math
import os

import numpy as np

USE = os.environ.get("SOLAR_PRISM_ROOF", "0") == "1"

BIN_M = 0.25           # width of a profile bin across the building
TOL_M = 0.25           # a return this close to the profile (or a face's plane) is explained
CAP_M = 0.6            # a return this far from its bin's median (plus the bin's own rise) is not roof: a chimney does not bend the line
MAX_BINS = 160         # bins across one building
PEN_M = 0.10           # a break must take this much mean misfit off a metre-wide strip
MIN_PIECE_M = 0.75     # the narrowest face: three bins
MIN_SHARE = 0.85       # of the returns explained, for the roof to be a prism
GAIN = 0.10            # ...and this much more than the reader's faces explain
MIN_RETURNS = 60
MIN_PER_M2 = 1.5
WALL = math.tan(math.radians(62))   # a steeper piece is a step between two faces, not a face (point_roof.MAX_SLOPE)
SAME_DEG = 12.0        # neighbouring pieces this close in pitch, and level where they meet, are one face
# ONLY A STEEP ROOF IS TAKEN FROM ITS SECTION. A line the reader draws 0.5 m
# to one side is tan(pitch) x 0.5 m off the roof in height: under TOL_M below
# 27 degrees, so on a shallow roof the reader's faces fit wherever its lines
# fall and the section has nothing to correct. On a flat roof it does harm:
# the section cuts a face at every level and round every raised lantern, which
# the markup draws as one face with an obstruction. Of the 181 drawn roofs
# (4 Dec 2026) the section took three without this rule and two came out
# wrong, both flat town-centre roofs drawn as 2 faces and built as 4
# (#5372590: three flat levels; #5370320: a flat roof with a raised ridge
# along its middle, line F 1.00 to 0.00 on each).
STEEP = 0.5            # tan of the pitch where a 0.5 m line error is TOL_M of height: 26.6 degrees
STEEP_SHARE = 0.5      # of the section's roof area on pieces at least that steep
MEET_M = 0.6           # two pieces meet at their crossing when it lies this close to the break


def _wall_dirs(poly):
    """Wall directions (degrees mod 180), longest first: the candidate ridge directions."""
    c = np.array(poly.exterior.coords)
    d = c[1:] - c[:-1]
    ln = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    dirs = []
    for a, l in sorted(zip(ang, ln), key=lambda t: -t[1]):
        if l >= 1.0 and all(min(abs(a - b), 180 - abs(a - b)) > 8 for b in dirs):
            dirs.append(float(a))
    return dirs[:3]


def _fit(s, z):
    """Least-squares line z = m s + c, made robust by one pass that drops the far returns."""
    if len(s) < 2 or np.ptp(s) < 1e-6:
        return 0.0, float(np.median(z)) if len(z) else 0.0
    m, c = np.polyfit(s, z, 1)
    r = np.abs(z - (m * s + c))
    keep = r <= max(TOL_M, 2.0 * np.median(r))
    if keep.sum() >= max(3, 0.5 * len(s)) and np.ptp(s[keep]) > 1e-6:
        m, c = np.polyfit(s[keep], z[keep], 1)
    return float(m), float(c)


def fit_profile(s, z):
    """The broken line through (s, z): [(s0, s1, m, c)], pieces in order of s.

    Dynamic programme over bins across the building: the cost of a piece is
    its returns times their RMS misfit to their own least-squares line (from
    running sums, so a piece costs nothing to price), and each piece costs
    PEN_M of misfit over a metre-wide strip, so a break is made only where it
    explains the roof. Returns far from their bin's median (a chimney, a
    flue) are left out of the fit. Bins are BIN_M wide, wider on a building
    over MAX_BINS of them: the first version priced each piece with its own
    fit and took 2 s a roof (4 Dec 2026).
    """
    order = np.argsort(s)
    s, z = s[order], z[order]
    width = max(s[-1] - s[0], BIN_M)
    step = max(BIN_M, width / MAX_BINS)
    lo = s[0] - 1e-6
    n = max(1, int(math.ceil((s[-1] - lo) / step)))
    which = np.minimum(((s - lo) / step).astype(int), n - 1)
    med = np.full(n, np.nan)
    for k in np.unique(which):
        med[k] = np.median(z[which == k])
    keep = np.abs(z - med[which]) <= CAP_M + abs(step) * WALL
    sk, zk, wk = s[keep] - s[0], z[keep], which[keep]
    def run(v):
        out = np.zeros(n + 1)
        np.add.at(out, wk + 1, v)
        return np.cumsum(out)
    N, Sx, Sz, Sxx, Sxz, Szz = run(np.ones(len(sk))), run(sk), run(zk), run(sk * sk), run(sk * zk), run(zk * zk)
    k_min = max(1, int(math.ceil(MIN_PIECE_M / step - 1e-9)))
    pen = PEN_M * len(sk) / max(width, 1.0)
    best = np.full(n + 1, np.inf)
    back = np.zeros(n + 1, dtype=int)
    best[0] = 0.0
    for j in range(1, n + 1):
        i = np.arange(0, j)
        ok = (j - i >= k_min) | ((i == 0) & (j == n))
        cnt = N[j] - N[i]
        with np.errstate(divide="ignore", invalid="ignore"):
            mx, mz = (Sx[j] - Sx[i]) / cnt, (Sz[j] - Sz[i]) / cnt
            vxx = (Sxx[j] - Sxx[i]) - cnt * mx * mx
            vxz = (Sxz[j] - Sxz[i]) - cnt * mx * mz
            vzz = (Szz[j] - Szz[i]) - cnt * mz * mz
            sse = np.where(vxx > 1e-9, vzz - vxz * vxz / vxx, vzz)
        sse = np.where(cnt > 2, np.maximum(sse, 0.0), 0.0)
        v = np.where(ok, best[i] + np.sqrt(sse * np.maximum(cnt, 0.0)) + pen, np.inf)
        k = int(np.argmin(v))
        best[j], back[j] = v[k], k
    cuts, j = [], n
    while j > 0:
        cuts.append((back[j], j))
        j = back[j]
    out = []
    for i, j in reversed(cuts):
        a, b = lo + step * i, lo + step * j
        k = (s >= a) & (s <= b) & keep
        m, c = _fit(s[k], z[k]) if k.sum() >= 3 else (0.0, float(np.nanmedian(med[i:j])) if j > i else 0.0)
        out.append([a, b, m, c])
    # two pieces of one slope are one face: neighbours within SAME_DEG of each
    # other and level at the break are fitted again as one (the first slope of
    # 25 Stanley Street came out as 48 and 57 degrees, its eave returns ragged)
    i = 0
    while i < len(out) - 1:
        a, b = out[i], out[i + 1]
        turn = abs(math.degrees(math.atan(a[2]) - math.atan(b[2])))
        gap = abs((a[2] * a[1] + a[3]) - (b[2] * a[1] + b[3]))
        if turn <= SAME_DEG and gap <= TOL_M:
            k = (s >= a[0]) & (s <= b[1]) & keep
            m, c = _fit(s[k], z[k])
            out[i:i + 2] = [[a[0], b[1], m, c]]
        else:
            i += 1
    # two pieces meet where their lines cross, when that is at the break
    for a, b in zip(out[:-1], out[1:]):
        if abs(a[2] - b[2]) > 1e-6:
            x = (b[3] - a[3]) / (a[2] - b[2])
            if abs(x - a[1]) <= MEET_M:
                a[1] = b[0] = x
    return [tuple(p) for p in out]


def _explained(pieces, s, z):
    r = np.full(len(s), np.inf)
    for s0, s1, m, c in pieces:
        k = (s >= s0 - 1e-9) & (s <= s1 + 1e-9)
        r[k] = np.minimum(r[k], np.abs(z[k] - (m * s[k] + c)))
    return r <= TOL_M


def faces_explain(faces, pts):
    """Share of the returns over `faces` that lie within TOL_M of their face's best plane."""
    import shapely
    hit = total = 0
    for f in faces:
        k = shapely.contains_xy(f, pts[:, 0], pts[:, 1])
        n = int(k.sum())
        total += n
        if n < 4:
            continue
        p = pts[k] - np.array([f.centroid.x, f.centroid.y, 0.0])
        A = np.column_stack([p[:, 0], p[:, 1], np.ones(n)])
        coef = np.linalg.lstsq(A, p[:, 2], rcond=None)[0]
        r = np.abs(p[:, 2] - A @ coef)
        keep = r <= max(TOL_M, 2.0 * np.median(r))
        if keep.sum() >= 4:
            coef = np.linalg.lstsq(A[keep], p[keep, 2], rcond=None)[0]
            r = np.abs(p[:, 2] - A @ coef)
        hit += int((r <= TOL_M).sum())
    return hit / total if total else 0.0


def read(poly, pts):
    """The roof as a prism, or None: {"faces", "planes", "share", "dir", "pieces"}.

    `poly` is the roof edge and `pts` its returns (N x 3), in one frame.
    Planes are (a, b, c) with z = a x + b y + c in that frame.
    """
    import shapely
    from shapely.geometry import Polygon
    if poly.geom_type != "Polygon" or pts is None or len(pts) < MIN_RETURNS:
        return None
    on = shapely.contains_xy(poly, pts[:, 0], pts[:, 1])
    p = pts[on]
    if len(p) < max(MIN_RETURNS, MIN_PER_M2 * poly.area):
        return None
    cx, cy = poly.centroid.x, poly.centroid.y
    best = None
    for ang in _wall_dirs(poly):
        d = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])     # along the ridges
        nrm = np.array([-d[1], d[0]])                                                 # across them
        s = (p[:, 0] - cx) * nrm[0] + (p[:, 1] - cy) * nrm[1]
        pieces = fit_profile(s, p[:, 2])
        share = float(_explained(pieces, s, p[:, 2]).mean())
        if best is None or share > best[0]:
            best = (share, ang, d, nrm, pieces)
    if best is None or best[0] < MIN_SHARE:
        return None
    share, ang, d, nrm, pieces = best
    reach = 2.0 * math.hypot(*np.subtract(poly.bounds[2:], poly.bounds[:2]))
    c0 = np.array([cx, cy])
    ext = np.array(poly.exterior.coords)
    es = (ext[:, 0] - cx) * nrm[0] + (ext[:, 1] - cy) * nrm[1]
    faces, planes = [], []
    last = len(pieces) - 1
    for i, (s0, s1, m, c) in enumerate(pieces):
        if abs(m) > WALL:
            continue                                   # a step: the faces either side keep their own edges
        a0 = es.min() - 0.01 if i == 0 else s0         # the outer faces run out to the roof edge
        a1 = es.max() + 0.01 if i == last else s1
        strip = Polygon([c0 + a0 * nrm - reach * d, c0 + a1 * nrm - reach * d,
                         c0 + a1 * nrm + reach * d, c0 + a0 * nrm + reach * d])
        g = poly.intersection(strip).buffer(0)
        for q in (g.geoms if hasattr(g, "geoms") else [g]):
            if q.geom_type == "Polygon" and q.area >= 1.0:
                faces.append(q)
                planes.append((m * nrm[0], m * nrm[1], c - m * (cx * nrm[0] + cy * nrm[1])))
    if not faces:
        return None
    return {"faces": faces, "planes": planes, "share": share, "dir": ang, "pieces": pieces}


def choose(poly, pts, reader_faces):
    """(faces, note): the profile's faces where the roof is a prism and they
    explain GAIN more of the returns than the reader's; else the reader's."""
    r = read(poly, pts)
    if r is None:
        return reader_faces, None
    import shapely
    on = pts[shapely.contains_xy(poly, pts[:, 0], pts[:, 1])]
    theirs = faces_explain(reader_faces, on) if reader_faces else 0.0
    area = sum(f.area for f in r["faces"])
    steep = sum(f.area for f, (a, b, _) in zip(r["faces"], r["planes"]) if math.hypot(a, b) >= STEEP) / max(area, 1e-9)
    if r["share"] < theirs + GAIN or steep < STEEP_SHARE:
        return reader_faces, {"prism": False, "share": round(r["share"], 3), "reader": round(theirs, 3), "steep": round(steep, 2)}
    return r["faces"], {"prism": True, "share": round(r["share"], 3), "reader": round(theirs, 3), "steep": round(steep, 2),
                        "dir": round(r["dir"], 1), "pieces": len(r["pieces"])}
