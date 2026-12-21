"""The true move of the LiDAR onto the drawing, per roof, and how close the estimates in fit.py get.

Planes are fitted to the returns under each drawn face; where two drawn faces share an edge their planes' meeting
line should lie on it. The move that best lays every such line on its drawn edge (least squares, two rounds) is
the roof's true move. On 39 tuning roofs with three creases or more it is 0.66 m at the median, and one move a
roof takes the creases from 0.39 m off the drawn edges (median) to 0.11 m."""
import json, sys
import numpy as np
import common as F
import fit as FF
import shapely

def oracle(R, t0=np.zeros(2), rounds=3):
    """Move t with drawn = lidar + t, iterated (faces pick their returns after the move)."""
    t = np.array(t0, float); n = 0; res = None
    for _ in range(rounds):
        P = R["pts"][R["cls"] != 2].copy(); P[:, :2] += t
        cx, cy = R["od"].centroid.x, R["od"].centroid.y
        fits = []
        for poly, _ in R["D"]:
            m = shapely.contains_xy(poly.buffer(-0.4), P[:, 0], P[:, 1])
            if m.sum() < 12: fits.append(None); continue
            q = np.c_[P[m, 0] - cx, P[m, 1] - cy, P[m, 2]]
            k = FF.fit_plane(q)
            if np.median(np.abs(q[:, 0] * k[0] + q[:, 1] * k[1] + k[2] - q[:, 2])) > 0.08: fits.append(None); continue
            fits.append(k)
        rows = []
        for a in range(len(R["D"])):
            for c in range(a + 1, len(R["D"])):
                if fits[a] is None or fits[c] is None: continue
                s = R["D"][a][0].buffer(0.1).intersection(R["D"][c][0].buffer(0.1))
                if s.is_empty or s.area < 0.2: continue
                xs, ys = s.minimum_rotated_rectangle.exterior.coords.xy
                e = sorted(((np.hypot(xs[j + 1] - xs[j], ys[j + 1] - ys[j]), j) for j in range(4))); j = e[-1][1]
                if e[-1][0] < 1.5: continue
                p0 = np.array([(xs[j] + xs[(j - 1) % 4]) / 2, (ys[j] + ys[(j - 1) % 4]) / 2]); p1 = np.array([(xs[j + 1] + xs[(j + 2) % 4]) / 2, (ys[j + 1] + ys[(j + 2) % 4]) / 2])
                d = fits[a] - fits[c]; g = np.hypot(d[0], d[1])
                if g < 0.15: continue
                u = (p1 - p0) / np.linalg.norm(p1 - p0); nrm = d[:2] / g
                if abs(u @ nrm) > 0.26: continue
                mid = (p0 + p1) / 2
                rows.append((nrm[0], nrm[1], (d[0] * (mid[0] - cx) + d[1] * (mid[1] - cy) + d[2]) / g, e[-1][0]))
        if len(rows) < 2: return None
        r = np.array(rows); w = np.sqrt(r[:, 3])
        # need two directions
        if np.linalg.matrix_rank(r[:, :2] * w[:, None], tol=0.3) < 2: return None
        dt, *_ = np.linalg.lstsq(r[:, :2] * w[:, None], r[:, 2] * w, rcond=None)
        t = t + dt; res = float(np.median(np.abs(r[:, :2] @ dt - r[:, 2]))); n = len(rows)
    return t, n, res

if __name__ == "__main__":
    # each tuning roof's true move beside the estimate, where the true move is trusted (4 creases, 0.15 m residual)
    import fit as FF
    rows = []
    for i in F.ids("tune"):
        R = F.load(i)
        if R is None or R["od"].area > 1500:
            continue
        o = oracle(R, rounds=2)
        if o is None or o[2] > 0.15 or o[1] < 4 or np.hypot(*o[0]) > 2:
            continue
        _, d0 = FF.fit_roof(R, detail=True, refine=False)
        _, d1 = FF.fit_roof(R, detail=True)
        rows.append((np.hypot(*o[0]), np.hypot(*(o[0] - d0["move"])), np.hypot(*(o[0] - d1["move"]))))
    r = np.array(rows)
    for k, n in ((0, "no move"), (1, "outline"), (2, "outline + lines")):
        print(f"{n:16s} median error {np.median(r[:, k]):.2f} m  within 0.25 m {np.mean(r[:, k] <= .25):.0%}  0.5 m {np.mean(r[:, k] <= .5):.0%}  ({len(r)} roofs)")
