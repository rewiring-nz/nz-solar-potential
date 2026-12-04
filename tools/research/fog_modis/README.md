# Fog-aware daily sunlight from public data (research, 4 Dec 2026)

ERA5 and every other gridded source tested miss the inland-basin fog that
makes long dark winter spells. MODIS overpasses see that fog. A day that MODIS
shows white over the site on both overpasses is capped at clearness 0.25.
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
  nothing measurable. The Queenstown excess is still unexplained.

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

## Scripts

Run them from a scratch folder; downloads cache into the working directory.
`sat.py`, `barra.py` and `modis.py` fetch data. `run8.py` scores the rule at
the five stations, and `tab.py` prints the fog table. The station CSVs come
from DataHub and live in `data/stations/`, which is not in git.
