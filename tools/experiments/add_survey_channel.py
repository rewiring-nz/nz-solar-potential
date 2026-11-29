"""A copy of a reader training set with the surveyed outline as one more
input channel (the last): the building's LINZ outline as it lies, filled.

    add_survey_channel.py data/line_set/typed_set9 data/line_set/typed_set9s

The surveyed outline has the roof's shape but sits off the photo (right
within 0.5 m on 32 of 167 drawn roofs as it lies, 92 at its best position);
the reader's own edge map lies 0.5 m or more off the drawn edge on 18% of
the length it sees on unseen roofs. Given the outline as a picture, the
reader can place a known shape instead of finding one. Outlines come from
data/regions/*/building_outlines.geojson, then
data/line_set/survey_outlines.geojson; a roof with neither gets an empty
channel. Train with SOLAR_LINES_SURVEY=1 (tools/train_roof_lines.py).
"""
import sys, os, glob, json, numpy as np
from pathlib import Path
from shapely.geometry import shape
from shapely.affinity import affine_transform
from rasterio import features

src, out = Path(sys.argv[1]), Path(sys.argv[2])
want = {os.path.basename(f)[:-4] for k in ("hand", "vision") for f in glob.glob(f"{src}/{k}/*.npz")}
S = {}
for g in sorted(glob.glob("data/regions/*/building_outlines.geojson")) + glob.glob("data/line_set/survey_outlines.geojson"):
    for ft in json.load(open(g))["features"]:
        k = str(ft["properties"].get("building_id") or ft["properties"].get("id") or ft.get("id"))
        if k in want:
            S.setdefault(k, shape(ft["geometry"]))
for kind in ("hand", "vision"):
    (out / kind).mkdir(parents=True, exist_ok=True)
    n = miss = 0
    for f in sorted(glob.glob(f"{src}/{kind}/*.npz")):
        d = dict(np.load(f)); bid = os.path.basename(f)[:-4]
        mpp, b0, b1, b2, b3 = [float(v) for v in d["meta"][:5]]; size = d["weight"].shape[0]
        ch = np.zeros((size, size), np.uint8)
        if bid in S:
            o = affine_transform(S[bid], [size / (b2 - b0), 0, 0, -size / (b3 - b1), -b0 / (b2 - b0) * size, size + b1 / (b3 - b1) * size]).buffer(0)
            if not o.is_empty:
                ch = features.rasterize([o], out_shape=(size, size)).astype(np.uint8) * 255
        else:
            miss += 1
        d["image"] = np.dstack([d["image"], ch])
        np.savez_compressed(out / kind / f"{bid}.npz", **d); n += 1
    print(kind, n, "roofs,", miss, "without a surveyed outline", flush=True)
