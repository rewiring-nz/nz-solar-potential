"""The move that lays a roof's LiDAR returns on the photo (SOLAR_LIDAR_MOVE, off by default: a trial).

THE RULE. After a roof is read, its returns are moved once more, by the move that (1) puts most roof-high
planar returns inside the roof's edge and (2) lays the meeting lines of the planes fitted to them on the
reader's line map. The reading is stored with that slide, so every later step that sets returns against the
read faces (a face's plane and tilt, the returns' say on which faces stand, obstructions) has them in place.

THE MEASUREMENT. Planes fitted to the returns under drawn faces meet 0.39 m from the drawn edges at the
median; one move a roof (0.66 m at the median) brings that to 0.11 m, and this finder is 0.15 m off that move
at the median on 25 tuning roofs with the drawn outline as the edge, 0.57 m with no move (BACKLOG.md, 22 Dec).
Under the reader's own faces, the returns within 0.1 m of their face's plane go from 63% to 70% of a roof
(better on 50 of 98 tuning roofs, worse on 9; unseen 16 and 5 of 33) and a face's tilt changes by over
2 degrees on a third of faces. The reader's lines do not change with it (lines right 36 and 38 of 98).

THE REASON. The LiDAR and the photo are in different frames and the drawing shift the reader starts from
does not close the gap; the returns and the reader's own maps do, at about a second a roof.

The finder is the plane lab's (tools/experiments/plane_lab/fit.py), used as it was measured. Roofs over
MAX_M2 are left as they are: the lab left them out and the fit's time grows with area.
"""
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
# 0: off. 1: the reading's slide takes the move.
USE = int(os.environ.get("SOLAR_LIDAR_MOVE", "0"))
MAX_M2 = 1500.0
MIN_MOVE_M = 0.075
MAX_MOVE_M = 2.1          # the finder's reach (1.5 m by the outline, 0.6 m by the lines)


def found(edge, roof_pts, ground_pts, maps, b, mpp):
    """(dx, dy) to add to the returns, all arguments in the frame the roof was read in: `edge` the roof's
    edge, `roof_pts` its returns (N 3), `ground_pts` ground returns around it (N 3, may be empty), `maps`
    the reader's maps (C H W, 0..1) with bounds `b` and metres a pixel `mpp`. None where there is no move to
    make (too large a roof, too few returns, a move under MIN_MOVE_M)."""
    if edge is None or edge.is_empty or edge.geom_type != "Polygon" or edge.area > MAX_M2:
        return None
    lab = str(ROOT / "tools" / "experiments" / "plane_lab")
    for q in (str(ROOT), str(ROOT / "tools"), lab):
        if q not in sys.path:
            sys.path.insert(0, q)
    import fit as FF
    g = np.empty((0, 3)) if ground_pts is None else np.asarray(ground_pts, float).reshape(-1, 3)
    R = dict(od=edge, pts=np.vstack([np.asarray(roof_pts, float), g]),
             cls=np.r_[np.full(len(roof_pts), 6), np.full(len(g), 2)],
             maps=np.asarray(maps, np.float32), b=list(b), mpp=float(mpp), shift=np.zeros(2))
    mv = np.asarray(FF.fit_roof(R, move_only=True), float)
    d = float(np.hypot(*mv))
    if not np.isfinite(d) or d < MIN_MOVE_M or d > MAX_MOVE_M:
        return None
    return float(mv[0]), float(mv[1])
