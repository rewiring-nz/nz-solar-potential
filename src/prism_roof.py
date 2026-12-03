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
profile) and the reader's faces, each with its best plane, explain clearly
fewer of them (GAIN). A hip roof, an L-shaped one or one with dormers is not
a prism and keeps the reader's faces.

SOLAR_PRISM_ROOF=1 turns it on (tools/line_reader_faces.py); off by default.
"""
import math
import os

import numpy as np

USE = os.environ.get("SOLAR_PRISM_ROOF", "0") == "1"

BIN_M = 0.25           # width of a profile bin across the building
TOL_M = 0.25           # a return this close to the profile (or a face's plane) is explained
CAP_M = 0.6            # the most one return can cost: a chimney's returns do not bend the line
PEN_M = 0.10           # a break must take this much mean misfit off a metre-wide strip
MIN_PIECE_M = 0.75     # the narrowest face: three bins
MIN_SHARE = 0.85       # of the returns explained, for the roof to be a prism
GAIN = 0.10            # ...and this much more than the reader's faces explain
MIN_RETURNS = 60
MIN_PER_M2 = 1.5
WALL = math.tan(math.radians(62))   # a steeper piece is a step between two faces, not a face (point_roof.MAX_SLOPE)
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

    Dynamic programme over bins of BIN_M: the cost of a piece is its returns'
    misfit (capped at CAP_M each), and each piece costs PEN_M of misfit over
    a metre-wide strip, so a break is made only where it explains the roof.
    """
    order = np.argsort(s)
    s, z = s[order], z[order]
    lo = math.floor(s[0] / BIN_M) * BIN_M
    n = max(1, int(math.ceil((s[-1] - lo) / BIN_M + 1e-9)))
    edges = np.searchsorted(s, lo + BIN_M * np.arange(n + 1))
    edges[-1] = len(s)
    k_min = max(1, int(round(MIN_PIECE_M / BIN_M)))
    pen = PEN_M * len(s) / max(BIN_M * n, 1.0)
    cost = {}

    def piece(i, j):                               # bins i..j-1
        if (i, j) not in cost:
            a, b = edges[i], edges[j]
            if b - a < 3:
                cost[(i, j)] = (0.0, 0.0, float(np.median(z[a:b])) if b > a else 0.0)
            else:
                m, c = _fit(s[a:b], z[a:b])
                cost[(i, j)] = (float(np.minimum(np.abs(z[a:b] - (m * s[a:b] + c)), CAP_M).sum()), m, c)
        return cost[(i, j)]

    best = [math.inf] * (n + 1)
    back = [0] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(0, j):
            if j - i < k_min and not (i == 0 and j == n):
                continue
            if best[i] == math.inf:
                continue
            v = best[i] + piece(i, j)[0] + pen
            if v < best[j]:
                best[j], back[j] = v, i
    if best[n] == math.inf:
        return [(lo, lo + BIN_M * n, *piece(0, n)[1:])]
    cuts, j = [], n
    while j > 0:
        cuts.append((back[j], j))
        j = back[j]
    out = []
    for i, j in reversed(cuts):
        _, m, c = piece(i, j)
        out.append([lo + BIN_M * i, lo + BIN_M * j, m, c])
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
    if r["share"] < theirs + GAIN:
        return reader_faces, {"prism": False, "share": round(r["share"], 3), "reader": round(theirs, 3)}
    return r["faces"], {"prism": True, "share": round(r["share"], 3), "reader": round(theirs, 3),
                        "dir": round(r["dir"], 1), "pieces": len(r["pieces"])}
