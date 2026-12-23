"""    python tools/experiments/plane_lab/face_planes.py <tune|test> <reader_moved.json>

What the move does to the plane the build fits under each of the reader's faces: the share of a face's returns
within 0.1 m of its plane, and the plane's slope, with the returns as the build lays them and moved onto the
photo by the move fit.py finds (read from a reader_moved.py output). The faces are the reader's, from the saved
maps, inside the drawn outline."""
import json, sys
import numpy as np
import shapely
import common as F
import fit as FF


def planes(R, faces, move):
    P = F.roof_points(R, 1.0).copy(); P[:, :2] += move
    c = np.array([R["od"].centroid.x, R["od"].centroid.y, 0.0])
    out = []
    for f in faces:
        m = shapely.contains_xy(f, P[:, 0], P[:, 1])
        if f.area < 4 or m.sum() < 20:
            out.append(None); continue
        q = P[m] - c; k = FF.fit_plane(q)
        r = np.abs(q[:, 0] * k[0] + q[:, 1] * k[1] + k[2] - q[:, 2])
        out.append((float((r <= 0.10).mean()), float(np.degrees(np.arctan(np.hypot(k[0], k[1])))), f.area))
    return out


if __name__ == "__main__":
    moves = {i: r["move"] for i, r in json.load(open(sys.argv[2])).items()}
    rows = []; roofs = []
    for i in F.ids(sys.argv[1]):
        R = F.load(i)
        if R is None or i not in moves:
            continue
        faces = F.baseline_faces(R)
        a, b = planes(R, faces, np.zeros(2)), planes(R, faces, np.array(moves[i]))
        got = [(x[0], y[0], x[1], y[1], x[2]) for x, y in zip(a, b) if x and y]
        if got:
            g = np.array(got); w = g[:, 4]
            roofs.append((np.average(g[:, 0], weights=w), np.average(g[:, 1], weights=w))); rows += got
    g = np.array(rows); r = np.array(roofs)
    print(f"{len(r)} roofs, {len(g)} faces")
    print("returns within 0.1 m of their face's plane, a roof (area-weighted): as laid %.3f, moved %.3f (medians %.3f, %.3f)" % (r[:, 0].mean(), r[:, 1].mean(), np.median(r[:, 0]), np.median(r[:, 1])))
    up, dn = int((r[:, 1] > r[:, 0] + .02).sum()), int((r[:, 1] < r[:, 0] - .02).sum())
    from scipy.stats import binomtest
    print(f"   better on {up} roofs, worse on {dn}, sign test p = {binomtest(up, up + dn).pvalue:.3g}")
    d = np.abs(g[:, 3] - g[:, 2])
    print("a face's slope changes by: median %.1f degrees, over 2 degrees on %.0f%% of faces, over 5 on %.0f%%" % (np.median(d), 100 * (d > 2).mean(), 100 * (d > 5).mean()))
