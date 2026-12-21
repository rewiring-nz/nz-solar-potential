"""Run the plane fit and the live reader's faces on roofs; score both; optionally render."""
import argparse, json, sys, time
import numpy as np
import common as F
import fit as FF


def render(R, sets, path):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rgb = np.moveaxis(R["rgb"], 0, -1); t = R["rgb_tr"]
    ext = [t[2], t[2] + t[0] * rgb.shape[1], t[5] + t[4] * rgb.shape[0], t[5]]
    fig, ax = plt.subplots(1, len(sets), figsize=(6 * len(sets), 6))
    sh = R["shift"]
    for a, (name, faces, col) in zip(np.atleast_1d(ax), sets):
        a.imshow(rgb, extent=ext)
        for f in faces:
            for g in getattr(f, "geoms", [f]):
                x, y = g.exterior.xy
                a.plot(np.array(x) - sh[0], np.array(y) - sh[1], color=col, lw=1.6)
        b = R["od"].bounds
        a.set_xlim(b[0] - 2, b[2] + 2); a.set_ylim(b[1] - 2, b[3] + 2); a.set_title(name, fontsize=10); a.axis("off")
    fig.tight_layout(); fig.savefig(path, dpi=80); plt.close(fig)


MOVES = {}
MAXM2 = 1500


def one(job):
    i, rend, nobase = job
    R = F.load(i)
    if R is None or R['od'].area > MAXM2:
        return None
    t0 = time.time()
    try:
        faces, det = FF.fit_roof(R, detail=True, move=MOVES.get(i) if MOVES else None)
    except Exception as e:
        import traceback; traceback.print_exc()
        return None
    new = F.score(R, faces)
    base_faces = [] if nobase else F.baseline_faces(R)
    base = F.score(R, base_faces) if base_faces else None
    row = {"faces": [f.wkt for f in faces], "base_faces": [f.wkt for f in base_faces], "new": new, "base": base, "move": [float(x) for x in det["move"]], "planes": len(det.get("planes", [])), "vector": bool(det.get("vector")), "feats": det.get("feats"), "s": round(time.time() - t0, 1), "cls": R["row"].get("cls")}
    f = lambda r: "-" if r is None else f"faces {r['faces_built']:2d}/{r['faces_drawn']:2d} found {r['line_found']:.2f} real {r['line_real']:.2f} ridge {r['ridge_err_m']:.2f} match {r['faces_matched']} {'L' if r['ok']['lines'] else '.'}{'F' if r['ok']['faces'] else '.'}"
    print(i, str(R["row"].get("cls"))[:4], "| live", f(base), "| new", f(new), "| move %.1f,%.1f" % tuple(det["move"]), row["s"], flush=True)
    if rend:
        render(R, [("drawn", [p for p, _ in R["D"]], "#00e5ff"), ("live reader", base_faces, "#ffd400"), ("planes together", faces, "#ff4dd2")], f"{rend}/{i}.png")
    return i, row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", nargs="*"); ap.add_argument("--set", default="tune")
    ap.add_argument("--render"); ap.add_argument("--out"); ap.add_argument("--no-base", action="store_true"); ap.add_argument("--jobs", type=int, default=8); ap.add_argument("--moves"); ap.add_argument("--max-m2", type=float, default=1500)
    a = ap.parse_args()
    ids = a.ids or F.ids(a.set)
    global MAXM2
    MAXM2 = a.max_m2
    if a.moves:
        MOVES.update({k: v for k, v in json.load(open(a.moves)).items()})
        ids = [i for i in ids if i in MOVES]
    import multiprocessing as mp
    with mp.get_context("fork").Pool(a.jobs) as pool:
        rows = dict(x for x in pool.imap_unordered(one, [(i, a.render, a.no_base) for i in ids]) if x)
    for k in ("base", "new"):
        v = [r[k] for r in rows.values() if r[k]]
        if v:
            print(f"{k:5s} n {len(v)}  lines right {sum(x['ok']['lines'] for x in v)}  faces right {sum(x['ok']['faces'] for x in v)}  both {sum(x['ok']['lines'] and x['ok']['faces'] for x in v)}"
                  f"  mean found {np.mean([x['line_found'] for x in v]):.3f} real {np.mean([x['line_real'] for x in v]):.3f} face iou {np.mean([x['face_iou'] for x in v]):.3f}")
    b = [(r["base"], r["new"]) for r in rows.values() if r["base"]]
    print("lines: gained", sum(n["ok"]["lines"] and not l["ok"]["lines"] for l, n in b), "lost", sum(l["ok"]["lines"] and not n["ok"]["lines"] for l, n in b),
          "| either right", sum(l["ok"]["lines"] or n["ok"]["lines"] for l, n in b))
    if a.out:
        json.dump(rows, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
