"""    python tools/experiments/plane_lab/reader_moved.py <tune|test> <out.json>

The live reader's faces from the saved maps, with the LiDAR heights its plane check uses (line_graph.PLANES)
as the build lays them, and moved onto the photo by the move fit.py finds. The maps themselves are as saved:
the reader's own picture had the unmoved LiDAR in it, so this measures the plane check alone."""
import json, sys, time
import numpy as np
import common as F
import fit as FF
from src import line_graph as LG
from src.line_reader import fill_edge


def faces(R, move):
    P = F.roof_points(R, 1.0).copy()
    P[:, :2] += move
    edge = F.to_px(R["od"], R)
    f = LG.faces_from_regions(R["maps"], F.NAMES, edge, height=F.height_raster(R, P))
    return [F.to_true(x, R) for x in fill_edge(f, edge, step=0.1 / R["mpp"])]


def one(i):
    R = F.load(i)
    if R is None or R["od"].area > 1500:
        return None
    try:
        t0 = time.time()
        _, det = FF.fit_roof(R, detail=True)
        s = time.time() - t0
        mv = np.array(det["move"], float)
        return i, {"base": F.score(R, faces(R, np.zeros(2))), "moved": F.score(R, faces(R, mv)),
                   "move": [float(x) for x in mv], "s": round(s, 1)}
    except Exception:
        import traceback; traceback.print_exc()
        return None


if __name__ == "__main__":
    import multiprocessing as mp
    which, out = sys.argv[1], sys.argv[2]
    with mp.get_context("fork").Pool(8) as pool:
        rows = dict(x for x in pool.imap_unordered(one, F.ids(which)) if x)
    json.dump(rows, open(out, "w"), indent=1)
    ids = sorted(rows)

    def line(name, v):
        print(f"{name:26s} lines right {sum(x['ok']['lines'] for x in v):2d} faces right {sum(x['ok']['faces'] for x in v):2d} "
              f"found {np.mean([x['line_found'] for x in v]):.3f} real {np.mean([x['line_real'] for x in v]):.3f} overlap {np.mean([x['face_iou'] for x in v]):.3f}")
    print(len(ids), "roofs; fit seconds a roof: median %.1f, max %.1f" % (np.median([rows[i]["s"] for i in ids]), max(rows[i]["s"] for i in ids)))
    line("heights as laid", [rows[i]["base"] for i in ids])
    line("heights moved", [rows[i]["moved"] for i in ids])
    from scipy.stats import binomtest
    for name, fn in (("worst of found/real", lambda x: min(x["line_found"], x["line_real"])), ("face overlap", lambda x: x["face_iou"])):
        a = np.array([fn(rows[i]["base"]) for i in ids]); b = np.array([fn(rows[i]["moved"]) for i in ids])
        up, dn = int((b > a + .02).sum()), int((b < a - .02).sum())
        print(f"   {name}: better on {up}, worse on {dn}, sign test p = {binomtest(up, up + dn).pvalue if up + dn else 1:.2f}")
    print("   move: median %.2f m" % np.median([np.hypot(*rows[i]["move"]) for i in ids]))
