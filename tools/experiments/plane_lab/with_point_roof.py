"""    python tools/experiments/plane_lab/with_point_roof.py <tune|test> <out.json> <run.json>

The build's own point roof (src/point_roof.py) run on the saved returns inside the drawn outline, scored like
run.py's rows: with its own slide onto the returns, and with the move found from the outline and the reader's lines."""
import json, sys, time
import numpy as np
import common as F
import fit as FF
from shapely.affinity import translate
from src import point_roof as PR

class Fake:
    def __init__(self, R): self.R = R
    def _tiles_overlapping(self, *a): return ["one"]
    def _load_tile(self, path):
        p = self.R["pts"]; return p[:, 0], p[:, 1], p[:, 2], self.R["cls"]

def faces_pr(R, move=None):
    PR._PC = Fake(R)
    if move is None:
        rec = PR.reconstruct(int(R["id"]), R["od"])
        dx, dy = rec["shift"]
    else:
        dx, dy = -move[0], -move[1]
        rec = PR.reconstruct(int(R["id"]), translate(R["od"], dx, dy), slide=False)
    fs = [translate(f["poly"], -dx, -dy).intersection(R["od"]).buffer(0) for f in rec["faces"]]
    out = []
    for f in fs:
        out += [g for g in getattr(f, "geoms", [f]) if g.geom_type == "Polygon" and g.area > 0.5]
    return out, (dx, dy)

def one(i):
    R = F.load(i)
    if R is None or R["od"].area > 1500: return None
    try:
        f1, sh = faces_pr(R)
        _, det = FF.fit_roof(R, detail=True)
        f2, _ = faces_pr(R, det["move"])
    except Exception as e:
        import traceback; traceback.print_exc(); return None
    return i, {"own": F.score(R, f1) if f1 else None, "moved": F.score(R, f2) if f2 else None, "slide": [-sh[0], -sh[1]], "move": [float(x) for x in det["move"]]}

if __name__ == "__main__":
    import multiprocessing as mp
    which, out, run = sys.argv[1], sys.argv[2], sys.argv[3]       # set, output json, a run.py output for the same set
    with mp.get_context("fork").Pool(8) as pool:
        rows = dict(x for x in pool.imap_unordered(one, F.ids(which)) if x)
    json.dump(rows, open(out, "w"), indent=1)
    base = new = json.load(open(run))
    ids = [i for i in rows if i in base and rows[i]["own"] and rows[i]["moved"]]
    def line(name, v):
        print(f"{name:34s} lines right {sum(x['ok']['lines'] for x in v):2d} faces right {sum(x['ok']['faces'] for x in v):2d} found {np.mean([x['line_found'] for x in v]):.3f} real {np.mean([x['line_real'] for x in v]):.3f} overlap {np.mean([x['face_iou'] for x in v]):.3f}")
    print(len(ids), "roofs")
    line("reader faces (live reading)", [base[i]["base"] for i in ids])
    line("point roof, its own slide", [rows[i]["own"] for i in ids])
    line("point roof, move from outline+lines", [rows[i]["moved"] for i in ids])
    line("prototype (planes + lines)", [new[i]["new"] for i in ids])
    m = lambda x: min(x["line_found"], x["line_real"])
    a = np.array([m(rows[i]["own"]) for i in ids]); b = np.array([m(rows[i]["moved"]) for i in ids])
    print("point roof, new move vs own slide (worst of found/real): better on", int((b > a + .02).sum()), "worse on", int((b < a - .02).sum()))
    a = np.array([rows[i]["own"]["face_iou"] for i in ids]); b = np.array([rows[i]["moved"]["face_iou"] for i in ids])
    print("   face overlap: better on", int((b > a + .02).sum()), "worse on", int((b < a - .02).sum()))
    d = np.array([np.hypot(rows[i]["slide"][0] - rows[i]["move"][0], rows[i]["slide"][1] - rows[i]["move"][1]) for i in ids])
    print("its slide and the new move differ by: median %.2f m, over 0.5 m on %d" % (np.median(d), (d > .5).sum()))
