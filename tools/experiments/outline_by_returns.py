"""Choose among the reader's edges by the LiDAR returns (experiment; nothing in the build).

    python tools/experiments/outline_by_returns.py <tune|test> [--lam 0.5]

tools/experiments/outline_lab.py found that the best of three edges for each roof (the surveyed outline with
the photo shift, the reader's own roof area, the surveyed outline slid onto the edge map) would be right on 61
of 100 tuning roofs against 46 for the live choice, and that no measure from the reader's maps picks them.
This tries a measure from the returns: each edge is scored after the LiDAR's best move onto it
(plane_lab fit.move_by_outline) by the share of roof-high planar returns inside it, less the share in the
1.5 m band outside it, less LAM times the share of its area with no such return within 0.5 m.

Never run on the test roofs while fixing the rule."""
import argparse, json, sys
from pathlib import Path
import numpy as np
import shapely
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "experiments" / "plane_lab")); sys.path.insert(0, str(ROOT / "tools" / "experiments"))
import common as F
import fit as FF
import outline_lab as OL
from shapely.ops import unary_union

KINDS = ("given", "own", "fit")


def features(R, edge, P):
    """(inside share, band share, empty share of the edge's area) after the best move of the returns P."""
    from scipy.spatial import cKDTree
    mv, _ = FF.move_by_outline(dict(R, od=edge), P)
    Q = P[:, :2] + mv
    ins = shapely.contains_xy(edge, Q[:, 0], Q[:, 1])
    band = shapely.contains_xy(edge.buffer(1.5), Q[:, 0], Q[:, 1]) & ~ins
    x0, y0, x1, y1 = edge.bounds
    gx, gy = np.meshgrid(np.arange(x0 + .25, x1, .5), np.arange(y0 + .25, y1, .5))
    cell = shapely.contains_xy(edge, gx.ravel(), gy.ravel())
    c = np.c_[gx.ravel(), gy.ravel()][cell]
    d = cKDTree(Q).query(c, k=1)[0] if len(c) and len(Q) else np.ones(len(c))
    return float(ins.mean()), float(band.mean()), float((d > 0.5).mean()) if len(c) else 1.0


def one(i):
    R = F.load(i)
    if R is None:
        return None
    d = np.load(F.MAPS / f"{i}.npz")
    cand, (b, mpp) = OL.candidates(d, {"lo": 0.35, "hi": 0.65})
    cand = {k: OL.to_m(g, b, mpp, R["shift"]) for k, g in cand.items() if k in KINDS + ("live",)}
    near = shapely.contains_xy(unary_union(list(cand.values())).buffer(3.0), R["pts"][:, 0], R["pts"][:, 1]) & (R["cls"] != 2)
    Pall = R["pts"][near]
    row = {k: dict(OL.outline_row(R["od"], g)) for k, g in cand.items()}
    if len(Pall) < 60:
        return i, row
    rng = np.random.default_rng(0)
    c0 = Pall[:, :2].mean(0); Q = Pall.copy(); Q[:, :2] -= c0
    planes = FF.ransac_planes(Q, rng, max_planes=40)
    planar = np.zeros(len(Q), bool)
    for k in planes:
        planar |= np.abs(k[0] * Q[:, 0] + k[1] * Q[:, 1] + k[2] - Q[:, 2]) <= FF.RANSAC_TOL
    P = Pall[planar & (FF.above_ground(R, Pall) > 1.5)]
    if len(P) < 50:
        return i, row
    for k in KINDS:
        if k in cand:
            row[k]["feat"] = features(R, cand[k], P)
    return i, row


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("set"); ap.add_argument("--lam", type=float, nargs="*", default=[0, .25, .5, 1, 2]); ap.add_argument("--out")
    a = ap.parse_args()
    import multiprocessing as mp
    with mp.get_context("fork").Pool(8) as pool:
        rows = dict(x for x in pool.imap_unordered(one, F.ids(a.set)) if x)
    if a.out:
        json.dump(rows, open(a.out, "w"), indent=1)
    live = [r["live"] for r in rows.values()]
    print(len(rows), "roofs; live choice right", sum(x["right"] for x in live), " best of three right", sum(any(r[k]["right"] for k in KINDS if k in r) for r in rows.values()),
          " with a returns score:", sum(any("feat" in r[k] for k in KINDS if k in r) for r in rows.values()))
    for lam in a.lam:
        pick = []
        for r in rows.values():
            c = [(r[k]["feat"][0] - r[k]["feat"][1] - lam * r[k]["feat"][2], k) for k in KINDS if k in r and "feat" in r[k]]
            pick.append(r[max(c)[1]] if c else r["live"])
        up = sum(p["iou"] > l["iou"] + .01 for p, l in zip(pick, live)); dn = sum(p["iou"] < l["iou"] - .01 for p, l in zip(pick, live))
        print(f"  lam {lam:4.2f}: right {sum(p['right'] for p in pick):3d}  median overlap {np.median([p['iou'] for p in pick]):.3f} (live {np.median([l['iou'] for l in live]):.3f})  overlap better on {up}, worse on {dn}")
