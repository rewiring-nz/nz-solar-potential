"""Explicit public frontend assets shared by static site/preview publication."""

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]

# The Resilience Analysis box (low_solar.js) fetches climate/era5/index.json
# and the nearest cell's file at run time. They were left off this list, so on
# the live site every roof's box asked for index.json six times, got 404s and
# showed nothing (4 Dec 2026). 23 files, 0.9 MB.
CLIMATE_FILES = tuple(sorted(p.relative_to(_ROOT).as_posix()
                             for p in (_ROOT / "climate" / "era5").glob("*.json")))

FRONTEND_FILES = (
    "index.html", "rooftop-solar.html", "preview.html", "data-explorer.html",
    "build-maps.html",
    "economics.js", "bill_tool.js", "panel_editor.js", "context_menu.js", "workings.js",
    "generation.js", "sun_shadows.js", "buildings3d.js", "low_solar.js", "load_profiles.js",
    "video_export.js", "address_search.js", "home_cut.js",
    "map_layers.js", "map_layers.css", "ui.css", "methodology.css", "map_navigation.js", "pipeline_progress.js",
    "pipeline_raster_preview.js", "pipeline_tree.js",
    "pipeline_ui.js",
    "methodology.js", "methodology.json", "roadmap.json", "regional_prices.js",
    "wholesale.html", "wholesale.js", "wholesale_prices.json",
    # The public review page and the markup tool, with the progress file the
    # markup tool reads. The site is published from this list alone: both
    # pages were 404 on the live site while they were missing from it (the
    # map's own link to rate_roofs.html included, 4 Dec 2026).
    "rate_roofs.html", "mark_roofs.html", "label_progress.json",
    # every page's tab icon; without one each visit asked for /favicon.ico
    # at the domain root and got a 404
    "favicon.svg",
    *CLIMATE_FILES,
)
