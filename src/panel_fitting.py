"""
Per roof facet: fit the maximum number of panels (config.PANEL_WIDTH_M x
PANEL_HEIGHT_M, 1.134 x 1.961 m), respecting an edge
setback.

The key subtlety: a facet's polygon (from roof_segmentation) is in
plan-view (map) coordinates, but a panel lying flush on a tilted roof
covers *more* roof surface than its plan-view footprint suggests -- the
dimension running up/down the slope is foreshortened in plan view by
cos(slope). Packing panels directly against the plan-view polygon would
under- or over-fit real panels.

Fix: "unroll" the facet into its own 2D on-surface coordinate frame
(u = along the ridge/contour direction, unaffected by tilt; v = up the
slope, plan-view length scaled by 1/cos(slope) to recover true surface
length), pack real panel-sized rectangles there, then map the fitted panel
corners back to plan-view world coordinates for output/mapping.

Panels are packed in uniform aligned rows (the way real installations are
racked), not general 2D bin-packing -- a handful of row/column start
offsets are tried per orientation (portrait/landscape) and the
best-fitting configuration is kept. This will sometimes miss a panel that
true irregular bin-packing could squeeze in; documented approximation,
not hidden.
"""

import sys
from pathlib import Path

import warnings

import math
import os

import numpy as np
from affine import Affine
from rasterio.features import rasterize
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from shapely.ops import transform as shapely_transform
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

RASTER_RESOLUTION_M = 0.1  # occupancy grid cell size in surface space; 10 cells/m
TWIN_ASPECT_TOL_DEG = 25.0   # opposed within this = the other side of the same ridge
TWIN_SLOPE_TOL_DEG = 6.0
TWIN_AREA_RATIO = 0.55       # generous on purpose: 1 Gorge Rd's symmetric gable
# partitions 66 vs 39 m2 because the outline is rotated against the roof, and a
# tight ratio let exactly the roofs that need this rule escape it. Opposed
# aspect plus matching slope already identifies "two sides of one ridge".
LANDSCAPE_WIN_MARGIN = float(os.environ.get("SOLAR_LANDSCAPE_MARGIN", "0.40"))  # landscape must
# fit this much more than portrait to be chosen. Below that the tidier, conventional orientation is
# worth more than the extra panel, and two near-identical halves of one roof then agree. Josh, 21 Oct:
# arrays are portrait -- long side up the slope, two rails across the panels' top and bottom along
# the array -- and at 0.10 the live layouts were 36-51% landscape on pitched roofs. At 0.40, on 200
# Arrowtown roofs: landscape 47% -> 7% of pitched panels (what is left is the fallback where a
# portrait row does not fit), panels -4.7%, empty good faces 4% -> 5%; 1.00 changed nothing more.
OFFSET_STEPS = 10  # vertical row-start offsets tried per orientation (columns are scanned exhaustively, see _pack_orientation)


FLAT_SLOPE_DEG = float(os.environ.get("SOLAR_FLAT_SLOPE_DEG", "5.0"))  # below this, slope direction
# barely constrains racking. It was 10: 40 Youghal St, Wanaka (Josh, 24 Oct) is a plain gable at
# 9.9 degrees each side, and both faces were racked as flat -- rows along the building axis, panels
# landscape across the slope. Above 5 degrees a LiDAR face's slope direction is real (half a metre
# of fall over 6 m), and installers rack it as pitched: rails along the eave, portrait up the slope.
FACET_RECTANGULARITY_MIN = 0.7  # facet area / its own bounding rectangle's area
EDGE_GAP = os.environ.get("SOLAR_EDGE_GAP", "1") == "1"  # size-dependent edge gap, see below
EDGE_GAP_WIDE_M = float(os.environ.get("SOLAR_EDGE_GAP_WIDE_M", "0.4"))  # outer-edge gap on a large face
RIDGE_GAP_WIDE_M = float(os.environ.get("SOLAR_RIDGE_GAP_WIDE_M", "0.3"))  # ridge/hip gap on a large face
EDGE_GAP_SMALL_PANELS = int(os.environ.get("SOLAR_EDGE_GAP_SMALL_PANELS", "6"))
EDGE_GAP_KEEP_FRACTION = float(os.environ.get("SOLAR_EDGE_GAP_KEEP", "0.75"))
# A traced edge or ridge is off by a few tenths of a metre (0.3 m photo, outline
# offsets, ridge lines from LiDAR), so a panel packed 0.1 m from it often sits
# over the ridge or past the eave. A large array can give up its outermost
# column or row to stand clear of that error and still be most of the system;
# a small face cannot. So with SOLAR_EDGE_GAP=1 a face that fits more than
# EDGE_GAP_SMALL_PANELS at the tight gaps is packed with the wide gaps, unless
# the wide gaps keep under EDGE_GAP_KEEP_FRACTION of its panels (a two-row strip
# losing a row); a small face keeps the tight gaps, so a narrow section keeps
# the row it fits (a face still needs the ladder's 2-panel start and an array
# ARRAY_MIN_PANELS long, so a lone single panel is not placed). Judged blind on the 31 pilot development roofs
# it changed: preferred on 10, the 0.1 m layout on 4, no difference on 17.
# The grid search in register_frame picks each face group's phase by the most
# panels. With the edge gap decided inside each trial, the search favoured a
# phase where the wide gap kept under EDGE_GAP_KEEP_FRACTION and the tight
# count came back. Measured on 160 rectangular pitched faces over 6 panels,
# the effect is small: the wide gap reached the framed layout on 107 of them,
# and 110 with SOLAR_FRAME_TIGHT=1, which scores phases at the tight gaps and
# decides the edge gap once, at the chosen phase. On by default: with
# SOLAR_FRAME_MARKUP, judged blind on the 26 pilot roofs the pair changes:
# better on 4, worse on 1, the same or unsure on 18 (9 Nov).
FRAME_TIGHT = os.environ.get("SOLAR_FRAME_TIGHT", "1") == "1"
SETBACK_LADDER_MIN_GAIN_PANELS = 2  # a tighter edge setback has to win at least this many more
# panels to be worth taking. Two, not a percentage: a percentage sounds principled but scales
# with facet size, so it blocked a genuine extra row on a small roof while waving through a
# handful of edge-jammed panels on a big one. The point of the rule is only to refuse the
# single panel squeezed hard against a boundary -- a clean install over every square
# inch -- not to refuse real capacity.


FRAME_SNAP_DEG = 7.0   # a family's bearing within this of the building axis takes the axis
FAMILY_TOL_DEG = 10.0  # eaves within this of each other rack to one bearing
WALL_SNAP_DEG = 20.0   # a family within this of a main wall direction racks to the wall
WALL_CLEAN_COVER = float(os.environ.get("SOLAR_WALL_CLEAN_COVER", "0.8"))  # an outline this
# square racks every face to its walls, however far off the face's own reading
WING_WALL_M = 3.0        # ...unless a wall at least this long runs the face's way
WING_WALL_TOL_DEG = 7.0


def eave_bearing_deg(aspect_deg):
    """The eave direction of a face, mod 90, in the MATH convention the frame
    uses everywhere else (degrees counter-clockwise from east -- what
    atan2 and cos/sin mean). aspect_deg is compass, clockwise from north;
    the eave runs perpendicular to it, and in plan that vector is
    (cos a, -sin a), whose angle is -a. This was (a + 90) mod 90 -- compass
    -- and the two agree only at 0 and 45 degrees mod 90, which is why every
    E-W and N-S roof and 32 Frankton Road (40-50 degrees) racked cleanly
    while a 62-degree sawtooth came out 34 degrees skew: 211 roofs lost
    42% of their panels to the frame on the 23 Sep re-lay (37 -> 2, 87 -> 11)."""
    return (-(aspect_deg or 0.0)) % 90.0


def building_frame(facets, building_polygon):
    """ONE grid frame for the whole building: a bearing (mod 90) and an origin.

    32 Frankton Road had a disorganised layout on a simple, straight roof
    with many obstructions. Measured on it: 832 panels on FIVE grid bearings -- 40,
    45, 50, 135 and 140 degrees -- because every one of its 42 faces racked
    to its own rectangle, from its own centroid, with its own choice of
    portrait or landscape and its own row and column phase. Four independent
    choices per face, and a simple roof came out as a patchwork.

    A real install racks the whole roof to one frame. The bearing is the
    area-weighted dominant eave direction of the pitched faces (rows run
    along eaves), snapped to the building outline's own axis when within
    FRAME_SNAP_DEG of it; a building with no pitched faces takes the outline
    axis. The origin is the building centroid, so panel edges fall on the
    same grid lines on every face. fit_panels_on_facet uses this frame when
    it is given one; nothing changes for callers that pass none.
    """
    import math
    def axis_of(poly):
        try:
            cc = list(poly.minimum_rotated_rectangle.exterior.coords)
        except Exception:
            return None
        if len(cc) < 3:
            return None
        e = [(math.hypot(cc[i + 1][0] - cc[i][0], cc[i + 1][1] - cc[i][1]),
              math.degrees(math.atan2(cc[i + 1][1] - cc[i][1], cc[i + 1][0] - cc[i][0])))
             for i in range(2)]
        return max(e)[1] % 90.0
    # The WALLS' direction, not the bounding rectangle's: on a stepped outline
    # the rectangle lies along the diagonal (src/outline_axis.py).
    from src.outline_axis import dominant_axis_deg
    bld = dominant_axis_deg(building_polygon) if building_polygon is not None else None
    if bld is None and building_polygon is not None:
        bld = axis_of(building_polygon)
    elif bld is not None:
        bld %= 90.0
    # FAMILIES OF BEARINGS, NOT ONE BEARING. One bearing per building would
    # skew multi-angled roofs. Measured on four regions: 10-18% of pitched buildings have a
    # face more than 10 degrees off a single frame, 4-6% of pitched roof area
    # would have been racked skew to its own eave. So the pitched faces are
    # clustered by eave bearing (mod 90) within FAMILY_TOL_DEG; each family
    # gets its own bearing -- the area-weighted mean, snapped to the outline
    # axis when within FRAME_SNAP_DEG -- and its own registration. Faces in a
    # family line up with each other; a wing at a different angle is its own
    # family and lines up with itself. Flat faces join the family nearest the
    # outline's axis, which is the only edge a flat roof has to rack against.
    def dev(a, b):
        d = abs(a - b) % 90.0
        return min(d, 90.0 - d)
    pitched = [(f["geometry"].area, eave_bearing_deg(f.get("aspect_deg")))
               for f in facets or [] if (f.get("slope_deg") or 0.0) >= FLAT_SLOPE_DEG]
    families = []   # [(angle, weight)]
    for a, e in sorted(pitched, key=lambda t: -t[0]):
        for k, (ang, w) in enumerate(families):
            if dev(e, ang) <= FAMILY_TOL_DEG:
                # circular mean mod 90, area-weighted
                sx = w * math.cos(math.radians(ang * 4)) + a * math.cos(math.radians(e * 4))
                sy = w * math.sin(math.radians(ang * 4)) + a * math.sin(math.radians(e * 4))
                families[k] = ((math.degrees(math.atan2(sy, sx)) / 4.0) % 90.0, w + a)
                break
        else:
            families.append((e, a))
    # RACK TO A WALL, NOT TO A FACE'S READING. A face's eave bearing comes
    # from its fitted aspect, and a misread face (a hip cut in the wrong
    # place, a plane fitted across two slopes) carries a bearing no wall of
    # the building has -- and racked its panels 30 degrees across a square
    # house (9 Sandford Terrace, #4731128, 15 Oct; about 2% of panels in the
    # LiDAR towns sat more than 5 degrees off every main wall). Installers
    # rack to walls. So a family within WALL_SNAP_DEG of one of the outline's
    # wall families takes that wall's direction exactly; a wing at its own
    # angle has its own walls and keeps them.
    #
    # AND ON A SQUARE BUILDING, ALWAYS (Josh, 27 Oct: "make sure panels are
    # generally square/perpendicular with the edges of rooftops"). The 20
    # degrees let a misread face through whenever its reading was further off
    # than that, and on low pitches it often is: a 6-13 degree face's fitted
    # direction can swing 20-45 degrees. Measured on v63: 1.3% of panels more
    # than 3 degrees off every wall, nearly all on outlines that are entirely
    # square-cornered (one wall family covering the whole perimeter) -- a
    # Tucker Beach house racked 31 degrees across its rectangle, an Arrowtown
    # Millbrook flat-topped block at 46, Wanaka and Speargrass roofs at 21-22.
    # Where every wall runs one of the outline's wall directions
    # (WALL_CLEAN_COVER of its length), no face of the roof has an eave at
    # another angle, so every family takes its nearest wall. An outline with
    # curves, bays or a wing at its own angle keeps the 20-degree rule. And a
    # face whose direction some real wall shares (WING_WALL_M or longer) is a
    # wing too small to be a wall family -- the angled wing on 4729648,
    # Speargrass Flat, lost 13 panels racked across its eave -- and keeps it.
    from src.outline_axis import wall_families_deg, wall_cover, _edges
    walls = wall_families_deg(building_polygon) if building_polygon is not None else []
    square = bool(walls) and wall_cover(building_polygon, walls) >= WALL_CLEAN_COVER
    edges = list(_edges(building_polygon)) if square else []
    angles = []
    for ang, _ in families:
        near = min(walls, key=lambda w: dev(ang, w)) if walls else None
        wing = any(L >= WING_WALL_M and dev(a, ang) <= WING_WALL_TOL_DEG for L, a in edges)
        if near is not None and ((square and not wing) or dev(ang, near) <= WALL_SNAP_DEG):
            ang = near
        elif bld is not None and dev(ang, bld) <= FRAME_SNAP_DEG:
            ang = bld
        angles.append(float(ang))
    if not angles:
        angles = [float(bld) if bld is not None else 0.0]
    flat_family = 0
    if bld is not None:
        flat_family = int(min(range(len(angles)), key=lambda k: dev(angles[k], bld)))
        if dev(angles[flat_family], bld) > FAMILY_TOL_DEG:
            angles.append(float(bld)); flat_family = len(angles) - 1
    c = building_polygon.centroid if building_polygon is not None else \
        (facets[0]["geometry"].centroid if facets else None)
    return {"angle": angles[0], "angles": angles, "flat_family": flat_family,
            "origin": (float(c.x), float(c.y)) if c is not None else (0.0, 0.0),
            "portrait": True}


def register_frame(frame, facets, obstructions=None, counted=None, **fit_kwargs):
    """Let the LARGEST face choose the frame's registration and orientation.

    A locked grid loses up to a column and a row on every face wherever the
    face's edges do not sit on the frame's grid lines. Measured on the first
    locked pass: 32 Frankton Road 832 -> 690 panels, 4 Kent Street 44 -> 31.
    Searching the phase once, on the face with the most to lose, and moving
    the frame origin so that phase becomes zero keeps the alignment and gives
    back most of the count: every face still racks to one bearing from one
    origin, the origin is just the best one for the roof's main face.
    """
    if not facets:
        return frame
    # counted: the faces the final fit will panel (build_layout_geojson leaves
    # drawn no-panel and away-from-sun faces bare). Every face is still a
    # sibling for the seam clearances, but only these choose the frame.
    pool = facets if counted is None else [f for f in facets if any(f is c for c in counted)]
    if not pool:
        return frame
    if FRAME_TIGHT:
        fit_kwargs = dict(fit_kwargs, edge_gap=False)
    big = max(pool, key=lambda f: f["geometry"].area)
    best = None
    for portrait in (True, False):
        trial = dict(frame, portrait=portrait, _search=True)
        # The orientation is judged on the WHOLE building's count, not the
        # largest face's: on a hip roof the largest face is one of four and
        # the other three can lose more than it gains. The registration
        # (origin) still comes from the largest face.
        total = 0; big_placed = []
        for f in pool:
            try:
                placed = fit_panels_on_facet(f, obstructions=obstructions, frame=trial,
                                             sibling_facets=[o for o in facets if o is not f], **fit_kwargs)
            except Exception:
                placed = []
            total += len(placed)
            if f is big:
                big_placed = placed
        if total and big_placed and (best is None or total > best[2] * ((1.0 + LANDSCAPE_WIN_MARGIN) if not portrait else 1.0)):
            best = (portrait, big_placed, total)
    if not best:
        return frame
    portrait, placed, _ = best
    # PHASE PER FACE GROUP. One phase for the whole building lost 15% of the
    # panels on the marked-roof bench: a hip roof has two perpendicular grid
    # families and a phase that suits one strands columns on the other. Faces
    # that rack along the same frame axis share a phase; it is searched over
    # the group's faces jointly, then locked, so rows stay tidy within the
    # family and the count comes back. Flat groups also search the row phase.
    res = fit_kwargs.get("resolution", RASTER_RESOLUTION_M)
    pw, ph = (config.PANEL_WIDTH_M, config.PANEL_HEIGHT_M) if portrait else (config.PANEL_HEIGHT_M, config.PANEL_WIDTH_M)
    # phases in whole cells over one true pitch (_pack_orientation)
    w_cells, h_cells = int(np.ceil(pw / res)), int(np.ceil(ph / res))
    groups = {}
    for f in pool:
        groups.setdefault(frame_group(frame, f.get("aspect_deg"), f.get("slope_deg")), []).append(f)
    phases = {}
    for gk, members in groups.items():
        def total_for(col_phase, row_phase):
            trial = dict(frame, portrait=portrait, col_phase={gk: col_phase}, row_phase={gk: row_phase})
            n = 0
            for f in members:
                try:
                    n += len(fit_panels_on_facet(f, obstructions=obstructions, frame=trial,
                                                 sibling_facets=[o for o in facets if o is not f], **fit_kwargs))
                except Exception:
                    pass
            return n
        flat = all((f.get("slope_deg") or 0.0) < FLAT_SLOPE_DEG for f in members)
        best_c = max(range(w_cells), key=lambda c: total_for(c, None))
        best_r = max(range(h_cells), key=lambda r: total_for(best_c, r)) if flat else None
        phases[gk] = (best_c, best_r)
    return dict(frame, portrait=portrait,
                col_phase={k: v[0] for k, v in phases.items()},
                row_phase={k: v[1] for k, v in phases.items()})


def frame_group(frame, aspect_deg, slope_deg):
    """Which bearing family this face belongs to: the family whose bearing is
    nearest its own eave (mod 90). Flat faces take the outline-aligned family.
    Faces in the same family share a bearing and a column phase."""
    angles = frame.get("angles") or [frame["angle"]]
    if (slope_deg or 0.0) < FLAT_SLOPE_DEG:
        return int(frame.get("flat_family", 0))
    eave = eave_bearing_deg(aspect_deg)
    def dev(a, b):
        d = abs(a - b) % 90.0
        return min(d, 90.0 - d)
    return int(min(range(len(angles)), key=lambda k: dev(angles[k], eave)))


def _frame_axes(frame, aspect_deg, slope_deg):
    """u along the face's FAMILY bearing (or its perpendicular -- whichever
    runs along this facet's eave), v perpendicular and pointing up-slope."""
    import math
    angles = frame.get("angles") or [frame["angle"]]
    a = math.radians(angles[frame_group(frame, aspect_deg, slope_deg)])
    cands = [np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])]
    theta = math.radians(aspect_deg or 0.0)
    up = np.array([math.sin(theta), math.cos(theta)])        # up-slope, plan view
    eave = np.array([math.cos(theta), -math.sin(theta)])     # along the eave
    if (slope_deg or 0.0) < FLAT_SLOPE_DEG:
        u_hat = cands[0]
    else:
        u_hat = max(cands, key=lambda c: abs(float(c @ eave)))
        if float(u_hat @ eave) < 0:
            u_hat = -u_hat
    v_hat = np.array([-u_hat[1], u_hat[0]])
    if (slope_deg or 0.0) >= FLAT_SLOPE_DEG and float(v_hat @ up) < 0:
        v_hat = -v_hat
    return u_hat, v_hat


def _edge_aligned_axes(facet_polygon, aspect_deg, slope_deg=None, building_polygon=None):
    """Real installers rack panels parallel to the roof edge, not to
    whatever direction the RANSAC-fit plane's aspect happens to point --
    and the fitted aspect can be off by a few degrees from the facet's
    actual eave/ridge line (segmentation noise). This finds that real
    edge direction via the polygon's minimum-rotated-rectangle (its two
    edges are, for a roughly rectangular/parallelogram roof facet, a
    good estimate of the true eave-parallel and slope-parallel
    directions) and uses that for the packing axes instead of raw aspect.
    Falls back to the pure-aspect axes if the polygon is degenerate.
    Returns (u_hat, v_hat) unit vectors in world (east, north)."""
    theta = np.radians(aspect_deg)
    fallback_v = np.array([np.sin(theta), np.cos(theta)])
    fallback_u = np.array([np.cos(theta), -np.sin(theta)])

    # On a near-flat roof there is no slope direction to rack against, and
    # the FACET polygon is a hull-derived blob whose minimum rectangle can
    # sit at any angle -- which is why flat-roof rows came out skew to the
    # parapets. The building outline is crisp and rectilinear, so use it as
    # the reference there. Pitched roofs keep using their own facet edges
    # (eave/ridge lines), which is the correct reference for them.
    # Only override when the facet's own shape is an unreliable guide: a
    # low-slope facet whose outline is blobby rather than rectangular (the
    # hull of a segmented flat roof). A clean rectangular facet already
    # agrees with the building and keeps its own edges; a pitched roof always
    # does, since its eave/ridge lines are the correct reference.
    # The slope test that used to gate this is gone. It only allowed the
    # building-outline fallback below FLAT_SLOPE_DEG, on the theory that a
    # pitched facet always has trustworthy eave/ridge lines. It does not: a
    # BLOBBY facet's minimum rotated rectangle is an unreliable axis estimate
    # at any pitch, and two examples show it plainly -- 26 Ballarat
    # St's bad facet sits at 12.0 deg (rectangularity 0.63) and 18 Ballarat
    # St's at 29.1 deg (rectangularity 0.44, its axis running 41.9 deg against
    # the building's own 132.3 deg, a 90-degree cross-grain block). On 111
    # Hallenstein St one plane of a roof is racked correctly and the other,
    # same roof, is skewed. Blobbiness is the right test; slope was never part
    # of it. A clean facet still keeps its own edges, which is what the
    # rectangularity check protects.
    reference = facet_polygon
    if building_polygon is not None:
        try:
            rect = facet_polygon.minimum_rotated_rectangle.area
            blobby = rect > 0 and (facet_polygon.area / rect) < FACET_RECTANGULARITY_MIN
        except Exception:
            blobby = False
        # NEAR-FLAT facets always defer to the building, blobby or not. A flat
        # roof has no real slope direction, so its "aspect" is noise, and two
        # facets of the SAME flat roof can end up racked at different angles --
        # 26 Isle St filled with two different angles of panels where it should
        # fill consistently in one direction. Deferring to the building outline is what makes every array on one
        # building share an angle, which is the thing that reads as a real
        # install. A pitched facet still uses its own eave/ridge lines, because
        # there the slope direction IS real -- unless the facet is blobby, in
        # which case its own rectangle is not to be trusted at any pitch.
        if blobby or (slope_deg is not None and slope_deg < FLAT_SLOPE_DEG):
            reference = building_polygon

    try:
        ax = None
        if reference is building_polygon:
            # the building's walls, not its bounding rectangle (src/outline_axis.py)
            from src.outline_axis import dominant_axis_deg
            ax = dominant_axis_deg(building_polygon)
        if ax is not None:
            a = np.radians(ax)
            edge1 = np.array([np.cos(a), np.sin(a)])
            edge2 = np.array([-np.sin(a), np.cos(a)])
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                mrr = reference.minimum_rotated_rectangle
            coords = list(mrr.exterior.coords)
            if len(coords) < 4:
                return fallback_u, fallback_v
            edge1 = np.array(coords[1]) - np.array(coords[0])
            edge2 = np.array(coords[2]) - np.array(coords[1])
    except Exception:
        return fallback_u, fallback_v

    if (not np.all(np.isfinite(edge1)) or not np.all(np.isfinite(edge2))
            or np.linalg.norm(edge1) < 1e-6 or np.linalg.norm(edge2) < 1e-6):
        return fallback_u, fallback_v
    edge1, edge2 = edge1 / np.linalg.norm(edge1), edge2 / np.linalg.norm(edge2)

    # Pick whichever of the two perpendicular edge directions best matches
    # the aspect-derived contour direction -- that one becomes u_hat (sign
    # doesn't matter for u), the other becomes v_hat, whose sign is then
    # set to point downslope so the foreshortening correction lands on
    # the right axis.
    if abs(np.dot(edge1, fallback_u)) >= abs(np.dot(edge2, fallback_u)):
        u_hat, v_hat = edge1, edge2
    else:
        u_hat, v_hat = edge2, edge1
    if np.dot(v_hat, fallback_v) < 0:
        v_hat = -v_hat
    return u_hat, v_hat


def _surface_transform(u_hat, v_hat, slope_deg, origin):
    """Returns (to_surface, to_world) coordinate-transform functions between
    plan-view world (x, y) and the facet's own (u, v) on-surface frame,
    where u = edge-aligned contour direction, v = true surface distance
    up-slope. u_hat/v_hat: orthonormal world-frame unit vectors from
    _edge_aligned_axes."""
    slope_rad = np.radians(slope_deg)
    cos_slope = max(np.cos(slope_rad), 1e-6)  # guard near-vertical, shouldn't happen post slope-filter
    x0, y0 = origin

    def to_surface(x, y, z=None):
        x, y = np.asarray(x), np.asarray(y)
        dx, dy = x - x0, y - y0
        u = dx * u_hat[0] + dy * u_hat[1]
        v_plan = dx * v_hat[0] + dy * v_hat[1]
        v = v_plan / cos_slope
        return u, v

    def to_world(u, v):
        u, v = np.asarray(u), np.asarray(v)
        v_plan = v * cos_slope
        dx = u * u_hat[0] + v_plan * v_hat[0]
        dy = u * u_hat[1] + v_plan * v_hat[1]
        return x0 + dx, y0 + dy

    return to_surface, to_world


FRAME_MAX_LOSS = 0.25        # a face leaves the building frame if the locked grid costs it more than this

# RACKS, NOT PANELS (Josh, 20 Oct). Panels go on racks: rows run across a
# face along its eave, the panels portrait up the slope, in clear arrays. An
# install never puts a landscape panel beside a portrait one on the same
# rack, never leaves one panel on its own, and 100% density means every
# clean array that fits -- not a clean array plus a strip of rotated panels
# along its edge (his screenshot, 20 Oct). With SOLAR_RACKING on:
#   - a face that leaves the building grid keeps the building's orientation
#     (only its row/column phase is freed), never the other one;
#   - the "pockets" pass, which packed leftover strips in EITHER orientation
#     on a free grid, is off;
#   - enforce_arrays drops a lone panel, and a face left with fewer than
#     ARRAY_MIN_PANELS, at every density (blocks on one face share its grid,
#     so 3 + 3 split by a skylight stays).
RACKING = os.environ.get("SOLAR_RACKING", "1") != "0"
TRIAL_TURN = os.environ.get("SOLAR_TRIAL_TURN", "1") != "0"  # see _pack_usable
ARRAY_MIN_PANELS = 3   # per face, in all: a clean block of 3 is a real install on a small
# section (Josh: only 2-panel arrays are "very rare"); at 4, 16 faces in the 400-roof sample
# went empty that hold one tidy row of 3
ARRAY_MIN_GROUP = 2    # touching panels in one block: never a lone panel
ARRAY_PAIR_FACE_M2 = 12.0  # a face smaller than this (plan) may hold just a clean pair:
# Josh's "two panel arrays on small roof sections (like for very angular rooftops)".
# Without it a roof of small triangular faces (4725488) went 138 -> 12 panels and a
# small gable of two 8.7 m2 faces (4746517) went 4 -> 0.
# Panels within this of each other are one array: rack gaps are ~2 cm, and a
# rail runs on past a vent or skylight, so a row broken by a small obstruction
# is still one array (a first cut at 0.3 m dropped those halves as "small
# arrays": 4719600's flat roof went from 58 panels to 18).
ARRAY_TOUCH_M = 1.30  # one skipped panel (a vent in the row) plus slack: rails span it.
# At 1.10 a row of 2 + gap + 3 on 5370794 (gap ~1.1 m edge to edge) split into two
# "small arrays" and the whole clear face went empty.
ALIGN_LOSS_TOLERANCE = 0.05  # column-aligned packing is preferred unless it fits more than
# max(1, this fraction) fewer panels than the free per-row scan -- real installers rack rows
# with columns lined up, so a small capacity cost buys a much more realistic layout, but a
# jagged/angled facet edge where rigid columns strand serious usable area still falls back


# TRUE PITCH. Panels are packed and drawn at config.PANEL_WIDTH_M x
# PANEL_HEIGHT_M. Rounded to whole 0.1 m cells they were 1.10 x 2.00 m.
# SOLAR_TRUE_PITCH=0 restores the rounded cells.
TRUE_PITCH = os.environ.get("SOLAR_TRUE_PITCH", "1") != "0"


def _pitch_cells(size_m, res):
    """A panel side in cells: exact, or whole cells with TRUE_PITCH off."""
    return size_m / res if TRUE_PITCH else max(1, round(size_m / res))


def _cell_span(start, pitch):
    """Cells whose centres lie under a panel from `start` to `start + pitch`
    (both in cells). The occupancy raster marks a cell usable when its centre
    is inside the usable area, so this tests the panel against the same
    points: no edge reaches more than half a cell past a tested centre, the
    tolerance the old whole-cell panels had."""
    return int(np.ceil(start - 0.5 - 1e-9)), int(np.floor(start + pitch - 0.5 + 1e-9)) + 1


def _pack_orientation(occupancy, res, w, h, offset_steps=OFFSET_STEPS, phases=None):
    """occupancy: boolean grid, True = usable. w, h in metres.

    Panels are laid at their true pitch (w x h). The grid is only for testing
    free space: rounding the panel to whole 0.1 m cells packed and drew a
    1.134 x 1.961 m panel as 1.10 x 2.00, so rows of ten overlapped by 0.34 m
    across the slope and lost 0.39 m up it. Placed rectangles are returned in
    fractional cell units (r0, c0, r1, c1).

    Two packing strategies, best-of:
    1. Column-aligned grid (preferred): panels sit at a shared column pitch
       across every row -- every column phase is tried, so the grid snaps to
       whichever registration fits the facet best. This is how real arrays
       are racked: rows with their vertical edges lined up, a blocked slot
       skipped rather than the whole row sliding sideways.
    2. Free per-row scan (fallback): each row-band independently scans every
       column start, packing maximum panels at the cost of staggered,
       unrealistic column seams -- kept only for facets where rigid columns
       genuinely strand usable area (see ALIGN_LOSS_TOLERANCE).
    A handful of vertical (row) start offsets are tried for both, since where
    the first row-band starts can gain or lose a whole extra row lower down."""
    rows, cols = occupancy.shape
    pw, ph = _pitch_cells(w, res), _pitch_cells(h, res)
    if _cell_span(0.0, pw)[1] > cols or _cell_span(0.0, ph)[1] > rows:
        return []

    # Precompute a summed-area table so any rectangle's "all occupied?"
    # check is O(1) instead of O(w_cells*h_cells) -- matters once this runs
    # across thousands of facets.
    sat = np.zeros((rows + 1, cols + 1), dtype=np.int32)
    sat[1:, 1:] = np.cumsum(np.cumsum(occupancy.astype(np.int32), axis=0), axis=1)

    def rect_fully_occupied(r0, r1, c0, c1):
        total = sat[r1, c1] - sat[r0, c1] - sat[r1, c0] + sat[r0, c0]
        return total == (r1 - r0) * (c1 - c0)

    def fits(r, c):
        r0, r1 = _cell_span(r, ph)
        c0, c1 = _cell_span(c, pw)
        if r0 < 0 or c0 < 0 or r1 > rows or c1 > cols:
            return False
        return rect_fully_occupied(r0, r1, c0, c1)

    # Every row phase, not a sample of them. This used to try offset_steps=10 of
    # the possible alignments (10 of 20 for a portrait panel at 0.1m cells), so
    # whether a facet got its best row alignment was partly luck -- and the luck
    # changed whenever the usable SHAPE changed, which made otherwise-strict
    # improvements upstream look like small regressions. The extra phases cost
    # one more sweep each and the summed-area table makes a sweep cheap. Whole
    # cells are enough: the occupancy cannot tell finer phases apart.
    n_row, n_col = int(np.ceil(ph)), int(np.ceil(pw))
    row_offsets = range(n_row) if n_row <= 2 * offset_steps else \
        np.linspace(0, ph, offset_steps, endpoint=False)

    col_offsets = range(n_col)
    # A building frame fixes the phase (building_frame): the grid is anchored
    # to the frame origin, and a locked phase is not searched. The free
    # per-row scan below is skipped too -- staggered columns are exactly what
    # the frame exists to prevent.
    if phases is not None:
        row_phase, col_phase = phases
        col_offsets = [col_phase]
        if row_phase is not None:
            row_offsets = [row_phase]
    best_aligned = []
    for r_off in row_offsets:
        for c_off in col_offsets:
            placed = []
            r0 = float(r_off)
            while _cell_span(r0, ph)[1] <= rows:
                c0 = float(c_off)
                while _cell_span(c0, pw)[1] <= cols:
                    if fits(r0, c0):
                        placed.append((r0, c0, r0 + ph, c0 + pw))
                    c0 += pw  # always step by the panel pitch -- columns stay aligned
                r0 += ph
            if len(placed) > len(best_aligned):
                best_aligned = placed

    best_free = []
    for r_off in ([] if phases is not None else row_offsets):
        placed = []
        r0 = float(r_off)
        while _cell_span(r0, ph)[1] <= rows:
            c0 = 0.0
            while _cell_span(c0, pw)[1] <= cols:
                if fits(r0, c0):
                    placed.append((r0, c0, r0 + ph, c0 + pw))
                    c0 += pw  # jump past the panel just placed
                else:
                    c0 += 1  # fine-grained search for the next valid start in this row
            r0 += ph
        if len(placed) > len(best_free):
            best_free = placed

    allowed_loss = max(1, int(np.ceil(ALIGN_LOSS_TOLERANCE * len(best_free))))
    best = best_aligned if len(best_aligned) >= len(best_free) - allowed_loss else best_free
    return best, pw, ph


SHALLOW_SEAM_DEG = 9.0         # a fold gentler than this needs no ridge cap.
# 12.0 was too permissive and it broke pyramid/hip roofs. The angle between two
# plane NORMALS is small whenever both faces are shallow, however differently
# they point: 36 Stanley St is a 8-degree pyramid whose hips measure only
# 10.6-11.5 degrees between normals, so every hip was granted the token
# clearance and its four arrays butted together across the ridges with a 7 cm
# gap: a pyramid roof with overlaps on its ridges.
#
# Aspect is NOT the discriminator, though it looks like one: the case this
# relief was built for, 7 Malaghan St, has seams between faces pointing 176
# degrees apart (shallow opposed folds) and an aspect test would delete exactly
# the relief it needs. The two populations separate cleanly on the fold angle
# itself -- Malaghan 5.7-7.0 degrees, Stanley 10.6-11.5 -- so the threshold sits
# between them. Keep both buildings in mind before moving it again.
SHALLOW_SEAM_SETBACK_M = 0.05  # token clearance so two grids do not collide
SHALLOW_SEAM_REACH_M = 1.0     # how far in from such a seam the relief applies


def _shallow_seams(facet, sibling_facets):
    """Region near boundaries shared with near-coplanar neighbours, or None.

    Panels still cannot SPAN the seam -- each facet keeps its own grid -- but
    they do not need to stand half a metre back from a 6 degree change in a roof
    that has no ridge along it."""
    if not sibling_facets:
        return None
    from shapely.ops import unary_union as _uu
    na = np.array([-facet["plane_a"], -facet["plane_b"], 1.0])
    na /= np.linalg.norm(na)
    near = []
    for other in sibling_facets:
        nb = np.array([-other["plane_a"], -other["plane_b"], 1.0])
        nb /= np.linalg.norm(nb)
        ang = float(np.degrees(np.arccos(np.clip(abs(na @ nb), -1.0, 1.0))))
        if ang > SHALLOW_SEAM_DEG:
            continue
        shared = facet["geometry"].buffer(0.05).intersection(other["geometry"])
        if shared.is_empty:
            continue
        near.append(other["geometry"].buffer(SHALLOW_SEAM_REACH_M))
    if not near:
        return None
    region = _uu(near).intersection(facet["geometry"])
    return None if region.is_empty else region



def _has_twin(facet, sibling_facets):
    """Is this face one half of a symmetric pair -- the other side of a ridge?

    Roofs with the same plane dimension on each side should have a mirrored
    install layout, not portrait on one side and landscape on the other (1
    Gorge Rd). The per-facet orientation contest cannot deliver that: an
    obstruction or setback nick on ONE side changes that side's winner. So a
    face with a twin does not get a contest at all -- both halves take
    portrait (the norm), landscape only if portrait fits nothing.
    Deterministic and symmetric by construction: both halves evaluate the same
    predicate about each other."""
    if not sibling_facets:
        return False
    a = facet.get("aspect_deg")
    sl = facet.get("slope_deg")
    ar = facet["geometry"].area
    if a is None or sl is None:
        return False
    for o in sibling_facets:
        oa, osl = o.get("aspect_deg"), o.get("slope_deg")
        if oa is None or osl is None:
            continue
        d = abs((a - oa + 180.0) % 360.0 - 180.0)     # angular distance
        if abs(d - 180.0) > TWIN_ASPECT_TOL_DEG:
            continue
        if abs(sl - osl) > TWIN_SLOPE_TOL_DEG:
            continue
        r = min(ar, o["geometry"].area) / max(ar, o["geometry"].area, 1e-9)
        if r >= TWIN_AREA_RATIO:
            return True
    return False


# The tighter rung of the setback ladder (_ladder). SOLAR_EDGE_SETBACK_FALLBACK
# overrides config.PANEL_EDGE_SETBACK_FALLBACK_M for A/B runs. With the roof
# edge on the surveyed outline (SOLAR_ROOF_EDGE=survey, about 0.15 m inside
# the fitted edge) rows that cleared the 0.1 m edge gap by centimetres no
# longer fit: candidate B1 zeroed 9 small roofs, and on #5371143 two of five
# identical 58-degree faces (1.95 m deep in plan against 1.96 m) took no
# panels. The outline is good to about 0.1 m, so a whole extra row (the
# ladder's 2-panel gain) is kept at a smaller gap.
EDGE_SETBACK_FALLBACK_M = float(os.environ.get("SOLAR_EDGE_SETBACK_FALLBACK",
                                               config.PANEL_EDGE_SETBACK_FALLBACK_M))


def fit_panels_on_facet(facet, panel_width=config.PANEL_WIDTH_M, panel_height=config.PANEL_HEIGHT_M,
                         setback=config.PANEL_EDGE_SETBACK_M, resolution=RASTER_RESOLUTION_M,
                         obstructions=None, sibling_facets=None, ridge_setback=config.RIDGE_SETBACK_M,
                         fallback_setback=EDGE_SETBACK_FALLBACK_M, frame=None,
                         fold_keepouts=None, edge_gap=None):
    """Returns list of panel dicts: {geometry (world XY Polygon), facet_id fields}.
    obstructions: optional list of world-XY Polygons (e.g. from
    obstruction_detection.detect_obstructions) to exclude from the usable
    area -- subtracted before the setback buffer, in plan-view world
    coordinates, before anything gets unrolled into surface space.
    sibling_facets: kept for signature compatibility; ridge clearance now
    comes from eroding the facet's own boundary (see below), which covers a
    shared ridge and any other facet edge alike.

    Two DIFFERENT clearances, applied to two different boundaries:
      - the full edge setback, measured from the building's real outer edge
      - the smaller ridge setback, measured from this facet's own boundary

    They used to compound. The facet was eroded by the edge setback AND the
    siblings were separately buffered out by the ridge setback, so an
    internal seam lost 0.55m on EACH side -- a 1.10m gap between panels
    across a ridge, where a real install leaves about 0.3m. Measured over
    the pilot area: 12,697 m2, 5.6% of all roof, and up to 20% of an
    individual complex residential roof. It also split every multi-facet
    roof into separate islands, which is most of the confetti look.

    fallback_setback: the ladder's tighter rung -- see the loop below."""
    geom = facet["geometry"]
    aspect_deg, slope_deg = facet["aspect_deg"], facet["slope_deg"]
    building_polygon = facet.get("building_geometry")

    if obstructions:
        geom = geom.difference(unary_union(obstructions))
        if geom.is_empty:
            return []

    if frame is not None:
        # The building's frame, not this facet's: same bearing, same origin,
        # so rows and columns line up across every face (building_frame).
        origin = frame["origin"]
        u_hat, v_hat = _frame_axes(frame, aspect_deg, slope_deg)
    else:
        origin = (facet["geometry"].centroid.x, facet["geometry"].centroid.y)
        u_hat, v_hat = _edge_aligned_axes(facet["geometry"], aspect_deg, slope_deg,
                                           facet.get("building_geometry"))
    to_surface, to_world = _surface_transform(u_hat, v_hat, slope_deg, origin)

    surface_poly = shapely_transform(lambda x, y, z=None: to_surface(x, y), geom)
    # The facet's own boundary carries the RIDGE clearance: that is what keeps a
    # panel off a shared hip/valley and out of the next facet's grid, and it is
    # applied once, not once per neighbour.
    # ...but scaled to the fold it actually is. The clearance exists because a
    # rigid panel cannot lie across a fold and a ridge needs its cap; both are
    # about how sharply the roof turns. Applied flat, a 45 degree gable ridge and
    # a 6 degree seam get the same 0.25 m each side -- a 0.5 m gap between
    # arrays. Measured on 7 Malaghan St, whose faces differ by 5.6-6.7 degrees
    # with height steps of 0.06-0.09 m, the setback costs 71 m2 of a 474 m2 roof
    # while packing inside the usable area is already 84-87% efficient: lots
    # of empty space unused.
    #
    # So a boundary shared with a near-coplanar neighbour keeps only a token
    # clearance, and a real ridge keeps the full amount.
    surface_ridge = surface_poly.buffer(-ridge_setback)
    shallow = _shallow_seams(facet, sibling_facets)
    if shallow is not None:
        relief = shapely_transform(lambda x, y, z=None: to_surface(x, y), shallow)
        surface_ridge = unary_union([surface_ridge,
                                     surface_poly.buffer(-SHALLOW_SEAM_SETBACK_M)
                                                 .intersection(relief)])
        if surface_ridge.geom_type not in ("Polygon", "MultiPolygon"):
            surface_ridge = surface_poly.buffer(-ridge_setback)
    # The building's real outer edge carries the full EDGE clearance. Where the
    # facet meets that edge the stricter of the two wins, which is the setback;
    # at an internal seam only the ridge clearance applies.
    surface_building = None
    if building_polygon is not None and not building_polygon.is_empty:
        surface_building = shapely_transform(lambda x, y, z=None: to_surface(x, y),
                                              building_polygon)

    # Try the whole setback ladder and keep whichever fits the most panels,
    # rather than only dropping to the fallback when the generous setback fits
    # ZERO. Measured on #4733121: that facet is a 3.4m-wide strip, so a 0.3m
    # setback each side leaves 2.8m -- exactly two 1m panel rows with 0.8m
    # stranded. At 0.2m it leaves 3.0m and takes three. The packing strategy
    # was never the problem there (a global lattice, a per-row column phase and
    # an exhaustive row phase all placed the same 12 panels, against a
    # geometric ceiling of 14 for two rows); the usable SHAPE was.
    #
    # Under "place them everywhere that is technically feasible", the
    # tolerance between adjacent panels can be relaxed. The generous
    # setback stays the default because it wins whenever it can; it just no
    # longer strands a whole row to keep a margin nobody asked for.
    # Drawn fold lines subtract from the usable surface AFTER the clearance
    # stages, raw: passed as obstructions they carved edges that then accrued
    # the ridge clearance again, and that double tax emptied #4725488's
    # narrow sawtooth faces (100 -> 32 panels). Here a keepout costs exactly
    # its own width and nothing more: a panel may touch the strip, so its
    # clearance to the drawn line is the strip's half-width by construction.
    surface_keepout = None
    if fold_keepouts:
        surface_keepout = unary_union([
            shapely_transform(lambda x, y, z=None: to_surface(x, y), k)
            for k in fold_keepouts])

    relief = (shapely_transform(lambda x, y, z=None: to_surface(x, y), shallow)
              if shallow is not None else None)

    def _ridge_surface(r_sb):
        if r_sb == ridge_setback:
            return surface_ridge
        out = surface_poly.buffer(-r_sb)
        if relief is not None:
            out = unary_union([out, surface_poly.buffer(-SHALLOW_SEAM_SETBACK_M)
                                               .intersection(relief)])
            if out.geom_type not in ("Polygon", "MultiPolygon"):
                out = surface_poly.buffer(-r_sb)
        return out

    args = (surface_poly, surface_building, surface_keepout, frame, aspect_deg, slope_deg,
            panel_width, panel_height, resolution, to_world, facet, sibling_facets)
    best = _ladder(surface_ridge, setback, fallback_setback, *args)
    if (EDGE_GAP if edge_gap is None else edge_gap) and len(best) > EDGE_GAP_SMALL_PANELS:
        edge_w = max(setback, EDGE_GAP_WIDE_M)
        wide = _ladder(_ridge_surface(max(ridge_setback, RIDGE_GAP_WIDE_M)), edge_w, edge_w, *args)
        # ...and only in the same orientation: the wider gap must not turn a
        # portrait array into a landscape one to claw panels back.
        if (len(wide) >= EDGE_GAP_KEEP_FRACTION * len(best)
                and _long_axis_deg(wide[0]["geometry"]) is not None
                and abs(((_long_axis_deg(wide[0]["geometry"])
                          - _long_axis_deg(best[0]["geometry"])) + 90) % 180 - 90) < 10):
            best = wide
    return best


def _long_axis_deg(poly):
    """Bearing (0-180) of a panel's long side in plan."""
    xy = list(poly.exterior.coords)[:4]
    if len(xy) < 3:
        return None
    sides = [(xy[i + 1][0] - xy[i][0], xy[i + 1][1] - xy[i][1]) for i in range(len(xy) - 1)]
    dx, dy = max(sides, key=lambda d: d[0] ** 2 + d[1] ** 2)
    return math.degrees(math.atan2(dy, dx)) % 180


def _ladder(surface_ridge, setback, fallback_setback, surface_poly, surface_building,
            surface_keepout, frame, aspect_deg, slope_deg, panel_width, panel_height,
            resolution, to_world, facet, sibling_facets):
    best = []
    for sb in sorted({setback, fallback_setback}, reverse=True):
        if surface_building is not None:
            usable = surface_ridge.intersection(surface_building.buffer(-sb))
        else:
            usable = surface_poly.buffer(-sb)   # no outline: fall back to the old behaviour
        if surface_keepout is not None:
            usable = usable.difference(surface_keepout)
        # Under a building frame the grid is anchored to the frame origin:
        # columns always, rows too on a flat face (no eave to hang rows from).
        lock = None
        if frame is not None:
            gk = frame_group(frame, aspect_deg, slope_deg)
            lock = {"cols": True, "rows": (slope_deg or 0.0) < FLAT_SLOPE_DEG,
                    "portrait": frame.get("portrait", True), "search": frame.get("_search", False),
                    "col_phase": (frame.get("col_phase") or {}).get(gk),
                    "row_phase": (frame.get("row_phase") or {}).get(gk)}
        candidate = _pack_usable(usable, panel_width, panel_height, resolution, to_world, facet,
                                 sibling_facets, lock=lock)
        # The generous setback is tried first and kept unless a tighter one is a
        # REAL gain -- a whole extra row, not one squeezed panel. The goal is
        # a clean install, not every inch of roof. One extra panel hard
        # against an edge is exactly the scrappiness to avoid.
        if len(candidate) >= len(best) + SETBACK_LADDER_MIN_GAIN_PANELS:
            best = candidate
    return best


def _pack_usable(usable, panel_width, panel_height, resolution, to_world, facet, sibling_facets=None,
                 lock=None):
    """`usable` is already fully eroded -- edge clearance from the building's
    outer edge, ridge clearance from the facet's own boundary, obstructions
    removed. This just lays the lattice on it."""
    if usable.is_empty:
        return []

    min_part_area = min(panel_width, panel_height) * max(panel_width, panel_height) * 0.9
    all_parts = list(usable.geoms) if usable.geom_type == "MultiPolygon" else [usable]
    parts = [p for p in all_parts if p.area >= min_part_area]
    if not parts:
        return []

    # ONE grid for the whole facet, never one grid per disconnected piece.
    # Packing each piece separately gave every piece its own grid origin AND its
    # own independent choice of portrait/landscape, so a roof split in two by a
    # small vent came out as one tidy row and one broken, offset row at a
    # different orientation, where two consistent rows should be, and it is
    # why a 3.3 m2 obstruction could
    # wreck a 90 m2 layout. A single grid spans the exclusion: rows stay
    # collinear across it and on both sides of it, which is how a real install
    # is racked.
    u_min, v_min, u_max, v_max = unary_union(parts).bounds
    cols = max(1, int(np.ceil((u_max - u_min) / resolution)))
    rows = max(1, int(np.ceil((v_max - v_min) / resolution)))
    transform = Affine(resolution, 0, u_min, 0, resolution, v_min)
    occupancy = rasterize([(p, 1) for p in parts], out_shape=(rows, cols), transform=transform,
                           fill=0, dtype=np.uint8).astype(bool)

    # Portrait -- short edge to the ridge -- unless landscape wins by a real
    # margin. Picking whichever orientation fits one more panel is what put
    # different orientations on MIRRORED HALVES of the same roof face, because
    # a centimetre of difference between two nearly identical halves flips the
    # winner. On 7 York St the mirrored sides of one roof came out in
    # different orientations; a normal install has both the same, usually
    # portrait with the short edge facing the ridge.
    #
    # u runs along the eave/ridge and v up-slope (see facet_axes), so the first
    # candidate, 1 m across by 2 m up, IS portrait-with-short-edge-to-the-ridge.
    # Landscape still wins where the geometry genuinely calls for it -- a wide
    # shallow strip fits far more panels lying down -- but it has to earn it
    # rather than win a tie.
    candidates = []
    orients = ((True, (panel_width, panel_height)), (False, (panel_height, panel_width)))
    if lock:
        # one orientation per building, decided by register_frame -- and its
        # trials must each be held to ONE orientation too, or both trials
        # report the same best-of-both count and portrait wins by default
        # (4 Kent Street: 44 -> 32 panels, landscape 24+20 against portrait
        # 18+16, and the trial could not tell).
        orients = ((True, (panel_width, panel_height)),) if lock.get("portrait", True) \
            else ((False, (panel_height, panel_width)),)
    for is_portrait, (w, h) in orients:
        phases = None
        if lock and not lock.get("search"):
            # Grid lines at multiples of the panel pitch from the FRAME origin
            # (surface u = v = 0). The occupancy grid starts at (u_min, v_min),
            # so the first grid line inside it sits this many cells in.
            pw_, ph_ = _pitch_cells(w, resolution), _pitch_cells(h, resolution)
            # grid lines at multiples of the true pitch from the frame origin,
            # shifted by the group's registered phase (register_frame), in cells
            snap = (lambda x: x) if TRUE_PITCH else (lambda x: int(round(x)))
            col_phase = (snap(-u_min / resolution) + (lock.get("col_phase") or 0)) % pw_
            row_phase = None
            if lock.get("rows") and os.environ.get("SOLAR_FRAME_ROWS", "1") != "0":
                row_phase = (snap(-v_min / resolution) + (lock.get("row_phase") or 0)) % ph_
            phases = (row_phase, col_phase)
        result = _pack_orientation(occupancy, resolution, w, h, phases=phases)
        if phases is not None:
            # THE FRAME MAY COST A FACE A ROW OR A COLUMN, NOT A THIRD OF IT.
            # A locked grid on a narrow strip loses a row wherever the
            # strip's edges miss the grid lines (28 Melbourne Street's 38
            # strips: 207 -> 119 panels), and one orientation for the whole
            # building loses far more on a flat roof, where landscape rows
            # are half the depth of portrait ones (24 Beach Street: 340 ->
            # 205 with the bearing right and rows unlocked). So each face is
            # also packed free, in both orientations, and if the frame
            # places fewer than (1 - FRAME_MAX_LOSS) of the better one, the
            # face leaves the frame: alignment where it is cheap, count where
            # alignment is not.
            best_free, free_portrait = None, is_portrait
            free_orients = ((True, (panel_width, panel_height)), (False, (panel_height, panel_width)))
            if RACKING:
                free_orients = tuple(o for o in free_orients if o[0] == is_portrait)
            for fp, (fw, fh) in free_orients:
                fr = _pack_orientation(occupancy, resolution, fw, fh)
                if fr and (best_free is None or len(fr[0]) > len(best_free[0]) * (1.0 + LANDSCAPE_WIN_MARGIN if not fp else 1.0)):
                    best_free, free_portrait = fr, fp
            locked_n = len(result[0]) if result else 0
            if best_free and len(best_free[0]) * (1.0 - FRAME_MAX_LOSS) > locked_n:
                result, is_portrait = best_free, free_portrait
        # A FACE THAT CANNOT HOLD AN ARRAY IN THE BUILDING'S ORIENTATION
        # may turn the other way -- the whole face, never part of it
        # (racks run either way; mixing on one rack is what never happens).
        # The orientation trials in register_frame turn too, so each trial
        # counts the layout its choice would really produce. Without that,
        # a narrow strip only landscape fits scored for landscape alone and
        # swung the whole building: 44 Beach St's 3.4 m slope went to two
        # landscape rows (27 panels on the roof) where an installer racks one
        # portrait row; with the trial turning that strip as the locked fit
        # does, it is portrait, with the strip landscape (24 panels).
        # SOLAR_TRIAL_TURN=0 turns only the locked fit, as before.
        if (lock and RACKING and (phases is not None or TRIAL_TURN)
                and (len(result[0]) if result else 0) < ARRAY_MIN_PANELS):
            ow, oh = (panel_height, panel_width) if is_portrait else (panel_width, panel_height)
            alt = _pack_orientation(occupancy, resolution, ow, oh)
            if alt and len(alt[0]) >= ARRAY_MIN_PANELS:
                result, is_portrait = alt, not is_portrait
        if result:
            placed_o, wc, hc = result
            candidates.append((is_portrait, placed_o, wc, hc))

    panels = []
    if candidates:
        by_orient = {c[0]: c for c in candidates}
        port, land = by_orient.get(True), by_orient.get(False)
        if RACKING:
            # an orientation that cannot hold one real array does not count:
            # portrait winning with 2 panels that the array rule then drops
            # left whole clear faces empty (5370794, racking A/B, 20 Oct)
            port = port if port and len(port[1]) >= ARRAY_MIN_PANELS else (None if land and len(land[1]) >= ARRAY_MIN_PANELS else port)
            land = land if land and len(land[1]) >= ARRAY_MIN_PANELS else (None if port and len(port[1]) >= ARRAY_MIN_PANELS else land)
        if _has_twin(facet, sibling_facets):
            # Symmetric pair: no contest. Portrait on both sides, exactly as an
            # installer would rack a gable, unless portrait fits nothing here.
            # (land can be None too -- portrait-present-but-empty with no
            # landscape candidate crashed the whole building's build.)
            chosen = port if (port and port[1]) else (land or port)
        elif port and land:
            chosen = land if len(land[1]) > len(port[1]) * (1.0 + LANDSCAPE_WIN_MARGIN) else port
        else:
            chosen = port or land
        _, placed, _pw, _ph = chosen

        # POCKETS: 100% should place every panel that fits. One grid in one
        # orientation leaves usable pockets -- odd corners, strips beside
        # obstructions -- that the other orientation or a shifted origin
        # would take. So the residue (every placed panel blanked, with a
        # one-cell gap) is packed again, free, in both orientations, and the
        # better result is emitted as extra panels tagged gap_fill, which
        # assign_fill_ranks and rerank_layouts keep at fill_rank 100: they
        # appear only at 100% density, never in a partial layout.
        #
        # A pass with this intent existed until 24 Sep 2026 and never placed
        # anything: it tagged a PLACED panel gap_fill when the residue pack
        # returned the same rectangle, which it cannot, and never emitted its
        # own panels.
        occ2 = occupancy.copy()
        for r0, c0, r1, c1 in placed:
            r0, c0, r1, c1 = int(np.floor(r0)), int(np.floor(c0)), int(np.ceil(r1)), int(np.ceil(c1))
            occ2[max(0, r0 - 1):r1 + 1, max(0, c0 - 1):c1 + 1] = False
        extra = []
        if occ2.any() and not RACKING:
            for w2, h2 in ((panel_width, panel_height), (panel_height, panel_width)):
                got = _pack_orientation(occ2, resolution, w2, h2)
                if got and len(got[0]) > len(extra):
                    extra = got[0]
        gap_set = set(map(tuple, extra))

        for r0, c0, r1, c1 in list(placed) + list(extra):
            u0, v0 = u_min + c0 * resolution, v_min + r0 * resolution
            u1, v1 = u_min + c1 * resolution, v_min + r1 * resolution
            corners_u = [u0, u1, u1, u0]
            corners_v = [v0, v0, v1, v1]
            wx, wy = to_world(corners_u, corners_v)
            panel_poly = Polygon(zip(wx, wy))
            panels.append({
                **({"gap_fill": True} if (r0, c0, r1, c1) in gap_set else {}),
                "building_id": facet["building_id"],
                "facet_aspect_deg": facet["aspect_deg"],
                "facet_slope_deg": facet["slope_deg"],
                "geometry": panel_poly,
                "area_m2": panel_width * panel_height,  # true panel area, not plan-view (foreshortened) area
                # Placement sequence within this facet (row-major across parts) -- the density
                # filter fills in this order so a partial layout is contiguous rows, like a real
                # staged install, not a scatter of individually-scored panels. facet_key groups
                # a facet's panels through the flat cross-facet sort even when two facets share
                # an identical binned POA (common: two parallel strips of the same roof plane),
                # which would otherwise interleave their per-facet order sequences.
                "order": len(panels),
                "facet_key": id(facet),
            })

    return panels


MAIN_ARRAY_MIN_PANELS = 10  # straggler banding only applies when the building's largest
# array is at least this big: a "big commercial main array" exists. Below it (residential),
# a couple of 2-panel blocks IS the install -- never banded (direct user feedback).
STRAGGLER_MAX_SHARE = 0.35  # low-fit demotion may take at most this share of a roof's panels
STRAGGLER_RANK_FLOOR = 80  # stragglers rank 81..100: the 80% default density shows exactly
# the arrays an installer would quote; sliding past 80 progressively adds the extras.
MINOR_ARRAY_MIN_PANELS = 4  # a straggler group smaller than this is dropped (see below) --
# roughly the smallest string a real installer bothers mounting and wiring separately
MINOR_ARRAY_MIN_FRACTION = 0.25  # ...unless it's still a meaningful share of the building's
# largest array, which keeps legitimately tiny roofs (a 2-3 panel cottage) fully intact
MINOR_ARRAY_ALWAYS_KEEP_PANELS = 20  # ...and an array this size is a real install whatever
# else is on the roof. The relative test alone does not scale to big commercial roofs: 25% of
# 29 Park St's 399-panel main array is 100 panels, which called its 72-panel secondary array a
# fragment. That is a ~32 kW array; big secondary roofs with room for big arrays should
# be filled.


def drop_minor_arrays(facet_panels):
    """facet_panels: list of per-facet panel lists for ONE building. Returns
    the same structure with straggler groups emptied out.

    Real installers concentrate on the good contiguous areas; a couple of
    lone panels on a far corner of the roof, while the main array sits
    elsewhere, is visual noise and not how systems get quoted or built
    (direct user feedback, matching what the Brisbane real-installation
    survey showed: installs are one or two compact arrays, not confetti).
    A facet's group is dropped when it's both small in absolute terms
    (< MINOR_ARRAY_MIN_PANELS) and small relative to the building's largest
    group (< MINOR_ARRAY_MIN_FRACTION of it) -- the relative test is what
    protects a genuinely small roof whose "largest array" is itself 2-3
    panels: there, 2 panels IS the install, not a straggler."""
    # Softened (user feedback, bug-doc cycle 22 Aug): stragglers are no longer
    # DELETED -- they're tagged, and assign_fill_ranks banishes them to fill
    # ranks above STRAGGLER_RANK_FLOOR. The 80% default density therefore
    # shows main arrays only, while 100% still shows every feasible panel.
    # Banding only happens when a big main array exists (>= MAIN_ARRAY_MIN_PANELS):
    # on a small residential roof, scattered 2-panel blocks ARE the install.
    if not facet_panels:
        return facet_panels
    # pocket panels (gap_fill, 100% only) are not counted: they must not
    # decide which of the real arrays is a straggler
    main_n = lambda panels: sum(1 for p in panels if not p.get("gap_fill"))
    largest = max(main_n(panels) for panels in facet_panels)
    if largest >= MAIN_ARRAY_MIN_PANELS:
        for panels in facet_panels:
            n = main_n(panels)
            if 0 < n < max(MINOR_ARRAY_MIN_PANELS, MINOR_ARRAY_MIN_FRACTION * largest):
                for panel in panels:
                    panel["straggler"] = True
    return facet_panels


def drop_scraps(facet_panels):
    """facet_panels: list of per-facet panel lists for ONE building. Returns
    the same structure without scraps: groups of fewer than
    MIN_CLUSTER_PANELS that belong to no larger array, on a roof that has a
    main array (MAIN_ARRAY_MIN_PANELS).

    A scrap was demoted to fill rank 100, so it still showed at 100% and
    counted in the roof's economic size: 93 Beach St showed sets of 3 and 2
    between its ducts beside arrays of 53-133 panels (Josh, 30 Oct: "should
    not be placed, they are clearly not part of a bigger array").

    "Part of a bigger array" is what a rail can span: panels on one face
    within ARRAY_TOUCH_M (one skipped panel, a vent in the row) share a grid
    and a rack, so 3 + 3 split by a skylight stays; panels on different
    faces join only where they touch (ARRAY_TOUCH_TOL_M). A roof whose
    largest array is under MAIN_ARRAY_MIN_PANELS keeps its small groups: on
    a small roof a pair or three IS the install. SOLAR_DROP_SCRAPS=0 off."""
    if os.environ.get("SOLAR_DROP_SCRAPS", "1") == "0" or not facet_panels:
        return facet_panels
    flat = [(fi, p) for fi, panels in enumerate(facet_panels) for p in panels]
    if len(flat) < MIN_CLUSTER_PANELS:
        return facet_panels
    geoms = [p["geometry"] for _, p in flat]
    tree = STRtree(geoms)
    parent = list(range(len(flat)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, g in enumerate(geoms):
        for j in tree.query(g.buffer(ARRAY_TOUCH_M)):
            j = int(j)
            if j <= i:
                continue
            gap = g.distance(geoms[j])
            if gap <= ARRAY_TOUCH_TOL_M or (flat[i][0] == flat[j][0] and gap <= ARRAY_TOUCH_M):
                parent[find(i)] = find(j)
    size = {}
    for i in range(len(flat)):
        size[find(i)] = size.get(find(i), 0) + 1
    if max(size.values()) < MAIN_ARRAY_MIN_PANELS:
        return facet_panels
    keep = [[] for _ in facet_panels]
    for i, (fi, p) in enumerate(flat):
        if size[find(i)] >= MIN_CLUSTER_PANELS:
            keep[fi].append(p)
    return keep


def _erosion_order(panels, poa_key):
    """Fill order for the density slider, built by reverse erosion: strip the
    WORST panel from the full layout repeatedly, then reverse that sequence.
    Worst = least sunny, then closest to the array's edge, then furthest from
    the surviving cluster's centre.

    Why: filling row-major peels row-by-row, so a reduced system can end up a
    thin strip hugging a parapet. A real small install on a big roof is a
    compact block in the sunniest deep part of the roof. The
    edge term is normalised by the building's own array extent, so on a small
    house -- where every panel is near an edge -- it vanishes and placement
    stays realistic rather than being pushed artificially inward.
    """
    if len(panels) <= 2:
        return sorted(panels, key=lambda p: (-p[poa_key], p["facet_key"], p["order"]))

    pts = np.array([[p["geometry"].centroid.x, p["geometry"].centroid.y] for p in panels])
    span = max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1]))
    if span < 1e-6:
        return sorted(panels, key=lambda p: (-p[poa_key], p["facet_key"], p["order"]))

    poa = np.array([p[poa_key] for p in panels], dtype=float)
    poa_norm = (poa - poa.min()) / (np.ptp(poa) or 1.0)

    # Iterative erosion is O(n^2); on the biggest roofs (the airport fits
    # ~6,000 panels) that is minutes per building across 15k buildings. Above
    # this size, score once against the whole array's centre and sort -- same
    # compact-core behaviour, O(n log n).
    if len(panels) > 600:
        centre = pts.mean(axis=0)
        d = np.linalg.norm(pts - centre, axis=1)
        edginess = d / (d.max() or 1.0)
        score = poa_norm - 0.55 * edginess
        order = np.argsort(-score)
        return [panels[i] for i in order]

    alive = np.ones(len(panels), dtype=bool)
    removal = []
    tree_pts = pts
    for _ in range(len(panels) - 1):
        idx = np.flatnonzero(alive)
        live = tree_pts[idx]
        centre = live.mean(axis=0)
        # distance to the live cluster's edge, approximated by how far each
        # panel sits from the centre relative to the cluster's own reach
        d = np.linalg.norm(live - centre, axis=1)
        reach = d.max() or 1.0
        edginess = d / reach                     # 0 centre .. 1 rim
        score = poa_norm[idx] - 0.55 * edginess  # higher = keep longer
        worst_local = int(np.argmin(score))
        worst = int(idx[worst_local])
        removal.append(worst)
        alive[worst] = False
    removal.append(int(np.flatnonzero(alive)[0]))
    # reversed removal = fill order (last removed is filled first)
    return [panels[i] for i in reversed(removal)]


def _tag_fragment_arrays(panels):
    """Re-tag stragglers using TRUE contiguous array size.

    drop_minor_arrays makes this judgement per FACET -- it treats "every panel
    on this facet" as one array. On 29 Park St that is wrong in the way that
    matters: the roof is curved, segmentation splits it into three sections,
    each section holds plenty of panels, so nothing is a straggler -- while
    within each section the panels are a big clean block PLUS a scatter of
    lone panels and 2-3 panel fragments surrounding a large array. Facet size cannot see
    those; contiguous array size can.

    Same two thresholds as drop_minor_arrays, and the same relative test that
    protects a genuinely small roof where a 2-panel block IS the install."""
    if not panels:
        return panels
    largest = max(p.get("array_size", 1) for p in panels)
    if largest < MAIN_ARRAY_MIN_PANELS:
        return panels   # residential: scattered small blocks are the install
    cutoff = min(MINOR_ARRAY_ALWAYS_KEEP_PANELS,
                 max(MINOR_ARRAY_MIN_PANELS, MINOR_ARRAY_MIN_FRACTION * largest))
    for p in panels:
        p["straggler"] = p.get("array_size", 1) < cutoff
    # A small array is only a straggler if it is also NOT the sunny one. The
    # unconditional demotion sent small sunny arrays to the remove-first band,
    # so lowering density stripped good panels while a big shaded array
    # survived. The rule: remove the shadiest, lowest-producing first.
    # A fragment whose mean yield beats the main arrays' mean stays ranked on
    # yield like everything else; scrappiness only tie-breaks among equals.
    poa = "poa_kwh_m2_yr"
    mains = [q[poa] for q in panels if not q.get("straggler") and q.get(poa)]
    if mains:
        main_mean = sum(mains) / len(mains)
        by_arr = {}
        for q in panels:
            if q.get("straggler"):
                by_arr.setdefault(q.get("array_id", 0), []).append(q)
        for arr in by_arr.values():
            vals = [q[poa] for q in arr if q.get(poa)]
            if vals and sum(vals) / len(vals) >= main_mean:
                for q in arr:
                    q["straggler"] = False
    return panels


# ONE ARRAY, ONE WAY OF FACING. Panels that touch across a valley or a hip
# are one block by contact (_assign_array_membership) but not one install:
# they face different ways. Ranked as one block they share one mean yield,
# so a sunny face joined to a shady one waits behind every array sunnier than
# their average. 5 Panorama Place: the north slope's 4 panels (1,424
# kWh/m2) touched the 34 on a south-falling strip (1,012) across the valley;
# the 38 averaged 441 kWh a panel and filled after the south slope's 20
# (492), so Auto's 28 sat on the south side with the north slope bare.
# For ORDERING only, faces within ORIENT_SAME_ASPECT_DEG and
# ORIENT_SAME_SLOPE_DEG of each other (or both under ORIENT_FLAT_DEG) are
# one group; array_id, array_size, confetti and straggler tags are
# unchanged. SOLAR_ORDER_BY_ORIENTATION=0 orders by array alone.
ORDER_BY_ORIENTATION = os.environ.get("SOLAR_ORDER_BY_ORIENTATION", "1") != "0"
ORIENT_SAME_ASPECT_DEG = 30.0
ORIENT_SAME_SLOPE_DEG = 8.0
ORIENT_FLAT_DEG = 5.0


def _same_orientation(a, b):
    """True when two (slope, aspect) faces are one way of facing."""
    (sa, aa), (sb, ab) = a, b
    if sa < ORIENT_FLAT_DEG and sb < ORIENT_FLAT_DEG:
        return True
    if abs(sa - sb) > ORIENT_SAME_SLOPE_DEG:
        return False
    if sa < ORIENT_FLAT_DEG or sb < ORIENT_FLAT_DEG:
        return False
    return abs((aa - ab + 180.0) % 360.0 - 180.0) <= ORIENT_SAME_ASPECT_DEG


def _orientation_groups(panels):
    """{id(panel): label}: panels of one array that face one way share a
    label (see ORDER_BY_ORIENTATION); every label is 0 when it is off or a
    panel does not carry its face's orientation."""
    out, reps = {}, {}
    for q in panels:
        if (not ORDER_BY_ORIENTATION or q.get("facet_slope_deg") is None
                or q.get("facet_aspect_deg") is None):
            out[id(q)] = 0
            continue
        o = (float(q["facet_slope_deg"]), float(q["facet_aspect_deg"]))
        lst = reps.setdefault(q.get("array_id", 0), [])
        for i, r in enumerate(lst):
            if _same_orientation(o, r):
                out[id(q)] = i + 1
                break
        else:
            lst.append(o)
            out[id(q)] = len(lst)
    return out


def _order_by_array(panels, poa_key):
    """Fill order that finishes one array before starting the next.

    The old order eroded the building's whole panel set at once, scored by
    sunniness. So reducing the density slider stripped the least sunny SIDE
    first -- a large clean array -- while lone panels on the sunny side
    survived, because sunniness is a per-panel property and being a fragment
    is not. Removing one side's panels before the lonely panels and small
    arrays elsewhere is unrealistic.

    Arrays are taken in order of total yield, so the main array fills first
    and a big secondary roof follows, while fragments -- already tagged
    stragglers by _tag_fragment_arrays -- sit in the band above. Within an
    array the existing reverse-erosion order still applies, so a partly-filled
    array is a compact block in its sunniest deep part rather than a thin
    strip. Reducing therefore cleans up the ragged edges of one array at a
    time before it starts removing whole arrays."""
    if not panels:
        return []
    groups, way = {}, _orientation_groups(panels)
    for p in panels:
        groups.setdefault((p.get("array_id", 0), way[id(p)]), []).append(p)
    # MEAN yield per panel, not total. Total let a big shaded array outrank a
    # small sunny one -- 40 panels x poor sun beats 12 x full sun on total --
    # so lowering the density slider stripped the SUNNY panels first
    # (#4740662). The shadiest, lowest-producing panels must go first.
    # Fragments are already fenced into the straggler band above, so
    # mean cannot promote a two-panel scrap over a real array; among real
    # arrays the sunniest fills first, which is also the order an installer
    # would actually build them.
    ordered = sorted(groups.values(),
                     key=lambda g: (-sum(q[poa_key] for q in g) / len(g), -len(g)))
    ordered = _larger_first_among_equals(ordered, poa_key)
    out = []
    for g in ordered:
        out.extend(_block_order(g, poa_key) if BLOCK_ORDER else _erosion_order(g, poa_key))
    return out


# ARRAYS AS SUNNY AS EACH OTHER: THE LARGER FILLS FIRST. SOLAR_ARRAY_SUN_BAND
# (off at 0) is the share of yield within which two arrays count as equally
# sunny; among those the one with more panels fills first. Ordered by mean
# yield alone, 31 Trent Street, Island Bay (#5129652) filled a 12-panel
# lean-to at 3 degrees (1,253 kWh/m2 after shade) before the 18-panel east
# face of the main roof (1,240): 1% apart, which is inside what the sun model
# and a 1 m surface can tell apart, and no installer starts on the lean-to.
# The band is taken from the sunniest array still to place, so a chain of
# small steps cannot carry a much shadier array forward.
ARRAY_SUN_BAND = float(os.environ.get("SOLAR_ARRAY_SUN_BAND", "0"))


def _larger_first_among_equals(arrays, poa_key, band=None):
    """`arrays` (sunniest first) with each run of equally sunny ones largest first."""
    band = ARRAY_SUN_BAND if band is None else band
    if band <= 0 or len(arrays) < 2:
        return arrays
    mean = lambda g: sum(q[poa_key] for q in g) / len(g)
    left, out = list(arrays), []
    while left:
        top = max(mean(g) for g in left)
        equal = [g for g in left if mean(g) >= top * (1.0 - band)]
        pick = max(equal, key=lambda g: (len(g), mean(g)))
        out.append(pick)
        left = [g for g in left if g is not pick]
    return out


# FILL ORDER BUILDS AN ARRAY (Josh, 21 Oct: a partial system on 12 Brunswick
# St was "all separated ... random groups of panels or single ones" -- "it
# would be clean arrays all attached to each other"). The erosion order above
# ranks by each panel's own yield, normalised to the array's full range: on a
# big open roof the differences are shading noise, stretched to 0..1, so the
# first N panels were scattered. Now a panel goes earlier only if it is
# meaningfully sunnier (SUN_BAND share of the array's mean), and within that
# the array fills row by row along its rails, outward from its best row -- so
# any partial size is whole rows joined into one block. SOLAR_BLOCK_ORDER=0
# restores the erosion order.
BLOCK_ORDER = os.environ.get("SOLAR_BLOCK_ORDER", "1") == "1"
SUN_BAND = 0.03


def _row_axes(panels):
    """Unit vectors along the rails (u) and across them (v) for one array, and
    a panel's extent across the rails."""
    q = panels[0]
    cs = np.asarray(q["geometry"].minimum_rotated_rectangle.exterior.coords)[:3]
    e1, e2 = cs[1] - cs[0], cs[2] - cs[1]
    a, sl = q.get("facet_aspect_deg"), q.get("facet_slope_deg") or 0.0
    if a is not None and sl > 3.0:
        u = np.array([math.cos(math.radians(a)), -math.sin(math.radians(a))])   # along the eave
    else:
        pts = np.array([[p["geometry"].centroid.x, p["geometry"].centroid.y] for p in panels])
        if len(pts) >= 3 and np.ptp(pts, axis=0).max() > 0:
            w, vecs = np.linalg.eigh(np.cov((pts - pts.mean(axis=0)).T))
            u = vecs[:, int(np.argmax(w))]                                  # the array's long way
        else:
            u = e1 / (np.linalg.norm(e1) or 1.0)
    u = u / (np.linalg.norm(u) or 1.0)
    v = np.array([-u[1], u[0]])
    ring = np.asarray(q["geometry"].exterior.coords)
    across = float(np.ptp(ring @ v)) or 1.0
    return u, v, across


def _block_order(panels, poa_key):
    if len(panels) <= 2:
        return sorted(panels, key=lambda p: (-p[poa_key], p["facet_key"], p["order"]))
    u, v, across = _row_axes(panels)
    cen = np.array([[p["geometry"].centroid.x, p["geometry"].centroid.y] for p in panels])
    pu, pv = cen @ u, cen @ v
    row = np.round((pv - pv.min()) / across).astype(int)
    poa = np.array([p[poa_key] for p in panels], dtype=float)
    step = SUN_BAND * (poa.mean() or 1.0)
    rows = {r: poa[row == r].mean() for r in np.unique(row)}
    top = max(rows.values())
    rband = {r: int((top - m) // step) for r, m in rows.items()}      # 0 = best band
    best = min(rband.values())
    seed = min((r for r in rows if rband[r] == best), key=lambda r: (-rows[r], r))
    # WITHIN A ROW, ONE CONTINUOUS RUN (Josh, 26 Oct, 39 Panorama Tce: "it
    # should not leave standalone panels in the middle of an array ...
    # installers would make the array shorter, not split it"). Each panel's
    # own sun used to come before its place in the row, so a slightly shaded
    # panel mid-row was the first to go and left a hole. Now a row grows from
    # its sunniest panel one neighbour at a time, always to the sunnier side:
    # every partial row is one unbroken run, shortened from its shadier end.
    within = np.zeros(len(panels), dtype=int)
    for r in np.unique(row):
        idx = [int(i) for i in np.where(row == r)[0]]
        idx.sort(key=lambda i: pu[i])
        k = max(range(len(idx)), key=lambda j: (poa[idx[j]], -abs(j - (len(idx) - 1) / 2)))
        lo = hi = k
        within[idx[k]] = 0
        n = 1
        while n < len(idx):
            left = poa[idx[lo - 1]] if lo > 0 else -np.inf
            right = poa[idx[hi + 1]] if hi < len(idx) - 1 else -np.inf
            if right >= left:
                hi += 1; within[idx[hi]] = n
            else:
                lo -= 1; within[idx[lo]] = n
            n += 1
    key = [(rband[row[i]], abs(int(row[i]) - seed), int(row[i]), int(within[i]))
           for i in range(len(panels))]
    return [panels[i] for i in sorted(range(len(panels)), key=lambda i: key[i])]


def assign_fill_ranks(panels, poa_key="poa_kwh_m2_yr"):
    """Writes p["fill_rank"] (1..100, integer percentile) onto every panel of
    ONE building, following exactly apply_panel_density's fill order
    (sunniest facet first, then row-major within the facet). The frontend
    filters panels to fill_rank <= density% client-side, which is what makes
    the density slider work on the static deployed site with no server."""
    if not panels:
        return panels
    # POCKET PANELS (gap_fill) ARE RANKED APART, AFTER EVERYTHING ELSE. They
    # exist for 100% only, and they sit beside the real arrays: grouped with
    # them they would bridge arrays, change which count as confetti or
    # stragglers, and so change what every partial layout shows. The real
    # panels are ranked exactly as if the pockets did not exist.
    pocket = [p for p in panels if p.get("gap_fill")]
    if pocket:
        rest = [p for p in panels if not p.get("gap_fill")]
        assign_fill_ranks(rest, poa_key)
        _assign_array_membership(pocket)
        base_id = max((p.get("array_id", 0) for p in rest), default=0)
        n_rest = len(rest)
        for i, p in enumerate(sorted(pocket, key=lambda p: (-p[poa_key], p["facet_key"], p["order"]))):
            p["array_id"] = p.get("array_id", 0) + base_id
            p["fill_rank"] = 100
            p["fill_order"] = n_rest + i + 1
        return panels
    # Array membership is computed FIRST because the ordering below depends on
    # it. It used to run at the end, purely as metadata for the frontend, which
    # meant the pipeline had a correct notion of "one contiguous array" and
    # then ranked panels without using it.
    _assign_array_membership(panels)
    # Cluster-level cleanliness (see MIN_CLUSTER_PANELS): contiguous groups
    # under four panels are visual confetti unless they are all the roof has.
    # This runs on TRUE touching-cluster ids, which is what drop_minor_arrays
    # (per-facet groups) cannot see -- a facet whose five panels are split 3+2
    # by an obstruction passed that filter and still looked random on the map.
    sizes = {}
    for q in panels:
        sizes[q.get("array_id", 0)] = sizes.get(q.get("array_id", 0), 0) + 1
    if sizes and max(sizes.values()) >= MIN_CLUSTER_PANELS:
        # 100% panel density places every possible panel, so confetti is
        # not deleted -- it is DEMOTED to the very top
        # of the slider. Below 100% the map shows clean arrays; at 100% every
        # panel that physically fits appears.
        for q in panels:
            if sizes[q.get("array_id", 0)] < MIN_CLUSTER_PANELS:
                q["confetti"] = True
    _tag_fragment_arrays(panels)
    # low_conf_fit panels (poor plane-fit big-roof facets) stay demoted even
    # when they form a large array -- the tagger above rewrites "straggler"
    # from array size alone and was promoting them back to default density.
    for p in panels:
        if p.get("low_conf_fit"):
            p["straggler"] = True
    # A DEMOTION CANNOT SWALLOW THE ROOF. The low-fit rule on big roofs sends
    # a facet's panels to the straggler band when its LiDAR plane fit is poor
    # -- right for a plant deck, wrong for a flat commercial roof with vents
    # on it, where the fit is poor BECAUSE of the vents and the panels are
    # fine. 22 Earl Street: 601 of 686 panels demoted, so the 80% slider
    # showed 85 panels and 100% showed 686. Twenty buildings on the live
    # build hid over half their panels at 80%, 4,954 panels between them.
    # When the low-fit demotion would take more than STRAGGLER_MAX_SHARE of
    # the building, the tag is describing the roof, not the stragglers: those
    # panels go back into the main order, ranked by yield like everything
    # else. Confetti and fragments -- tagged by array size -- stay demoted.
    low_fit_only = [p for p in panels if p.get("straggler") and p.get("low_conf_fit")
                    and not p.get("confetti")
                    and p.get("array_size", 1) >= MIN_CLUSTER_PANELS]
    if low_fit_only and len(low_fit_only) > STRAGGLER_MAX_SHARE * len(panels):
        for p in low_fit_only:
            p["straggler"] = False
    # the shady side fills after everything on the sunny side, whatever the
    # size of its array (build_layout_geojson.SHADY_SIDE_PANELS); set after
    # the two rules above so neither promotes it back
    for p in panels:
        if p.get("shady_side"):
            p["straggler"] = True
    main = _order_by_array(([p for p in panels if not p.get("straggler")]), poa_key)
    extras = sorted((p for p in panels if p.get("straggler") and not p.get("shady_side")),
                    key=lambda p: (-p[poa_key], p["facet_key"], p["order"]))
    # the shady side grows as arrays do, a block at a time: ordered by yield
    # alone it filled as a ragged staircase across the face (84 Panorama
    # Terrace, test street round 7)
    extras += _order_by_array([p for p in panels if p.get("shady_side")], poa_key)
    # Main arrays occupy ranks 1..STRAGGLER_RANK_FLOOR, stragglers the band
    # above -- guaranteeing the default density cut excludes exactly the
    # stragglers regardless of their share of the building's panels.
    for i, p in enumerate(main):
        p["fill_rank"] = int(np.ceil((i + 1) / len(main) * STRAGGLER_RANK_FLOOR))
    for j, p in enumerate(extras):
        p["fill_rank"] = STRAGGLER_RANK_FLOOR + int(np.ceil((j + 1) / len(extras) * (100 - STRAGGLER_RANK_FLOOR)))

    # fill_order is the same sequence as an EXACT COUNT, 1..N, not a percentile.
    # A percentile cannot express "the best 14 panels", and that is the question
    # a real quote asks: an installer looks for an easy spot for a 6kW or 9kW
    # system, finds the best place for an array that size, and quotes on it
    # Because the order comes from reverse erosion -- repeatedly strip
    # the worst panel, then reverse -- the first N of it is already a compact
    # block in the sunniest deep part of the roof, which is exactly the array
    # such an installer would pick. So a target system size becomes
    # "fill_order <= ceil(target_kW / panel_kW)", client-side, with no rebuild
    # needed to change the targets.
    ordered = main + extras
    # The 100%-only band: confetti clusters and pocket panels appear when the
    # slider says "everything", and only then.
    tail = [p for p in ordered if p.get("confetti") or p.get("gap_fill")]
    for p in tail:
        p["fill_rank"] = 100
    # By identity: `p not in tail` compared whole panel dicts (geometry
    # included) against every tail panel. No two panels are equal -- each
    # has its own (facet_key, order) -- so identity is the same test, in O(N).
    tail_ids = {id(p) for p in tail}
    ordered = [p for p in ordered if id(p) not in tail_ids] + tail
    for i, p in enumerate(ordered):
        p["fill_order"] = i + 1
    return panels


MIN_CLUSTER_PANELS = 4       # 100% density once looked randomly placed: neither
# every panel nor only clean arrays. So 100% now MEANS "every clean array":
# a group under four panels that belongs to no larger array is dropped at fit
# time (drop_scraps) on a roof with a main array; assign_fill_ranks demotes
# any touching cluster under four that is left (a block bridged to an array
# by a rail) to rank 100. A small roof keeps its scrap: some only fit one,
# and it is still worth showing.
ARRAY_TOUCH_TOL_M = 0.35   # panels this close are the same physical array (tile gaps are 4cm)


def _assign_array_membership(panels):
    """Writes array_id and array_size onto every panel: which contiguous block
    of touching panels it belongs to, and how big that block is.

    This is what lets the frontend express "clean arrays only, nothing under N
    panels" as a filter, instead of it having to be a baked-in placement rule.
    Both are per-building integers and cost one small field each in the tiles,
    so the rules can be retuned without a three-hour rebuild."""
    if not panels:
        return panels
    geoms = [p["geometry"] for p in panels]
    tree = STRtree(geoms)
    seen, gid = {}, 0
    for i in range(len(geoms)):
        if i in seen:
            continue
        gid += 1
        stack, members = [i], []
        seen[i] = gid
        while stack:
            k = stack.pop()
            members.append(k)
            probe = geoms[k].buffer(ARRAY_TOUCH_TOL_M)
            for j in tree.query(probe):
                j = int(j)
                if j not in seen and probe.intersects(geoms[j]):
                    seen[j] = gid
                    stack.append(j)
        for k in members:
            panels[k]["array_id"] = gid
            panels[k]["array_size"] = len(members)
    return panels


def apply_panel_density(panels, density_pct, poa_key="poa_kwh_m2_yr"):
    """Keeps only the top density_pct% of panels across a building's *whole*
    panel list (spanning every facet), ranked sunniest-facet-first and,
    within a facet, in row-major placement order -- so a partial layout is
    the sunniest facet filling up contiguously, row by row, the way a real
    staged install grows, rather than a scatter of individually-scored
    panels (the original clearance-ranked version looked exactly like that
    scatter). density_pct=100 returns every panel unchanged --
    fit_panels_on_facet's own output is already "every feasible panel", so
    this only ever removes panels, never adds ones that placement itself
    ruled out (an obstruction, an edge, a roof join) -- density controls
    *how much* of the feasible area is used, not a relaxation of what
    counts as feasible in the first place. Each panel dict must carry
    poa_key (annual POA irradiance for its own facet's slope/aspect, e.g.
    from SolarModel.annual_poa_kwh_per_m2) plus the order and facet_key
    fields fit_panels_on_facet already attaches; facet_key keeps a facet's
    panels grouped through the sort when two facets share an identical
    binned POA."""
    if density_pct >= 100 or not panels:
        return panels
    density_pct = max(0.0, density_pct)
    ranked = sorted(panels, key=lambda p: (-p[poa_key], p["facet_key"], p["order"]))
    keep_n = int(round(len(ranked) * density_pct / 100))
    return ranked[:keep_n]


def enforce_arrays(panels, min_panels=None, face_area=None):
    """One face's panels: no lone panel, and at least ARRAY_MIN_PANELS (3) in all.
    A lone panel or a pair stuck in a corner is not an install (Josh's
    verdicts, 20 Oct: "single panels in strange places" on six of his 25
    roofs). The face's panels share one grid (one frame, one orientation), so
    blocks split by a skylight or chimney are still one install on aligned
    rails: two blocks of 3, or 2 + 2 along a row, stay; a pair alone goes,
    except on a face under ARRAY_PAIR_FACE_M2 (pass face_area, plan m2). Requiring 4 *touching*
    panels emptied 40 good faces in the 400-roof sample (4747521, 5370837)."""
    if not RACKING or not panels:
        return panels
    from shapely.strtree import STRtree
    k = ARRAY_MIN_PANELS if min_panels is None else min_panels
    if face_area is not None and face_area < ARRAY_PAIR_FACE_M2:
        k = min(k, ARRAY_MIN_GROUP)
    geoms = [p["geometry"] if isinstance(p, dict) else p for p in panels]
    tree = STRtree(geoms)
    parent = list(range(len(geoms)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, g in enumerate(geoms):
        for j in tree.query(g.buffer(ARRAY_TOUCH_M)):
            j = int(j)
            if j > i and g.distance(geoms[j]) <= ARRAY_TOUCH_M:
                parent[find(j)] = find(i)
    size = {}
    for i in range(len(geoms)):
        size[find(i)] = size.get(find(i), 0) + 1
    kept = [p for i, p in enumerate(panels) if size[find(i)] >= ARRAY_MIN_GROUP]
    return kept if len(kept) >= k else []


# INSTALLER-SHAPED ARRAYS (on; SOLAR_RECT_ARRAYS=0 turns it off). Josh, 20
# Oct: layouts must "look like how real installs would be laid out". An
# installer racks a face in rows: each row a continuous run on its rails,
# rows stepped where the face narrows. A single panel on its own in a row --
# a bump on top of a block, a stray in a corner -- is not on any rail run, so
# it goes, unless the whole array is one column (portrait panels stacked up a
# narrow face). Steps stay: rows of 6, 5, 4 on a hip face are a real install;
# a plain rectangle cover cut them to a 3 x 4 block.
RECT_ARRAYS = os.environ.get("SOLAR_RECT_ARRAYS", "1") == "1"


def shape_arrays(panels, face_area=None):
    """One face's panels as installer rows (see RECT_ARRAYS)."""
    if not (RACKING and RECT_ARRAYS) or len(panels) < 3:
        return panels
    geoms = [p["geometry"] if isinstance(p, dict) else p for p in panels]
    cs = np.asarray(geoms[0].minimum_rotated_rectangle.exterior.coords)[:3]
    e1, e2 = cs[1] - cs[0], cs[2] - cs[1]
    # rows run along the eave: horizontal, square to the face's aspect, snapped
    # to the panel edge nearest that; on a flat face (or without an aspect)
    # along the panel's short side -- portrait, the default racking
    q = panels[0] if isinstance(panels[0], dict) else {}
    a, sl = q.get("facet_aspect_deg"), q.get("facet_slope_deg") or 0.0
    if a is not None and sl > 3.0:
        eave = np.array([math.cos(math.radians(a)), -math.sin(math.radians(a))])
        along = e1 if abs(e1 @ eave) / (np.linalg.norm(e1) or 1.0) >= abs(e2 @ eave) / (np.linalg.norm(e2) or 1.0) else e2
    else:
        along = e1 if np.linalg.norm(e1) <= np.linalg.norm(e2) else e2
    across = e2 if along is e1 else e1
    u = along / (np.linalg.norm(along) or 1.0)
    v = np.array([-u[1], u[0]])
    wu, hv = float(np.linalg.norm(along)) or 1.0, float(np.linalg.norm(across)) or 1.0
    cen = np.array([[g.centroid.x, g.centroid.y] for g in geoms])
    pu, pv = cen @ u, cen @ v
    row = np.round((pv - pv.min()) / hv).astype(int)
    # runs along each row: neighbours closer than one panel width plus a small gap
    keep = np.ones(len(panels), dtype=bool)
    runs = []
    for r in np.unique(row):
        idx = np.where(row == r)[0]
        idx = idx[np.argsort(pu[idx])]
        run = [idx[0]]
        for a, b in zip(idx[:-1], idx[1:]):
            if pu[b] - pu[a] <= wu * 1.25:
                run.append(b)
            else:
                runs.append(run); run = [b]
        runs.append(run)
    if any(len(r) >= 2 for r in runs):
        for r in runs:
            if len(r) == 1:
                keep[r[0]] = False
    kept = [p for i, p in enumerate(panels) if keep[i]]
    if len(kept) == len(panels):
        return kept
    # Never empty a face to tidy it: on a narrow face the singles can be most
    # of the layout (empty good faces 5.6% -> 8.0% on 213 CBD roofs when they
    # were dropped regardless), and a face with no panels is a worse answer
    # than one with a stepped column.
    shaped = enforce_arrays(kept, face_area=face_area)
    return shaped if shaped else panels


# CENTRED ARRAYS (Josh, v55 verdicts, 4 Kent St: "panels should be more
# centered"). The packer anchors each face's grid to the building frame, so a
# face's block of panels sits hard against one side of the face with the
# spare space all on the other. Installers centre an array on its face. After
# packing, the face's panels move together -- along the rows and up the slope,
# never rotated, never fewer -- to where they stand furthest from the face's
# edges, obstructions and no-panel strips, never closer to any of them than
# they were. SOLAR_CENTRE_ARRAYS=0 turns it off.
CENTRE_ARRAYS = os.environ.get("SOLAR_CENTRE_ARRAYS", "1") == "1"
CENTRE_MAX_M = 20.0   # how far the search reaches each way (m)
CENTRE_STEP_M = 0.1


def centre_panels(panels, face_geom, blocked=()):
    """panels: one face's panel dicts (plan geometry). Returns them moved as a
    block to the middle of the run they can slide along, along the rows and
    then up the slope (each axis on its own, so a tight eave never stops the
    block centring along the face)."""
    if not CENTRE_ARRAYS or not panels or face_geom is None or face_geom.is_empty:
        return panels
    from shapely.affinity import translate
    from shapely.prepared import prep
    geoms = [p["geometry"] for p in panels]
    allowed = face_geom
    for b in blocked or ():
        try:
            allowed = allowed.difference(b)
        except Exception:
            pass
    if allowed.is_empty:
        return panels
    room = prep(allowed.buffer(1e-6))
    block = unary_union(geoms)
    if not room.contains(block):
        return panels            # it does not sit clear now: leave it to the packer's judgement
    cs = np.asarray(geoms[0].minimum_rotated_rectangle.exterior.coords)[:3]
    e1, e2 = cs[1] - cs[0], cs[2] - cs[1]
    axes = [e / (np.linalg.norm(e) or 1.0) for e in (e1, e2)]
    total = np.zeros(2)
    for ax in axes:
        reach = []
        for sgn in (1, -1):
            d = 0.0
            while d + CENTRE_STEP_M <= CENTRE_MAX_M:
                dx, dy = total + ax * sgn * (d + CENTRE_STEP_M)
                if not room.contains(translate(block, dx, dy)):
                    break
                d += CENTRE_STEP_M
            reach.append(d)
        shift = (reach[0] - reach[1]) / 2.0
        if abs(shift) >= CENTRE_STEP_M:
            total = total + ax * shift
    if not total.any():
        return panels
    return [dict(p, geometry=translate(p["geometry"], total[0], total[1])) for p in panels]
