# Fog-aware daily sunlight from public data (research, 4 Dec 2026)

ERA5 and every other gridded source tested miss the inland-basin fog that
makes long dark winter spells. MODIS overpasses see that fog. A day that MODIS
shows white over the site on both overpasses, under a warm (fog) cloud top,
is capped at clearness 0.20. The first tables below are the earlier
both-passes-white rule; "Telling fog from overcast" and "National run" give
the current rule.
With that cap, ERA5's dark-day share and run lengths come close to the
pyranometers' readings, using public data only.

## Measured (May–July 2016–2025)

A dark day is one under a fifth of the site's yearly mean. Cells are the share of
dark days and the longest run of them in a row.

| Site | Pyranometer | ERA5 | BARRA2 | Himawari (Open-Meteo) | ERA5 + MODIS fog | BARRA2 + MODIS fog |
|---|---|---|---|---|---|---|
| Cromwell   | 23% / 13 | 10% / 4 | 6% / 3 | 11% / 4 | **24% / 11** | 22% / 11 |
| Alexandra  | 19% / 6  | no cell | 6% / 3 | 11% / 4 | no cell | **16% / 8** |
| Lauder     | 16% / 6  | no cell | 8% / 3 | 10% / 4 | no cell | **16% / 5** |
| Wānaka     | 24% / 9 † | 10% / 4 | 8% / 3 | 14% / 4 | **16% / 9** | 14% / 9 |
| Queenstown | 11% / 4  | 11% / 3 | 13% / 6 | 13% / 5 | 17% / 5 (too dark) | 19% / 6 |

† Wānaka's sensor is shaded on winter mornings (BACKLOG.md), which raises its dark share.

Winter day-to-day correlation with the Cromwell sensor: ERA5 0.60, BARRA2
0.56, Himawari 0.58. With the fog cap on ERA5 it is 0.74.

During the 6–25 June 2023 spell at Cromwell the sensor read 1.3–2.3 MJ/m² a day.
Himawari read 5–7 MJ/m², the sunlight of a clear day; the fog-capped series reads 2.4–2.6.
On the 14 June image the fog fills the Cromwell and Upper Clutha basins while the
ranges are clear.

## Why the other sources fail

ERA5 (about 25 km) and BARRA2 (12 km) are models, and their cells are wider
than the basin floor. Himawari's sunlight retrieval treats the fog top as
clear or thin. On days MODIS shows white on both passes and Himawari calls
sunny, the Cromwell sensor's median clearness is 0.20 against Himawari's 0.56
(90 days, 66% dark). On days white on neither pass, 2% are dark.

## The rule (`run8.py`)

- A pass is white when its true-colour pixel block over the site (about 2.5 km)
  is bright (mean > 0.72) and grey (spread < 0.1).
- **Fog** is when both passes, Terra at about 10:30 and Aqua at about 13:30,
  are white. A day white on one pass between two fog days also counts: fog
  that lifts before one pass.
- On a fog day, clearness = min(base clearness, 0.25). Base is ERA5 or BARRA2.
- Requiring water cloud in bands 7-2-1, to set ice cloud apart, changed
  nothing measurable.

## Telling fog from overcast (`run9.py`, `run11.py`)

Queenstown's excess dark days came from frontal overcast. Both passes were
white, but the station still got 4–6 MJ/m² through breaks in the cloud.
Inversion fog has two signatures that overcast lacks. Both were measured on
wide windows (±0.2°, about 280 m pixels, `wide.py`, `widefeat.py`). The
terrain under them is Copernicus GLO-90 (`demgrid.py`).

Days with the site white on both passes:

| Site | Hills more than 500 m above the site clear: dark | Hills clouded: dark | Cloud top ≥ 264 K: dark | Cloud top < 258 K: dark |
|---|---|---|---|---|
| Cromwell   | 90% (69 days) | 61% | 88–91% | 55% |
| Alexandra  | 81% (27) | 55% | 83–100% | 51% |
| Lauder     | 91% (22) | 58% | 73–94% | 54% |
| Wānaka     | 100% (28) | 77% | 88–100% | 74% |
| Queenstown | 0% (4) | 55% | none that warm | 55% |

Band 31 (11 µm) brightness temperature gives the cloud-top temperature.
Fog tops read about 270 K and frontal tops about 239 K. The band-31 test
needs no terrain, so it also works on plains.

**Rule now:** fog = both passes white AND cloud top ≥ 264 K (plus
persistence); clearness = min(base, 0.20). Score as dark share / longest run:

| Base | Cromwell (23 / 13) | Wānaka (24 / 9) | Queenstown (11 / 4) |
|---|---|---|---|
| ERA5 alone | 10 / 4 | 10 / 4 | 11 / 3 |
| ERA5 + white on both passes (previous rule) | 24 / 11 | 16 / 9 | 17 / 5 |
| ERA5 + warm-top fog | 18 / 7 | 15 / 6 | **11 / 3** |

Queenstown is now right. Cromwell is still short: some of its dark days are
fog under frontal cloud, which no satellite sees through. A milder cap on
overcast days (0.3–0.5) changed no dark-day count.

## Licences, for a public map

| Source | Licence | Public derived use |
|---|---|---|
| ERA5 (via Open-Meteo) | CC BY 4.0 | yes, with attribution |
| BARRA2 (BoM, NCI THREDDS, no login) | CC BY 4.0, cite Su et al. 2025 | yes |
| MODIS via NASA GIBS (no login) | NASA open data, GIBS acknowledgement | yes |
| Himawari via Open-Meteo / JAXA P-Tree | JAXA: non-profit research and education, no redistribution | doubtful; not needed |
| PVOutput | free tier is personal use; republishing needs a Data Service licence | no |
| Earth Sciences NZ (NIWA) DataHub | non-commercial; derived "Outputs" need written consent | ask before relying on it |
| Solcast | research only, no third-party sharing | no |

## Scale

One GIBS WMS request at 8000 × 8000 px covers NZ (166–179 °E, 34–47.5 °S) at
about 180 m. That is 86 MB and 11 s. Two satellites over 2002–2025 come to
about 17,500 requests, or about 35,000 with bands 7-2-1, under 13 hours on
the VM with 8 in parallel. Keep the pixel blocks of the ERA5 cells' valley
points and discard the image.

## National run (`nz_daily.py`, `fog_qmap.py`)

`nz_daily.py grid` builds a 0.02° NZ land grid from Copernicus GLO-90: 75,780
cells. `nz_daily.py fetch` reduces four whole-NZ GIBS images a day (Terra and
Aqua true colour and band 31, at 0.004°) to 8 bytes per land cell: brightness,
greyness, roughness and kelvin for each pass. That is about 0.6 MB a day and
5 GB for 2002–2025, so the rule can be refitted without fetching again. Run
it on the VM in its own folder, never in the build checkout. A day already on
disk or locked by a second process is skipped. Delete stale `.lock` files
before resuming a killed run.

GIBS holds no band-31 image for 1 May to 6 June 2023 (both satellites). It
answers those days with an XML exception, and `nz_daily.py` stores them as no
data. A day with no cloud-top temperature is not fogged.

`fog_qmap.py check` scores the rule at the pyranometers from the national
features (0.02 degree cells, about 2 km). Each cell below is dark share / longest
run, May to July 2016–2025, on ERA5:

| Rule | Cromwell (23 / 13) | Wānaka (24 / 9) | Queenstown (11 / 4) |
|---|---|---|---|
| ERA5 alone | 10 / 4 | 10 / 4 | 11 / 3 |
| Station's own cell, bright ≥ 0.70, top ≥ 264 K | 19 / 9 | 16 / 6 | 13 / 3 |
| Half the cell's valley, bright ≥ 0.70, top ≥ 264 K | 18 / 7 | 16 / 6 | 11 / 3 |
| **Half the cell's valley, bright ≥ 0.66, top ≥ 264 K** | **20 / 9** | **17 / 6** | **11 / 3** |
| Half the cell's valley, bright ≥ 0.66, top ≥ 260 K | 20 / 9 | 19 / 8 | 13 / 3 |

The bold rule is the one in `fog_qmap.py`. Raising brightness to 0.74 takes
Cromwell to 16 / 6. Tops of 260–268 K move each site by three points or less.
Queenstown stays at 11 / 3 for every brightness from 0.66 at 264 K or warmer.

**A quantile map cannot carry fog.** The page's `qmaps` keep ERA5's order of
days and remap each day's place in the month. They darken the days ERA5
already calls dull, not the fog days ERA5 calls sunny:

| Same fog, applied as | Cromwell | Wānaka | Queenstown | Day-to-day correlation, Cromwell |
|---|---|---|---|---|
| a quantile map | 22 / 6 | 18 / 7 | 11 / 3 | 0.60 (as ERA5) |
| a per-day fog mask | 20 / 9 | 17 / 6 | 11 / 3 | 0.74 |

So the shipped form is a per-day mask for the MODIS years (July 2002 on),
with the quantile map only for the years before. `fog_qmap.py build` writes
the quantile map per valley ERA5 cell into `climate/era5/index.json` in the
format `tools/station_qmap.py` writes. Station maps stay first in the list,
so they keep precedence.

## Scripts

Run them from a scratch folder; downloads cache into the working directory.
`sat.py`, `barra.py` and `modis.py` fetch data. `run8.py` scores the rule at
the five stations, and `tab.py` prints the fog table. The station CSVs come
from DataHub and live in `data/stations/`, which is not in git.
