"""Role-specific acquisition footprints derived from building outlines."""

from __future__ import annotations

from collections.abc import Mapping

import config

RASTER_ROLES = ("dsm", "imagery", "reference_imagery")
ACQUISITION_ROLES = (*RASTER_ROLES, "pointcloud")


def buffered_footprints(outlines: dict, buffer_m: float) -> list[list[float]]:
    """Return WGS84 bboxes for disjoint building clusters buffered in NZTM."""
    import pyproj
    from shapely.geometry import shape
    from shapely.ops import transform, unary_union

    if isinstance(buffer_m, bool) or not isinstance(buffer_m, (int, float)) or buffer_m < 0:
        raise ValueError("Acquisition buffer must be a non-negative number")
    geometries = []
    for feature in outlines.get("features", []):
        if not isinstance(feature, dict) or not feature.get("geometry"):
            continue
        geometry = shape(feature["geometry"])
        if geometry.is_empty:
            continue
        geometries.append(geometry.buffer(float(buffer_m)))
    if not geometries:
        return []
    merged = unary_union(geometries)
    parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
    to_wgs84 = pyproj.Transformer.from_crs(
        "EPSG:2193", "EPSG:4326", always_xy=True).transform
    footprints = []
    for part in parts:
        projected = transform(to_wgs84, part)
        west, south, east, north = projected.bounds
        footprints.append([
            round(west, 6), round(south, 6), round(east, 6), round(north, 6),
        ])
    return sorted(footprints, key=lambda bbox: (bbox[0], bbox[1], bbox[2], bbox[3]))


def footprints_by_role(outlines: dict, *, buffers: Mapping[str, float] | None = None) -> dict[str, list[list[float]]]:
    """Build the acquisition footprint set for every building-data role."""
    configured = config.ACQUISITION_BUFFER_M
    if buffers is None:
        buffers = configured
    result = {}
    for role in ACQUISITION_ROLES:
        if role not in buffers:
            raise ValueError(f"Missing acquisition buffer for {role}")
        result[role] = buffered_footprints(outlines, buffers[role])
    if any(not result[role] for role in ACQUISITION_ROLES):
        raise ValueError("Cannot derive acquisition footprints without building outlines")
    return result


def footprints_from_record(record: dict, role: str) -> list[list[float]] | None:
    """Read role-specific footprints, supporting records made before this schema."""
    if role not in ACQUISITION_ROLES and role not in RASTER_ROLES:
        raise ValueError(f"Unknown acquisition role: {role}")
    by_role = record.get("acquisition_footprints_by_role") if isinstance(record, dict) else None
    if isinstance(by_role, dict) and isinstance(by_role.get(role), list):
        return by_role[role]
    legacy = record.get("acquisition_footprints") if isinstance(record, dict) else None
    return legacy if isinstance(legacy, list) and legacy else None
