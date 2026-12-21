"""Shared loading for the plane lab: one roof's saved reader maps, LiDAR returns and drawn faces, in known frames.

Inputs (ignored data, made on the build VM and copied here): data/stage_scores/reader_maps_21dec/<id>.npz (a
scorecard run with SOLAR_LINE_READER_DUMP), data/stage_scores/roofs140/<id>.npz (returns with class, photo crop)
and a scorecard label folder with <region>_drawn.json and readings/.

Frames: `true` is NZTM as the build writes faces (LiDAR frame). The photo sits at true - shift.
The reader's maps are pixels of the photo frame: x_px = (x - b0)/mpp, y_px = (b3 - y)/mpp.
"""
import json, os, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
os.environ.setdefault("SOLAR_LINE_STRAIGHT", "1"); os.environ.setdefault("SOLAR_LINE_PLANES", "1")
os.environ.setdefault("SOLAR_ST_KEEP_EDGE", "1")
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tools"))
import stage_scorecard as S
from shapely.geometry import Polygon
from shapely.affinity import affine_transform, translate
from shapely.ops import unary_union

NAMES = ["line", "core", "ridge", "valley", "cliff", "outline", "join", "roof"]
SS = ROOT / "data" / "stage_scores"
MAPS, ROOFS, LABEL = SS / "reader_maps_21dec", SS / "roofs140", SS / "dump_21dec"
_split = json.loads((ROOT / "data" / "roof_split.json").read_text())
ROOF = {str(r["id"]): dict(r, set=k) for k in ("tune", "test") for r in _split[k]}
_drawn = {}


def ids(which):
    return [i for i, r in ROOF.items() if r["set"] == which]


def load(i):
    r = ROOF[i]
    fd = LABEL / f"{r['region']}_drawn.json"
    if fd not in _drawn:
        _drawn[fd] = S._load(fd)
    D = [(p, s) for p, s in _drawn[fd][i]["facet"] if p.area >= S.MIN_FACE_M2]
    if not D or not (MAPS / f"{i}.npz").exists() or not (ROOFS / f"{i}.npz").exists():
        return None
    m = np.load(MAPS / f"{i}.npz"); q = np.load(ROOFS / f"{i}.npz")
    shift = json.loads((LABEL / "readings" / f"{i}.json").read_text()).get("shift") or [0, 0]
    *b, mpp = m["frame"]
    pts = q["pts"].astype(np.float64); pts[:, 0] += q["origin"][0]; pts[:, 1] += q["origin"][1]
    od = unary_union([p.buffer(0.15) for p, _ in D]).buffer(-0.15)
    if od.geom_type != "Polygon":
        od = max(od.geoms, key=lambda g: g.area)
    return dict(id=i, D=D, od=od, maps=m["maps"].astype(np.float32) / 255.0, b=b, mpp=float(mpp), shift=np.array(shift, float),
                pts=pts, cls=q["cls"], rgb=q["rgb"], rgb_tr=q["rgb_tr"], row=ROOF[i])


def to_px(g, R):
    """true-frame geometry -> map pixels."""
    b, mpp = R["b"], R["mpp"]
    g = translate(g, -R["shift"][0], -R["shift"][1])
    return affine_transform(g, [1 / mpp, 0, 0, -1 / mpp, -b[0] / mpp, b[3] / mpp])


def to_true(g, R):
    b, mpp = R["b"], R["mpp"]
    return translate(affine_transform(g, [mpp, 0, 0, -mpp, b[0], b[3]]), R["shift"][0], R["shift"][1])


def roof_points(R, pad=0.3):
    """Returns inside the drawn outline (true frame), ground left out."""
    import shapely
    g = R["od"].buffer(pad)
    p = R["pts"]
    m = shapely.contains_xy(g, p[:, 0], p[:, 1]) & (R["cls"] != 2)
    return p[m]


def height_raster(R, pts):
    """As line_reader.picture: nearest return's height above the low point on the map grid, 0 where none."""
    from scipy.spatial import cKDTree
    b, mpp = R["b"], R["mpp"]; n = R["maps"].shape[1]
    gx, gy = np.meshgrid(np.linspace(b[0] + mpp / 2, b[2] - mpp / 2, n), np.linspace(b[3] - mpp / 2, b[1] + mpp / 2, n))
    xy = pts[:, :2] - R["shift"]
    dist, idx = cKDTree(xy).query(np.c_[gx.ravel(), gy.ravel()], k=1)
    z = pts[idx, 2].reshape(n, n).astype(np.float32)
    z[dist.reshape(n, n) > 2.5] = np.nan
    base = np.nanpercentile(z, 5) if np.isfinite(z).any() else 0.0
    return np.where(np.isfinite(z), np.clip(z - base, 0.0, 10.0), 0.0).astype(np.float32)


def score(R, faces):
    """Scorecard row for faces (true frame polygons)."""
    return S.score_roof({"facet": R["D"], "panel": 0}, {"facet": [(f, None) for f in faces], "panel": 0})


def baseline_faces(R):
    """The live reader's faces inside the drawn outline, from the saved maps."""
    from src import line_graph as LG
    from src.line_reader import fill_edge
    edge = to_px(R["od"], R)
    h = height_raster(R, roof_points(R, 1.0))
    f = LG.faces_from_regions(R["maps"], NAMES, edge, height=h)
    f = fill_edge(f, edge, step=0.1 / R["mpp"])
    return [to_true(x, R) for x in f]
