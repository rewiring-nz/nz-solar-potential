# Backlog

The LiDAR's move onto the photo, in the build behind `SOLAR_LIDAR_MOVE`
(off) (23 Dec). What the move changes was measured first on the Mac's saved
maps and returns, with the drawn outline given
(`tools/experiments/plane_lab/reader_moved.py`, `face_planes.py`):

| measure | tuning roofs (98) | unseen roofs (33) |
| --- | --- | --- |
| reader's lines right, heights as laid / moved | 36 / 38 | 5 / 7 |
| reader's faces right | 28 / 26 | 4 / 6 |
| worst of line length found and real: roofs better / worse | 6 / 4 (p 0.75) | 4 / 2 (p 0.69) |
| returns within 0.1 m of their face's plane, mean of roofs | 0.633 / 0.703 | 0.619 / 0.664 |
| the same: roofs better / worse | 50 / 9 (p 5e-8) | 16 / 5 (p 0.03) |
| faces whose tilt changes by over 2 degrees / over 5 | 31% / 17% | 36% / 21% |

1. The reader's own lines and faces do not change when the heights its
   plane check uses (`line_graph.PLANES`) are moved: the check joins or
   keeps apart whole regions, and half a metre moves few of them.
2. The planes under the reader's faces do: the move belongs in the slide a
   reading is stored with, which every later step that sets returns against
   the read faces uses (a face's tilt, obstructions, which faces stand).
3. `src/lidar_move.py` finds the move after a read from the read edge, the
   returns and the reader's maps, with the plane lab's finder as measured
   (about a second a roof; roofs over 1,500 m2 left as they are), and
   `tools/line_reader_faces.py` stores the reading with it. On building and
   ground returns alone, as the reader has them, it is 0.15 m off the true
   move at the median on the 25 tuning roofs (72% within 0.25 m), the same
   as the lab on all returns.
4. Creases taken straight from pairs of candidate planes, with no
   labelling, are not enough for the second step: 0.25 m off at the median
   (0.30 m with a test that each plane lies on its own side), against
   0.15 m; the outline step alone gives 0.30 m.
5. The scorecard compared a blind and a drawn roof in the build's frame. A
   reading stored with the move is built that far from the drawn build of
   the same roof, so the scorecard takes the move off before comparing
   (`stage_scorecard.moved_back`): the two are compared where the photo
   shows them. The drawn build still lays its returns without the move, so
   its panel counts are not a reference for a tilt that changed.

6. Scored on the VM with the switch on, all 140 marked roofs
   (`move_23dec` against `merged_21dec`; with the drawn outline given,
   `move_given_23dec` against `live_given_21dec`). 127 of 140 readings
   took a move. No stage gains: right at every stage 5 to 4 of 100 and 0
   to 0 of 40 unseen (outline given: 14 to 9, and 1 to 2). Unseen roofs,
   blind: outline, lines and faces unchanged roof for roof; face overlap
   better on 10 and worse on 7, ridge error better on 11 and worse on 9
   (sign test p 0.6, 0.8). Tuning roofs: face overlap better on 29 and
   worse on 18 (p 0.14), ridge error 29 and 20 (p 0.25). Pitch error is
   worse on 59 of 100 and 15 of 40 unseen (p under 0.02), and panels are
   lost on more roofs than gained (14 and 12; unseen 5 and 3). The switch
   stays off.
7. Two things that run cannot say. (a) Pitch and panels are measured
   against the drawn build, which fits each drawn face's tilt to returns
   laid without the move: a tilt that changed counts as an error whichever
   is nearer the roof. The returns under the same faces lie on their
   planes more often with the move (the table above), and no measure here
   says which tilt is right. (b) With the outline given, the outline's
   overlap is worse on 14 of 40 unseen roofs and better on 1 (p 0.001):
   the hand outline is laid by the markup's own shift while the reading's
   faces move, so the build cuts moved faces with an outline that did not
   move. To judge the move, markup has to be laid on the returns by the
   same move as the reading (drawn build and blind build alike), and the
   two builds compared again. Not started: the outline loses more roofs
   than tilt does.

The LiDAR returns do not pick the roof edge either (23 Dec, tuning roofs
only; `tools/experiments/outline_by_returns.py`). Each of the three edges
the reader can choose from was scored after the LiDAR's best move onto it:
the share of roof-high planar returns inside it, less the share in the
1.5 m band outside, less a price on its area with no return. Taking the
top score: outline right on 38 to 41 of 100 across the prices tried,
against 46 for the live choice and 61 for the best of the three; overlap
better on 23 roofs and worse on 36. Overriding the live choice only where
the top score leads by a margin: 47 at the best margin (4 gained, 3 lost),
46 at every wider one. With the maps (21 Dec) and the returns both ruled
out as the chooser, the outline needs a reader that sees the edge better,
not a better rule over what this one gives.

The LiDAR sits 0.66 m off the drawings and can be put on them; planes and
lines fitted together are level with the reader, not ahead (22 Dec).
`tools/experiments/plane_lab/` works on the Mac from saved reader maps and
saved returns, with the drawn outline given, and scores faces on the
scorecard's line and face bars (same verdict as the VM build on 87 of 100
roofs for lines, 89 for faces). Roofs over 1,500 m2 are left out (2 of the
100 tuning roofs, 7 of the 40 unseen).

1. The offset. Planes fitted to the returns under each drawn face meet
   0.39 m from the drawn edge at the median (376 creases, 39 tuning roofs);
   one move a roof brings that to 0.11 m, and a lean that grows with height
   adds nothing (0.10 m). The move is 0.66 m at the median. It is found
   without the drawing in two steps (`fit.py`): the move that puts most
   roof-high planar returns inside the outline, then the move that lays the
   planes' creases on the reader's line map. Against the true move on 25
   roofs: 0.15 m off at the median, 76% within 0.25 m.
2. The build's own point roof (`src/point_roof.py`) with that move in place
   of its own slide (0.25 m steps, overlap of outline and returns), 97
   tuning roofs: lines right 19 to 26, line length found 0.653 to 0.765 and
   real 0.639 to 0.733, face overlap 0.729 to 0.764, mean ridge error 0.59 m
   to 0.41 m; the worse of found and real is better on 45 roofs and worse
   on 12, overlap better on 51 and worse on 11. On 33 unseen roofs: better
   on 17 and worse on 6 (sign test p = 0.03), overlap better on 18 and
   worse on 6, found 0.585 to 0.694, real 0.580 to 0.726. The reader's own
   faces on the same roofs are still ahead of the moved point roof (lines
   right 35 of 97, overlap 0.774; unseen 5 of 33, 0.720). Not in the build:
   the move needs the reader's maps, which the point roof (a prepare step)
   does not have.
3. Planes and lines in one sum (`fit.py`: each cell of the roof takes a
   plane, paying its returns' misfit, a price per neighbour on another
   plane that the reader's line map lowers, and a price per plane; ridges
   rebuilt on the planes' meeting lines). 98 tuning roofs against the
   reader's faces: lines right 27 against 36, faces right 23 against 28,
   line length found 0.878 against 0.865, real 0.765 against 0.834, face
   overlap 0.788 against 0.776; no paired measure differs (sign test p 0.4
   to 1.0). Unseen, 33 roofs: lines right 6 against 5, faces 3 against 4,
   overlap 0.710 against 0.720. It misses less (5% of drawn line length has
   nothing built within 1.5 m, against 12%) and draws more where nothing is
   drawn (13% of built length against 8%: skylights, plant boxes, parapets,
   the wall band at a step; two thirds of it on larger buildings). By roof
   pitch (median plane slope): under 6 degrees lines right on 5 roofs
   against 11, 6 to 29 degrees 19 against 17, over 29 degrees 3 against 8.
   Choosing between the two per roof by pitch and by how well planes
   explain the returns reaches 35 against 36: no gain. Nothing ships.

Next (23 Dec): the move is in the build behind a switch and scored, above;
it gains no stage. The two places the planes lose are flat roofs and roofs
over 29 degrees.

Outline rules tried on saved reader maps: none ships; the reader's maps are
the limit (21 Dec). `tools/experiments/outline_lab.py` rebuilds the edges the
reader chooses from out of maps saved by a scorecard run
(`SOLAR_LINE_READER_DUMP`) and scores each against the drawn outline, on the
Mac, in a minute. Outline right, 100 tuning / 40 unseen roofs: the surveyed
outline with the photo shift 33 / 16, the reader's own roof area 31 / 6, the
surveyed outline slid onto the edge map 43 / 12, the live choice between the
last two 46 / 14; the best of the three for each roof would be 61 / 21.
Tried: (1) the slid outline less its bodies the roof map scores low, plus
bodies of the reader's area it scores high: 33 of 100, worse. Of 109 bodies
the slid outline has and the reader's area lacks, 65 are drawn roof and 30
are not, and the roof map's mean over them is 0.32 against 0.16 at the
median; of 56 the reader's area has and the outline lacks, 13 are roof and
37 are not, at 0.77 against 0.70. The roof map does not tell a deck from a
lean-to. (2) The roof map with LiDAR height above ground: the only clean
cell is roof map under 0.15 and under 1 m, 5 bodies in 100 roofs. Fourteen
bodies that are not drawn roof stand over 2 m with a low roof map (covered
decks, canopies: not judged by render). (3) Keeping the surveyed outline as
it lies unless sliding gains edge strength: 50 of 100 at the best setting,
14 of 40 unseen, no gain unseen. Sliding makes 7 of 40 unseen outlines wrong
that were right as they lay, and 3 right that were wrong. Open: the 15 tuning
and 7 unseen roofs where one of the three edges is right and the live choice
is not; no measure taken from the present maps picks them. The scorecard's
reader groups now run four at a time: 40 minutes a run against 80, the same
scores roof for roof (`dump_21dec` against `merged_21dec`).

The live method scored by stage, and the 20 Dec figures corrected (21 Dec).
The live map was read and built by `tools/reader_build.sh` on branch
`claude/loving-tesla-d3qouz` with twelve switches; that branch is 146 commits
ahead of main and 132 behind (merge open as PR #185). The 20 Dec scorecard
runs below ran main with four of the twelve and were not the live method.
Scored on the build branch with all twelve (`scorecard-on-live`, fold models,
paid readings off), roofs lost at each stage (first failure), tune / test:

| run | outline | lines | faces | panels | right at all four |
| --- | --- | --- | --- | --- | --- |
| live method, twelve switches (`live_21dec`) | 56 / 28 | 22 / 7 | 10 / 3 | 7 / 2 | 5 / 0 |
| live method, drawn outline given (`live_given_21dec`) | 16 / 6 | 54 / 27 | 8 / 3 | 8 / 3 | 14 / 1 |

The outline still loses the most roofs under the live method: right on 44 of
100 and 12 of 40 unseen (main with four switches: 25 and 4). Of the 56 tune
failures, roof is built where none is drawn on 21, drawn roof is missing on
23 (both on 8), and 20 have the edge off with no body 1 m wide. With the
drawn outline given, the outline is right on 84 and 34, and the lines lose
54 of 100 and 27 of 40: lines right taken alone on 31 and 7. Right at every
stage is 5 of 100 and 0 of 40 either way. Tried on main's code, 20 to 21 Dec:
(1) the fitted edge (`SOLAR_LINE_EDGE_FIT=1`, one of the twelve) against the
reader's own edge: outline right 25 to 31 of 100 and 4 to 10 of 40, roofs
with a missing body 50 to 27; (2) the surveyed outline kept as the edge
(`SOLAR_LINE_READER_EDGE=survey`): outline right on 6 of 100, not kept; (3)
dropping or adding outline bodies by LiDAR height on a 0.5 m grid: as many
outlines worse as better, not kept. Of 84 bodies the rule flagged, 44 were
drawn roof where the 2021 LiDAR has ground or no returns under a 2026 photo;
about 10 of 100 drawn roofs have 5 m2 or more of roof at LiDAR ground level,
so height alone cannot decide a body and the photo has to; (4) `fill_edge`
as first merged (#183) dropped 1 face in 4 on real readings (outline right 79
to 51 with the outline given); fixed in #184 (79 and 31 of 40, from 26).
The merge (#185) scores the same as the build branch on all 140 roofs
(`merged_21dec`: no roof changes at outline, lines or faces; panels differ
on 3), and rebuilds 29 of 31 live pilot roofs from their live readings with
the shipped panel and face counts, against 28 of 31 on the build branch
itself. Open: (1) no whole region has been built from main since the merge; (2) the
fold models are the J recipe and the live reading used `L_all.pt`, which saw
these roofs, so the blind score is of the J folds under the live switches;
(3) scores are in ignored `data/stage_scores/<label>/scores.json`, on the VM
and this Mac.

Stage scorecard: where roofs are lost (20 Dec). `tools/stage_scorecard.py`
builds each marked roof blind (read by the fold model that never saw it, paid
readings off, four of the twelve live switches: see 21 Dec above) and with its markup, and scores four stages
in order against the markup: outline (overlap 0.90 and 95% of edges within
0.5 m, both ways), lines (95% within 0.5 m, both ways), faces (every drawn
face matched at overlap 0.80, equal count), panels (within one panel or 10%).
`data/roof_split.json`: tune = the 100 reference roofs, test = 40 other
complete marked roofs no rule was fixed on. Roofs lost at each stage (first
failure), tune / test:

| run | outline | lines | faces | panels | right at all four |
| --- | --- | --- | --- | --- | --- |
| main, four of the twelve live switches (`baseline_20dec`) | 75 / 36 | 12 / 1 | 7 / 2 | 2 / 1 | 4 / 0 |
| drawn outline given (`--given outline`) | 21 / 14 | 48 / 20 | 9 / 2 | 8 / 2 | 14 / 2 |
| LiDAR planes lead (`SOLAR_STUDENT_LEADS=0`) | 86 / 32 | 11 / 5 | 1 / 0 | 0 / 2 | 2 / 1 |

The outline loses the most roofs, and it is edge position, not gross shape:
61 of the 100 overlap the drawn outline by 0.90, 26 have 95% of their edges
within 0.5 m (median edge found 0.86). With the drawn outline given, face
overlap rises on 80 of 100 roofs (median 0.73 to 0.81, sign test p < 0.001;
33 of 40 unseen), and the lines become the largest loss: 33 of 100 right
taken alone, 6 of 40 unseen. More faces are built than drawn on 38 to 41
roofs, fewer on 25. Panels are within tolerance on 41 of 100 whatever the
faces. The LiDAR-plane path is worse than the line reader on every geometry
measure (ridge error 0.43 m against 0.12 m; worse on 80 roofs). Open: (1) 21
of 100 still fail the outline when it is given (overlap fine on 18, edges
0.89): something between the drawn ring and the emitted outline moves edges;
(2) the 30 held-back roofs have 15 labels and none complete, so the test 40
is the only unseen measure; its roofs are larger and off-pilot more often
than the tune 100 and carry no building class; (3) scores are in ignored
`data/stage_scores/<label>/scores.json` on this Mac.

A read face that is two or three slopes passes as one plane (5/43 Belfast
Terrace, #4735032, 18 Dec; case logged). Reported as bad panel placement with
empty roof at full density. The live layout (v102, 15 panels) reproduces
exactly from the roof-line reader's reading on the VM
(`data/student_faces/4735032.json`, reader `lines`): five faces, one of them
the 44 m2 upper roof with 0.453 of its returns on its plane, against the
`SELECTED_MIN_PLANE_INLIER` bar of 0.45, so it is racked as one plane at
16 degrees. The returns cut that face into 24 deg west (10 m2), 13 deg east
(18 m2) and 35 deg east (12 m2), each with 0.91 to 0.95 on its plane
(`docs/review/belfast_5_43_18dec.jpg`). The reading also holds a 7 m2 face at
3 degrees across the top of the roof, which leaves the big face C-shaped:
the packer fits 8 panels on it and `shape_arrays` keeps the one full row of
5. The twin #4735066 is the same (52 m2 face, 0.463); #4735347 scores 0.440,
is cut, and its reading gives way. The six units at number 43 are near
identical and get six readings of 4 to 9 faces and 11 to 16 panels
(`docs/review/belfast_43_units_18dec.jpg`). Tried, not kept: trying the
clean cut (`_clean_cut`) on a line-reader face under 0.70 changes nothing
here, because one part is 10 m2 against `READ_CUT_MIN_PART_M2` 12. Open: (1)
the bar between "one plane" and "cut it" for a read face, and the part-size
floor, on the 100 roofs; (2) identical roofs should share one reading when
the line reader leads (`repeat_roofs` runs below it); (3) no markup on this
roof form (split level, upper roof with a kinked east slope): one of the six
drawn would give the truth. Judged from LiDAR and renders by the agent only.

Panels of two buildings drawn over each other (2/14 Vancouver Drive,
#5370945 and #5373415, 15 Dec). Measured on v100 (the VM's `data/regions`,
same build as published): 226 pairs of buildings share more than 0.2 m2 of
panel among 63,828 buildings with panels in 46 regions
(`tools/panel_overlap.py`). Cause, by pair: 169 where an outline that
replaced the surveyed one reaches over the neighbour's surveyed outline (150
of them the roof-line reader's own roof edge: `line_reader.reader_edge` keeps
the reader's edge when the surveyed outline covers too little of the roof it
sees, and two units under one roof are one roof in the photo; the rest the
point-roof edge or the paid reader), 56 where an outline detected on the photo
(`tools/detect_new_buildings.py`, ids from 900,000,000) lies over a row of
surveyed houses, 1 with outlines clear. In code: (1)
`outline_fit.keep_apart` (in `fitted_outlines`, `SOLAR_OUTLINES_APART`):
no outline covers ground surveyed as another building. On v100's inputs,
pairs of overlapping outlines go from 861 to 0 among 66,265; 1,130 outlines
change and 43 buildings are left without ground of their own (3 detected
outlines, about 30 sheds slid onto the house beside them) and get no
layout. Against 174 hand-drawn outlines built blind, 17 move: 14 nearer the
drawn outline, 3 further (0.014 IoU at most). The three shared roofs built
off and on: `docs/review/shared_roof_15dec.jpg` (overlap 38.9, 83.2 and
36.7 m2 before, none after; judged by the agent's eye only). All 1,242
buildings the rule touches, built off and on with the build's own code
(`tools/layout_ab.py`, 35 regions, no errors): 226 pairs off, 2 on, both in
Cromwell where a modelled roof's faces (no LiDAR) ran past the cut outline;
`roof_segmentation._synthetic_facets` now cuts them to the outline and both
pairs are clear. (2)
`emit_region` records `panel_overlap` in each summary and
`tools/predeploy_check.py` fails a release with any pair or an unmeasured
region (`tests/test_panel_overlap.py`, on the real pair's v100 panels). NOT
DONE: no region is rebuilt, so the live map still shows the overlaps; every
region must be re-emitted before the gate can pass. Not judged by the owner.
Open: the reader still writes a whole-roof edge for a shared roof (the build
now cuts it at the party wall; the faces under it are the whole roof's);
detected outlines over surveyed houses should be dropped where they are
made; build keys do not follow a neighbour's reading.

Cromwell's roofs are behind the photo (94 Barry Ave, #1644407, 14 Dec).
Cromwell has no LiDAR; what is old is the LINZ outlines (traced from 2019-21
photos) and the photo the roofs were read from (Oct 2023 - Feb 2024), under a
map background from Oct 2025 - Jun 2026. In an 800 m block around Barry Ave
(520 outlines) the newest photo holds 153 buildings with no outline and 23
larger than their outline. In code: (1) `tools/photo_currency.py` and the
weekly Photo currency workflow list every region built from an older photo
than LINZ publishes (`data/photo_sources.json` holds each region's photo,
matched to LINZ's surveys by pixel correlation on the VM, 0.92 or better
except kelvin_heights 0.37 and frankton_arm 0.52, whose only candidate above
zero was the same 2026 photo as their neighbours; dalefield matched nothing
and is unrecorded). First run: 9 of 35 regions behind (kingston 64 months,
pilot 60, hawea and the three Wanaka regions 41, Cromwell east and west and
Bannockburn 28). (2) `tools/detect_new_buildings.py` takes `--photo` and
gives an outgrown outline the photo's shape (4 of the block's 23; judged by
eye only, not by the owner or markup). Run on the newest photo over the whole
of the three regions (VM scratch `~/pc/regions/`, 14 Dec): cromwell_east 550
new buildings and 34 reshaped outlines (LINZ has 2,468), cromwell_west 485
and 27 (2,432), bannockburn 112 and 12 (489). The screen's keep score went
from 0.75 to 0.87 and dark green canopy is rejected: at 0.75 about 40 of 64
kept candidates under 0.87 were conifers, vineyard rows, ponds and car parks;
at 0.87 and over about 3 of 64 (by eye). About a third of what the tighter
screen drops are real sheds and containers. Of the 80 reshaped outlines about
70 read right by eye; the misses take in a car park or yard between two
buildings. The newest photo is fetched onto each region's 0.1 m grid as
`~/pc/regions/<r>/imagery_mosaic_2025.tif`. LIVE in v101 (15 Dec): Cromwell
east, west and Bannockburn rebuilt on the 2025-26 photo with 998 detected and
69 reshaped outlines. The first rebuild put 37 detected buildings on top of
LINZ buildings (panels of two buildings overlapping; the worst a 794 m2 shape
over six terraced units), because overlap was measured against one LINZ
outline at a time; a detected outline is now measured against all of them
together and cut clear (0 pairs among 6,048 buildings, `tools/panel_overlap.py`).
The gate listed 7 zeroed and 46 big-drop roofs, all rendered and judged by eye
only. 94 Barry Ave has 243 panels on its reshaped outline, as one face across
the real ridge: faces on a modelled roof (no LiDAR) are still open. NOT DONE:
(a) the other regions behind their photo are not rebuilt (issue #157);
untested: how the photo roof reader does on a 0.15 m photo;
(b) demolished buildings in no-LiDAR towns: the demolished stage does nothing
without a survey-year photo. Against the photo the outlines were traced from
(0.3 m, 2019-21) its screen took 22 of 510 outlines and 2 of 5 buildings seen
gone by eye; the finder alone called 19 outlines empty, about 10 of them
standing roofs (green, white and dark). A union of both screens with the
referee is the candidate, untested: the VM's Anthropic key is rejected (401,
14 Dec), so the paid referee cannot run in any build until the owner renews
the `Claude-API` secret.

3D at 3 Poole Lane, Queenstown (#4750993): two faults, both general.
(1) Fixed in code, live with the site: a selection outline (or any draped
layer) stayed painted on the 3D ground after it changed, wherever the map was
zoomed past the buildings tiles' own zoom. MapLibre 5.24.0 matches reloaded
source tiles to terrain textures by overscaled zoom and misses these;
`MapLayers.keepDrapedFresh` (`map_layers.js`) matches by tile position.
(2) Live in v100: the ground was pressed flat under each surveyed outline
only, while the solid stands where the map draws the building (slid outline,
moved by the photo lean). At 3 Poole Lane (lean 1.2 m east, bank and trees
against the east wall) 14% of v99 ground-tile cells inside the drawn outline
stood over 0.7 m above the pad, up to 8.0 m, through the solid.
`tools/build_terrain_tiles.py` (`drawn_outlines`) now presses under the drawn
outline as well; in v100 the highest cell inside that outline is 1.0 m above
the pad. v100 is v99 copied as it was with `terrain_ground` rebuilt on the VM
for the 39 served regions (48,348 of 48,356 outlines have a drawn position)
and laid over v99's set. On this Mac's 14 Nov copy of `pilot`: drawn buildings
with a ground cell over 2 m above their pad 98 -> 25 of 1,064. To do: render
the 25.

Staging inventory now compares recorded geometry/yield fingerprints and PV
assumptions with this checkout, shows known differences on the map and leaves
source freshness unknown. Entering Staging refreshes cloud inventory with
progress; older submissions without original manifests are shown but cannot be
imported. Ticked staged localities can open the existing local candidate plan;
production promotion remains disabled. These changes have offline tests, not a
new live-cloud round-trip or production publication.

Purakaunui's regional build succeeded, but its former automatic checkout-wide
combine failed on mixed system derates (13.79% versus 11.34%). Local queue jobs
now freeze each successful complete locality into an independently viewable
rooftop candidate as soon as it finishes; they no longer scan every `data/out`
directory or combine unrelated local regions. The later selected-set candidate
combines only the explicit selection. Grid cells retain their explicit cell
combine. Regional, locality-preview and selected-set candidate failures remain
separate in History. Older jobs can still show their historical combine failure;
they are not retried or rewritten. The legend now uses Building through preview
preparation, green Built once the locality preview is ready, and Failed for
regional or preview failure. Combined map outcomes remain separate and do not
downgrade ready localities. No data rebuild, candidate recovery, cloud
action or production publication has been performed.

Aranui's Developer selection failed before submission because the launcher
passed queue arguments to the older `ee1f38e1` VM code. Bexley's unstarted
child run then remained queued in the failed batch despite leaving the queue.
Terminal batches now close stranded child runs, startup repairs older records,
and area history applies the same rule without altering retained VM work.
The Developer launcher refreshes and pins pushed code before VM use and refuses
revisions without the queue entry point or a mismatched VM source revision.
Job, catalogue and cloud-launcher regression suites pass offline. Bexley's
saved attempt is repaired as cancelled/unstarted; no new cloud build has
been launched.

Developer previews now use a durable VM-owned queue in the separate
`~/solar-developer` worktree, with one independently observable/cancellable
regional task per area using the Local coordinator and worker. Later approved
same-revision selections can join running work. Failures leave later areas
running; only a complete successful selection gets its preview. Closing the
panel retains accepted work, and reopening observes the original request without
starting a VM or resubmitting. Explicit recovery refuses live consumers and
never automatically retries interrupted builds or uncertain previews.
This is a single-VM, one-worker implementation, not multi-VM scheduling.
Production continues through the district build and deploy gate.
The isolated preview reports the production comparison as not run. Offline
tests cover the orchestration; no cloud build or browser review has run.
Developer Layers now shows an advisory source-footprint snapshot captured by a
successful build; it never starts the VM and may be stale or incomplete.
Developer panel estimates now pin the Local source plan, transfer it to the VM
with a digest, and calculate VM-local disk admission. Offline tests cover both
handoffs; no real VM capture or build has run.
Cloud staging now supports a manually confirmed CLI upload on either machine
and verified import by staging ID and source-manifest hash. Imported copies can
join locally staged regions in a local release candidate; terrain and markup
remain unavailable. This has offline tests only: cloud assembly, production
promotion and a real cloud round-trip remain open.
The Staging workspace reuses the locality tree and status map; its automatic
inventory shows staged areas and allows one version per area.
Production promotion remains disabled. Browser checks use mocked cloud inventory,
not a live bucket.
Developer candidate uploads can now be submitted from the candidate's machine
with `tools/cloud_staging_cli.py upload-candidate`, which verifies and binds its
regional copies before terminal confirmation. `tools/cloud_release.py` prepares
a local candidate from imported copies only when every live region is present
and unverified replacements are explicitly accepted. The candidate disables 3D;
its `gate` action runs the production comparison but cannot promote it. Developer
panel staging now queues a separately confirmed, candidate-bound upload on the
shared VM. It has offline tests only; cloud-hosted assembly/promotion remain open.
Build data Config can now capture selected local areas, import a pinned cloud
submission with confirmation, and assemble a local mixed-source candidate.
API tests use fake cloud storage; no real cloud round-trip or production
comparison has run.
It can also list committed cloud submission manifests after a charge warning,
and select one for the separately confirmed, payload-verified import. Manifest
listing is not artifact verification.
The panel can plan, assemble, preview and gate a production-coverage candidate
on the local assembly machine, with explicit replacement confirmation. A CLI
can also import pinned cloud copies before assembly on that machine. Gate
verification rechecks its record and baseline. Cloud-hosted orchestration and
production promotion remain unimplemented; these paths have offline tests only.
Legacy publishers now use a create-only cloud publication lock through gating
and the Git switch; interrupted runs retain the lock for manual recovery.
The lock migration has offline tests only and older publishers must be stopped
before rollout. Mixed-source production still needs pinned terrain and markup
inputs before it can preserve 3D, plus cloud orchestration and promotion.

Normal build VM starts again require the Monitoring uptime lookup and monthly
budget check. If Monitoring access remains unavailable, starts fail closed;
no cloud action was run to verify Monitoring access.

The Developer build launcher now accepts and forwards the web estimate's
survey pins and point-cloud choice to the shared VM command. Offline tests
cover the handoff; a real cloud build has not yet been rerun.

The wide 8 m DEM cache accepted Papanui inside the outer rectangle of a VRT
with no Christchurch source tiles. Acquisition now checks required cached
tiles, preserves previous VRT coverage, and rejects missing ground at regional
model origins and building centroids. Regression tests cover the gap, warm
reuse, corrupt downloads and failed publication. Papanui's 10 missing terrain
tiles are recovered and its regional model origin and building centroids have
valid ground. Full local regional-only rebuild `20261205T213508Z` completed:
all 147 horizon cells used the DEM with zero open-horizon fallbacks, and all
92,168 emitted panels re-derived without a workings mismatch. The existing
DSM-only warning remains. Combined map data, staging and production are
unchanged; no cloud action ran.

Little Akaloa's failed DSM merge now aligns multiple footprint crops on a
shared grid. Its saved plan and cached source prepared successfully offline;
a complete build has not yet been rerun. Automatic synthetic fallback for
unavailable elevation is not implemented: admission bounds, source
transitions, cached roof evidence and truthful provenance still need safe
handling. Fleet workers no longer repeat the optional point-cloud fetch.

Local imagery planning now omits a mapped reference photo whose tile bounds
do not cover every reference footprint, retaining the selected build photo and
warning that photo-to-photo alignment and survey-photo demolition checks will
not run. Offline planning and pinning tests cover this fallback; its effect on
roof alignment has not been judged against markup or in a blind review.

The production gate now reads nested locality summaries and refuses a mismatch
between the combined region list and its summaries. Missing live regions and an
unavailable gate block production even with a review override; build-only and
developer-preview runs retain their warning behaviour. The check is not an
atomic production-pointer lock, and the staged cloud release workflow below is
still unimplemented. Tests use mocked deployment commands; no cloud action ran.

Local Build now queues whole areas immediately with defaults, plans each at
launch and skips already-running, queued or staging work. Planning failures
affect only their own jobs; cancellation during metadata work waits for that
calculation to return. Unprepared localities now plan from outline-derived
footprints rather than the area bbox, addressing the Waltham first-run mismatch;
fetch-time footprint validation remains in place. Offline queue and planning
regressions cover these paths; a fresh real Waltham build has not been run.

Build data now turns each successful Local or Developer whole-locality
selection into one immutable selected-set candidate. Candidates freeze the
emitted regions, combine that exact selection with terrain and selected markup,
and publish a pinned local or developer preview from the same manifest.
Developer estimate chunks become individually tracked VM queue tasks with one
selected-set finalization. Candidate upload to private
cloud staging and production promotion remain separate work; no real cloud
candidate build or browser review has run yet.

Build data now has a read-only production baseline readiness check against the
deployed site's region list and local artifacts; it reports checkout drift and
refuses a configuration change while reading the baseline. It flags
unverified, missing and queued/building areas and verifies the integrity of
locally staged or imported copies, without claiming they match production.
It can select missing areas and, only when requested, areas with unverified
inputs for a grouped replacement build estimate. The check does not inspect the VM or
remote staging, establish a match to the live release, or gate publishing.
Cloud candidate assembly and production promotion remain unimplemented.

Build data now groups active builds and cloud staging pushes under Tasks, with
completed outcomes in History. Staging progress reports measured
area or per-phase artifact counts, not a whole-push completion estimate.

Build data now removes orphaned queue-owned region locks when both the recorded
worker PID and process group have stopped. The health check performs the same
serialized recovery as a conflicting queued build; live, incomplete and
reservation conflicts remain blocked. Each interrupted locality or grid cell
still requires a deliberate successful resubmission, so failed partial work is
never counted as complete.
**Wellington City is live in v102 (15 Dec 2026, tag `wcc1`).** 51 suburbs
(Island Bay was already served) were pinned, fetched and built on spot
clones, reader-led recipe with `SOLAR_READ_FACE_GRID=1
SOLAR_NEAR_SHADE_FINE=1`, commit `b7c9373e`; Brooklyn read and built on the
build VM. All pin to the 2019-2020 city LiDAR (point cloud
`NZ19_Wellington`), the 2025 0.075 m photos and the 2025 surface for the
merge. v102 is v101's 39 regions unchanged (gate: 49,346 buildings compared,
nothing zeroed, dropped or vanished) plus Wellington: 90 regions, 121,799
buildings, 4,313,816 panels, 161,802 addresses. The served set was combined
with `--frozen-inputs` through a folder of links (`~/wcc/out_v102` on the
VM) into a side folder, and gated and published from this branch.
- **Open: 437 pairs of buildings share panels** among the 73,572 Wellington
  buildings with panels (`tools/panel_overlap.py` on `main`; Karori 40). The
  shared-roof fix is the next version. This branch's gate has no OVERLAP
  check, and `main`'s gate fails every region emitted before it had one.
- **Open: the address index is sharded for the first time** (over 150,000
  addresses: `data/addresses/`, no `addresses.json`). The pull in
  `tools/deploy_from_vm.sh` stopped on the missing file and now takes either
  kind. Search was checked live on a suburb, Wellington and Queenstown
  addresses.
- *A frozen-input combine refused Brooklyn:* a cell whose only buildings have
  no usable roof area had no `kwp_`/`kwh_` fields. `emit_region` now writes
  zeros; Brooklyn, Karori and Owhiro Bay's `cells.json` were filled the same
  way on the VM.
- *A rehearsal combine and gate in a side folder* (`--out-root`, `--dest`)
  found both faults above while another session's publish held `data/`.
- *Pulling the served set through the IAP tunnel stalled;* copying it from
  the VM to the private bucket and down from there took minutes.
  **Open:** make that the pull in `deploy_from_vm.sh`.
- **Open: `main` cannot publish `roof_fit.json`** (its combine does not write
  it, its served-file list does not name it); v101 went out without it and
  the file was copied in by hand.
- *What the build took:* about 30 hours from first launch, against a first
  estimate of 12. The read ran at about 1 hour per 1,000 buildings and the
  whole build at about 2 clone-hours per 1,000.
- *Sydney spot clones were preempted 7 times, Melbourne's never*
  (`CLONE_MACHINE=n2-standard-16 CLONE_ZONE=australia-southeast2-a`). A
  preempted or timed-out clone's regions are launched again by hand, and the
  laptop that launches them must be awake: 4 of 5 relaunches went out 4 hours
  late overnight.
- *The launch guard reserves 12 hours per live clone,* so the month's cap
  (305) refuses new clones long before the hours are spent.
- *The address index stopped at 10,000 points* in Kelburn and Te Aro: one WFS
  reply is capped there. A reply at the cap is now fetched in quarters and
  joined by id (`fetch_data.fetch_building_outlines`,
  `tests/test_wfs_split.py`).
- *Buildings gone since the 2019 LiDAR:* `merge_surfaces.py --gone-only`
  found 161 of 59,918 compared (786 changed), in 34 suburbs. It runs by hand
  after collect, then the stages from `demolished` on and a re-emit.
  **Open:** make it a step of `split_reader.sh collect`.
- **Open: stages run on several regions at once share one temporary file**
  (`data/solar_potential.geojson.tmp`, `bake_building_horizons`): Johnsonville
  failed in a 4-way run and passed alone.
- **Open: a relaunched clone's region tar leaves out the readings it
  restored.** Karori, Kelburn, Mornington, Mount Victoria and Northland
  arrived with no files in `data/student_faces`; their layouts were built from
  the readings (build keys match), which were put back from
  `split_wcc1/faces/`. `collect` should unpack those too.
- *A coastal suburb's box centre can be sea,* where the wide DEM has no
  height (Breaker Bay, Lyall Bay): `check_region.py` now passes "distant
  terrain" on height under the buildings.
- *One footprint with no photo tile cost Karori all its photos.* 4 of its 82
  building groups lie past the edge of the 0.075 m urban photos. A footprint
  the collection has no tile over is now left out and reported
  (`fetch_regions.fetch_s3_footprints`, `tests/test_s3_rasters.py`).
- *Brooklyn had no survey with a point cloud* because its box runs 400 m past
  the city survey's extent. `tools/plan_sources.py` now takes surveys that
  overlap the box and lets the share of buildings held decide (99% for
  Brooklyn), and a pinned survey need only overlap the region.
- *Planners run side by side* now: the source cache is written through a
  temporary file per process. 56 suburbs took over an hour, at about 5
  minutes each. **Open:** most of that is listing the same photo and
  point-cloud stores for every suburb; cache the listings per run.
- **Open: five rural suburbs are not built.** Ohariu, Mākara, Mākara Beach,
  Horokiwi and Takapu Valley (1,416 buildings): the city LiDAR holds 4% to
  80% of their buildings and the 2013-2014 regional survey has no public
  point cloud. They can build from the surface alone, unpinned.
- *Clone limits met on the day:* 128 CPUs over all regions, 100 in Sydney and
  4,096 GB of standard disk there, so five clones of 600 GB fit in Sydney
  beside the build VM and the sixth ran in Melbourne
  (`CLONE_MACHINE=n2-standard-16 CLONE_ZONE=australia-southeast2-a`, a second
  `launch` under the same tag). Increases were requested.
- **Open, for a national run:** a clone should fetch its own regions from the
  open stores (the build VM fetched 23 suburbs in 42 minutes, one at a time,
  and a batch is limited to what its 600 GB disk holds), and take regions
  from a queue so a preempted clone's work is picked up without a relaunch.

The Build data and rooftop-solar page links now retain the geographic map
extent in both directions. Root loopback rooftop maps read the latest combined
local outputs rather than the published bucket; `?data=published` remains
available, and public/immutable-release data selection is unchanged. Local
single-area builds still replace the current combined contract with that area.

Local map imagery now has separate pink legend overlays for selected tiles
awaiting transfer, selected tiles downloaded locally, and all downloaded native
imagery tiles. Regional imagery footprints also use pink; preserved prior
photos are excluded. Queue transitions and periodic running-job checks refresh
local headers automatically. Selection is the latest estimate in the page;
downloaded extents persist across reloads through the disk catalogue. Header
presence does not assert integrity, freshness or valid-pixel coverage.

Local web imagery now uses a single-select per-area survey choice, preselecting
full coverage, finer resolution, then more recent capture. The choice is pinned
through estimates, jobs and native tile acquisition; it is not an advisory
preview. LINZ's national survey index (95677) and spatial tile indexes are
cached indefinitely, with explicit national index refresh. Public RGB S3 tiles
share the DSM cache, and regional photos use an aligned 0.1 m RGBA grid.
Reference imagery remains separate; partial coverage warns and keeps uncovered
pixels invalid. Replaced or legacy indexed imagery is preserved under
`previous_imagery/`. Offline selection/pinning/acquisition tests and a tiny real
Christchurch tile download/crop validate this slice of #63; no full solar build
or performance benchmark is claimed.

The local map shows cached native raster headers by default and automatically
inspects national DSM tiles by viewport against a refreshable metadata index.
The overlay is metadata-only, bounded and does not select build sources or
reserve tiles; it is not proof of valid-pixel coverage.

Local web builds now prefer the experimental national DSM native cache, with
automatic disk estimates and sequential multi-area queue submissions.
The queue releases stopped mapped jobs and recovers stopped stale raster locks;
existing unprovenanced DSM mosaics are preserved and block the new path.
National DSM web estimates now obtain missing STAC tile sizes from HTTP
headers before admission, preventing a known-size tile from overrunning the
default unknown-size transfer allowance.

Completed the opt-in local DSM-cache slice of #63: approved plans select
verified LINZ national DSM tiles, share validated native payloads across areas,
and prepare provenance-tracked regional mosaics. Offline tests cover cold and
warm reuse, grid and mask preservation, admission, corruption, and leased-input
protection. Operator-bounded jobs remain experimental; process-group checks
cannot detect detached descendants. Production
queue lifecycle, source selection, benchmarking and broader UI/eviction work
continue in #71, #72, #73 and #74; no real-world savings are claimed.

Completed: 3D ground tiles left roofs standing where two regions overlap. Each
region's ground raster pressed only the buildings its deduplicated outline
list owns, and the tiles read the first region with a height at each cell,
so buildings owned by the second region stood in the ground at full roof
height through their 3D solids (63 McBride Street: frankton_arm's surface,
frankton_flats' outlines; the v86 ground tile there equals the raw DSM).
Fixed in `tools/build_terrain_tiles.py` (`all_outlines`: every region's
surface is pressed with every outline on it); frankton_arm alone goes from
1,400 to 1,998 buildings pressed. Live in v87: v86 copied as it was, with
the ground tiles rebuilt on the VM for all 50 served regions (13,893 tiles;
the McBride tile 1,608 -> 14,397 cells pressed, single-region tiles
unchanged).

Cloud staging submission (#66): the area list uploads completed local builds
directly after verified-byte/destination confirmation. Temporary checksummed
copies are not added to the old local staging set; existing local staging and
release files and their CLIs remain available. Developer-VM staging in the panel, cloud
candidate assembly and production promotion remain unimplemented. The full local run found synthetic and golden
geometry-output mismatches; the golden remainder was interrupted, and no
baselines were rewritten. No real cloud action ran for these UX refinements.
A prior real Southshore submission (61 artifacts, 4,858,152 bytes) was
verified in the configured private bucket in 3 minutes 30 seconds; its objects
remain stored and incur ongoing charges. Cloud release assembly, activation and
production promotion remain future work.

Completed per-area web build queue: each selected region or locality grid cell
is submitted as a separate sequential job, with independent progress, logs and
cancellation. Grid estimates materialise one cell per work area while preserving
whole-grid ownership rules; per-job source choices, timing and cost approvals
are pinned. Cloud estimates sum separate-job allowances. Multi-area local batches
combine existing emitted outputs once at the end without geometry/yield rebuilds.
Queue/HTTP regression tests cover order, failures, cancellation and cell isolation.

The retained local release CLI assembles immutable candidates
from staged complete regions, carries forward unrelated active regions, pins
frontend/data, compares metadata with traffic-light states, records checksum- and
generation-bound reviews, and atomically activates a local deployment. All-pass
candidates support automatic review; unknowns/warnings require a manual reason.
Stale candidates and integrity/contract failures are blocked. Bounded rollback
and explicit mark/grace/apply retention protect live/referenced data and retain
purge metadata. CLI parity, frozen-input real tile assembly and authenticated
HTTP tests cover the local loop without cloud calls or geometry/yield rebuilds.
Terrain and markup overlays are explicitly unavailable in these local releases.
Remaining scale tracks: cloud storage/reviewer adapters, source-cache scheduling,
urban prioritization and richer producer-recorded source/completeness metadata.

The legacy local snapshot staging workflow verifies a
snapshot and copies it into a separate local staging store, preserving the
original manifest with a checksum-bound staging record. Repeated staging reuses
a verified completed copy; interrupted copies stay incomplete, and corrupted
copies are never overwritten. Independent staged verification, persistent web
status and CLI parity are covered by cloud-free tests. No build, approval,
deployment, cloud access or automatic deletion occurs.
Comparison, approval, activation and retention are now covered by local releases.

Legacy local regional snapshots can capture one idle emitted
region into an independent copy and verify its inventory, sizes and SHA-256
checksums. Authenticated background operations persist status; capture holds
the workspace lock, rejects links and detected source changes, and never
rebuilds, publishes or deletes data. Manifests preserve emitted summaries and
unknown provenance. CLI parity and cloud-free integrity/HTTP tests are included.
Comparison, approval, activation and retention are now covered by local releases.

Completed pipeline queue progress UX: shared queue/detail progress and timing,
current stage and area, readable locality titles, pending-job positions and
wait reasons, and the last three outcomes per lane for ten minutes. Unknown
cloud/preparation progress is indeterminate; only success reaches 100%, and
failed or cancelled work is not counted as complete. Overdue estimates and
disconnected updates are explicit, with last-known cards retained. Backend,
HTTP/SSE and JavaScript presentation tests cover the progress contract.

Completed local-queue imagery-option recovery: tasks persist and validate
`include_imagery`, forward both checkbox states to the pipeline worker, and
default older task records to including imagery. Real worker-process tests
cover both choices and validation rejects non-boolean values.

Completed web-job environment recovery: source-layer overrides merge into
the panel's environment instead of replacing it, retaining `PATH` and other
inherited settings for GDAL and subsequent stages. Regression tests exercise
default, empty and partial overrides and run source-choice pinning through
the job-test entry point.

Completed local web-build reliability follow-up: raster-export creation allows
120 seconds for LINZ and reports timeouts without automatically duplicating
export jobs. Layout workers close Rasterio handles before interpreter teardown.
Regression tests cover both paths; a Sunshine Bay grid selection is verified
through the HTTP estimate/job endpoints and final map-contract validation,
without a separate preview server.

Completed #48: roof facets are filled by facing direction, with pitch encoded
as saturation (full at 45°), and a distinct colour for missing/invalid geometry
data. The shared legend, catalogue styling and rooftop map use the same
expression; panels and obstructions stay above facets and 3D hides both facet
fills and outlines. No dataset rebuild or output-contract change is needed.

Completed #47: shared grouped map-layer legend in the pipeline panel and
separate data explorer, with independent overlay toggles, feature-attribute
queries, aerial/OpenStreetMap selection, cached-source extent overlays and
available intermediate layers. Analysis stacking is panels above building
outlines above the heat map. The simple map is `rooftop-solar.html`, with
`preview.html` retained as a compatibility redirect. Local cache layers are
isolated from cloud targets. Documentation renders from `docs/index.md`.
Remaining: Published source catalogues, live Developer inventory, valid-data
masks rather than file extents, and full raster viewing for intermediate datasets.
Follow-up baseline (superseded): the simple rooftop map linked to the explorer,
local pipeline panel and documentation through a collapsed navigation menu.
The map-user guide distinguished catalogue layers from the simple map's
analysis modes.

Completed Build data UX consolidation: renamed the pipeline page, integrated
area status with area selection, removed the separate explorer destination,
and replaced Regions/New build/Queue/Jobs navigation with expandable build,
queue and newest-first job-history sections. Shared map-layer controls remain
available in the workspace; the former explorer URL redirects to Build data.

Completed: national [area catalogue](docs/data-maintainers/areas.md), grouped
by council with LINZ ids and pipeline region ids. `tools/list_areas.py`
refreshes the snapshot from LINZ without fetching buildings or starting
builds. Candidates exclude lakes and inland bays; building presence and
survey readiness still need checking before scheduling.

Completed first local slice of #45: loopback task coordinator with JSON
persistence, subprocess workers, default pipeline dispatch, explicit conflict
and interruption reporting, and cloud-free multi-process tests.
Remaining: common cloud/local task/configuration contracts, regional/final
assembly separation and migration of the existing GCS worker path.

Completed second slice of #45: one shared per-region stage plan
(`src/build_plan.py`) read by the local, district and fleet engines, with a
drift test (`tests/test_build_plan.py`). Every engine now runs outline fit,
identical roofs, imagery registration before layout, demolition screening,
addresses and emit. The paid demolition referee is off unless approved by a
start-of-run yes/no question (or `--paid-referee` / workflow input).
Remaining: shared input preparation (fetch, prediction, dedupe, pack
restore), output-equivalence tests between engines, a VM cost confirmation
on `fleet.sh up`, and re-recording `tests/synthetic/reference.json` on Linux
(stale on HEAD since the 20 Oct record: 606 → 459 panels).

Completed local slice of #12: web pipeline panel (`tools/pipeline.py`,
`build-maps.html`, [guide](docs/data-maintainers/web-pipeline.md)). Loopback,
token-protected; picks LINZ suburbs/localities on a map, estimates buildings,
download, time and disk, offers source checkboxes that recalculate the
estimate, builds regions in sequence with live progress and cancel, then
combines all built regions. `tools/pipeline.py` writes `status.json` and
accepts `--no-preview-server`.
Cloud slice of #12: the panel's Local / Developer / Published toggle lists
local areas, every developer's previews and the live data version; starts
developer previews and gated publishes on the shared VM after an NZD cost
estimate acknowledged by checkbox; and shows selected and queued work per
lane (local, cloud). Cloud mode of `tools/pipeline.py` accepts several
space-separated regions. Remaining: a hosted backend with team auth (the
panel still runs on each developer's computer with their own `gcloud`
credentials).
Completed source-discovery follow-up to #12: covering LINZ elevation and
imagery layers are discovered from metadata and cached locally rather than
listed as regional surveys in `config.py`. Estimates pin the selected layers
for the job; where a raw point-cloud bulk source cannot be verified, the
estimate warns and the build uses the DSM.
Completed follow-up to #12: optional locality sub-area selection uses a
configurable 2×2–10×10 grid clipped to LINZ locality boundaries, with
deterministic whole-building ownership and nested selection work areas. It
uses the existing LINZ boundary and credentials; no additional dataset or
API key is required.

Completed: unattended quickstart and pipeline runs. A failed deploy gate on a
developer preview or build-only `tools/remote_build.sh` run now prints
`GATE WARNING` and continues (`GATE_RESULT=pass|flagged|not-run` for
callers); `--interactive` stops and asks instead. `tools/pipeline.py --yes`
accepts the printed, logged cloud cost estimate without a prompt and never
approves the paid referee or a gcloud install. Production `--publish` still
needs a passing gate or `--reviewed`.

Completed: LINZ locality regions. A region can be named by its LINZ NZ
Suburbs and Localities place, `<council>/<town>/<suburb>`, with nested
directories under `data/regions/` and `data/out/`; `tools/find_area.py` finds
ids, `src/localities.py` fetches attribute-matched outlines at preflight, and
[Choosing an area](docs/data-maintainers/choosing-an-area.md) guides
maintainers. Legacy `config.REGIONS` bbox regions still build and are not
migrated. Remaining: a full district build of a locality region on the build
VM (fleet queue, pack/restore and publish paths are untested with nested ids).

Open work, in priority order. Finished work is in git history. Open items
are also GitHub Issues on the project board
(https://github.com/orgs/rewiring-nz/projects/5); pick up and assign work
there.

Completed documentation: [tooling and execution architecture](docs/developers/tooling-execution.md)
maps launchers, machine boundaries, stage differences and run lifetimes;
the linked architecture and operating guides distinguish current behaviour
from the proposed common pipeline interface.
The [documentation index](docs/index.md) now routes readers by persona;
setup, access administration, release procedures and execution comparisons
have primary guides rather than repeated walkthroughs.
Guides now live in matching persona subdirectories, with historical notes
under `docs/ai-agents/archive/`; references follow the moves. Documentation
maintenance includes removing obsolete code paths and redundant explanations.

Live: data version 74 (published 9 Nov). 35 regions, 1,256,226 panels,
720.4 GWh, with the size-dependent edge gap on (`SOLAR_EDGE_GAP=1`,
`src/panel_fitting.py`).

v69 (2 Nov): 32,838 buildings, 35 regions, 1,300,366
panels (+1,123), 777.0 GWh. Carries the v68 review fixes below (weak shared
readings compete, copies keep their roof, a tiny sunny side does not bare
the roof). Built in 10 h 40 min. Gate run on the VM: 0 zeroed, 0 newly
withheld, 2 big drops (rendered, below); the laptop gate's 308 NEWLY
WITHHELD are its stale September reasons.

v68 (1 Nov): outline fit, identical-roof sharing, the Beach St roof fixes
and 216 demolished buildings withheld.

v68 review (gate, `tools/face_area_check.py` against the saved v67 layouts,
`tools/render_built.py` renders): flagged roofs improved or unchanged; 24
roofs still on the map lost face area, and about 10 big drops were rendered.
- Fixed for v69, each A/B'd and rendered on the photo. v69 district build
  (35 served regions, `--force`) started 1 Nov 04:27 UTC; v68 layouts saved
  on the VM in `~/v68_layouts` for the before/after review:
  - `SOLAR_REPEAT_KEEP_ROOF`: a copy given a neighbour's reading that leaves
    part of the roof unread (wanaka_town 4736995 15 -> 42, 5375073 14 -> 49).
  - `SOLAR_REPEAT_CONTEST`: a weak shared reading (under 0.60) competes with
    the LiDAR path (4749739 189 -> 248, 4749406 127 -> 165, 5370646 81 -> 140).
  - `SUN_SIDE_MIN_SHARE` / `SUN_SIDE_MIN_PANELS`: a tiny sunny face does not
    bare the roof (4734459 6 -> 32).
  - Lake Hayes 4731151 recovers with the two identical-roof rules (39 -> 77).
  - 600-roof sample, v68 code vs v69: 12 roofs change, panels +0.6%.
- v69 review (`tools/render_built.py --before ~/v68_layouts`): the review
  roofs render as the A/B did. `SOLAR_REPEAT_CONTEST` moves 184 of the 530
  roofs on the map with a weak agreed reading (under 0.60): 118 up (+1,065
  panels), 66 down (-354). The 12 biggest drops all render worse, and in one
  way: on a long plain shed or flat roof (wanaka_town 5375921, 5375984,
  5375975, 5375972, 5376055/5375061; frankton_arm 4739603 sawtooth, 72 -> 42)
  the LiDAR path wins with an extra split along the roof, leaving a bare or
  narrow strip the agreed reading did not have. Each goes back with
  `SOLAR_REPEAT_CONTEST=0` (4739603 42 -> 72, 5376055 24 -> 52).
  Tried and rejected (2 Nov): the LiDAR path replaces an agreed reading only
  with fewer faces. Every drop above had the LiDAR path at as many faces or
  more, every rendered gainer at fewer -- but across all 543 weak agreed
  readings (A/B on the VM, `~/ab70`) 73 change, 34 up and 33 down, panels
  19,320 -> 19,376, and the renders of the down side are worse on 10 of 12
  (4729804 63 -> 38 and 5373571 53 -> 30 lose sunny faces; the Wanaka gables
  4743318 and 4743327 26 -> 13 go half bare behind a jagged line). Gainers
  and drops have the same face counts and overlapping explained scores, so
  neither separates them. Several Wanaka drops look like the gables that
  gained; which reading is true needs markup. The blind check below
  settled most of these for v69.
- Blind check (2 Nov): none of the 64 roofs judged in the v69 review and the
  fewer-faces A/B has markup, so every better/worse above is an agent's
  reading of the photo. 48 of them are on a blind side-by-side page for the
  owner (https://claude.ai/artifact/AiBqdiPoePuuL9qrEJRBJq; verdicts in its
  `verdicts` collection; answer key and the agent's own calls, recorded
  first, in `data/blind_check/answer_key_2nov.json`; owner verdicts in
  `data/blind_check/owner_verdicts_2nov.json`).
  Scored (2 Nov): v68 vs v69 on 36 roofs, owner picks v69 on 22, v68 on 9,
  same on 5. The agent agreed on 20 of the 31 decided, and called v68 on 14
  where the owner backed it on 5: render review leans against change. Three
  of the four plain-shed drops the agent flagged (4739603, 5376055,
  5375921) are better at v69 in the owner's eye; 5375984 is better at v68.
  v69's contest stays. The fewer-faces rule loses 10 of 12 (owner backs it
  only on 4724517 and 5371948, neither of which the agent picked): the
  rejection holds. Roofs where v68 was better, to draw in the roof set:
  4725214, 4736995, 4735193, 4749406, 5375061, 5370646, 5375984, 5375975,
  4731151. Owner notes repeat two faults: panels across a ridge (5375073)
  and stray landscape rows at a face edge (5374556, 5373571, 4731151).
- Tried and rejected (2 Nov): drop a single landscape row on a pitched
  face (A/B on 984 roofs, VM `~/ab71`: 492 change, 37,484 -> 35,111
  panels, 103 roofs to zero). Owner's blind review of 40 movers
  (https://claude.ai/artifact/ExStV2iwLSfDEEzPtvfCwy; answers in
  `data/blind_check/owner_v70_sideways.json`): v69 picked 24, v70 3, same
  10; mean score 5.3 vs 3.2. Roofs that went to zero: v69 on 11 of 12
  (6.1 vs 1.2). Roofs that kept panels: v69 13, v70 3, same 10. Only two
  of the three roofs that prompted it improved. A sideways row on a strip
  is better than an empty strip; the "weird" rows in the 2 Nov notes are
  a symptom of wrong roof lines, not of racking ("racking" was tagged on
  2 of 40). The agent's prior agreed on 14 of 27.
- Fault tags from that review, both versions (40 roofs): roof lines wrong
  16, empty space unused 8 (v69), outline wrong 7, panels across a ridge
  7, obstructions 2, off the roof 1, racking 2. Roof lines are the main
  fault; ridge-tagged roofs: 4741990, 4731151, 4746845, 4725292, 4720823,
  5373571, 1560393. 4746515: lines trace a tree's shadow instead of the
  roof edge behind it. 4719462: a diagonal wing's panels are not square
  to its eave.
- Panels across a ridge, 5375073 (wanaka_town): about 70% of the returns
  inside its face are at ground height, so the house postdates the LiDAR.
  Its faces come from the photo (a repeat reading of 5375075 via SAM), and
  with no heights the roof reads as one 1.5 deg face across the ridge.
  How many roofs postdate the LiDAR, and what a photo-only roof should
  get, is open; the review's ridge tag will say how often it shows.
- Kept as is: 5370587 (Arrowtown terrace, 132 -> 73) loses one 2-3 panel
  array per unit to the scrap rule. Relaxing the rule to keep them brought
  the same scattered pairs back on complex houses across the sample, which
  is what the rule removes.
- Still open: 4749146 (town_west_fernhill, 90 -> 51): its slid outline
  breaks its faces into jagged pieces, with or without its saved reading.
  Readings in `data/selected_faces` predate the outline slide (20 Sep) and
  `tools/predict_faces.py` does not read fitted outlines; slid buildings
  (853) may need their readings recomputed.
- Completed #52: fixed `tests/test_xref.py` to resolve nested package modules
  and scope-local module aliases, with regression cases for shadowing and
  genuinely missing imports. CI now runs the deterministic pipeline-web and
  map-layer catalogue tests, accumulates Python and JavaScript failures, and
  runs the JavaScript checks independently of Python failures.
- Partial on the flagged Beach St roofs: 48 Beach St still has panels on the
  dark plant box's east half; 44 Beach St's second strip stays landscape.
- `tests/test_local_queue.py` interrupt test fails on the Mac ("Operation
  not permitted" signalling the worker); passes elsewhere.

## Ship

- **Owner's reports, 4 Dec (v97): six roofs, all logged in `roof_cases.json`.**
  - 32 Frankton Rd `4725584`, panels in the courtyard: FIXED in code, needs a
    pilot re-lay. `trim_to_roof` rebuilt the trimmed footprint from its outer
    ring, so the outline's 1,200 m2 courtyard hole became roof; residual fill
    laid a 1,207 m2 flat face with 285 panels over the garden. Holes are kept
    now (`tests/test_trim_keeps_holes.py`). 12 outlines in the local regions
    have holes.
  - 36 Stanley St `4735292` and 32 Suburb St `4740721`, drawing off the
    photo: see Imagery, "Weak but self-consistent lean".
  - 5 Panorama Pl `4740512` (first logged as 4740514, which shares the
    address), panels on the south slope first: FIXED in code, needs a rerank
    of pilot. The north slope's 4 panels (1,424 kWh/m2) touched 34 on a
    south-falling strip across a valley, so they were one array averaging
    441 kWh a panel, ranked after the south slope's 492. Fill order now
    ranks one array's faces that face different ways apart
    (`ORDER_BY_ORIENTATION` in `panel_fitting` and `rerank_layouts`). On the
    local pilot layouts the first 28 change on 17 of 515 roofs, 15 gaining
    yield; this roof's first 28 go from 14,306 to 14,736 kWh a year.
  - 24 Panorama Tce `4740515` (frankton_arm_lake), lone panel: FIXED in the
    page. The two sunny faces hold 27 panels, and the household cap took
    the 28th from the shady array. The cap now stops before a run of fewer
    than 4 panels that starts a block (`home_cut.js`); this cut left a 1-3
    panel scrap on 1,654 of 8,834 roofs over 28 panels.
  - Roof lines, 5 Panorama Pl and 22 Earnslaw Tce `4740970`: both drawn
    from the student (photo) reading. 22 Earnslaw is under trees: the
    student and SAM readings are both wrong and the LiDAR is cluttered.
    On 5 Panorama the point reading draws the valley under the top strip
    that the built faces lack. Reading errors, not a stage bug; see Roof
    lines.
- **Finding bad layouts automatically: not solved.** `tools/layout_faults.py`
  measures each served roof against LINZ's open LiDAR (panels off their
  array's plane, over open air, faces that misfit the surface) and for
  implausible face shapes. Against the owner's blind scores on the 40 random
  v72 roofs, the LiDAR measures predict nothing useful (the build fits to
  the same LiDAR; the faults seen are against the photo). Face shape looked
  promising on those 40 but failed on the 25 frame-fix roofs.
  A vision referee (`tools/layout_referee.py`, Opus 5.5 at low effort,
  about $0.006 a render) tracks the owner better and held up on the
  second set: rank correlation 0.47 and AUC 0.71 on the 40, AUC 0.65 on
  the 50 frame-fix drawings. It is harsher than the owner and over-tags
  outline and missed. Next: show it the plain photo beside the drawing,
  try medium effort, then decide whether to screen the district with it.

- **Line detector retrained on every town (10 Nov).** The build's
  detectors (`roof_lines_v5`/`v6`, Sep) learned from Queenstown-central roofs
  only: the other towns' photos are not on the Mac. Exported on the VM from
  all 164 usable drawn roofs, the 14 drawn held-back roofs pinned as
  validation (`--val-ids`), trained on the Mac. Mean F1 (ridge, valley,
  cliff) on those 14: v5 0.090, v6 0.071, v8 0.143; new model on 149 roofs
  0.252 (ridge 0.46, valley 0.24, cliff 0.06, hip 0.26),
  `data/models/roof_lines_v9_eval.pt`. Same recipe on subsets: the 64
  Queenstown-central roofs alone 0.088; 37 random roofs 0.20/0.14; 75
  random 0.21/0.19. Variety of towns is what carried over; more random
  drawings still help, more gently. Not yet in the build: v5 drives the
  calibrated line extractor and v6 the evidence map, so v9 needs the blind
  benchmark (predict_faces on the VM, then markup_benchmark) before it
  replaces either. Cliffs stay near zero: steps are a LiDAR question.
  Blind benchmark (11 Nov, 179 drawn roofs, VM): v9 as the evidence map
  only ties v6 (line_f 0.573 both, 79 lines right, face IoU 0.614 vs
  0.613; 2 better, 2 worse); v9 for both roles is worse (line_f 0.561, 74
  right, face IoU 0.617; 16 better, 30 worse, change -0.012 [-0.029,
  +0.004]). Pixel F1 on held-back roofs did not carry over to faces: the
  build stays on v5/v6. The faces' errors are not in the line detector.

- **The roof set: get 100 roofs right, then scale.** `data/roof_set.json`
  (`tools/make_roof_set.py`): 100 development roofs (35 flagged, 9 from the
  v68 render review, 25 new of the failing kinds, 31 already drawn) and 30
  held back at random from the whole map. Marking page:
  https://claude.ai/artifact/RroCQEBj9kA7BntDryKt4V (saves each roof online
  as it is drawn; B shows the build's faces as a reference). 91 roofs need
  drawing, development roofs first. Next:
  - ingest the drawn roofs into `data/roof_labels.json`: done 10 Nov for
    the 53 drawn on 4-5 Nov (197 roofs held; 14 of the held-back 30 now
    drawn and usable). Faces come from the page's own facesFor, run on
    the 130-roof bundle's outlines;
  - `tools/markup_benchmark.py score --set open|dev|holdout|all`: done.
    The default (`open`) leaves the held-back roofs out. **Every benchmark
    figure recorded before this ("195 drawn roofs", "179 drawn roofs")
    included the drawn held-back roofs (14 of the 30), in the means and in
    the "worst 15" list by address.** The 16 not yet drawn are untouched;
    whether the 14 still count as held back is the owner's call (re-draw 14
    fresh ones at random, or accept them as seen in aggregate).
    Still to add: panel checks (installer rules: margins, no panel across a
    line, whole groups, orientation);
  - baseline the 100 on the VM, then fix one general rule at a time;
  - score the 30 once, at the end, beside the 600-roof sample.
  The detector models (3-18 Sep) trained on 72 of the old drawn roofs, so
  only the held-back 30 are a fair final test. Blind runs now slide drawn
  outlines like any other (`outline_fit._marked` honours `SOLAR_HIDE_LABELS`).

- **Roofs Josh flagged on 31 Oct** (all in `data/roof_cases.json`):
  - *Demolished buildings still drawn.* Built: the `demolished` stage
    (`src/demolished.py`) screens every outline against both photos and asks
    a vision referee about the 987 it keeps; "gone" or "replaced" withholds
    the roof with reason `demolished`. In every build since v68 (v68
    withheld 216):
    - All 987 answered ($4.60 in all). 247 would be withheld (194 gone,
      53 replaced), all reviewed on contact sheets and judged right
      (`demolished-review/`, outside the repo). Borderline but kept:
      4736289, 4739163, 4736316. 4728200 and 5370424 have a blank survey
      photo and were judged on today's photo alone.
    - The deploy gate will list them under NEWLY WITHHELD; that drop is
      expected.
  - *Three "nothing is there" labels show a standing building* in both
    photos: 4718482, 4718539, 4744515 (in `config.DEMOLISHED_BUILDING_IDS`,
    so off the map entirely). Check them in the labelling tool.
  - *Identical roofs, different answers.* Fixed in code
    (`src/repeat_roofs.py`, `SOLAR_REPEAT_ROOFS`, on by default); in every
    build since v68.
    - 6/60 Hallenstein St: the LiDAR shows six of the eight townhouses with
      an 8–10° strip along the north-east edge, 0.7 m higher there and
      falling south-west, so the size slider is right to drop it first. The
      two corner units are flat with no strip. The six had been read five
      ways; all six now share one reading (2° membrane + strip).
    - Panel counts still differ (33–47) because LINZ outlines for the one
      design range 143–186 m² and obstructions are detected per roof. Next:
      let a set agree on its outline and obstructions too.
    - District: 592 sets of identical roofs, 1,547 buildings. 204 sets keep
      their own readings because the shared one fit the LiDAR worse.
  - *Outline outside the roof edge.* Fixed in code
    (`src/outline_fit.py`, `SOLAR_OUTLINE_FIT`, on by default); in every
    build since v68. 41 Ballarat
    St's outline sits 1.25 m south-east of its LiDAR roof; slid onto it, the
    hips meet at the photo's apex and no panel is over the yard. District:
    853 of 24,138 outlines slide (3.5%, median 0.9 m); 18% in
    town_west_fernhill, where the survey photo agrees with the slide. The
    3D view and the map outline follow the slid outline. Eaves (outline
    the right place, roof wider) are not changed.
  - *Commercial roofs on Beach St.* Fixed in code and in every build
    since v68; needs Josh's look.
    - 48 Beach St `5370368`: the plant room (3.9 m up, 22 m2) is now an
      obstruction (`STRUCTURE_MIN_M`); 10 panels came off it. Still open:
      small colour blobs on the clear white roof (the small-object
      contrast path). Gating colour blobs on returns *above* the deck was
      tried and reverted: it also dropped real vent hoods on 5370326,
      whose LiDAR reads as flat as a shadow.
    - 93 Beach St `4725633`: scraps under 4 panels that belong to no
      array are dropped (`drop_scraps`), so they leave the economic size.
    - 24 Beach St `4735237`: the layout respected the markup; the map
      drew it with a borrowed lean 1.5 m short, so rows sat on the ridge
      skylights. A weak match is now measured on the roof alone before
      borrowing (`ROOF_LOOK`): 3.6 m, vents on vents. 61 of the pilot's
      169 borrowed leans change. Needs `register_imagery` re-run.
    - 44 Beach St `5370317`: the main slope is portrait now. The narrow
      second strip stays landscape (portrait does not fit 1.8 m); the
      strips may be mis-split (the map photo shows two light strips).
    - 40 commercial pilot roofs, A/B: panels 7,506 -> 7,295, all from the
      100%-only band (255 -> 57); ranks 1-80 unchanged (6,678 -> 6,677).
- **`cases.py check`: fixed in code, not yet run on the VM.** The layout
  worker holds one region; `measure` initialised it once per region and never
  again, so a case after another region's was looked up in the wrong outlines
  (`KeyError(<building id>)`). It now re-initialises on a region change and
  walks the cases region by region. A rebuild that crashed or timed out is
  reported as an error instead of being written into the case's history as
  0 faces (which flipped fixed roofs to regressed). `check --render` draws
  with `tools/render_built.py`, which also finds nested locality regions.
  `tests/test_cases.py` covers these with a stand-in worker. To do on the
  VM: run `tools/cases.py check` and confirm no `KeyError`; if cases whose
  status flipped during the broken runs are in `data/roof_cases.json`
  history (entries with `facets` 0), remove those entries.
  `tools/research/render_cases.py` still rebuilds each roof and is unused.

- **Re-record the synthetic reference** on the VM: v66 packs panels at
  their true size (1.134 x 1.961 m), so the synthetic region's panel counts
  no longer match its reference.
- **Deploy gate reads reasons and face areas from the summaries: in code,
  takes effect at the next emit.** `emit_region` writes `withheld` (reason
  per roof without an estimate) and `face_m2` (roof-face plan area per
  building) into each region summary. The gate reads NEWLY WITHHELD from the
  summaries (a laptop's September `data/regions` copies are used only for a
  summary without `withheld`), lists LOST ROOF-FACE AREA (over 8% of more
  than 20 m2, on roofs that kept an estimate; it fails the gate), and finds
  the nested summaries of LINZ locality regions, which a flat glob missed.
  Both keys are optional in the contract, so v89's summaries still read; the
  first gate with face areas on both sides is the release after the next
  one emitted. Until then the gate prints NOT COMPARED and
  `tools/face_area_check.py` stands in. `tests/test_predeploy_gate.py`.
  Not run: a real emit (no tippecanoe on the machine this was written on).
- **Audit: still to do in the pipeline.**
  - Plane-intersection and reflex cuts drift after the first cut
    (`roof_partition.py:1066, 2134`; needs `_reanchor`).
  - Frame rules: a wing under 20 deg gets snapped anyway; `frame_group`
    reassigns faces; `register_frame` votes with faces that stay empty;
    `centre_panels` breaks the shared grid.
  - Coverage kWp uses plan area x kW/m2: low by cos(slope).
  - The region-centre horizon is still a floor under every building's beam
    (the lookup table is built with it).
- **Misread faces may carry the wrong aspect.** v64 racks panels square to
  the walls, but the face's direction used for sun is unchanged. The same
  misread faces (low 6–13° faces read 21–46° across the walls) likely have
  the wrong aspect for yield and the sunny-side rule.
- **Re-record the goldens.** Last recorded at v52; the installer-layout
  changes since then are not in them.

## Roof lines

- **3D view: no-survey roofs drawn from the tiles' faces at a set pitch;
  photo on the roofs by default (1 Dec). On main from 2 Dec.**
- **One row of panels where two fit: the reader was reading without each
  roof's photo shift (5 Dec 2026, open: the fix helps the reported roofs and drops faces on others; three rules since, candidate building; not shipped).** Reported
  on four Cashmere roofs (cases #2029283 9 Karitane Drive, #2085445 58
  Rossmore Terrace, #5139741 49 Holliss Avenue, #2132247 37 Holliss Avenue).
  - *Cause.* The reader traces on the map's photo with the returns laid over
    it by the roof's drawing shift. That shift holds a lean only for roofs
    built from point faces, so a region read before it was ever built has
    none. Readings stored with no shift: Cashmere 3,208 of 3,208, Hillcrest
    3,501 of 3,501, Somerfield 3,769 of 3,819, Island Bay 2,966 of 2,966,
    Wanaka town 7,311 of 7,311, Hawea 1,289 of 1,289, Albert Town 246 of
    246; the Queenstown regions of the 1 Dec rebuild, which had a lean from
    v89, 2 to 7%. In Cashmere the lean of the 49 sharp roofs in a sample of
    148 is a median 0.66 m (p90 1.32 m), so the reader's lines sit that far
    off the surveyed roof. Each face's plane then has returns far below it
    along one edge, the detector marks a strip about a metre wide as an edge
    drop, and the fitter keeps panels off it: one row fits where two would.
  - *Fix, behind `SOLAR_READ_LEAN=1` (off).* `register_imagery.read_shifts`
    measures every roof with point faces by the lean of its own lines,
    whichever reading leads it, and `tools/line_reader_faces.py` reads with
    it. On the four roofs, read again with their own lean and built alone
    (panels fitted, shipped to candidate): Karitane 57 to 74 (main face 23
    to 32), Rossmore 29 to 40 (north face 6 to 11), 49 Holliss 24 to 32
    (sunny face 9 to 15), 37 Holliss 16 to 19 (its north face 5 to 6: still
    one row). Renders read by the agent only; no markup in Cashmere.
  - *Running.* Cashmere read again and built with the switch on the VM
    (`~/lean_chain.sh`, log `~/lean_chain.log`; v99 state kept as
    `pub_v99_cashmere`, the result as `cash_readlean`). Not published.
  - *The VM powered off 8 minutes into the first run.* Its idle check was
    still the `pgrep -E` version of 8 Nov (`busy=` empty at every check in
    `/var/log/idle-stop.log`), so only a load over 1.0 kept it up, and the
    lean pass ran on one core. `read_shifts` now measures across the cores
    (Cashmere in about 30 s), and the fixed `tools/vm_idle_stop.sh` is the
    VM's `startup-script` metadata and installed on the running VM: the next
    check logged `busy=16`.
  - *Candidate built (`cash_readlean`), not good enough to review.* Against
    v99 over Cashmere's 3,632 buildings: panels 112,931 to 118,250, roofs
    with more panels 1,570, with fewer 1,117 (437 lost 5 or more, 10 lost
    all, mostly small roofs under trees), unchanged 945; roofs under 0.9
    confidence 1,045 to 680. The four reported roofs in the region build:
    57 to 74, 29 to 40, 24 to 32, 16 to 19. Losses do not follow the shift:
    about a third of roofs lose panels in every band of sharpness and of
    shift size. Six of the biggest losers re-read without the switch and
    built alone, panels with the switch against without: #2132565 41 / 69,
    #2104218 45 / 71, #2006321 and #1976302 also fewer, #2146764 and
    #2147240 not explained by the switch alone. On #2132565 and #2104218,
    both roofs of several flat-pitched slabs at different heights, the
    reading with the switch has one face fewer (a whole slab unread) and
    its lines sit over a metre off the photo: one shift a building, the
    lean at the mean line height, does not fit slabs at different heights.
    Renders read by the agent only.
  - *VM state.* `data/regions` and `data/out` for Cashmere are back at
    `pub_v99_cashmere`. `data/student_faces` held the switch-on readings
    after the candidate run; they are kept in `~/student_faces_readlean`
    and Cashmere is being read again without the switch
    (`~/reread_off.sh`, log `~/reread_off.log`), because a later Cashmere
    build would otherwise take the switch-on readings unasked.
    `reader_build.sh` overwrites the readings in place and
    `keep_regions.sh` does not keep them: a test read needs its own copy.
  - *Why a section goes bare (5 Dec).* The reader returns the same number
    of faces with and without the switch; the build drops one. A read face
    whose returns are under 45% on one plane is kept bare unless the returns
    cut it cleanly (`roof_partition._clean_cut`). #2132565: the east face
    read with the switch is 57 m2 against 49, sits 1.5 m further north and
    takes in returns from another level (388 returns against 190, on-plane
    share 0.17 against 0.94). #2104218: one read face lies over two slabs
    either way (0.13); without the switch the returns cut it in two, with
    it the cut returns one part and the face goes bare, so that loss is the
    cut being unstable, not the shift.
  - *Two rules from the losers (5 Dec, both behind switches, off).*
    (1) `SOLAR_FILL_MERGE_STEP=1` (`roof_partition._plane_step`): two fill
    facets merge only where their planes meet within 0.3 m. The fill merged
    two slabs of the same tilt a metre apart in height into one part that
    fits no plane, and the read face over them stayed bare. Built alone
    from the switch-on reading: #2104218 45 to 81 panels (71 in v99),
    #2132565 41 to 54 (69 in v99; its east slab holds 13 against 18).
    (2) The reader keeps a roof's lean only where it lays at least as many
    returns inside the edge it read as the shift used before
    (`tools/line_reader_faces.py` `lean_holds`; the doc records
    `read_with`); otherwise the roof is read as before the switch. Returns
    inside the edge, with the lean against without: the four reported roofs
    +1.3 to +2.1%, #2104218 +4.9%, #2132565 +13%, #2006321 -2.5% (its lean
    of 0.67 m at sharpness 2.0 is wrong: faces hang 0.6 m over the south
    wall, an edge drop is kept clear, 58 panels to 28). The share of each
    face's returns on its plane was tried as the measure first and picked
    the wrong reading on #2006321 (0.84 with, 0.81 without).
  - *Both rules over the region (`cash_hybrid`), with a control read again
    and built with neither (`cash_reread_off`), 5 Dec.* Against v99, over
    3,632 buildings:

    | build | panels | roofs under 0.9 confidence | more panels | fewer | lost 5+ | gained 5+ |
    | --- | --- | --- | --- | --- | --- | --- |
    | v99 | 112,931 | 1,045 | | | | |
    | control (no switch) | 113,071 | 1,062 | 395 | 403 | 138 | 147 |
    | lean on every roof | 118,250 | 680 | 1,570 | 1,117 | 437 | 821 |
    | both rules | 118,051 | 739 | 1,343 | 902 | 336 | 726 |

    The four reported roofs keep their gain (74, 40, 32, 19); #2104218 71
    to 81, #2006321 back at 57, #2132565 54 against 71. The lean was kept
    on 2,395 roofs and set aside on 839. A panel count is not the measure
    of a layout: of three losers built alone both ways, #2086261 and
    #1976302 lose panels with faces that lie on planes better (0.81 to
    0.97, 0.47 to 0.68), and only #2101366 is a wrong lean. Roofs losing 5
    or more are 9 to 18% of every band of plane agreement, return density
    and bare area: the count does not find the wrong ones.
  - *The control differs from v99 on 798 roofs with no switch set.* The
    reader is not the cause: 40 roofs read twice, and against the
    afternoon's reading, are identical file for file. Open: what else
    differs between the v99 Cashmere build and a build of the same
    readings now (the readings v99 was built from were overwritten by the
    candidate run and cannot be compared).
  - *Third rule (5 Dec): the lean's faces must lie on planes no less
    well.* #2101366 passed the returns test by 8 returns of 245 with a
    lean 0.57 m off; its faces fell from 65% on plane to 44% and the build
    left both north faces bare (46 panels to 23). `lean_holds` now reads
    each roof both ways and keeps the lean only where its reading holds at
    least as many returns inside its edge and its faces' on-plane share is
    no more than 0.02 lower: 211 of the 2,395 fail it, leaving 2,189 with
    the lean. The lean's own faces laid at both positions do not stand in
    for the second reading (129 of the 339 roofs whose planes got worse),
    so the reading time doubles for roofs with a lean.
  - *All three rules over the region (`cash_hybrid2`, 5 Dec).* 117,799
    panels (v99 112,931); 739 roofs under 0.9 confidence (1,045); against
    v99 1,270 roofs with more panels and 851 with fewer, 315 losing 5 or
    more (336 with two rules, 138 in the control) and 682 gaining 5 or
    more. The reported roofs keep 74, 40, 32, 19; #2101366 is back at 46,
    #2132565 at 69 (v99 71). Of the 336 losers under two rules 307 still
    lose: the third rule moves few roofs.
  - *Owner's blind review, 5 Dec: v99 over the candidate, and the pictures
    were not what the map draws.* 20 homes (60 to 350 m2 of roof faces:
    Cashmere has no zones file), seed 512: 8 that lost 5 or more panels, 8
    that gained 5 or more, 4 with a smaller change. Outline v99 10,
    candidate 3, same 4, unsure 3; lines 11, 3, 3, 3; obstructions 10, 3,
    4, 3; panels 9, 4, 4, 3. Among the 8 gainers lines went to v99 4 to 1.
    The agent's calls (candidate 7, v99 2, same 11) agreed on 6 to 8 of 17
    an aspect. Notes: "outline misaligned", "both quite bad" on two.
    The pictures (`tools/render_built.py`) draw the survey photo with no
    shift. A reading made with the roof's lean is stored moved back by it,
    0.3 to 1.2 m on 17 of the 20, so the candidate was drawn that far from
    where it was traced; the 3 roofs the owner gave to the candidate are
    3 of the 4 whose reading moved 0.36 m or less.
  - *The map would have drawn them off too: fixed (5 Dec).* The drawing
    shift skipped the slide of any reader roof that also has point faces
    (`register_imagery._point_faces_lead`), though the build takes the
    reader's reading first under `SOLAR_STUDENT_LEADS=1`: 2,514 of 3,234
    Cashmere roofs. It now follows the switch
    (`tests/test_reading_shift_frame.py`). The candidate's emitted data
    carries the old shift and is not to be published; the layout stages
    that sample the photo by the drawing shift (`src/demolished.py`,
    heat map) ran with it too.
  - *Owner's second blind review, 5 Dec: drawn as the map draws it, the
    candidate leads on outline and lines.* The same 20 roofs on the map's
    tiles, each version moved by its own corrected drawing shift. Outline
    candidate 8, v99 5, same 6, unsure 1; lines 9, 5, 5, 1; obstructions
    6, 5, 8, 1; panels 6, 7, 6, 1 (first review, drawn wrong: lines 3 to
    11). Among the 8 roofs that lost 5 or more panels, lines went to the
    candidate 5 to 2: fewer panels on better lines. Notes: "both
    terrible", "both are bad", "both not good" on three. The agent's
    calls agreed on 4 to 8 of 19 an aspect, so its eye decides nothing
    here. 9 to 5 on 20 roofs is a lead, not a verdict to ship on.
  - *Rebuilt with the drawing fix (`cash_hybrid3`, 5 Dec 11:17Z).* Same
    readings (`~/student_faces_hybrid2`), commit d6804928. Panel counts
    equal `cash_hybrid2` on every one of the 3,632 roofs (117,799 panels,
    739 roofs under 0.9 confidence, 315 lost 5 or more against v99, 682
    gained 5 or more): the fix moves where a roof is drawn, not what is
    built. The second review's pictures therefore showed this build.
  - *Third blind verdict (6 Dec, 30 of 30 answered).* Outline and roof
    lines: candidate 12, v99 5, same 13 (identical picks on both aspects).
    Panels: candidate 11, v99 9, same 10. Obstructions: candidate 13,
    v99 5, same 12. By group, outline and lines: roofs that gained 5 or
    more panels, candidate 7, v99 1, same 2; roofs that lost 5 or more,
    candidate 4, v99 3, same 3; small movers, candidate 1, v99 1, same 8.
    Panels on the losers: v99 5, candidate 3, same 2. The agent's calls
    agreed on 17 of 30 for outline and lines, 15 for panels. v99 was
    better on outline and lines at #2146391, #2146400, #1942143 (losers),
    #2028229 (gainer) and #2131741 (small): these five are the failures
    to reason from before a wider build. Noted bad on both sides and
    logged as cases: #2086306, #2146400, #2086395 (outline not on the
    building), #2147013. With the second set (9 to 5 on 20 roofs) the
    candidate leads on lines 21 to 10 over 50 homes; the losers are
    still an even split, so the rule that sets a lean aside is not yet
    right on them. Answers in `data/blind_check/owner_cash_lean3_6dec*`
    on the Mac.
  - *Third blind set (6 Dec).* 30 homes (60 to 350 m2
    of faces in both versions, seed 613, none held back, none from the
    first two sets): 10 that lost 5 or more panels, 10 that gained 5 or
    more, 10 that moved less. Drawn on the map's tiles, each version by
    its own drawing shift. Page
    https://claude.ai/artifact/S3nhdZRg7cTdfeErEZieUV; the agent's calls
    (v99 7, candidate 5, same 18) and the answer key are in
    `data/blind_check/` on the Mac (`cash_lean3_6dec`).
  - *Fixed.* `tools/cases_sheet.py snap --layouts` read `image_shift.json`
    only, so the case sheets of the candidate sent on 5 Dec were drawn
    without the reading's slide. It now takes `drawing_shifts` of the kept
    copy, run with the build's readings folder and `SOLAR_STUDENT_LEADS`
    (`tests/test_cases_sheet.py`); the sheets are redone with `cash_hybrid3`.
  - *Open.* Why the control differs from v99 on 798 roofs with no rule on.
  - *37 Holliss Avenue's north face (#2132247): marginal, not the shift.*
    Read 4.25 m deep along the slope at its deepest; two upright rows need
    4.12 m (two panels of 1.961 m and the 0.1 m setbacks) across the whole
    row, and the face narrows. The returns on its plane span 4.53 m: the
    ridge is read 0.24 m north of where the returns end, and the south face
    (4.46 m, two rows) has the 0.11 m the north lacks. Moving read ridges
    onto the planes' meeting line is `SOLAR_RIDGE_SNAP`, off since 25 Oct
    (it put correct ridges 1 to 2 m off on the 131 drawn roofs). Open.
  - *The standing houses under the newer survey: first look.* In the full
    merge (`cash_merged41`) #2092186 and #2147028 are one bare face each
    (8 and 10 degrees), #2146671 three faces. None of the three has a
    reader's reading or point faces: the merge withholds the older returns
    and the reader skips a roof with too few returns, so the build falls
    back to the 1 m surface's own partition. In v98 #2092186's 41 panels
    stood on faces of 1 and 2 degrees from the older survey, on a building
    the surveys show changed by over 1 m on 60% of its roof: the older
    result may itself be a roof that was not there yet. Not yet rendered.
    Next: read these from the newer 1 m surface (the reader with the
    surface's cells as returns) on three houses.
  - *Open.* The share of Cashmere roofs
    carrying the placement warning (36% in v98) before and after; the same
    read for Hillcrest, Somerfield and Island Bay; Wanaka and Hawea, where
    the lean reads 0.0 to 0.2 m.

- **v99 is live: 16 Cashmere buildings taken down since the survey are
  withheld (5 Dec 2026).** v99 is v98 with those 16 marked "demolished"
  (375 panels removed, 1,895,625 on the map); every other building is
  unchanged and the gate listed only them. Site on `main` (65c75676).
  Checked live: 2 Wherstead Road (#2029229) shows "Demolished or replaced
  since the survey" and no panels. Bucket: v99, v98, v97, v95, v91, v90.
  - *The rule* (`src/merge_surfaces.py`, `is_gone`): a building the two
    surveys show changed, that dropped by over 1 m and stands under 1.5 m
    above the low ground around it in the newer surface. Cashmere: 16 of 41
    changed buildings, 15 under 0.5 m, the next lowest at 1.7 m; all stood
    1.8 m or more in 2020-21. `src/demolished.py` withholds them without the
    photo screen or the paid referee.
  - *The full merge was built and not shipped.* With the newer surface
    pasted over all 41 (kept on the VM as `cash_merged41`), the 25 standing
    buildings were mixed in the renders: #1976591, #1976561 and #2131731
    read better, #2092186 (41 -> 0 panels) and #2147028 (13 -> 0) are
    standing houses that lost everything, #2146671 fell 52 -> 11. Cashmere
    is on `--gone-only` (older survey for every standing building) until
    those are understood. **Open:** why a standing house built from the
    1 m surface ends with no panels.
  - **Open:** three sites the photo shows cleared or under construction
    still stand over 1.5 m in the newer surface and keep panels (#2085997
    92 panels at 2.9 m, #2132266 at 2.5 m, #2101663 at 2.9 m): on a slope
    the low-ground measure reads high. Island Bay (merged 2 Dec) has not
    been run through the gone rule. The card's text says "today's aerial
    photo" for a building the survey, not the photo, showed gone. Cashmere's
    41 changed readings were removed for the merged build; the next full
    `reader_build.sh` reads them again.
- **v98 is live: Cashmere, Christchurch added (4 Dec 2026).** Region
  `christchurch-city/christchurch/cashmere`, built for 9 Karitane Drive
  (#2029283) with `SOLAR_READ_FACE_GRID=1 SOLAR_NEAR_SHADE_FINE=1` at
  0a6b6f00: 3,251 of 3,298 outlines of 30 m2 or more read, 3,505 of 3,632
  buildings with an estimate, 113,306 panels, 8,079 addresses. 39 regions,
  48,348 buildings, 1,896,000 panels; the 38 regions of v97 are unchanged
  and the gate listed nothing. Site switched on `main` (d1f81e47), Cashmere
  in `towns` and on price region 30. Checked live: the search finds 9
  Karitane Drive, it opens with 57 panels and the placement warning, and 3D
  draws. Bucket: v98, v97, v96, v95, v91, v90. Open from this release:
  - *Newer survey not merged.* `merge_surfaces.py --dry` finds 41 of 3,069
    buildings (1.3%) changed between the 2020-2021 and 2024-2025 surfaces;
    they are drawn from the older one. Merge, re-read and rebuild, then
    publish as a new version.
  - *Placement warning on 1,174 of 3,291 roofs (36%)*, against 9% across
    v97. Cashmere is hill suburb with steep roofs; whether the faces or the
    measure is at fault there is not yet looked at.
  - *Terrain tiles at a seam.* A new region beside a published one shares
    tiles with it at every zoom, so tiles built for the new region alone
    would replace the neighbour's half. Cashmere's and Somerfield's were
    built together (1,396 tiles each, surface and ground) and laid over
    v98 before the site switched. The runbook now says so.
- **Roof Improvement Game, second version (4 Dec 2026).** `rate_roofs.html`
  renamed and reworked on the owner's notes: rounds of ten (then confetti
  and a new ten; the start page no longer shows the set's size); four
  answers, "Near perfect" (streamers, straight on), "Good(ish)", "Small
  faults" and "Wrong" (each opens "Any comments?" with a Next button); a
  robot's line pops in on each answer (`PHRASES` in `tools/rate_game.py`:
  two of the owner's for Wrong, one for Near perfect, the rest written in
  that voice for him to replace); a level title by roofs rated; "See
  examples of ratings" shows two roofs a rating from his 30-home review,
  drawn as he rated them (`data/review/rate_roofs1/examples.json`: the
  picks and captions are the agent's reading of his ratings and notes, for
  him to confirm); the picture zooms by pinch, trackpad, double tap and
  buttons and swaps in a 1280 px picture (`<key>_p2/_d2.jpg`), pins holding
  their place. "Copy my answers" is gone: answers go to the bucket as given
  and an unsent one goes again on the next visit. Checked live in desktop
  Chrome (zoom, sharp picture, phrase, answer stored and read back); the
  phone layout was checked at 375 px in the preview, the touch gestures
  only through synthetic events, not on a real phone. First real answers
  are in: 11 from one reader.
  Third pass, same day: from 880 px wide the roof sits on the left, sized
  to the window's height, with answers, comments and Next on the right (no
  scrolling at 1280 x 720 or 1382 x 729); a phone gets a smaller picture
  and the four answers in one row, Next on screen at 375 x 812. A click on
  the picture opens a comment box at that spot (points carry `text`, the
  kind chips are gone); the three lower answers ask for a click; the
  general box stays as "Any other comments?". The owner confirmed the eight
  example roofs and captions.
- **Cashmere, Christchurch: building (4 Dec 2026).** Asked for to serve 9
  Karitane Drive. `christchurch-city/christchurch/cashmere`, 3,632
  buildings. Pinned to Somerfield's sources (Christchurch 2020-2021 survey
  and point cloud, 2025 0.075 m photos); the planner's first choice was the
  Canterbury 2020-2025 survey, whose surface holds none of the buildings, so
  `tools/plan_sources.py` now counts the buildings a surface holds (90% or
  it moves on). Fetch clean, audit `ok` at 100% on every source, 16 of 16
  smoke roofs read. Reader-led build started on the build VM at 04:21 UTC
  with `SOLAR_READ_FACE_GRID=1 SOLAR_NEAR_SHADE_FINE=1` as Somerfield has;
  no survey merge, as Somerfield's is not published. Left to do: 3D terrain
  tiles, `check_region`, combine, gate, publish as v98, `site-config.js`
  (`towns`: Cashmere at 172.6347, -43.5737; `priceRegionByArea`: 30, Orion),
  `methodology.json`, live check of the address.
- **The map links to the rate-a-roof page** ("Help check roofs" beside "How
  this map is made", `main` b5a3b0a2). The page was a 404 for about an hour
  after the link went in: the site is published from `tools/site_assets.py`
  and neither `rate_roofs.html` nor `mark_roofs.html` was listed (the markup
  tool had been a 404 too). Both are listed now, with a test, and return
  200 after the publish workflow (`main` 3b8be392).
- **Steep roofs read from their section (4 Dec 2026, `SOLAR_PRISM_ROOF`,
  off; awaiting the owner's blind review).** Reported on 25 Stanley Street
  (#5371147): panels across the ridges of a steep sawtooth roof.
  - *Measured.* Of 346 roofs with half their faces at 45 degrees or more,
    151 (44%) are 40% or more off the survey (`tools/roof_fit.py`), against
    10% of the other 38,442. The pitch on these roofs is read right (57
    degrees); the lines are not. Stanley Street's five gabled bays have
    slopes 2 m wide in plan: the live reading has 8 faces where there are
    10 and they explain 53% of its returns. On a 57 degree face a line 0.5 m
    out is 0.77 m off the roof in height.
  - *The reading.* `src/prism_roof.py`: the returns seen along the ridges
    fall on one broken line; its pieces are the faces and its corners the
    ridges and valleys. Stanley Street: 10 faces, 97% of returns explained.
    0.02 s a roof. It replaces the leading reading (whichever it is: the
    live Stanley Street reading is a paid one) only when the roof is a
    prism (85% of returns within 0.25 m of the line), steep (half its area
    at 27 degrees or more) and the section explains 10 points more of the
    returns. `tools/prism_pass.py` applies it to regions already read.
  - *Against the markup.* Without the steep rule it took 3 of the 181 drawn
    roofs and 2 came out wrong, both flat town-centre roofs drawn as 2
    faces and built as 4 (#5372590, #5370320: line F 1.00 to 0.00). That is
    why it is limited to steep roofs. With the rule it takes one drawn roof
    (#5371581, line F 0.86 to 0.87). The markup holds almost no steep
    roofs, so it cannot say whether the reading is right on them.
  - *Reach.* 324 of 44,716 live roofs (0.7%), 315 of them homes: Wanaka 67,
    Arrowtown 62, Speargrass 23, Somerfield 22, Fernhill 19, Island Bay 19.
    44% of all roofs are prisms; most are shallow and keep their reading.
  - *Built.* Three houses through the build's own code
    (`data/review/steep_4dec/three_houses.jpg`): Stanley Street 55 to 73
    panels, none across a ridge; #4724317 (Wanaka) a missed ridge found, 24
    to 30; #4747685 (Gorge Road) kept its reading. A seeded random 24 of
    the 324, live beside section: `data/review/steep_4dec/sample_24.jpg`.
    The agent's calls before review: section better on 8, live on 3, the
    same on 13 (`data/review/steep_4dec/pairs.json`).
  - *Owner's blind review, 24 homes (4 Dec 2026): not good enough to
    ship.* Roof lines: section better on 9, live on 5, the same on 7, 3 he
    could not judge (trees; no building). Panels 9, 6, 6. Outline 8, 5, 8.
    (`data/blind_check/owner_steep_4dec.json`; the agent's own calls agreed
    on 13 of 21 for lines.) Five roofs worse is a regression rate of one in
    four, and on 9 of the 21 he called both drawings bad or terrible: steep
    roofs are poor under either reading. The share of returns explained
    does not separate his picks: the five where live won have the section
    at 0.90 to 0.98 (#3491169, #3490621, #2098633, #4725170, #4747921).
    Three of those five are plain two-face gables where both readings have
    two faces, so the difference is where the lines and outline sit, not
    how many there are. His notes point at two things to test next:
    (1) "middle roof line is not aligned with the ridge in photo
    underneath": the section's ridge is where the LiDAR has it, and on a
    steep roof the photo shows the ridge leaning away from the eaves by the
    photo's lean times the ridge's height, so a true line can look wrong on
    the photo the map draws on. Measure the lean per line height before
    judging these as wrong. (2) "a wrong building outline is having too
    much influence": the section cuts its faces from the surveyed outline
    as it lies, with no slide onto the returns. The switch stays off and
    nothing is built with it.
  - *Not covered.* Steep roofs that are not one prism: L-shaped and
    multi-wing roofs (#5371144, next door to Stanley Street: best direction
    explains 53%; #4741366 Kelvin Heights 79%). Next: read each wing's own
    section. A roof with a small hip or front gable can pass as a prism and
    lose it (#3491169 Island Bay in the sample).
- **Rate a roof: a public review page (4 Dec 2026).** Live at
  https://rewiring-nz.github.io/nz-solar-potential/rate_roofs.html
  (`rate_roofs.html` on `main`, built by `tools/rate_game.py`). A reader
  picks homes, businesses or both, sees one roof at a time as v97 draws it
  (the plain photo one tap away), answers with one tap (looks right, small
  faults, wrong) and can click the picture to pin a comment of a named kind.
  Confetti every ten roofs. The set is 200 homes and 100 other buildings,
  seeded and random over every built region, no held-back roof, named by
  town only (`data/review/rate_roofs1/manifest.json`); pictures are in
  `gs://solar-potential-map-tiles/rate/roofs1/`. Each answer is sent to
  `gs://solar-potential-map-answers` (made on the owner's word, 4 Dec):
  anyone may add an object, nobody outside the project can read, list,
  replace or delete one (tested: write 200, overwrite 401, read 403, list
  401, delete 401), and an answer sent from the live page arrived.
  `tools/rate_game.py fetch --out <dir>` then `tally` reads them; "Copy my
  answers" still works. Open: nothing limits how much a stranger can write
  to the bucket; nothing on the map links to the page yet.
- **v97 is live: the placement warning, set from the owner's review (4 Dec
  2026).** v97 is v96 plus `data/roof_fit.json` (same 44,716 buildings and
  1,782,694 panels; the gate listed nothing); site switched on `main`
  (08143095). The note shows from 40% of the roof off the survey
  (`ROOF_FIT_WARN` in `rooftop-solar.html`), on 4,079 roofs (9%); the file
  still carries every roof over 20% (7,327). Checked live: 25 Stanley Street
  and 11 Monarch Avenue show it, 86 Severn Street (rated right throughout)
  does not. Bucket: v97, v96, v95, v91, v90.
- **Owner's review of 30 homes against the roof-fit measure (3-4 Dec
  2026).** Ratings in `data/blind_check/owner_roof_fit_3dec.json`. Outline:
  20 right, 3 minor, 7 wrong. Lines: 17 right, 5 minor, 7 wrong, 1 unsure.
  Obstructions: 12 right, 9 minor, 6 wrong, 3 unsure. Panels: 15 right, 8
  minor, 7 wrong. Against the measure: all 7 roofs with panels rated wrong
  were 42% off or more; of the 8 roofs at 40% or more, 7 had panels wrong
  and 1 minor (#3371787, shape rated right at 52% off). At the 20% flag, 15
  were flagged: 7 wrong in shape, 3 minor, 5 right. One roof wrong in
  outline and lines scored 6% off (#3371961): the measure cannot see a roof
  whose wrong faces still lie on the surface. What he asked for in the
  notes, beyond lines and outline: (1) fill the face, then centre the array
  on it, never stop it in a visually odd place; (2) mirrored faces get the
  same panel orientation; (3) one array, not two with a gap, where nothing
  is in the way; (4) obstructions are drawn too large; a ridge was marked
  as one; (5) roof lines should be straight, not squiggly, with no short
  stray lines; (6) panels were laid over a missed ridge and a missed
  valley, and over a tree; (7) outlines run into empty space beside the
  roof. The seven roofs rated wrong throughout (#3845257, #3845907,
  #3864186, #2101519, #1995839, #3371961, #3527312) are the next cases.
- **Placement warning on the map (4 Dec 2026).** `tools/roof_fit.py` now
  scores every region and the flagged roofs are served as
  `data/roof_fit.json` (`{building id: [percent of the roof off the survey,
  percent on faces that fail the fit]}`; the emit step writes each region's,
  the combine joins them, `check_region.py` fails a region without one). The
  building panel says "Panel placement here may not be accurate" on a
  flagged roof that has a layout, and says which fault it is: faces that do
  not match the survey, or roof with no face drawn. 7,327 of 44,716 roofs
  carry it (16%): 5,851 for failing faces, 1,476 for undrawn roof. By
  region it runs from 2-5% (Glenorchy, Cromwell, Bannockburn) through 13-28%
  (most of the district, Island Bay 15%, Somerfield 23%) to Hillcrest 34%
  and Kingston 84%. Kingston is one cause: its faces cover a median 69% of
  each outline, and 235 of its 270 flagged roofs have no failing face. The
  measure is still the agent's and is not yet checked against the owner's
  blind review (`roof_fit_3dec`); the threshold (20% of the roof) is the 3D
  view's. 25 Stanley Street (#5371147), reported the same day, scores 100%
  off, 89% on failing faces. Two faults fixed on the way: a region owns
  roofs its own `dsm_mosaic.tif` does not reach (Arrowtown hills came out
  100% flagged), so each roof is read from whichever region's raster holds
  it; and the outline takes the photo lean before it is compared with the
  faces. Open: 361 roofs are not scored because no region's raster on the VM
  holds them (Arrowtown hills 52, Arrowtown east 176, Albert Town 123,
  Kingston 10): find what surface their layouts were built from.
- **Reported: steep sawtooth roofs (4 Dec 2026).** 25 Stanley Street
  (#5371147, case logged): faces wrong on a steep sawtooth roof and panels
  laid across its ridges. Steep faces are read badly in general. Two ideas
  to try, three houses first: read the tooth without LiDAR (photo lines
  only), or take the LiDAR at the bottom and the top of each tooth and
  calculate one slope between them.
- **v96 is live: finer near-field shade in the three new suburbs (4 Dec
  2026).** Published on the owner's word after the before/after sheets; the
  `nz5` rebuilds, site switched on `main` (42cc9fd6). Panels 1,787,261 →
  1,782,694, Queenstown Lakes unchanged. The gate listed 7 big drops, 5
  newly withheld and 5 roofs with less face area, all in the three suburbs.
  Checked live: the page reads `v96/`, 31 Trent Street (#5129652) opens with
  its first 28 panels on the two main faces, and its 3D view draws.
  `SOLAR_NEAR_SHADE_FINE` is still off by default and Queenstown Lakes has
  not been rebuilt with it. Open from this release: about 11 roofs that lost
  panels with nothing tall beside them; why 5 roofs lost face area when the
  readings were restored unchanged (#5155076: 198 → 109 m2). Kept on the VM
  as `pub_v96_3suburbs`. Versions in the bucket: v96, v95, v94, v91, v90.
- **Review page for one drawing reworked (4 Dec 2026).** The roof-fit blind
  page showed "A fits better" under a single drawing and asked for one score
  out of 10. Each aspect is now rated right / small fault / wrong, and a
  click drops a numbered point with a kind and comment
  (`tools/review_page.py`, `tools/score_review.py`). One answer (r01) was
  given in the old form and is kept.

- **Finer shade, corrected, rebuilt on all three new suburbs; not published,
  waiting for review (3 Dec 2026).** Clones, tag `nz5`, commit a2b431ab,
  `SOLAR_READ_FACE_GRID=1 SOLAR_NEAR_SHADE_FINE=1`, distant terrain present.
  All three pass `tools/check_region.py`. Against the published v95:

  | | Island Bay | Hillcrest | Somerfield |
  | --- | --- | --- | --- |
  | Panels | 96,251 → 95,517 | 138,803 → 138,218 | 121,954 → 118,706 |
  | Roofs with 6+ panels that lost all | 0 | 0 | 3 |
  | Roofs down over 30% | 13 | 5 | 121 |
  | Tall surroundings, dropped roofs vs unchanged (median) | 25% vs 3% | 25% vs 5% | 19% vs 4% |

  "Tall surroundings" is the share of 1 m surface cells in the 6 m ring
  outside the outline standing more than 2 m above the roof's median height.
  The roofs that lost panels sit beside trees and taller buildings; 8% of
  them (about 10 in Somerfield, 1 in Island Bay) have none, and whether
  those are the roof's own higher parts or a fault is not yet separated.
  31 Trent Street (#5129652) fills west (shade 0.984), east (0.997), then
  the lean-to (0.906); published it filled the lean-to second at 0.961.
  Sheets: `data/review/fine_shade_3dec/`. The rebuilds are in
  `gs://solar-potential-map-data/split_nz5/` (Island Bay also kept on the VM
  as `fine_shade_nz5`); the VM's regions are back at `pub_v95_3suburbs`.
  Still unreviewed, so the switch stays off by default. Three launches of
  five were taken back by Google. Two tool faults found and fixed: `collect`
  took a region's build log from the wrong clone (a stale open-horizon
  warning failed Island Bay's check), and `keep_regions.sh save` kept only
  the first of several regions given as separate words.
- **Long-term sunlight cells for the new cities (3 Dec 2026).** 76 ERA5
  cells packed (22 before). Five are still owed (the archive answered 429):
  rerun `tools/fetch_era5_cells.py --region <r>`. Station maps for dark days
  exist for the Wakatipu only; each city needs a NIWA daily radiation file.

- **The finer shade buried panels where the plane was not the surface;
  corrected, rebuild relaunched (3 Dec 2026).** First rebuild of Island Bay
  and Somerfield with `SOLAR_NEAR_SHADE_FINE=1` and distant terrain (tag
  `nz4`): 31 Trent Street filled west face, east face, then the lean-to.
  But Somerfield went from 121,954 to 116,030 panels, 45 roofs with six or
  more lost every panel and 165 lost over 30%; Island Bay 96,251 to 95,073,
  8 and 23. On six Somerfield roofs that lost all, the 1 m surface at the
  panels sat 1.7 to 10 m above the stored face plane (a nominal plane on a
  face with too few returns, or canopy over the roof), so an observer on
  the plane had every cell around it above it: near-field factor 0.71-0.98
  by the default scan, 0.00-0.32 by the finer one. The finer scan now
  applies only where the surface at the point is within 1 m of the plane
  (`src/building_shading.py` `_plane_is_the_surface`); those six keep
  0.50-0.98 and 31 Trent Street keeps its finer shade. The `nz4` builds are
  discarded, the published state is back on the VM
  (`~/kept_regions/pub_v95_3suburbs`), and all three suburbs are rebuilding
  as `nz5`. **Open:** a face whose plane lies metres from the surface is a
  fault of its own (which faces carry a nominal plane, and why they take
  panels); and a roof under canopy keeps the default scan, which reads the
  canopy as the observer's height.
  - *Why the address step fails on clones:* "LINZ_API_KEY not set and not
    readable from Secret Manager" (the clone's own build log, now
    uploaded). Clones are created with storage and compute scopes only.
    `tools/split_reader.sh collect` now adds addresses on the build VM and
    brings each region's build log from its clone.
  - Clones lost to preemption this run: 3 of 6 launches (zone -b twice,
    zone -c once). With the readings restored from the bucket each loss
    cost a build, not the three-hour read.

- **Open faults worked through; every roof scored against the survey
  (3 Dec 2026).**
  - *Roof fit.* `tools/roof_fit.py` applies the 3D view's test (70% of the
    1 m surface samples under a face within 0.3 m of its plane, photo lean
    taken off) to every roof of a region and flags one with over a fifth of
    its area failing or uncovered. Flagged: Island Bay 469 of 3,042 (15%),
    Hillcrest 1,209 of 3,551 (34%), Somerfield 881 of 3,877 (23%), pilot
    304 of 981 (31%), town_west_fernhill 334 of 1,183 (28%), frankton_flats
    150 of 751 (20%), wanaka_town 1,038 of 7,560 (14%), arrowtown_east 218
    of 342 (64%: a region the reader could not read). The measure is
    unverified: 30 homes (five flagged and five not, at random, from each
    new suburb) are on a blind one-drawing page for the owner, the flags
    recorded first in `data/blind_check/roof_fit_3dec_calls.json`.
    **Next, if the verdicts agree:** a second reading for flagged roofs,
    and flagged roofs first when marking each new city.
  - *Page (main):* a home away from a metered town takes its regional
    council's yearly use (`bill_tool.js` `btCouncilAt`, nearest of the
    council's main towns; an approximation at council borders); the money
    cache's signature includes the curve set and the band under the map's
    centre is loaded as the map moves; the sunlight-file cache is bounded;
    a missing sunlight file says so; `index.html` no longer says Queenstown.
  - *Not reproduced:* the black 3D map after a jump between cities. Seen
    twice while driving the page by script on 3 Dec; jumps between cities
    and within Queenstown rendered in a clean test.
  - *Stages that go on after an error* (`register_imagery`, `demolished`)
    now leave `data/regions/<r>/stage_warnings.json`, and
    `tools/check_region.py` fails the region on it.
  - *Weather cells:* `tools/pack_era5_daily.py` merges into the index and
    keeps the station maps; cells around the three new regions are being
    fetched with `tools/fetch_era5_cells.py`. A new cell has no station
    map, so it is raw ERA5 until `tools/station_qmap.py` is run with a
    pyranometer near it.
  - *One horizon for a region, measured:* direct sun lost to the centre's
    horizon beyond the roof's own, 250 roofs each: Island Bay 0.20 points
    (max 0.40), Hillcrest and Somerfield 0, town_west_fernhill 1.20 (max
    2.97, 18% of roofs over 2). Not changed.
  - *Rebuild of the three suburbs* with distant terrain and
    `SOLAR_NEAR_SHADE_FINE=1` (tag `nz4`): the clones restored the readings
    from the bucket and skipped the read, as designed; two of three were
    preempted within an hour and relaunched in other zones.
  - *Somerfield's survey merge* (71 buildings): 39 gained panels, 27 lost,
    9 of 4,227 others moved; 58 of the 71 could be read from the older
    returns, so most are not new buildings. Kept as
    `~/kept_regions/somerfield_merged_v1`, not published.

- **Audit for faults that pass in silence on a new region (3 Dec 2026).**
  Four read-only audits (inputs, sun and shade model, build-to-publish,
  page) after the first three cities outside Queenstown. An audit's claim
  is a reading of the code; the ones marked *measured* were checked.
  `tools/check_region.py` is the acceptance check a region now passes
  before it is combined or published; on the build VM it failed Island Bay
  and Somerfield (no distant terrain) and passed Hillcrest.

  **Fixed in this change set**
  - A region whose stage failed was still emitted, and the next combine
    published it (`src/run_district_build.sh`).
  - The deploy gate says almost nothing about a region that is not yet
    live: `tools/check_region.py` (pins, point cloud, photos, surface,
    distant terrain, roofs read, photo lean, estimates, emitted files and
    addresses, build log, price region, published 3D tiles).
  - Clone job: went on with the image's code when the checkout failed;
    packed every file under `data/` (its own combined map, a failed earlier
    region's files); restored faces were left out of the tar; the read was
    lost with a preempted clone (`tools/split_reader.sh`).
  - Pins lived only on the build VM's disk: now `pins/<flat id>.json`,
    tracked (`src/surveys.py`), written by `tools/plan_sources.py --write`.
  - The wide DEM's coverage check (bounds, not heights); a refetch for new
    regions alone would have removed the old regions' terrain.
  - A sharded address index left the build before's flat file to be
    published (`src/combine_regions.py`).
  - 3D terrain tiles for new regions (v95); the panel editor dropping
    panels; the reader's summary not adding up; `collect` unpacking twice.

  **Measured, not yet fixed: before more regions**
  - *Near-field shade under-counted beside a higher roof.* 0.961 kept
    against 0.910 on 31 Trent Street's lean-to. `SOLAR_NEAR_SHADE_FINE=1`;
    the three suburbs are rebuilding with it for the owner's review.
  - *No distant terrain in Island Bay and Somerfield (v92 to v95).* At
    Island Bay's centre the terrain stands up to 11.6 degrees (mean 5.3) and
    removes about 3% of the direct sun that those versions counted. Fetched
    on the VM; in the same rebuild.
  - *About one roof in five is drawn from faces that disagree with the
    survey.* The 3D view's own fit test (70% of samples within 0.3 m) sends
    more than a fifth of a roof to the raw surface on 19% of Island Bay
    buildings, 25% in Hillcrest, 9% in Somerfield and 31% in a Fernhill and
    Frankton sample: the jagged 3D roofs are the bad roof lines made
    visible. **Next:** compute the same fit at build time for every roof,
    send a blind set of flagged and unflagged roofs, give flagged roofs a
    second reading, and train the reader on roofs from each new city.
  - *One horizon for a whole region.* Each roof's direct sun is capped by
    the horizon at the region's centre (`src/solar_model.py`
    `_pilot_horizon_profile`, baked into the yield table). Measured loss
    against the roof's own horizon: Island Bay 0.2 points (max 0.4),
    Hillcrest and Somerfield none, Fernhill 1.2 (max 3.0; 18% of roofs lose
    over 2). Small; a table with no terrain cut plus the per-building
    horizon would remove it, and changes every region.
  - *No weather cell for Wellington or Christchurch* (`climate/era5/`):
    the sun there is the nearest station's, unscaled; the page has no
    long-term record and its year view falls back to an average year.
    `tools/fetch_era5_cells.py` is not tracked, and
    `tools/pack_era5_daily.py` rewrites the index from one folder alone.
  - *The page's 3D goes black after a jump between cities* (seen 3 Dec).
  - *Household use for Auckland and Christchurch* takes the national
    profile (`bill_tool.js` `btEmiRegion` knows Queenstown and Wellington
    only): Canterbury about 12% low.
  - *Money totals when zoomed out* use whichever seasonal curve was loaded
    last (`rooftop-solar.html` `econShape`; the cache key has no curve in
    it), and `SUN_DOCS` is unbounded: every region's sun file is fetched
    for a national total.
  - *Scripts load with no version* (`site-config.js` included): a browser
    holding an old `site-config.js` asks for a version folder that has
    been pruned. Pages caches for ten minutes, which limits it.
  - *The address step failed on every clone.* Likeliest cause, unverified:
    no key reachable (clones lack the scope for Secret Manager). The next
    clones upload their build logs.
  - *`register_imagery` and `demolished` catch every error, exit 0 and are
    marked done*; the paid demolition referee never runs on a clone, so
    buildings gone since the survey stay on the map in new cities.
  - *Building types outside Queenstown come from roof size alone*
    (`tools/fetch_zoning.py` knows one council; `tools/fetch_osm_uses.py`
    is untracked and does not import).

  **Read in the code, not measured: later**
  - Saved rasters are reused by file name whatever survey or pin they came
    from (`src/fetch_regions.py`); the shared `data/pointcloud` folder is
    read whole (`check_region` fails a region whose tiles have a twin of
    another year); the S3 tile index is cached for ever.
  - Point-cloud fetch failures only warn; photos for a whole region are
    dropped when one footprint is off the survey's edge; preflight's
    surface coverage is by bounds.
  - Address and outline WFS stop at 10,000 features without saying.
  - Grid north is treated as true north (about 3 degrees at Queenstown,
    1 at Auckland); one loss figure calibrated at Queenstown; the heat
    map's colour scale tops out at 1,650 kWh/m2, below a good Auckland
    roof; sunny-side thresholds tuned at latitude 45 south.
  - Seasonal curves are averaged by whole degree of latitude across the
    map: a new region in a band moves the curve of the regions already in
    it, and the gate does not see it.
  - Resume markers and build keys do not record the reader-recipe
    switches: a plain incremental build on the VM would re-lay the
    clone-built regions under the default recipe.
  - A stray file (`.DS_Store`) in `data/out/<council>/` hides the council's
    localities from the combine (`src/region_ids.py`).
  - Page title "Queenstown Rooftop Solar Potential" (`index.html`); a
    missing sun file shows "still loading" for ever; no GW unit.

- **31 Trent Street, Island Bay (#5129652), and what it showed about the
  new cities (3 Dec 2026).** Reported: no 3D, panels on the lower south
  roof before the main roof's east face, panels disappearing in the editor.
  - *3D:* a publish copies the terrain tiles of the version before
    (`tools/publish_served.py`), and none were ever built for the new
    regions. Built on the VM for the three (`tools/build_terrain_tiles.py`,
    with and without `--ground`, 1,162 tiles each) and added to **v95**
    (same buildings and panels as v94); checked live. The Mac's
    `data/terrain` is stale (5,020 tiles against 13,439 published), so
    `--fresh-terrain` from this Mac would have removed tiles. **Open:** build
    terrain tiles in the new-region path, and no overview tiles below z15
    exist for Wellington and Christchurch (the wide DEM has none there).
  - *Editor:* entering edit mode kept only the panels on show and dropped
    the rest the build placed; they are now parked within the slider's
    reach (`panel_editor.js`, on main). `panel_editor.js` is loaded with no
    version in its URL, so a browser can hold the old one. **Open.**
  - *Fill order, and the shade behind it:* the lean-to is read as a 3 degree
    face at 6.8 m, under the main roof's gable (9.0 m) to its north. The
    build kept 0.961 of its sun; read from the face's own plane in 0.5 m
    steps it keeps 0.910, and the two panels beside the wall 0.711 and
    0.791 against 0.894 and 0.897. Three causes in
    `src/building_shading.py`: a 2 m first sample, the observer on the 1 m
    surface cell, and everything within 1 m of the face up to 2.5 m above
    the observer masked as the face's own roof. `SOLAR_NEAR_SHADE_FINE=1`
    (off) fixes all three; at 0.910 the east face out-yields the lean-to.
    `SOLAR_ARRAY_SUN_BAND` (off) fills the larger of equally sunny arrays
    first. **Open:** rebuild one region both ways, count and render the
    roofs that move, then the owner's review; it changes every building's
    shade.
  - *No distant-terrain horizon in Island Bay and Somerfield (v92 to v95).*
    The wide DEM is a VRT over tiles near each region; its bounds, one
    rectangle round Queenstown and Auckland, contain Wellington and
    Christchurch, so the coverage check passed with no tile there and the
    build went on with an open horizon. The check now needs a height at
    each region (`src/fetch_dem_wide.py` `mosaic_has_terrain`), and a
    refetch covers every region on disk. **Open:** refetch on the VM and
    rebuild both regions; Hillcrest not yet checked.

- **v94 live: Island Bay with the two-survey merge (3 Dec 2026).** The 39
  buildings that changed between the 2019-2020 and 2025 surveys take the
  2025 surface (`src/merge_surfaces.py`); the owner approved the before and
  after sheet (`data/review/v92/island_merge2.jpg`). Gate against v93: 16
  roofs listed (1 zeroed and withheld, #5122295, 7 panels to none; 15 of 18
  with less roof-face area), every one among the 39; published by hand past
  the gate on that review. Every other building is unchanged. Checked live:
  17 Valley Street (#5119620), no layout in v93, opens with one. The build
  VM's Island Bay inputs carry the merge, so a rebuild gives the same.
  - *The first gate run compared nothing:* the pull from the VM dropped
    partway ("could not pull building_detail") and the script stopped; run
    again, it passed through. **Open:** `tools/deploy_from_vm.sh` pushes
    `origin main` from whatever branch is checked out, so from a branch the
    site switch is still made by hand in a checkout of main.
  - **Open:** Somerfield has 71 buildings under the same rule, not merged.

- **v93 live: Somerfield joins (3 Dec 2026).** 38 regions, 44,716
  buildings. Gate against v92: the 40,318 existing buildings identical
  (1,664,573 panels both, nothing flagged). Somerfield: 4,398 buildings,
  4,295 with a layout, 3,831 read (45 too few returns, 1 error), 8,942
  addresses; on its third clone (read 3 h 15 min, build 1 h 50 min).
  Fifteen random homes in `data/review/v92/somerfield.jpg`. Checked live:
  the search finds a Somerfield address and its building opens with Orion's
  prices (Central Canterbury, 30).
  - *The address step failed on this clone too* (three of three); run again
    on the VM. The clone predates the log upload, so the cause is still
    unknown. **Open:** read the next clone's uploaded build log.
  - *One roof (1989849) was not read:* a display tile of the photo could not
    be opened (`display_tiles/20_1027081_665543.webp`). **Open:** find how a
    corrupt tile is written and have the reader skip to the mosaic.
  - *Thin vertical lines in three render tiles* of Somerfield: a seam in the
    photo mosaic stitched from S3 footprints
    (`src/fetch_regions.py` `fetch_s3_footprints`). **Open:** not traced.
  - *Survey merge, second rule, built on Island Bay:* 39 buildings, 30
    gained panels and 6 lost (287 to 1,019), 4 of 3,484 other buildings
    moved. Sheet of all 39 in `data/review/v92/island_merge2.jpg`, sent to
    the owner; kept on the VM as `~/kept_regions/island_merged_v2`, not
    published. Roofs fitted from the 1 m surface carry fewer lines than
    read ones. `src/merge_surfaces.py --undo` puts a region's inputs back.
  - `tools/split_reader.sh collect` unpacks each region once: a second
    collect would have overwritten Island Bay and Hillcrest as repaired on
    the VM.

- **v92 live: Island Bay and Hillcrest on the Queenstown map (2 Dec 2026).**
  37 regions, 40,318 buildings. Gate against v91: Queenstown identical
  (1,430,253 panels both, nothing flagged), after the basin regions were
  rebuilt without `SOLAR_READ_FACE_GRID`. Island Bay: 3,607 buildings, 3,506
  with a layout, 2,993 read by the reader (49 too few returns). Hillcrest:
  3,873, 3,687, 3,503 (48). Both were built with `SOLAR_READ_FACE_GRID=1`,
  on the owner's request for every upgrade; that switch is still unreviewed
  on Queenstown (basin test: 10 big drops, 41 of 74 reported roofs changed,
  sheets in `data/review/basin_grid/`). Fifteen random homes of each suburb
  are rendered in `data/review/v92/`; nothing in either city is measured
  against markup, because none exists there. Per clone: read 2 h 35 min
  (Island Bay) and 3 h (Hillcrest), build 1.5 h, against Queenstown's two
  regions an hour. Checked live: both suburbs draw, the search finds the
  area and its addresses, a building opens with its network's prices.
  Site settings: `towns` and `priceRegionByArea` keyed by locality id
  (Hillcrest as Waitemata, inferred).
  - *Address search was empty* for both: the address step failed on the
    clones (non-fatal, and the clone's build log is not uploaded, so the
    cause is unknown). Re-run on the VM (`run_stage.py add_addresses`, then
    `emit_region`): 36,673 to 50,758 addresses. **Open:** upload each
    clone's build logs with its tar, and have `reader_build.sh` report a
    failed non-fatal step.
  - *Somerfield* lost two clones to preemption (20 minutes in, then about
    five hours in, mid-build) and is on its third. **Open:** a clone should
    upload the reader's faces when the read ends, so a preempted build
    costs the build and not the read.
  - *`?b=<id>` alone does not fly to a building outside Queenstown*; with
    `lat`/`lng` it opens. **Open.**
  - *The merge of two surveys, first rule, made Island Bay worse on roofs
    that had not changed.* Rebuilt with the 131 buildings of the 30% rule:
    68 lost panels, 49 gained. New buildings gained a layout (0 to 37-68
    panels on several); roofs with a tree grown over them or a rough newer
    surface swapped a good fit from the returns for the 1 m surface. The
    rule is now 60% of pixels, a newer surface within 0.8 m of one plane,
    and 40 m2 (`src/merge_surfaces.py`, measurement in its header): 39
    buildings in Island Bay, 71 in Somerfield. Island Bay is rebuilding
    with it; the first merged build is kept on the VM as
    `~/kept_regions/island_merged_v1`, the published one as `island_v92`.
    Not published: the 39 are to be rendered before and after first.
  - *`tools/keep_regions.sh save` refused on an idle VM*: its busy check
    matched the ssh command that called it. Anchored to the build scripts,
    as is `split_reader.sh collect`.

- **Three cities on clones, and what the first run taught (2 Dec 2026).**
  Island Bay (Wellington, 3,607 buildings), Hillcrest (Auckland, 3,873) and
  Somerfield (Christchurch, 4,398) were fetched from LINZ's open S3 stores
  and launched on three spot clones, reader-led recipe plus
  `SOLAR_READ_FACE_GRID=1`; results and the published version are recorded
  in the entry above this one when the run ends. The runbook is
  `docs/data-maintainers/howto-new-city.md`. Faults found and what changed:
  - *The LINZ key cannot create exports*, so the raster fetch stopped at the
    first surface. Sources are now pinned per region
    (`data/regions/<r>/survey_pins.json`, `src/surveys.py`), with `dsm_s3`
    and `imagery_s3` read from the open stores with no key.
  - *The newest survey is not always the one to build from.* Wellington 2025
    and Christchurch 2024-2025 have no public point cloud, and the reader
    reads nothing without returns: both build from the survey before
    (2019-2020, 2020-2021). For Island Bay the automatic photo choice was
    the 0.2 m rural survey over the 0.075 m urban one. Both are pinned by
    hand. `tools/plan_sources.py <region> --write` now chooses them
    from the sources' own metadata (point-cloud store and the year in its
    file names, S3 collections, urban photos, a newer surface) and gives the
    same pins as the hand-written ones for all three regions. **Open:** run
    it inside the fetch for a region with no pins; and rank photo
    surveys by resolution before recency in `src/surveys.py`
    `_select_imagery` (not changed here: it would move Queenstown's choice).
  - *Buildings that changed between two surveys.* `src/merge_surfaces.py`
    gives a changed building the newer 1 m surface and withholds the older
    returns over it. Dry run: 131 of 3,306 in Island Bay (4.0%), 324 of
    4,213 in Somerfield (7.7%). **Open:** apply it, rebuild both regions,
    and check the thresholds on renders of changed buildings.
  - *Locality ids hold slashes.* `tools/reader_build.sh` wrote its build log
    and done-marker, and the clone's upload its tar, to paths holding the
    id; the folders did not exist, so the build would not have run and the
    upload would have failed, after which a clone deletes itself. Caught
    while the clones were reading (folders made by hand on the three);
    the scripts now use the flat id (`tests/test_split_scripts.py`).
  - *Spot capacity.* Zone -a had no c2d-standard-16; one clone was taken
    back 20 minutes in. `tools/vm_start.sh --clone` now moves to the next
    machine type and zone on a stockout only, `split_reader.sh` records each
    launch in the bucket and `status` lists launched regions with no upload,
    and clone names carry the time so a relaunch under one tag does not
    collide. `SPLIT_COMMIT` builds a pushed commit other than HEAD.
  - *A test build overwrote live regions.* The basin test of
    `SOLAR_READ_FACE_GRID` kept only layouts, so restoring the 11 regions
    for a release meant rebuilding them. `tools/keep_regions.sh` saves and
    restores a region's built state.
  - *`tools/sync_vm.sh` with no `--ref` checks out main*, which moved the VM
    off the branch between two builds; documented in AGENTS.md.
  - **Open, for scale:** one region is one machine, so a locality larger
    than a clone builds in 12 hours cannot be split yet (grid selections
    exist for the web panel but are not combined into the served set);
    every clone also runs a full 35-region combine it throws away; and the
    clone image is the whole 600 GB build disk, where a region needs only
    its own inputs and the model.

- **Queenstown basin rebuilding with `SOLAR_READ_FACE_GRID=1` (2 Dec, VM
  `~/basin_build.out`).** 11 regions (`pilot town_west_fernhill
  town_gorge_north town_south_lake frankton_arm frankton_arm_lake
  frankton_flats frankton_quail_rise frankton_east_lake kelvin_heights
  kelvin_south`), the reader-led recipe of v91 plus the switch and the weld
  fix (ac98d032), built from the faces read on 1 Dec (no re-read), at
  bd47a451. v91's layouts of those regions are in `~/v91_layouts/` on the
  VM. Next: the deploy gate against v91, before/after sheets of every case
  roof, then the owner's blind page. Not published.

- **Fewer panels under the reader: the loss is inside the panel fitter, and
  a third of it is the shared panel grid (2 Dec). `SOLAR_READ_FACE_GRID`
  added, off.** The 48 homes of the entry below, built both ways and
  compared face by face (faces matched at 60% overlap both ways): 132 faces
  match and hold 1,780 panels before against 1,457 with the reader leading;
  74 old and 72 new faces match nothing and hold 630 against 390. So over
  half the loss is on faces that are the same face.
  - Counting panels after each step of the layout on four homes: the fitter
    itself returns fewer; the array rules after it take the same few either
    way. Inside the fitter the cause differs by roof: an 18 m2 edge keep-out
    that is drawn nowhere (#4727097, a 70 m2 face: 12 panels, 27 without
    it), the building's shared grid (#4747444, 56 m2 face: 12, 25 without),
    neighbouring faces and obstructions (#4719643, 75 m2 face: 15, about 20
    without either).
  - Levers on the 48, reader leading (1,847): shared grid off
    (`SOLAR_FRAME=0`) 2,039; edge keep-outs off (`SOLAR_EDGE_DROPS=0`)
    1,917; both 2,094. Built without the reader (2,410) both off gives
    2,450: the shared grid costs the reader's faces 192 panels and the
    faces from the returns almost none.
  - `SOLAR_READ_FACE_GRID=1` gives a face read from the photo a grid along
    its own edges and leaves other faces on the shared grid: 2,045 panels;
    37 homes more, 5 fewer (by 1 to 3), 6 the same. Without the reader it
    moves 2,410 to 2,437. Drawing of three homes three ways:
    `data/review/v91/read_face_grid.jpg`. Not judged by the owner, no
    markup on these homes: unverified, off.
  - Still open: the edge keep-out that is not drawn, about 300 panels on
    faces the two builds cut differently, and on #4746076 the reader's
    ridge runs at a slant across the two long faces (a line fault, not a
    panel one).
  - A first run of the face comparison showed the two builds 5 to 28 m
    apart: the script converted each build to metres at its own latitude.
    One latitude for both removed it.

- **v91 is live (2 Dec): the reader-led district rebuild, published past a
  failed gate at the owner's request for a live comparison with v90.**
  `tools/deploy_from_vm.sh --push-reviewed`; the script commits on the
  current branch and pushes local `main`, so from a work branch the
  `site-config.js` commit was cherry-picked onto `origin/main` by hand
  (31af7132). Live site checked: data version 91, layout tiles drawn, the
  only 404 is `addresses/index.json`, missing in v90 too (the page falls
  back to `addresses.json`). v88 pruned; v89 and v90 kept for rollback.
  **Fixed since:** the 5 `failed` houses all raised TopologyException in
  `face_weld.weld_polygons`; `weld_faces` now retries on a 1 mm grid and
  otherwise keeps the faces as read (ac98d032, in the next build).
  **Big drops by cause** (424 roofs, layouts before and after): 260 keep
  their faces and hold fewer panels, 96 have faces left empty, 68 lost face
  area. Renders: `data/review/v91/cause_{fewer,bare,lost}.jpg`. On two
  Millbrook houses the one switch that moves the count is
  `SOLAR_STUDENT_LEADS` (4736155: 43 panels and 0 obstructions without it,
  22 and 3 with it, faces within 3 m2 and 2 degrees of each other): read
  faces skip the seam stages (`SOLAR_KEEP_READINGS`), and
  `build_layout_geojson.py` records that a seam off the plane crossing makes
  obstruction detection mark the neighbour's slope. A wrong slide of the
  reading is ruled out in arrowtown_millbrook (stored position best on 951
  of 1,045 roofs with a slide of 0.3 m or more) and open in pilot and
  frankton_flats (half the slide matches the point faces best).
  **48 fewer-panel houses built four ways** (millbrook, pilot,
  frankton_flats, speargrass_hayes; `_build_one_inner` per switch set):
  old order 2,410 panels and 158 obstructions; reader leading 1,847 and
  182; reader leading with `SOLAR_KEEP_READINGS=0` 2,005 and 187; reader
  leading with `SOLAR_OBS_PLANE_CHECK=0` 1,799 and 197. The seam stages
  recover 158 of the 563 panels. Areas, old against reader: faces 9,268
  against 9,181 m2, faces holding panels 8,511 against 8,140 m2,
  obstructions 215 against 464 m2, panels 5,052 against 3,905 m2. So the
  roof is not smaller; obstruction area more than doubles, and that plus
  the seams does not account for the whole loss. Next: render the
  obstructions of both builds on these 48, and compare panel grid direction
  per face.

- **Reader-led district rebuild finished; the deploy gate failed (2 Dec).** 35 of 35 regions built, 0 failed stages (30 Nov 11:34
  to 1 Dec 14:59 UTC, one 16-core VM). Gate against live v90: 32,838
  buildings, none vanished; 32 zeroed, 454 big drops, 40 of 74 case roofs
  changed, 0 workings faults. From the summaries: 408 of 415 drops are in
  regions the reader read, 412 of them on roofs with more than 28 panels
  live, and 2,938 roofs gained over 30%. Renders
  (`data/review/v91/zeroed.jpg`, `drops.jpg`, 12 roofs each, from
  `tools/render_built.py --before ~/v89_layouts`): houses with no face at
  all where the old build had a full roof (5373715, 4742421, 5371987,
  4739546, 4726450: reason `failed`), and large commercial roofs with a
  whole section left without panels or without a face (4734728, 4729243,
  4743551, 4737355). Two zeroed roofs are right (926940268 is trees).
  Case sheets: `data/review/v91/sheets/` (snapshots `pre_reader`,
  `v91_reader` on the VM).
  **The reader read nothing where there are no point returns:** 0 roofs in
  cromwell_east, cromwell_west, bannockburn, glenorchy, glenorchy_north,
  kinloch, kingston and arrowtown_hills, 159 of 390 in arrowtown_east
  (`MIN_RETURNS_PER_M2` in `tools/line_reader_faces.py`). Those regions were
  rebuilt by the older method. A national run needs a reader path that does
  not need returns.
  Open: why a read house ends `failed`; whether the reader should lead on
  roofs over the home size, which the blind review (homes only) did not
  cover.

- **3D view: no-survey roofs drawn from the tiles' faces at a set pitch;
  photo on the roofs by default (1 Dec). On the branch, not on main.**
  Where a building is `pitch_guessed` (Cromwell, Bannockburn) the 3D view
  fitted each face to the stand-in hip surface and drew that surface where a
  face disagreed, so a roof looked surveyed (36 Antrim St, #1549074).
  `buildings3d.js` now gives each such face a 20 degree plane leaving the
  eave height at its own outer edge, checks nothing against the stand-in
  surface and welds every shared corner (`?SOLAR_3D_PHOTO_ROOF=0` draws the
  old way). The aerial photo is draped on 3D roofs unless switched off
  (`?SOLAR_3D_DRAPE=0`, the camera button). Checked in the preview against
  published v90 around 36 Antrim St: planes meet at ridges, no lumps. Not
  checked: a surveyed town side by side before and after (the surveyed path
  is unchanged in code), Bannockburn, large flat buildings. On #1549074 the
  six faces carry about 20 degrees and fit the stand-in surface at 0.83 to
  0.91, so whether Cromwell's faces come from the photo reading or from the
  stand-in surface is unconfirmed; if the latter, the photo reading is not
  reaching the build there, which is the larger fault.
  - Fast tests on the Mac: two failures, both present without this change
    (`test_mapped_job_handoff...`: no GDAL tools on the Mac;
    `test_pipeline_web_data.py` line 860, "move it aside" blocker).

  - **Live is v90**, published from main (be2ccd5b); the reader-led district
    rebuild will be v91. The "v89" side of the 1 Dec blind page was the build
    VM's layouts before the rebuild, not checked against v90.

- **Blind picks on Frankton Flats homes: the reader on every aspect; a
  split run over clones is written, not yet run (1 Dec).** 21 homes, v89
  against the reader build (`J_all.pt`), sides hidden
  (`data/blind_check/owner_ff_reader_1dec.json`):

  | aspect | reader | v89 | unsure / same | agent's call agreed |
  | --- | --- | --- | --- | --- |
  | outline | 15 | 4 | 2 | 14 of 20 |
  | lines | 11 | 8 | 2 | 12 of 20 |
  | obstructions | 10 | 6 | 5 | 12 of 18 |
  | panels | 12 | 5 | 4 | 13 of 19 |

  - **Outline is the clear gain; lines are close.** v89 kept the lines on
    4731387, 4730443, 5371700, 4730642, 4730995, 4730530, 4730596 and
    4730515. The two rendered again are plain two-face gables the reader
    bent: 4731387 has both eave corners cut off and a notch in one side
    (a tree overhangs the eave), 4730995 has the ridge a metre off the
    middle, leaving one face too narrow for its panels. Open: a plain
    rectangle with one straight ridge should not come out with more corners
    than its surveyed outline; measure how many read roofs gain corners.
  - **The agent's call matched on 60% of line picks**, no better than on the
    street of 24 Nov: the agent's eye is not a stand-in for the blind page.
  - 5372219: the reader's panels would win but for one part of the roof
    where the panels are laid at the wrong angle.
  - **Split run.** `tools/reader_build.sh "<regions>"` is the district
    script as a tracked tool (read, build, marker per region);
    `tools/split_reader.sh launch <tag> "<regions>" "<regions>" ...` starts
    one spot clone per list through `tools/vm_start.sh --clone`, each
    uploads a tar per finished region to
    `gs://solar-potential-map-data/split_<tag>/<clone>/` and deletes itself;
    `collect <tag>` unpacks them on the build VM. Checked only by a dry run
    (no machine started). Before a first real run: `tools/fleet.sh image`
    once the district run has ended (the image was deleted on 19 Nov), then
    one clone on one small region, compared file by file with the build
    VM's copy of that region. Unproven: that a clone's job finds the LINZ
    key (the 16 Nov clones did not; `tools/clone_startup.sh` now runs the
    job as j inside the checkout, where `.env` is), and that c2d spot has
    capacity in zone -a (`CLONE_MACHINE=n2-standard-16` ran on 16 Nov).
  - District run at 20:58 UTC 30 Nov: 14 of 35 regions built, none failed.

- **Frankton Flats built with the reader leading: clean; blind page out;
  district script ready (1 Dec).** `~/ff_reader.sh` on the VM: 750 of 841
  outlines read with `J_all.pt` (2 too few returns, no errors), the region
  built with no failed stage in 28 minutes. Rendered against v89's layouts
  (`tools/render_built.py --before ~/v89_layouts`) on 21 homes: the three
  fold-0 homes (4726034, 4730603, 5372219) and 18 drawn at random (seed 41)
  from the 132 zoned homes that were read, built and not held back. The
  readings sit on the roofs; the 0.4 m offset seen on 5372219 in the
  scratch render was the render, not the build. Blind page, one pick per
  aspect: https://claude.ai/artifact/D7wg2jDcPuoLnJv9Qm3hFb, key in
  `data/blind_check/ff_reader_1dec/answer_key.json` (the agent's calls:
  reader on 16, v89 on 5). No verdict yet. Main is merged into the branch
  (conflicts: this file and `src/line_graph.py`, where `fit_edges` and
  main's `fit_sides` were both kept). Fast tests on the Mac: one failure,
  `test_mapped_job_handoff_reaches_real_worker_under_its_reservation`,
  which needs the native GDAL tools this Mac lacks. `~/district_reader.sh`
  reads then builds each of the 35 non-Auckland regions in turn with
  `L_all.pt`, a marker per finished region in `~/dr_done` so a run cut by
  the 40-hour limit resumes; about 25 hours of reading and 16 of building.
  Started 13:26 UTC 30 Nov with `L_all.pt` (1,504 training roofs, best
  validation F1 0.947), log `~/district_reader.out`, a build log per region
  in `~/dr_build_<region>.out`, v89's layouts for all 35 regions in
  `~/v89_layouts`. The VM booted 11:34 UTC 30 Nov, so it stops itself at
  03:34 UTC 2 Dec; restart with `tools/vm_start.sh` and run the script
  again. Full tests on the VM after the merge: failures only in tests from
  main (`markdown_it` not installed; two raster tests whose GDAL calls
  fail there) and the goldens, recorded at v52 (0 of 28 match). Not
  checked: whether the same tests fail on main alone.
- **Run L on all five folds: lines on larger roofs up, nothing down; L is
  the reader for the next build (1 Dec).** All 167 unseen drawn roofs, each
  read by the fold that never saw it, round switches, paired against J:

  | class (roofs) | face IoU | line F |
  | --- | --- | --- |
  | all (167) | 0.741 to 0.746, +0.005 [-0.005, +0.015] | 0.799 to 0.819, +0.020 [-0.000, +0.044] |
  | home (71) | 0.796 to 0.801 | 0.923 to 0.918, -0.005 [-0.026, +0.012] |
  | centre home (42) | 0.744 to 0.753 | 0.764 to 0.789 |
  | larger (54) | 0.667 to 0.668, +0.002 [-0.016, +0.019] | 0.664 to 0.711, +0.048 [+0.006, +0.099] |

  Edge overlap on larger roofs 0.876 to 0.893. Faces on larger roofs do not
  move: US$96 of large-building readings bought line recall, not faces, and
  more of the same will not change that. `L_all.pt` (every drawn roof three
  times, the vision readings and the 288, J's schedule) is training on the
  Mac for the build. Trial under way on the VM (`~/ff_reader.sh`): Frankton
  Flats read with `J_all.pt`, round switches and
  `SOLAR_LINE_READER_SURVEY_EDGE=1`, then built with v89's switches plus the
  24 Nov reader-build ones (`SOLAR_READ_MAIN_PLANE=1 SOLAR_KEEP_READ_FACES=1
  SOLAR_STUDENT_LEADS=1 SOLAR_KEEP_UNREAD_FACE=1`); v89's layouts for the
  region are kept in `~/v89_layouts`, its readings in `~/student_faces_v89`.
  The branch is behind main by the front-end changes since v89; merge
  before any publish.
- **The reader through the build's own path, on the VM (30 Nov).**
  `SOLAR_LINE_READER=graph tools/line_reader_faces.py <region>` with reader
  J and the round switches writes readings in the form the build takes
  (`data/student_faces`). Frankton Flats, 16 cores: 841 buildings in 33.5
  minutes, 765 read, no errors: 2.4 s a building, 33 CPU-seconds. The 35
  non-Auckland regions on the VM hold 37,010 outlines: about 25 VM-hours
  for the district (about NZ$25). At that rate 3 million buildings is about
  27,000 CPU-hours (1,700 hours of this VM); the 16 forward passes a roof
  (8 turns, read twice) are the cost, so fewer turns or a GPU is the lever
  for a national build, not measured. Three unseen fold-0 homes (4726034,
  4730603, 5372219) read this way against the scored readings
  (`data/preview/roof100/build_path_3homes.jpg`): same faces, a less square
  edge, because the tool hands the reader the edge fitted to the returns
  where the scores came from the surveyed outline.
  `SOLAR_LINE_READER_SURVEY_EDGE=1` (off) hands it the surveyed outline;
  not yet run. Not checked: the readings placed by a build (the stored
  slide) on these three homes.
- **Run L: 288 large-building readings added to training, fold 0 scored;
  line recall up on the coarsest pictures, faces level, not a gain yet
  (30 Nov).** The 300 further readings cost US$56.55; 199 rated 0.5 or over
  became samples, 288 in all (US$96.46 spent on 476 buildings). The first
  run (89 samples, three times an epoch) was killed after 2 of 16 epochs
  with no error, most likely for memory: the sample builder ran beside it
  on the 19 GB Mac. Its score is void. Run L as scored: J's recipe on set 9
  plus the 288 once each (`data/line_set/typed_set9L`), 16 epochs, about
  400 s each, best validation F1 0.829. Read on the 35 unseen fold-0 drawn
  roofs with the round switches, paired against J (mean, 95% interval):

  | class (roofs) | face IoU | line F | lines found | lines real |
  | --- | --- | --- | --- | --- |
  | home (13) | 0.818 to 0.828, +0.010 [-0.014, +0.034] | 0.938 to 0.946 | 0.954 to 0.954 | 0.913 to 0.932 |
  | centre home (7) | 0.823 to 0.839, +0.016 [+0.001, +0.042] | 0.961 to 0.969 | 0.954 to 0.991 | 0.999 to 0.997 |
  | larger (15) | 0.756 to 0.742, -0.014 [-0.051, +0.022] | 0.742 to 0.777, +0.035 [-0.025, +0.118] | 0.726 to 0.757 | 0.728 to 0.700, 9 of 15 worse |

  Homes hold. On larger buildings the reader finds more of the drawn lines
  and adds more that are not drawn; face IoU is level. The 7 larger roofs
  pictured coarser than 0.15 m/px, which the samples were bought for: line
  F 0.696 to 0.798, face IoU 0.742 to 0.750 (5372239 at 0.46 m/px: line F
  0.42 to 0.92; 5372566: 0.58 to 0.81 with face IoU 0.80 to 0.90). The 8
  finer ones lose a little (face IoU 0.768 to 0.736). Fifteen roofs of one
  fold do not settle it: every interval on larger spans zero. Sheet:
  `data/preview/roof100/retrain_L_larger.jpg` (drawn, J, L). Owner verdict
  on the sheet: L about the same as J, slightly better on some; it agrees
  with the measure. Open: the
  paid readings draw more lines than the hand drawings on large roofs
  (parapets, plant, step lines), which would explain "lines real" falling;
  not measured. Next, all free: the other four folds (about 2 hours each,
  alone on the Mac) to put 54 larger roofs behind the comparison, and the
  count of extra lines by kind against the drawings.
- **Large-building readings: first batch in, retrain running, 300 more
  bought (30 Nov).** The 160 batch readings: 155 came back (US$29.67,
  US$0.19 a roof), 89 rated 0.5 or over became training samples
  (`data/line_set/large_set/vision`: median 0.141 m/px, 36 coarser than
  0.15, 9 beyond 0.25; 31 Frankton Quail Rise, 22 Frankton Flats, 17 pilot,
  14 Town Gorge North, 5 Town West Fernhill). Owner verdict on the check
  sheet: the paid reader is great on most large buildings. Run L, fold 0:
  reader J's recipe (ViT-B, batch 4, 16 epochs, hand roofs three times)
  on set 9 plus the 89, each seen three times an epoch
  (`data/line_set/typed_set9L`, 1,381 training roofs against 1,115), about
  430 s an epoch. Not scored yet. On the owner's word to do more, 300
  further large buildings are with the batch service (about US$57 at the
  measured rate): 76 Shotover Lake Hayes, 51 Frankton Quail Rise, 51
  Frankton Arm, 46 Arrowtown Millbrook, 45 Speargrass Hayes, 17 Frankton
  Flats, 11 Town West Fernhill, 3 Town Gorge North
  (`data/vision_work/large2_*`). Spent so far: US$39.91.
- **Paid readings of large buildings as training labels (30 Nov).** The
  owner approved about 300 readings (about US$53). Check first, on 21
  hand-drawn larger pilot roofs the paid reader was never shown the markup
  of (`data/vision_work/large_check`, sheet
  `data/preview/roof100/paid_reader_large_check.jpg`): face IoU 0.646 and
  line F 0.767 against reader J's 0.536 and 0.517 on the same roofs; the 10
  it rated 0.5 or over score 0.762 and 0.851. Good enough to teach from.
  Cost US$0.49 a roof at full price (4.7k tokens in, 11.2k out), three
  times a home, so the money buys 181 and not 300: 21 read at full price
  (US$10.24) and 160 sent as half-price batches, buildings wider than 35 m
  with no drawing, no reading and not held back: 50 pilot, 35 Frankton
  Flats, 35 Frankton Quail Rise, 20 Town Gorge North, 20 Town West Fernhill
  (`tools/experiments/large_crops.py` cuts the crops from the map's photo
  tiles, since only the pilot's mosaic is on the Mac).
  `tools/experiments/large_tiles.py` turns readings rated 0.5 or over into
  training samples under `data/line_set/large_set/vision`, never into
  `data/vision_faces`, which the build reads. Next: retrain fold 0 with
  them added and compare on the unseen larger roofs. The reader key in
  Secret Manager `Claude-API` of project solar-potential-map-512020 is
  rejected (401); the working key is in the secret of the same name in
  downloads-417521.
- **Fixed-scale pictures for large roofs: small gain; the gap is training
  roofs (30 Nov).** `tools/experiments/fixed_scale_maps.py` cuts a large
  roof's ground square again from the source photo and LiDAR at 0.08 m/px
  (up to 3 times the 384 px picture; rebuilt at its own scale it matches
  the stored picture exactly), runs the reader on the whole of it and
  shrinks the maps back. Reader J, each roof read by the fold that never
  saw it, the 25 pilot-region roofs coarser than 0.10 m/px (the source
  tiles of the other regions are not on the Mac), round switches on: face
  IoU 0.551 to 0.541 (-0.009 [-0.048, +0.034], 10 better, 9 worse), line F
  0.531 to 0.587 (+0.055 [-0.023, +0.155], 13 better, 7 worse), edge 0.854
  to 0.836. The 16 beyond 0.15 m/px: line F +0.057 [+0.004, +0.110], 11
  better, 2 worse; face IoU +0.003. A small gain on lines at about 20 s a
  roof on a laptop; stays an experiment. The scale is not the main cause.
  The training roofs are: of the 716 paid readings and 1,000 reader-labelled
  roofs the reader trains on, 72 are pictured coarser than 0.10 m/px, 2
  coarser than 0.15 and none beyond 0.25; of the 168 hand-drawn roofs 57,
  25 and 7 are. The reader has seen almost no large building except the
  hand-drawn ones of its own training folds. Next: labels for large
  buildings (paid readings at about US$0.175 a roof, or more hand markup),
  then a retrain; the paid reading costs money and is the owner's call.
- **Larger buildings are read coarser, and windows do not fix it (30 Nov).**
  Owner verdict on the larger-building and town-centre sheets: most are
  okay but not great. Main faces of 20 m2 or more, by area: homes 73%
  right, 18% split; town-centre homes 59%, 23%; larger 41%, 51% split, and
  30% of the reader's line length on larger roofs lies on no drawn line.
  Every roof is framed whole in 384 px, so homes are read at a median
  0.075 m/px, larger buildings at 0.143 and a quarter beyond 0.3. Larger
  roofs at 0.10 to 0.15 m/px (22): face IoU 0.75, line F 0.76; beyond 0.15
  (25): 0.60 and 0.56. Building size and kind change with the scale, so
  this is a lead and not a cause shown. Tried on four larger roofs
  (`tools/experiments/windowed_maps.py`: the picture enlarged to 0.08 m/px,
  read in overlapping 384 px windows, maps blended and shrunk back). All
  maps from the windows: the roof map marks neighbours and lawn, since a
  window does not centre one building, and faces collapse (face IoU 0.19
  against 0.49). Line maps from the windows with the whole-picture roof and
  outline maps: lines are crisper by eye but weaker, fewer faces close,
  face IoU up on two roofs (0.19 to 0.43, 0.28 to 0.47) and down on two
  (0.68 to 0.51, 0.82 to 0.44), line F down on all four. Not usable as a
  reading-time change. Two limits of the test: the enlarged picture holds
  no more detail than the 384 px one (the source photo is 0.1 m/px), and
  the reader never trained on part of a building. The real test is tiles
  cut at a fixed scale from the source photo with the reader trained on
  them, which needs the tile build (not on the Mac).
- **Owner verdict on the nine homes marked wrong (30 Nov).** Nine of the
  41 homes with a main face (20 m2 or more) under 0.8 IoU, spread from most
  to least wrong area, shown as drawing against reading. Verdict: the
  reading is very good on almost all of them; one is bad, on a blurry
  photo. The nine score 0.33 to 0.85 face IoU and their smallest main-face
  IoU is 0.31 to 0.61, so no cut on either number separates the accepted
  from the rejected: the per-face 0.8 rule and the ledger's faces-right
  count understate the reader on homes and cannot be used to rank home
  work. If eight in nine of the 41 are acceptable, about 66 of 71 homes
  are (not a random sample, so a rough figure). Next: the same sheets for
  larger buildings (46 of 54 with a main face marked wrong) and town-centre
  homes (22 of 42), `data/preview/roof100/larger_main_faces_wrong.jpg` and
  `centre_main_faces_wrong.jpg`, sent for a verdict; a measure that agrees
  with the verdicts is needed before any further face work is scored.
- **Where the reader's faces are wrong, by size and class (30 Nov).** J on
  the 167 unseen roofs, round switches on, each drawn face against the read
  face that fits it best (right: IoU 0.8 or more):

  | Drawn face | Faces | Share of roof area | Right | Merged into a neighbour | Split or missing |
  | --- | --- | --- | --- | --- | --- |
  | under 5 m2 | 245 | 0.7% | 2% | 56% | 40% |
  | 5 to 20 m2 | 547 | 6.9% | 24% | 33% | 36% |
  | 20 to 50 m2 | 388 | 14.1% | 57% | 18% | 21% |
  | 50 m2 or more | 352 | 78.1% | 52% | 9% | 35% |

  Faces of 20 m2 or more, by class: homes 72% right (285 faces), town-centre
  homes 58% (111), larger buildings 39% (344). Small faces are 7.6% of the
  area and nearly all wrong; the larger buildings hold most of the lost
  area. 41 of 71 homes have a main face marked wrong. Nine of those, spread
  from worst to least (`data/preview/roof100/home_main_faces_wrong.jpg`):
  on six the reading is close to the drawing by eye and fails on a small
  offset, a dormer cut from the face or one extra short line; the real
  misses are a side in deep shadow read as one face (#4731569), a wing
  under a tree (#4747778) and a slope the drawing divides where the photo
  shows no line (#4747778, #4746110). The 0.8 rule per face may be stricter
  than the owner's eye on homes: his verdict on such a sheet is the check.

- **LiDAR planes laid on the photo as a 3D shape (30 Nov, measured, nothing in the build).**
  Asked whether a different representation gives a large gain: faces as
  planes with lines where planes meet is what `src/point_roof.py` already
  does, and it scores under the reader. One thing it lacks: its faces are
  in the LiDAR's true position and the markup is drawn on a photo in which
  a ridge is displaced by its height. `tools/experiments/planes_on_photo.py`
  gives each roof one slide and one lean (metres per metre of height), moves
  every corner by its own height, and fits the four numbers to the reader's
  line maps (or to the drawn lines, the upper bound). 67 unseen roofs of
  folds 0 and 1 with returns on the Mac, simple measures at 0.5 m:

  | 67 unseen roofs | Face IoU | Line F |
  | --- | --- | --- |
  | Reader J, the round's switches on | 0.756 | 0.868 |
  | Point planes as built | 0.630 | 0.671 |
  | Point planes, slide and lean fitted to the reader's maps | 0.697 | 0.772 |
  | Point planes, slide and lean fitted to the drawn lines | 0.731 | 0.823 |
  | Better of reader and fitted planes, per roof | 0.798 | 0.884 |
  | Better of reader and best-placed planes, per roof | 0.817 | 0.906 |

  - Placement is over half of the plane method's gap to the reader (faces
    0.630 to 0.697 of 0.756; best placement median 0.35 m slide, 0.11 m/m
    lean). The fit lands within 0.25 m of the best slide on 61% of roofs.
  - Even placed perfectly the planes only equal the reader on faces
    (-0.025 [-0.074, +0.026]) and trail on lines (-0.045 [-0.085, -0.002]).
    Fitted to the reader's maps they are behind on both (faces -0.059
    [-0.108, -0.013]). Not a replacement.
  - The two err on different roofs (best-placed planes better on 24,
    worse on 33), so a per-roof choice is worth +0.04 to +0.06 face IoU if something can
    make it. On 25 Nov no cheap signal did; with the planes placed, how
    well each reading's lines sit on the photo is a candidate not yet
    tried.
  - Neither gets the number of faces right on more than a third of roofs
    (planes 22 of 67, reader 21). The three homes first looked at
    (#4741639, #4733916, #4741798; `data/preview/roof100/three_planes.jpg`)
    favoured the planes, 0.83 against 0.72: the 67 do not bear that out.

- **The maps-to-faces step on perfect input: where the outline is lost (28 Nov).**
  Run on the public benchmark alone, no VM (`tools/roof_ledger.py ceiling
  <label>` feeds each roof's drawn targets in as the reading; round 0 and
  round 1 reproduce there exactly, 13 and 15 of 100). The benchmark's
  targets give a ceiling of 51 of 100 (outline 74, lines 70, faces 59)
  with straight lines on. The outline, stage by stage on the 100: the roof
  map's own contour is the drawn edge on 91 (of the other 9, one roof,
  4739261, has an empty roof target and 8 differ from the reference:
  4719759, 5372219, 5371107, 5371176, 5372585, 4735249, 4735316, 5372566);
  after `straighten` 84; after the faces step 73.
  - *The faces step moves the edge it was given* on 11 roofs;
    `SOLAR_ST_KEEP_EDGE=1` (already used in round 2) leaves 1 (4747530).
  - *`straighten` squares up edges that are not square.* It turns every
    edge within 15 degrees of the main direction onto it whatever its
    length, which moved 7 correct outlines by 1.1 to 4.8 m (5370347: a
    roof with sides at 68 and 62 degrees). New switch
    `SOLAR_LINE_OUTLINE_SNAP_MOVE=<px>` (off by default): an edge is turned
    only if that moves its ends by this much or less. 3, 4, 6 and 8 px give
    the same result: 87 of the 91 after `straighten`.
  - Both switches at the ceiling: right 51 -> 58, outline 74 -> 87 (lines
    70 -> 69, faces 59, invented lines on 2 -> 7 roofs).
  - **On real readings the snap rule changes nothing** (all 168 unseen
    roofs, J folds, plane check on, reader's own edge, off against 4 px):
    outline right 45 -> 45 (one gained, one lost), face IoU +0.001
    [-0.000, +0.001], line F +0.002; on the 100, right 15 -> 15. The
    reader's soft edge, not the straightening, is what loses the outline
    there, which is what round 2's slid surveyed outline addresses. So the
    rule is correct on a correct edge and stays a switch until it is tried
    with the slid outline (`ROOF100_EDGE=regions_fit`), which needs the
    surveyed outlines.
  - *Also seen:* `straighten` reads the main direction off one-degree bins
    at their centres, so a square edge is itself turned by up to half a
    degree (1.4 px on a 300 px edge). Not changed.
  - **Merged faces at the ceiling: two mechanisms, neither moves unseen
    roofs (29 Nov; corrected 30 Nov).** `ROOF100_CLOSED=1
    tools/roof_ledger.py ceiling` feeds in the edges of the reference faces
    (closed lines). With it and the two outline switches: 63 of 100, 88
    drawn faces merged into a neighbour. (1) *A line map that stops short
    of the roof edge*: the faces either side are one basin of the smoothed
    map through the gap, and no later step divides a basin (5372064: a
    gable's two 34 m2 sides came out as one face). `SOLAR_LINE_RIM=6`
    carries the map across the band: 63 -> 67, merged 88 -> 74 (4 px 65,
    8 px 63). (2) *A face under 150 px2 joins its neighbour whatever line
    is round it*: every dormer face. `SOLAR_LINE_SEED_ENCLOSED=0.5` keeps a
    small region whose every boundary carries a line: merged 74 -> 57,
    roofs right 67 -> 67. Both off by default.
    **On the J reader's maps of all 168 unseen roofs, plane check on:**
    carry to the edge, right on the 100 15 -> 14, face IoU -0.001
    [-0.003, +0.000], merged +22; enclosed rule 15 -> 15; both 15 -> 14;
    `SOLAR_LINE_COMPLETE=1` changes one face in 168 roofs. Missing lines
    stay on 50 of the 100 with every switch.
    **Correction: the training targets are NOT cleared near the roof edge.**
    The 29 Nov entry said `tools/line_targets.py` clears the line map within
    3 to 4 px of the edge and proposed retraining with lines run to the
    edge. Measured per line end that meets the edge (981 ends on 123 drawn
    roofs, benchmark tiles): the target's line starts within 1 px of the
    edge at the median and 3 px or more inside on 8% of ends. The gap in
    the closed-line ceiling maps is `closed_lines`' own 4 px erosion, so
    most of mechanism (1)'s gain there was that test's artefact; the 8% are
    lines the hand left short. That retrain is not worth running.
    **What is true on the reader's side (30 Nov, 981 line ends that meet
    the edge, 123 drawn roofs, J folds):** the reader's line map starts 3 px
    or more inside the edge on 392 ends (40%). Of those, 217 are lines it
    has (60% or more of the line read) that fade over the last stretch
    (median 7 px, 0.63 m; the map falls from 0.50 at 11 px in to 0.14 at
    the edge, while its edge map there is as strong as on ends that reach,
    0.73 against 0.70), 127 are lines missed whole (under 30% read), 48 in
    between.
    **The fade costs nothing.** The roof is cut on any crest of the line
    map, however weak, and two regions join on the AVERAGE of the map along
    their whole boundary, so a line that fades at the eave still divides.
    `SOLAR_LINE_COMPLETE=1` was meant for this and never fired on real
    readings (its "another line leaves this end" test was true of every
    soft line: a line carried on for 3 of 40 roofs); with the test fixed it
    fires on 9 of 40 and moves one face in 167 roofs. Left as a switch.
    **So on unseen roofs the losses are the lines missed whole and the
    roof edge**, not gaps, fades, dormer size or the straightening: every
    converter switch tried on 29 and 30 Nov leaves the 100 at 15. The next
    gain has to come from what the reader sees (a line it misses whole
    cannot be cut) and from the edge (the slid surveyed outline, round 2).
  - **12 of the 100 reference roofs hold a face marked as never able to
    take a panel** (4719759, 5372219, 4733721, 5371107, 4735623, 5371176,
    5372585, 4735249, 4735316, 5372566, 5370837, 4739261).
    `tools/line_targets.py` takes such a face out of the roof the reader is
    taught; the ledger scores it as roof and as a face to find. On 9 of
    the 12 the benchmark tile's roof target leaves the face out, so the
    drawn lines themselves fail the outline there (these are the whole of
    the "8 differ from the reference" and the empty target above); on 3
    (4733721, 4735623, 4719759) the tile's target still has it, so the
    tiles and the labels are of different dates. `ROOF100_USABLE_ONLY=1`
    scores without those faces: at the ceiling 6 of the 12 gain a part and
    3 lose one (the three stale tiles). Off by default: it changes the
    yardstick. To settle: which rule is meant (a canopy is not roof, or it
    is a face), then re-export the tiles from the current labels and
    re-pack the benchmark as a new version.
  - **Round 2 on the 99-roof rule: 18 of 99 right against 14, outline 47
    against 34 (29 Nov, on the Mac).** J reader's maps of unseen roofs,
    `SOLAR_LINE_STRAIGHT=1 SOLAR_LINE_PLANES=1 SOLAR_LINE_EDGE_FIT=1
    SOLAR_ST_KEEP_EDGE=1`:

    | edge (`ROOF100_EDGE`) | right | outline | lines | faces |
    | --- | --- | --- | --- | --- |
    | `regions_own`, the reader's own (round `r2_new_own`) | 14 | 34 | 41 | 24 |
    | `regions_fit`, the slid surveyed outline (round `r2_new`) | 18 | 47 | 41 | 25 |

    By class, right: homes 10 and 10, centre homes 4 and 5, larger 0 and 3
    (larger outline 0 -> 9). Outline gained 18, lost 5; newly right 5370347,
    4735130, 4735015, 5370340, 4749465; no longer right 4736600. Paired on
    all 167 unseen roofs with a drawing, own -> slid: face IoU +0.008
    [+0.003, +0.013] (better 37, worse 14, sign p 0.00), line F +0.009
    [-0.003, +0.024]; outline right 48 -> 77, roofs right 19 -> 24. The gain
    is on the larger roofs (face IoU +0.015 [+0.006, +0.028]) and centre
    homes (+0.010 [+0.001, +0.019]); homes +0.001 [-0.005, +0.007]. The slid
    outline merges more faces (+53) and shifts fewer (-68).
    **The surveyed outlines file holds 168 of 168.** This Mac's
    `data/regions` gave 159; the other 9 (4724923, 4732904, 4736995,
    4741892, 4743267, 4748924, 5374910, 5375171, 5375740) are Wanaka, Hawea
    and Kingston roofs, built only on the VM, whose
    `building_outlines.geojson` were copied from it and read with
    `roof_benchmark.py survey --also <dir>`. None of the 9 is in the 99.
    `roof_compare.py`'s `survey()` now reads the region files first and the
    file for any roof they lack (before, it read the file only when there
    were no region files, so those 9 kept the reader's edge). The file is
    ignored by Git. **Waiting on the owner:** `pack` and publish as a new
    version (bump `VERSION`; never over v1).
  - **The three ceiling switches on the slid outline: nothing outside
    noise (29 Nov).** All 167, paired against the slid outline alone:

    | switch | face IoU | line F | outline right | right on the 99 |
    | --- | --- | --- | --- | --- |
    | none | | | 77 | 18 |
    | `SOLAR_LINE_OUTLINE_SNAP_MOVE=4` | +0.000 [-0.001, +0.001] | +0.001 [-0.000, +0.004] | 78 | 19 |
    | `SOLAR_LINE_SEED_ENCLOSED=0.5` | +0.000 [-0.000, +0.000] | +0.001 [-0.000, +0.002] | 77 | 18 |
    | `SOLAR_LINE_RIM=6` | -0.001 [-0.003, +0.002] | -0.000 [-0.004, +0.004] | 76 | 19 |
    | all three | -0.001 [-0.003, +0.002] | +0.000 [-0.003, +0.004] | 77 | 20 |

    The 20 is two roofs (4729367 from the snap rule's lines, 4736600 from
    the rim's faces) and none lost; on every roof the three move 9 better
    and 8 worse on face IoU, and the rim makes larger roofs worse (face IoU
    -0.005 [-0.011, +0.001]; all three -0.005 [-0.011, -0.001]; merged +11
    and +9). Snap: outline gained 4735075, 4741892, 4747486, lost 4743267,
    4750934. Rim: lines gained 4740551, 4741798, lost 4719731, 4730603,
    4735263; outline lost 4718601. The enclosed rule changes no part on any
    roof. All three stay switches, off.
  - **Why the outline is still wrong on 90 of the 167 (52 of the 99) with
    the slid outline (29 Nov).** `tools/experiments/outline_causes.py
    data/line_set/heldout_J <score.json>` applies the ledger's outline test
    to each candidate edge. Edge right, of 167: surveyed outline as it lies
    32, reader's own 48, slid 65, **at its best position 92**, the one
    `best_edge` takes 78, the better of own and slid each time 89.

    | cause | roofs | of the 99 |
    | --- | --- | --- |
    | survey wrong at any position: larger by 8% or more | 17 | 12 |
    | survey wrong at any position: smaller by 8% or more | 10 | 3 |
    | survey wrong at any position: same area, different shape | 15 | 9 |
    | survey a near miss: same area, 85 to 95% of the edge within 0.5 m | 16 | 11 |
    | survey right at its best position, slid to the wrong place | 19 | 7 |
    | slid survey taken, the reader's own was right | 8 | 5 |
    | reader's own kept, the slid survey was right | 3 | 3 |
    | chosen edge right, moved by a later step | 2 | 2 |

    - *Survey the wrong shape, 58.* Larger: a deck, terrace or canopy is in
      the surveyed outline and not in the drawn roof (4741338, a roof
      terrace, 1.36 times the drawn area; 4726047, a lower triangle beside
      the roof, 1.30; 4740503, 1.95). 8 of the 17 hold a face flagged
      not-roof. Smaller: part of the roof is not in the survey (4731569,
      0.74; 4742252, a link between two wings, 0.88; 4725292, 0.86). Whether
      those are additions since the survey has not been checked against the
      survey dates. Near miss and same area: the survey's corners and
      returns differ from the drawn ones by 0.5 to 1 m (4724740, 4728128,
      4740662). The example readings are from a render, not a measurement.
    - *Slid to the wrong place, 19.* Of the 92 roofs whose survey is right
      at its best position the slide lands within 0.25 m of that position
      on 53, 0.25 to 0.5 m on 23, 0.5 to 1 m on 10, over 1 m on 6
      (5372392, 0.5 m; 4751041, 1.0 m; 4735106, 1.7 m on a blurred photo
      where the drawing itself sits off the roof in the picture). The
      building's own offset is 0.59 m at the median, so the slide is needed.
      **Tuning the slide does not fix it:** roof-map weight 0, 0.5, 1, 2, 4,
      a 1 px against a 2 px step and a blur of 1 or 2 px give 62 to 70 slid
      outlines right of 167 (both halves alike). The reader's edge map does
      not place a rigid outline better than this.
    - *The choice, 11.* Where the slid survey was taken and the reader's
      own was right (8) the slid one is itself close: IoU 0.91 to 0.95,
      87 to 92% of the edge within 0.5 m (4727413, 4746196, 4735075). Where
      the reader's own was kept (3) its edge map was 0.2 or more stronger
      along its own soft edge (4742423, 5370320).
    - *Seen in passing:* where a not-roof face is the only link between two
      parts of a roof, the ledger scores the larger part alone as the
      outline (5372219, parts of 111 and 58 m2; 4726050, 2,266 and 622 m2;
      one of them in the 99). Not changed.
  - **Each edge of the slid outline fitted on its own: no gain (29 Nov).**
    `SOLAR_LINE_EDGE_EACH=<metres>` (`line_graph.fit_edges`, off): after the
    slide, each straight edge 1 m or longer moves along its own normal,
    within the reach, to where the edge map is strongest along it, if the
    map there is 0.5 or more and 0.3 or more above the map where the edge
    lies; corners are re-cut where neighbouring edges' lines cross. Paired
    on the 167 against the slid outline:

    | reach | face IoU | line F | outline right (167) | right (99) |
    | --- | --- | --- | --- | --- |
    | none | | | 77 | 18 |
    | 0.5 m | -0.001 [-0.005, +0.001] | -0.002 [-0.007, +0.002] | 80 | 19 |
    | 1.5 m | -0.001 [-0.005, +0.003] | +0.000 [-0.004, +0.005] | 77 | 17 |

    At 0.5 m the outline gained 4727413, 4732043, 4735378, 4747492, 5370320,
    5371581 and lost 4734696, 4740680, 5371118; right gained 4735378,
    5371581. At 1.5 m outline gained 7 and lost 7. Before the later steps
    (`outline_causes.py`), the fitted slid outline is right on 71 to 73 of
    167 against 65, and with looser thresholds (map 0.25, gain 0.05) on 65
    to 68 with as many lost as gained (13 and 13 at 1 m). Stays a switch,
    off.

    **Why: the edge map itself is off on some edges.**
    `tools/experiments/outline_crest.py data/line_set/heldout_J <score.json>`
    finds, for each drawn outer edge 1 m or longer (2,196 edges, 16.4 km),
    where the edge map is strongest within 1.5 m. The map reaches 0.5
    somewhere on 76% of the length; of that, the crest is 0.25 m or more
    from the drawn edge on 33%, 0.5 m or more on 13%, 1 m or more on 3%
    (upper bounds: a parallel edge within 1.5 m can be taken for the crest),
    with no lean in or out (+0.03 m). 48 of 167 roofs have an edge 2 m or
    longer whose crest is 0.5 m or more off. The outline test wants 95% of
    the edge within 0.5 m, so an edge moved onto the crest fails where the
    crest does, and the rigid slide is the better of the two there because
    it averages the map over the whole outline. Seen in renders (not
    measured): on 5370320 the map runs along the inside of a parapet the
    drawing puts outside; on 4735015 it follows a lower roof's edge beside
    the drawn one.

    **Next: the reader's edge map, not the fitting.** Slide tuning, the
    choice rule and the per-edge fit all end between 77 and 80 outlines
    right of 167; the survey at its best position gives 92. An edge map that
    lies on the drawn edge looked like the way forward, measured with
    `outline_crest.py` (13% of seen length 0.5 m or more off, 24% unseen);
    the runs below tried it and it did not move the outline. The 27 roofs where the survey is larger or smaller need the
    reader's roof map to cut or extend the outline; that is separate.

    **The edge map is learnable; the loss is from seen to unseen (29 Nov).**
    `outline_crest.py` on fold 0's 35 roofs, read by a reader that trained
    on them and by one that did not:

    | Fold 0, 35 roofs | Edge seen | Crest 0.5 m+ off | Roofs with a bad edge |
    | --- | --- | --- | --- |
    | J trained on them | 95% | 4% | 4 |
    | J, unseen | 81% | 18% | 11 |

    So the target and the loss are not the fault, and a thinner target or
    a crest-distance loss would not address the gap. The fold-0 maps of the
    earlier runs, measured the same way (seen / 0.5 m+ off / roofs): no
    hand roofs 80% / 26% / 14, half the hand roofs 82% / 15% / 13, any-angle
    rotation 79% / 12% / 12, RoofVIP 82% / 13% / 11, sharp LiDAR
    77% / 13% / 11, line direction 83% / 11% / 11, ViT-S 84% / 16% / 14.
    All sit at 10 to 18% off with 10 to 14 roofs; 35 roofs cannot separate
    them. More training of the same kind does not move the edge.

    **Two reader runs aimed at the edge, fold 0 (29 Nov).** Both behind
    switches in `tools/train_roof_lines.py`, off by default, J's schedule
    (ViT-B/14, 16 epochs, 1,115 training roofs), scored on the same 35
    unseen roofs with the round's switches and the survey slid:

    | Run | Edge seen | Crest 0.5 m+ off | Bad-edge roofs | Outline right | Edge found / real | Face IoU vs J | Line F vs J |
    | --- | --- | --- | --- | --- | --- | --- | --- |
    | J | 81% | 18% | 11 | 13 | 0.847 / 0.842 | | |
    | U: paid-reader roofs do not teach the edge (`SOLAR_LINES_VISION_EDGE=0`) | 76% | 9% | 10 | 13 | 0.864 / 0.864 | -0.007 [-0.030, +0.015] | -0.006 [-0.044, +0.025] |
    | V: surveyed outline as a ninth input picture (`SOLAR_LINES_SURVEY=1`, set from `tools/experiments/add_survey_channel.py`) | 80% | 12% | 13 | 12 | 0.830 / 0.822 | -0.011 [-0.023, +0.001] | +0.002 [-0.020, +0.026] |

    - U: the 716 paid-reader roofs teach the edge channel from the rim of
      the paid reader's faces, which is unchecked (IoU with the survey:
      median 0.90). Without them the crest lies closer to the drawn edge
      where the map sees it, and the map sees less. Paired outline change
      +0.017 found [-0.011, +0.051], +0.023 real [-0.005, +0.058]: a lean,
      not a gain. Faces and lines unchanged.
    - V: the reader is given the outline as surveyed, shifted up to 1 m on
      half the training samples so the photo decides its position. No gain
      on any measure; its own edge gets 8 outlines right against 13. Giving
      the shape as an input does not make the reader place it. Stays off.

    **U repeated on fold 1: a cleaner edge map, the same outlines (30 Nov).**

    | Run U against J | Fold 0 (35) | Fold 1 (34) | Both (69) |
    | --- | --- | --- | --- |
    | Crest 0.5 m+ off, J to U | 18% to 9% | 9% to 4% | |
    | Edge seen, J to U | 81% to 76% | 76% to 72% | |
    | Outline edge found | +0.017 | +0.024 | +0.021 [-0.002, +0.046] |
    | Outline edge real | +0.023 | +0.027 | +0.025 [+0.003, +0.051] |
    | Outline right, J to U | 13 to 13 | 19 to 19 | 32 to 32 (4 gained, 4 lost) |
    | Face IoU | -0.007 | -0.016 | -0.011 [-0.032, +0.006] |
    | Line F | -0.006 | -0.033 | -0.019 [-0.061, +0.013] |

    The crest error halves on both folds, so the paid-reader edges do pull
    the edge map off the drawn edge. It does not carry through: outlines
    right stay at 32 of 69, and faces and lines lean down. J's maps with
    only the edge channel taken from U score the same as J (edge found
    +0.001, real +0.004, 30 outlines right against 32). U stays off and
    the other three folds are not trained.

    **What this rules out.** The crest of the edge map is not what holds
    the outline back: halving its error moved no outline to right. With
    the per-edge fit (no gain) and the survey input (no gain) that closes
    the "better edge map" line. What is left from `outline_causes.py` is
    the surveyed shape itself: the 27 roofs where it is larger or smaller
    than the drawn roof, which need the reader's roof map to cut or extend
    it.
  - `scikit-image` was in no requirements file though `src/line_graph.py`,
    `src/face_regions.py` and the ledger import it; added to
    `requirements.txt`. The lock still lacks it (and torch): freeze both
    from the VM's venv.
- **Every face where panels fit takes them (29 Nov, ba71b956).** A face
  under `SUN_SIDE_ABS` (65% of the best sun at the site) took no panels;
  it is now laid out like the rest of the shady side, ranked after every
  sunny-side panel, so the density slider reaches it last (owner: "panels
  should go on any side of the roof where they will fit"). The second pass
  (sunny side empty: use the next-best side) counts only sunny-side panels.
  Layout A/B on 200 roofs each in pilot and kelvin_heights (`~/shadyab`):
  panels 14,744 -> 15,416 and 8,399 -> 8,808, all gains on shady faces; the
  sunny-side count unchanged on 387 of 395 roofs; 66 roofs gain, 1 loses
  one panel. Raw layout output ranks a shady panel before a sunny one on
  30 roofs (19 + 5 before the change); the build's rerank stage is meant to
  put the shady side last, checked on B4's built layouts.
  Open: on Auto the map shows every panel on a non-home and a home's best
  28 (`withinSize`), so shady panels show by default there; the layouts do
  not ship the `shady_side` flag to the tiles.
- **Candidate B4 gate result (29 Nov).** B3 plus the change above plus the
  reading-frame drawing shift, four areas (77 min). Gate PASSED against live
  v89: zeroed 0, big drops 0, panels 1,324,796 -> 1,332,026 (+0.5%), 10 case
  roofs changed. Built layouts: on 41 of 3,310 roofs a sunny-side panel
  ranks after a shady one; on all 41 its array yields less per panel than
  every shady panel ahead of it, so the order is still sunniest first by
  output (the rerank bands shady panels with small arrays and orders that
  band by mean yield). Before/after of six roofs that gained:
  `docs/review/shady_faces_29nov.jpg` (homes draw them outlined: reached by
  the slider, not shown on Auto).
- **v90 live (29 Nov, be2ccd5b on main).** B4 published: 35 regions,
  1,332,026 panels, 759.4 GWh. v87 pruned; v88 and v89 kept for rollback.
- **v89 live (29 Nov).** v88 with the reading-frame drawing shift only (pilot
  re-emitted); gate against v88: no panel changes.

- **Drawing shift of readings traced on the survey-year photo (29 Nov, 435b5341).**
  Owner's B3 notes (r08, r09, r14, r25, r30): outlines and lines "not
  aligned with clearly where the rooftop is". #4750959 (pilot) was drawn by
  its paid reading's slide (-0.75, -0.75) while its measured lean is
  (1.3, 0.1) at sharpness 6.2: about 2 m west of the roof; at the lean it
  sits on it. The readers trace on the region photo, which in pilot is the
  reference photo (both names link to one file), so the slide is tracing
  error, not lean. Rule: a reading traced on the region photo takes the
  measured lean where that photo is the reference; the roof-line reader
  traces on the map's tiles and keeps its slide (`drawing_shifts`,
  `tests/test_reading_shift_frame.py`). Moves 270 pilot roofs by more than
  0.5 m, none elsewhere. Measured on the 207 with faces: mean photo
  gradient under the drawn face edges (map tiles, 0.05 m) higher on 144,
  lower on 56, median x1.44 (a random 1.5 m offset gives x0.55); own lean
  126 / 51, borrowed 18 / 5. Not the cause of #5370954 (frankton_arm, lean
  measured short on a hillside building): open.
- **B3's drops traced, and the owner's blind picks (29 Nov).** The 56
  flagged roofs laid out again on the VM with each B switch removed in turn
  (`~/dropab`): identical panels in every arm, so none of
  `SOLAR_POINT_MERGE_LOOSE`, `SOLAR_ROOF_EDGE=survey`, `SOLAR_POINT_GAP_SEAMS`
  makes the drops. With the point roof off they total 2,916 panels against
  2,361 (v85 4,056); with v85's photo-model readings back, unchanged. So
  the drops come from the point roof leading and the readings that changed
  since v85. Owner's picks on 30 roofs, blind
  (`data/blind_check/owner_B3_28nov.json`): outline B3 12 / v85 8 / same 8;
  lines 12 / 7 / 9; obstructions 16 / 4 / 7; panels 15 / 4 / 9. On the 18
  largest drops panels B3 11, v85 2. The 2 zeroed: v85 better on lines on
  both. Agent's calls on 2 roofs: agreed on #4741658, not #5372656. Faces
  overlapping in plan by over 1 m2 in the four areas: v85 303 roofs, B3 14
  (`~/ov_B3.json`). Published as v88 past the gate on these picks.
  Owner's notes to work on: panels on balconies (r03, r07, r18), panels on
  the shady side when the sunny side fits (r15, r21, r25), doubled or
  overlapping lines (r12, r15, r17, r22), missed obstructions (r10, r12,
  r13). r17 (#4735154) and r18 (#4735276): "a great example of a very
  terrible roof we should get right".

- **Candidate B3 gate result (28 Nov).** B2's switches plus gap seams
  (`SOLAR_POINT_MERGE_LOOSE=1 SOLAR_ROOF_EDGE=survey
  SOLAR_POINT_GAP_SEAMS=1`, acdaabd4), four Queenstown areas, `--force`
  (81 min). Gate FAILED, not published: zeroed 2 (B2: 4; #4751092 and
  #4722654 now take panels), big drops 54 (B2: 57), panels 1,325,054 ->
  1,324,796, vanished 0, newly withheld 2 (#4741658, #5372656, both
  `low_confidence`), 52 of 72 case roofs changed. Largest drops unchanged
  from B1/B2 (#4729407 414 -> 183, #4725986 391 -> 210): gap seams do not
  touch the obstruction and edge stages where B2's drops were.
  - #5372656: B3 reads hip roof, pergola and deck as one 36 deg face; v85
    put 5 panels on the pergola. Neither is right; withholding it is the
    lesser fault.
  - #4741658: on the VM the selected reading gives 2 faces (45 deg north,
    44 deg south) with large obstruction marks and no panels; v85 had 9.
    Laid out on this Mac with the same switches it gives 5 faces and 6
    panels, with the surveyed and the fitted edge alike, so the Mac and the
    VM inputs differ for this roof (selected faces or obstructions). Not
    found yet which.
  - Blind page for the owner (v85 | B3, 30 roofs: the 2 zeroed, the 18
    largest drops, 10 changed reported roofs drawn at random, seed 41; one
    pick per aspect; key `data/preview/cases/review_B3_key.json`, render
    set `~/droptool3` on the VM):
    https://claude.ai/artifact/JY85ZXXStNVgcgbhmC4bLA. Agent's calls
    recorded first on 2 roofs only (#4741658 v85, #5372656 B3).
    The owner's picks decide whether the B line replaces v85.

- **Gap seams in the point reading (28 Nov, `SOLAR_POINT_GAP_SEAMS`, off).**
  Traced from B2's zeroed #4751092 (11 panels on v85, 0 on B2): the point
  reading grows four planes, one a 59 deg strip of 92 returns, but a band of
  unlabelled returns (gutter, eave) keeps it from being a kNN neighbour of
  the 3 deg deck beside it (3 pairs), so no seam is made and the deck takes
  the strip. The build's plane check then finds 21% of that face's returns
  on one plane, drops it, refills the area as one 39 deg face, and nothing
  fits. Rule (`src/point_roof.py` `boundary_pairs`): planes of 14 returns or
  more with under 10 direct pairs also pair each return with the other
  plane's nearest within `SOLAR_POINT_GAP_SEAM_M` (1.2 m; 0.8 m found no
  seam on this roof). #4751092: 3 faces -> 4 (the strip 27.5 m2, the mirror
  of the 26.9 m2 face opposite), 0 -> 9 panels. Blind on the drawn roofs, B
  switches on, both arms re-read with one code version (174 of 195: the
  Cromwell, Hawea, Kingston and Wanaka inputs are not on the Mac): line F
  0.675 -> 0.687, lines right 103 -> 109, face IoU 0.661 -> 0.665, outline
  0.914 -> 0.915, faces right 51 -> 51; per roof, line F better on 20 and
  worse on 10 (sign p 0.10), face IoU 12 and 8. Panel drops over 15% on
  #4726050 (774 -> 694), #4735316 (312 -> 254), #4735249 (184 -> 151, its
  line F up). Next: renders of the 40 changed roofs, then into the next
  B candidate on the VM. Editing `point_roof.py` restamps every stored
  reading. #5372656 (B2's other plain zeroed roof) is a different fault:
  one 109 m2 reading on the build's 73 m2 footprint; not traced yet.
- **Roof edge: each side fitted on its own, not kept (28 Nov).** On the 100
  reference roofs the edge costs most of all: drawn lines in, drawn edge 77
  right, the build's edge (`best_edge`) 55; real reader, drawn edge 29,
  build's edge 18. The edge failures are near misses (85-95% of the edge
  within 0.5 m against the 95% needed): the slid survey outline is rigid.
  `line_graph.fit_sides` moves each side along its normal onto the edge
  map's crest (`tools/experiments/edge_probe.py`, edges right of 100):
  drawn lines 74 -> 84; real reader 54 -> 48, and at every reach (0.3-1 m)
  and margin (0.05-0.3) tried, as many roofs lost as gained (best: 2 and 1).
  The reader's edge map has crests at gutters and wall lines a side jumps
  to. Off (`SOLAR_EDGE_SIDES`, not wired into the build). Untested: the
  LiDAR height step as the edge to fit, which needs LiDAR channels not
  aligned to the drawing (`tools/align_lidar_channels.py` slides them onto
  the label, so a test on those would be flattered).

- **Candidate B2 gate result (25 Nov).** B1's switches plus the strip rule
  (3 m slope limit, quarter-of-roof share; 83e8be5d), four Queenstown areas.
  Gate FAILED, not published: zeroed 4 (B1: 9; #4751092, #4722654,
  #4741658, #5372656), big drops 57 (B1: 57), panels 1,325,054 ->
  1,324,368 (-0.1%), vanished 0, newly withheld 0. Sheets v85 | B2 on the
  VM (`~/droptool2/drops_B2b`, `~/droptool/drops_B2`, `~/qtB2_cases`). The
  largest drops rendered (#4725986 391 -> 210, #4740321 130 -> 88,
  #4734677 90 -> 61) carry many more small obstruction marks than v85 and,
  on #4725986, an empty strip along one long edge: the drop is in the
  obstruction and edge stages, not the faces. Against the markup the new
  method's obstructions are level with the current method's (precision
  0.335 against 0.319 on 135 roofs; found 9.5 of 21.2 m2 against 9.6), so
  whether the extra marks on those roofs are real is the owner's call.
  Not found yet: why #4751092 and #4722654 (plain faces) take no panels.
- **#4729407 balconies: the LiDAR cannot see them (25 Nov).** The point
  reading gives 2 faces for 738 m2 (669 m2 at 17 degrees); inside the big
  face 3,364 building returns, none more than 0.6 m below or above the
  plane, 25 of 1,186 cells without returns. So the surveyed surface is one
  clean slope where the photo shows terraces: the LiDAR is of an earlier
  state of the building, the sunken-region rule (`_sunken_regions`) has
  nothing to carve, and a height-step test cannot work here. The photo
  reader gives 21 faces and 80 lines (photo faces against LiDAR faces
  21 : 2, the complexity flag above), and with the reader leading (A5) the
  terraces came out as faces of their own but still took panels. What is
  missing is a per-face call from the photo: roofing or terrace. Next for
  this roof: (1) treat a roof whose photo reading and LiDAR disagree this
  far as "LiDAR out of date" and let the photo faces lead there; (2) a
  roofing/terrace call per read face, trained on the drawn roofs' "no
  panels here" faces. 2 m slope limit on the marked street: identical to
  3 m, 18 of 18 (`street_S2`, `street_S3`).
- **Photo flag for roofs the LiDAR reads with too few or too many faces (25 Nov, provisional).**
  Owner's idea: pick out complex roofs from the photo and process them
  differently. Test on the 90 drawn roofs that have a local photo reading
  (`data/student_faces`, lines_L19) against the point reading (VM
  `~/mb_survey2`, `~/mb_new`; rows `~/flag_rows.json`):
  - too few: photo faces > 1.3 x LiDAR faces flags 29 roofs and catches 15
    of the 18 the LiDAR builds with under 0.75 of the drawn faces; on the
    flagged roofs the reader's lines beat the point reading's on 20 and
    lose on 5 (unflagged 20 / 14);
  - too many: LiDAR faces > 1.3 x photo faces (and 2 more) flags 14 and
    catches 10 of 16; reader lines better 6, worse 1;
  - where the two counts agree within 1 (43 roofs) the count matches the
    drawing within 1 on 35.
  NOT a clean test: lines_L19 is taken to have trained on these roofs, so
  its face count is close to the drawing by memory. Next: the same table
  with each roof read by a fold model that did not train on it
  (`data/line_set/runs/*fold*.pt`), then route flagged roofs (finer plane
  growing; photo lines place the cuts) and score blind.
- **Strip rule on the slope: 2 m (25 Nov).** Owner: a face 2 m or more on
  the slope is enough; 1.2 m with panels on their side if really needed.
  `SOLAR_NARROW_SLOPE_M` 2.0 (9a542ad2); the 1.2 m landscape case is not
  switched on. B2 was launched before this with 3 m. To check on the marked
  street before a build: the three marked strips (1.3-1.6 m in plan) pass a
  2 m slope limit above about 37 degrees.
- **Owner's picks on B1 and the strip rule (25 Nov).** Five roofs, blind,
  v85 against B1 (`data/blind_check/owner_B1_25nov.json`): outline B1 3 /
  same 2 / v85 0; lines 3 / 2 / 0; obstructions B1 3, same 1, unsure 1;
  panels B1 2, v85 2, same 1. Notes: #4729407 "B is much better ... but B
  still misses many parts of the balconies and places panels on them";
  #4729782 "Both bad and too few panels" (new case). The two panel losses
  (#5371143 47 -> 29, #4739240 26 -> 20) and B1's zeroed roofs are not the
  edge gap (`SOLAR_EDGE_SETBACK_FALLBACK` 0.05 and 0 change nothing): on
  #5371143 two of ten identical 58-degree faces came out 1.64 m wide in
  plan and were skipped by the strip rule (`NARROW_FACE_M` 1.7). Two
  general changes to that rule, each with a switch: a face narrow in plan
  but 3 m or more on the slope is roof (`SOLAR_NARROW_ON_SLOPE`), and a
  narrow face holding a quarter or more of the roof's face area is roof
  (`SOLAR_NARROW_MAX_SHARE`). Marked test street (`street_v85.json`), rule
  old against new: identical, 18 of 18 "should not be here" still gone.
  B1 switches plus the new rule: #5371143 30 -> 48 (v85 47); of the 9
  zeroed, #4734810 4, #4731836 6, #5371669 9, #4741332 4, #5373255 6;
  still none on #4751092, #4722654, #5372656, #4741658; #4739240 (20) and
  #4729782 (3) unchanged, cause not found yet. Candidate B2 (same switches,
  83e8be5d) building on the VM from 07:06 UTC.
- **Candidate B1: live method with the flat rules and the surveyed outline, gate result (25 Nov).**
  `SOLAR_POINT_MERGE_LOOSE=1 SOLAR_ROOF_EDGE=survey`, no reader switches,
  four Queenstown areas rebuilt with `--force` at ae62d496 (82 min). Gate
  FAILED, not published: zeroed 9 (largest 15 panels: #4751092, #5371669,
  #4722654, #4741658, #4731836, #4734810, #4741332, #5373255, #5372656), big
  drops 57 (reader candidate A5: 135), panels 1,325,054 -> 1,324,230
  (-0.1%), vanished 0, newly withheld 0, 23 of 38 case roofs changed.
  Largest drop #4729407 414 -> 183. Blind page for the owner (v85 | B1, 32
  roofs: the 22 flagged roofs judged for A5 plus 10 reported roofs drawn at
  random, seed 31; key `data/preview/cases/review_B1_key.json`):
  https://claude.ai/artifact/LaayHkpkuYc5wMRnCKcfi6. Next: render the 9
  zeroed and the largest drops and find the shared cause; owner's picks
  decide whether B1 replaces v85.
  The 9 zeroed, rendered (`drops_B1b` on the VM, v85 | B1): the faces are
  as plain or plainer than v85's and the layout step itself fits no panel
  (not a later gate). Laid out again with the fitted edge, 6 of the 9 take
  panels; with the surveyed edge, none. #5373255: the sunny face is 1.70 m
  deep in plan at 46 degrees (2.45 m on the slope) and takes no row; the
  same two planes took 6 panels on v85 behind an edge about 0.15 m further
  out. So the tighter outline removes rows that fitted by centimetres on
  small roofs (largest zeroed: 15 panels). Not settled: whether those rows
  were real (the edge clearance was tuned with the larger fitted edge).
  The largest drop, #4729407 (414 -> 183), is a reported roof ("panels
  placed over balconies"): B1 stops at the balconies.
- **Roof shape and outline against the markup: three changes to the point reading (25 Nov).**
  Owner: roof shape and outline come before obstructions. All on the 195
  drawn roofs, built blind, like for like (point readings re-read with one
  code version; VM `~/mb_ctrl`, `~/mb_flat`, `~/mb_noedge`, `~/mb_survey`,
  `~/mb_survey2`). Outline IoU / face IoU / line F / faces right / lines right:
  - current method: 0.891 / 0.643 / 0.679 / 49 / 115;
  - `SOLAR_POINT_MERGE_LOOSE=1` (flat neighbours join only when one plane
    holds both; specks inside one face are not faces): 0.892 / 0.647 / 0.689
    / 50 / 118. #5372239 (drawn 2 faces) 34 built faces -> 2, face IoU 0.34
    -> 0.97; #5372232 (drawn 3) 24 -> 7, 0.26 -> 0.72. With pitched
    neighbours joining too (`SOLAR_LOOSE_ANG=4`): line F 0.686 and a lost
    annex on #4735130, so the default is 0;
  - `SOLAR_ROOF_EDGE=0` as well: 0.922 / 0.658 / 0.667 / 59 / 110;
  - `SOLAR_ROOF_EDGE=survey` (faces run out to the surveyed outline as it
    lies): 0.926 / 0.663 / 0.670 / 60 / 112;
  - `SOLAR_ROOF_EDGE=survey` with the outline placed on the fitted edge
    (as committed): 0.918 / 0.661 / 0.681 / 57 / 118. Against the current
    method: outline better on 44 roofs and worse on 9, faces 35 and 19,
    lines 22 and 19.
  - *Why:* the edge fitted to the returns sits 0.13 m outside the drawn edge
    on average (0.17 m on homes; 0.28 m2 outside and 0.15 m2 inside per
    metre of edge); the surveyed outline is 0.04 m inside (0.00 on homes;
    0.13 and 0.17). Found from 14 Wanaka roofs whose stored readings predate
    the fitted edge (16 Nov, code a338dc25fd98): outline 0.953 stored against
    0.900 re-read, faces right 7 against 2.
  - *Stored readings are of mixed code versions* (9e1a52fff9cc 19 Nov,
    882918aed6b1 21 Nov, a338dc25fd98 16 Nov): a re-read changes roofs
    whatever the switch, so compare against a re-read control.
  - Sheets: `data/preview/cases/outline_25nov/s2_markup_after.jpg` (drawn |
    new) and `s2_before_after.jpg` (current | new), 8 most improved and 4
    most worsened roofs.
  - *Next:* re-read the four Queenstown areas with both switches, rebuild,
    gate, blind page for the owner. Editing `point_roof.py` restamps every
    stored reading, so the re-read is every roof in the build.

- **Both methods against the markup, and where the errors are (25 Nov).**
  `tools/markup_benchmark.py` on 195 drawn roofs, built blind (VM
  `~/mb_live`, `~/mb_new`). Current code with live settings: outline IoU
  0.895, face IoU 0.647, line F 0.678 (lines right 115, faces right 54),
  obstruction precision 0.437, recall 0.451. A5 switches: 0.910, 0.668,
  0.727 (129, 59), 0.364, 0.394. The reader's lines_L19 model is taken to
  have trained on these roofs, so its line and face scores are flattered
  (seen 0.97 against unseen 0.85 on J). Per roof, line F: reader better on
  41, worse on 16, identical on 102; best of the two per roof is 0.742, so a
  per-roof chooser adds little over the reader on drawn roofs.
  - *No cheap signal picks the owner's side.* On the 39 roofs judged blind
    (22 flagged, 17 street), plane-fit confidence, bare-area share and panel
    count do not separate his line picks; facet shape measures need the
    untessellated faces (layout_ab output facets are triangles).
  - *The 8 roofs live won outright:* straightening already runs
    (`SOLAR_LINE_STRAIGHT=1` in the readings); #4739240's ridge kinks are
    6 cm. #4751245 and #4731197 are bad readings (boundaries where the
    reader saw no line), not unstraightened ones.
  - *Obstructions are the weakest part and get worse with the reader.* On
    the 161 roofs with under 15 m2 drawn, live marks 2,076 m2 against 258
    drawn and finds 126 of it: eight times too much, and half missed. All
    195: 4,681 m2 marked, 1,627 real; 4,141 drawn, 1,866 found. Next: split
    the false area by detector (colour, height, edge) on these roofs and cut
    the largest source, judged on the markup and by the owner.
  - Progress charts for the owner: `data/preview/progress_25nov.html`.

- **Rebuild cost and a staged build (25 Nov, plan).** Pilot, 1,270 buildings,
  19 min on 16 cores: register_imagery 2.4, layout (roof shape and panels)
  4.8, gate_panels 3.6, rerank/derive/confidence 1, horizons 0.3, heat-map
  raster 6.3, addresses and emit 1. Half the time is stages a layout change
  cannot affect, and any code or config edit marks every building stale
  (`build_keys` hashes all of it). Plan: three per-building stages with
  stored results and their own keys: faces (inputs: outline, LiDAR, photo,
  roof-shape code) -> panels (faces, layout code) -> yield (panels, sun
  model). A layout change re-runs panels and yield from stored faces; a
  roof-shape change re-lays only roofs whose faces changed; heat map and
  horizons key on the outline alone. Not started.

- **Owner's blind picks on A5 (25 Nov), 22 flagged roofs, v85 against A5**
  (`data/blind_check/owner_flagged_A5_25nov.json`). Outline v85 12, A5 8,
  same 2; lines v85 12, A5 9; obstructions v85 10, A5 11; panels v85 12,
  A5 9. On the 20 judged before, panels moved from v85 15 / new 3 to
  v85 12 / new 7. A5 is still behind live on the roofs the gate flags, so
  it is not published. #4750944 (112 -> 72 panels, edge 0.5 m in) went to
  A5 on all four: the smaller edge and the lower count were right there, so
  the edge shift is not a fault in itself. v85 on all four picks, the roofs
  to work next: #5371143, #4739240, #4729782, #4740497, #5370318, #4734995,
  #4731197, #4751245.

- **A5 candidate (25 Nov): A4 plus the main-plane rule, four areas rebuilt.**
  Gate FAILED, not published: zeroed 6 (A4 7, A3 16), big drops 135 (A4 139),
  panels 1,325,054 -> 1,319,852 (-0.4%). Blind page of the 20 flagged roofs
  judged on A3, plus #4750944 and #5371141, live v85 against A5, with the
  building outline as its own pick (`tools/review_page.py --aspects`; key
  `data/preview/cases/review_flagged_A5_key.json`): awaiting the owner.
  Third cause of the remaining drops, measured on six frankton_arm roofs:
  plain build gives the v85 counts (110/170/112/126/107/107), the student
  reading leading gives 72/136/91/82/79/69, and `SOLAR_EDGE_GAP=0` recovers
  part (88/138/106/97/90/78). The reading's fitted edge sits about 0.5 m
  inside the selected face (#4750944: 273 -> 242 m2), which costs a panel
  row a side. Grid bearing, edge-drop keepouts and the empty-face refit are
  ruled out. Which edge is right is the owner's outline pick, not a count.

- **Roofs that lost panels in the candidate: two causes found and fixed, a third open (24 Nov).** The owner's blind picks on 20 flagged roofs (`data/blind_check/owner_flagged_A3_24nov.json`): on the 8 that lost every panel v85 was better on panels 8 of 8 and on lines 6 to 2; on the 12 that lost over 30%, lines candidate 6, v85 4, same 2; obstructions 5, 5, 2; panels v85 7, candidate 3, same 2. One roof noted as bad in both (#4734995).
  - Cause 1, roofs withheld (156e3be3): a line reading that explains under 0.45 of the returns had no fallback, and a point reading left mostly bare was kept. Both now give way to the next reading. Rebuild "A4": gate zeroed 16 -> 7, big drops 140 -> 139, panels -0.4%; gate failed, not published. Of the 29 flagged zeroed roofs 10 have panels again; 19 small ones (2 to 11 panels on v85) are still empty (15 `low_confidence`, 4 `too_small`).
  - Cause 2, a large flat face kept bare (7b949fda, `SOLAR_READ_MAIN_PLANE=1`): a read face that is one plane with plant or a raised part on it failed the one-plane test and took no panels (#4743917: 1,329 m2 face, 21% of returns on one plane, though 954 m2 of it is one 2 deg plane; #5371141: 294 of 312 m2). The main part now takes panels and the rest stays bare. Re-laid on the 153 flagged roofs: 46 change, none loses panels, 6,528 -> 7,475 panels (v85 11,779); #4743917 871 -> 530 -> 841, #4743911 394 -> 185 -> 341, #5371141 321 -> 178 -> 257. Rebuild "A5" with the rule on is the candidate; not yet seen by the owner.
  - Open: about 100 flagged roofs barely move. On these the reader cuts one face into many (#4729407: one 889 m2 face with 360 panels becomes 11 faces, 837 m2 of 1,056 kept, 201 panels) and more area is marked as obstruction. Whether the extra lines are right is for the markup and the owner's eye, not the panel count.

- **Four areas rebuilt with the plane check and the fitted roof edge (24 Nov): gate lists 16 zeroed, 140 big drops, 105 big rises; not published.** Panels -0.5% against v85. The gate's lists are roofs to look at, not a verdict: a roof that loses panels can be the better layout where v85 put panels over missed obstructions.
  - Traced: all 153 flagged roofs carry reader faces with face area about equal to the footprint; the zeroed ones are withheld as `low_confidence` (5 small ones `too_small` or unread). On 4743917 (871 -> 530) the build leaves one large flat face empty. Cause not yet found.
  - Sheets: `data/preview/cases/drops_A3/` (42 flagged roofs, v85 | new), `data/preview/qtA3_cases/` (71 reported roofs). 20 of the flagged roofs are with the owner as a blind page (key `data/preview/cases/review_flagged_A3_key.json`).
- **Owner's blind picks on the test street, v85 against the candidate (24 Nov, 17 houses):** lines 10 candidate, 3 v85, 4 same; obstructions 7, 4, 6; panels 11, 3, 3 (`data/blind_check/owner_street_L20_24nov.json`). None of the 17 was right in either version, so the win says less bad, not good. v85 better on 4729287 (all three), 4729764 (lines, panels), 4729550 (lines, obstructions); both miss the outline shape on 4729767.
- **Fitted pairwise merge rule, not kept (24 Nov).** A classifier on 2,505 neighbouring-region pairs from 150 roofs (`tools/experiments/merge_pairs.py`) picks merge or keep at 0.845 against 0.813 for the current rule: too small a gain to change the converter.
- **Round 2: the roof edge from the surveyed outline slid onto the reader's edge (24 Nov). 18 of 100 right, outline 32 -> 52.** With the drawn edge the same readings give 30 right against 15 with the reader's own edge, so the edge was the largest single loss. Edge within 0.5 m of the drawn one on the 100: surveyed outline as it lies 20; reader's own edge 34; surveyed outline at its best position 54 (larger roofs 19 of 30, where the reader's own is 1). `line_graph.slide_outline` finds the position from the reader's edge map and roof map (44 right), `best_edge` keeps the reader's own edge where its edge map is more than 0.2 stronger along it (54; margin chosen on half the roofs and tested on the other half: 24.8 of 50 against 16.9). `SOLAR_ST_KEEP_EDGE=1` keeps that edge exact through the straight-lines step (refitting it lost 7 of them). Switches: `SOLAR_LINE_EDGE_FIT=1 SOLAR_ST_KEEP_EDGE=1`; ledger `ROOF100_EDGE=regions_fit`. Round `r2_edge` against `r1_planes`: outline gained 24 lost 4; right 15 -> 18 (homes 10, centre 5, larger 3); newly right 5, no longer right 2 (4729367, 4736600). In the build the edge slid is the build's own (survey fitted to LiDAR), not the raw survey measured here: to check on the street roofs.
  - Still: lines right on 41 (a drawn line missing on 45 roofs, a line not drawn on 43), faces on 25.

- **Queenstown part A rebuilt with the bare-reading rule: gate FAILED again, not published (24 Nov, 03:00 UTC build).** 32,838 buildings, panels 1,325,054 -> 1,321,291 (-0.3%). Zeroed 5 (#4723003 16 -> 0, #4740521, #4732231, #4731855, #5372657; 75 before the rule), big drops 106 (137 before; worst #4729407 414 -> 204, #4740325 354 -> 196), 23 of 38 case roofs with a changed layout, none vanished or withheld. Before/after sheets of all 71 reported roofs: `data/preview/qtA2_cases/index.html` (snapshots `v85all` and `qtA2` on the VM). The five zeroed and the big drops are not yet traced. VM stopped 03:30 UTC after about 6.2 hours (about NZ$6).

- **The reference itself was part of the failure: the 100 re-picked, the drawing completed, the scoring fixed (24 Nov).** Working through the ceiling failures (the drawn lines fed to the converter as maps, 51 of 100) found four faults that are not the converter's:
  - *28 of the 100 were not flagged "I marked EVERY line on this roof"* (`complete` in `roof_labels.json`). On those a read line that is not drawn cannot be called invented. `roof_ledger.py pick` now takes only roofs flagged complete, with no problem noted, whose every drawn line closes a face. 119 qualify (50 homes, 33 centre homes, 36 larger); 63 of the old 100 stay, 37 are new.
  - *Drawn lines that close nothing.* `joined_faces.py` carried a loose end straight ahead only. An end with nothing ahead but a line or the edge beside it within the same 1.0 m now meets that at the nearest point (`data/line_set/faces_joined_side.json`; 68 of 180 roofs gain faces over the stored ones, none lose). `..._unused_m.json` is, per roof, the metres of drawn line still on no face edge. **16 fully-marked roofs still have over 0.5 m of it and are out of the reference until their lines are finished**: 4725584 (332 m), 5372567, 4744126, 5371183, 4735242, 4726056, 4735237, 5372232, 5372565, 4719462, 4734678, 5370548, 4730523, 4725794, 4747492, 4728319. Mostly large flat roofs with parapet lines drawn as open chains 2 to 4 m from anything.
  - *The targets were drawn from the raw lines.* The line map of a drawn roof stopped where the hand stopped, while the face edge runs on to the eave. `line_targets.closed_lines` draws the edges of the completed faces; `data/line_set/perfect_maps2` has them (19 of 168 roofs gain line, median 464 px). **The reader has been trained on the gapped targets**: retraining on the closed ones is the next round.
  - *Scoring.* A face inside another (a dormer) was painted over by the larger one (now largest first). A small face cannot reach an overlap of 0.8 on a 384 px picture (a 1 m face is about 11 px across), so a face also counts as the drawn one when 95% of each one's edge is within 0.5 m of the other's. The reader's own edge is now taken as the build takes it, with the edge map (`reader_edge`).
  - **Ceiling on the new basis** (drawn lines in, 100 roofs): drawn edge, no straightening 76; reader's own edge 65 to 72; own edge and straight lines 56 (outline 74, lines 74, faces 65; invented lines on 2 roofs, missing on 26). So three converter stages each cost roofs with perfect input: the small faces and joins (24), the roof edge from the roof map (about 10), straight lines (about 9).
  - **Rounds on the new basis** (J folds, reader's own edge, straight lines): round 0 13 right (outline 32, lines 37, faces 24; missing lines on 53 roofs, invented on 35); round 1 with the plane check 15 (lines 40, faces 26), homes 7 -> 10. Larger roofs 0 of 30 in both.
  - Tried and not kept: a smaller minimum face (`SOLAR_LINE_SEED_MIN` 30 or 60 against 150) halves merged faces at the ceiling (62 -> 23) and adds splits, no roof gained; capping how far the straightened roof edge may move (`SOLAR_LINE_OUTLINE_MOVE=4`) gains 5 roofs at the ceiling and loses 3 on real readings, where the roof map is soft and the straightening is doing work. Both are switches, default unchanged.
  - **Where the unseen roofs fail, maps against converter** (89 of the 100 with lines inside, J folds, plane check on): every drawn line is in the reader's maps (95% of its length within 0.5 m at 0.35 or more) on 52 roofs, and the maps' strong lines are all drawn ones on 67; after the converter the lines are all found on 39 and all real on 56. On 14 roofs the map has every line and the converter loses one; on 15 the map's strong lines are all real and the converter adds one. Renders of those 15 show no single cause (faint map lines kept as faces, a slanted cut from straightening, the reader's edge taking in a neighbour).
  - Also tried, switches left off: a line is squared up only if no point of it moves more than `SOLAR_ST_SNAP_MOVE` px, and a slanted roof-edge run is kept from 15 px (`SOLAR_ST_FREE_EDGE`): ceiling with straight lines 67 -> 70, unseen readings 15 -> 15 (face IoU better on 4, worse on 0).
  - **Retraining on the closed targets: no gain (fold 0, 35 unseen roofs, own edge, plane check, straight lines).** T against J: face IoU +0.009 [-0.007, +0.025], 10 roofs better and 5 worse (sign p 0.30); line F -0.019 [-0.085, +0.026]. On the 25 of them in the reference: right 3 -> 2, lines 11 -> 7. Only 19 of 168 drawn roofs have a different target, so this was a small change to the training; the closed targets stay as the correct ones (`typed_set9c`) but the other four folds are not retrained for it.
  - Larger roofs are a resolution limit as well: a 384 px picture of a 70 m roof is 0.2 m a pixel, where a 1 m2 face is 25 px. They need to be read in tiles.

- **Queenstown part A: gate FAILED, cause fixed, rebuilding (24 Nov, VM `~/qt_A2.out`).** Part A (`pilot frankton_arm frankton_arm_lake kelvin_heights`, 3,114 roofs read) built at 01:23 UTC after a layout-stage import fix (1fa092e9). Gate against v85: 75 roofs lost every panel, 137 lost over 30%, panels -0.6%, 24 of 38 case roofs changed. Cause of the zeroed roofs (8 of 8 checked): the reader saw 1 to 5 faces on a complex roof, none of them one plane, and `SOLAR_KEEP_READ_FACES` kept them bare. Rule added (ab690cfe): a roof-line reading with over half its area bare gives way to the next reading (`READ_BARE_MAX`); the 8 roofs carry 68 to 213 panels again. Part A is rebuilding with it. **Part B (the other 19 regions, about 20 VM hours of reading) is not being run**: the reader stands at 8 of 100 on the reference roofs, and the plan is to get those right before a district-wide read. Not published.

- **THE PLAN (owner, 24 Nov): 100 reference roofs made right one round at a time, then scale.** `data/roof100.json` (50 homes outside the town centre, 20 town-centre homes, 30 larger roofs; all hand-drawn, Queenstown, none of the 30 held back) and `tools/roof_ledger.py` (`round <label> <maps dir>`, `diff`). A roof is right when, within 0.5 m of the markup: the outline is the drawn one, no drawn line is missing and none is invented, and every drawn face has its own read face with the counts equal. Each roof is read by a model that did not train on it. Ledgers in `data/roof100/`, pages in `data/preview/roof100/<label>/index.html`.
  - **Round 0** (J folds, straight lines, reader's own edge): 8 of 100 right; outline 28, lines 29, faces 15; 57 roofs miss a line, 44 have an invented one. Larger roofs: 0 of 30.
  - **Round 1, plane check on**: 9 right; outline 29, lines 33, faces 16; no roof lost.
  - **Ceiling** (the drawing itself through the lines-to-faces step): 51 of 100; outline 77, lines 75, faces 53. So half the roofs cannot come out right whatever the reader does: the converter is the first thing the rounds fix, and it needs no training.
  Rule of the rounds: group the failures by cause, fix the largest with a general rule, rerun all 100, and a fix that makes a right roof wrong does not go in.

- **Judging by fine paired measures, and the planes deciding with the lines (24 Nov).** Owner: the accept/reject calls rested on one coarse count, and combinations were not tried. `tools/experiments/roof_compare.py` now scores every unseen roof (face IoU, line F, faces merged / split / shifted, edge IoU) and compares two runs roof by roof with a bootstrap interval and a sign test, by class of roof. Found with it, all 168 unseen roofs, drawn edge, straight lines on:
  - **`SOLAR_LINE_PLANES=1`** (`line_graph._plane_basins`): two regions merge only when the line between them is weak AND the unsmoothed LiDAR heights do not put them on different planes, or when the heights put them on one plane. Homes outside the town centre: face IoU +0.021 [+0.011, +0.033], 19 roofs better, 2 worse, merged faces 119 to 89, right 40 to 44. Town-centre homes +0.018 (11 better, 6 worse), right 22 to 27. Larger roofs -0.007, right 19 to 16 (more splits): not yet good there. Stable across the thresholds tried (same 0.06-0.15 m, different 0.3-0.8 m, line 0.45-0.8). Wired into the build's reader (`line_reader.roof_faces` passes the heights); off by default, not in the Queenstown build now running, not yet tried on the street.
  - LiDAR creases as extra cuts (`SOLAR_PL_CREASE`): fewer merges (-40 to -60 on homes) but as many new splits; line F down 0.05 to 0.07. Off.
  - Earlier runs re-judged on fold 0 (35 roofs): P, R and N each within noise of J on every measure. The three averaged (J+P+R maps): line F +0.019 [+0.007, +0.037], 9 roofs better, none worse; face IoU +0.010 (not significant).
  - A region has a say only when it fits its own plane (median within `SOLAR_PL_OWN`, 0.3 m): plant and stepped regions no longer keep faces apart. With it, all 168: face IoU +0.016 [+0.008, +0.025], 36 better, 8 worse, right 81 to 90; homes 18 better, 1 worse; town-centre homes 10 and 4; larger roofs +0.006, 8 and 3 (no longer hurt). The veto does the work; the one-plane merge alone moves 10 roofs. With the reader's own edge the gain is about half (+0.008, 27 better, 13 worse).
  Next: planes on larger roofs (why splits rise), the reader's own edge (39% against 48% with the drawn edge), averaging with the planes, then the street.

- **Any-angle rotation in training, run R: no gain, not adopted (24 Nov).** `SOLAR_LINES_ROT=1` (roofs turned -45 to 45 degrees and resized 0.75 to 1.05 on three samples in four), fold 0, same schedule as J. Unseen fold-0 roofs against the rebuilt faces, straight lines on: faces right 20 of 35 with the drawn edge (J 20), 18 with the reader's own (J 18); face IoU 0.791 / 0.757 (J 0.798 / 0.768); validation line F1 0.815 (J 0.832). With the flat learning curve and run P, three ways of giving this reader more examples have not moved unseen roofs: the remaining loss is not a shortage of examples of the same picture. Untried: a sharper picture for large roofs (a 50 m roof is read at 16 cm a pixel), and the lines-to-faces step on faint lines.

- **Queenstown build with the roof-line reader leading: launched in two parts (24 Nov, VM `~/qt_lines.sh`, output `~/qt_lines.out`, `~/qt_lines_A.out`, `~/qt_lines_B.out`).** Owner's instruction: a working version to test on the live map. `J_all.pt` reads every roof (`tools/line_reader_faces.py`, `SOLAR_LINE_READER=graph SOLAR_LINE_STRAIGHT=1`) into `data/student_faces` (v85's files kept in `~/student_faces_v85`, layouts in `~/v85_layouts`), then `run_district_build.sh --force` with `SOLAR_KEEP_READ_FACES=1 SOLAR_STUDENT_LEADS=1 SOLAR_KEEP_UNREAD_FACE=1`. `SOLAR_STUDENT_LEADS` (new, off by default) puts the local reader's faces before the point roof's; markup and the paid readings still lead. The test street built with these settings (L19) matched L18 roof for roof. Reading runs at about 21 roofs a minute on 15 cores (16 passes a roof), about a day for all 33,000, so part A is `pilot frankton_arm frankton_arm_lake kelvin_heights` (where the reported roofs are) and part B the other 19 regions. Unseen roofs fail mostly by faint or missing lines that merge two faces (homes outside the centre, 31 wrong of 71: 94 faces merged, 52 split, 60 shifted). A reader trained with any-angle rotation (`SOLAR_LINES_ROT=1`, run R, fold 0) is training on the Mac.

- **Learning curve on the hand-drawn roofs (24 Nov).** The J reader taught with none, half and all of the hand-drawn roofs outside fold 0 (`tools/train_roof_lines.py --hand-share`; the 716 vision readings always in), scored on the 35 unseen fold-0 roofs against the rebuilt faces, straight lines on (drawn edge / reader's own edge):
  - 0 drawn roofs: faces right 0 / 2 of 35, face IoU 0.346, line F 0.355;
  - 66 drawn roofs: 19 / 17, face IoU 0.787 / 0.755, line F 0.853;
  - 133 drawn roofs: 20 / 18, face IoU 0.798 / 0.768, line F 0.849.
  The vision readings alone teach nothing that matches the drawing; the first 66 drawn roofs do nearly all the work; doubling to 133 adds one roof of 35. On this evidence more markup of the same kind will not close the seen-to-unseen gap (83% to 57%) with this reader: the model has to change. One fold of 35 is noisy, so the half-share run was repeated on folds 1-4 (`heldout_C05`, `data/line_set/runs/curve2_scores.txt`). All 168 unseen, half against all of the drawn roofs: faces right 85 against 81 with the drawn edge, 65 against 65 with the reader's own; face IoU 0.758 against 0.753; homes outside the town centre 44 against 40 of 71, larger roofs 19 against 19 of 55. Flat on every row: this reader has stopped learning from more drawn roofs at about 66.

- **Public roofs added to training, run P (23 Nov).** 2,386 RoofVIP roofs (Munich, 0.2 m, CC BY 4.0; `tools/public_roofvip.py`, known maps line, core, outline, join, roof) beside the hand and vision sets, fold 0, same schedule as J. Scored on the 35 unseen fold-0 roofs against the rebuilt faces, straight lines on:
  - drawn edge: faces right 23 of 35 (J 20), face IoU 0.796 (0.798), line F 0.857 (0.849);
  - reader's own edge: 19 of 35 (J 18), face IoU 0.751 (0.768), line F 0.856 (0.865);
  - faces read 333 against 285 drawn (J 268): P splits roofs into more faces than drawn.
  Three roofs of 35 is inside the fold-to-fold spread, and face IoU did not move: no measurable gain from foreign roofs at this size. Not adopted; `J_all.pt` stays the reader.

- **Scoring faces rebuilt from the drawn lines (23 Nov).** `tools/experiments/joined_faces.py <reach m> out.json`: a loose line end is carried along its direction to the first line or edge within reach (ends within 0.3 m are joined), and the faces are the cells of that plus the stored faces' own edges. At 1.0 m, 59 of 180 drawn roofs gain faces the stored `faces` lacked (45 from the 0.3 m join alone), none lose any; renders of eight changed roofs follow the drawn lines. `face_score.py` reads it with `SOLAR_TRUTH_FACES=data/line_set/faces_joined_1.0.json`. Faces right, straight lines on, drawn edge, stored truth -> rebuilt truth:
  - the drawing itself through the converter: 135 -> 148 of 168 (88%);
  - roofs J_all trained on (fold 0): 25 -> 29 of 35 (83%), line F 0.968;
  - the same roofs unseen (J fold 0): 20 -> 20 of 35 (57%), line F 0.849;
  - all 168 unseen (J folds): 77 -> 81 with the drawn edge (48%), 65 with the reader's own edge (39%). Homes outside the town centre: line F 0.927 and faces right on 40 of 71; larger roofs 19 of 55.
  So the reader reproduces a roof it has been shown (83%, against a ceiling of 88%) and falls to 57% on one it has not: the main loss is from seen to unseen. The stored `faces` in `roof_labels.json` are unchanged; the rebuilt set is for scoring only, and whether it should replace them in training targets is open.

- **Seen against unseen, and the converter's ceiling (23 Nov).** Asked: does the reader get right a roof it has been shown? Fold 0's 35 drawn roofs, faces right with the drawn edge, straight lines on:
  - the drawn targets themselves fed to the converter as maps (`data/line_set/perfect_maps`): 135 of 168 (80%), face IoU 0.889, line F 0.940;
  - read by J_all, which trained on them (`data/line_set/seen_Jall0`): 25 of 35 (71%), IoU 0.852, line F 0.952;
  - read by J fold 0, which did not: 20 of 35 (57%), IoU 0.792, line F 0.841.
  So the reader reproduces the LINES of a roof it has seen (0.95, the level of the drawing itself); the loss on seen roofs is after the maps.
  - *Part of that loss is the scoring truth, not the converter.* On the failing perfect-map roofs looked at (4725521, 4718601, 5372392, 4734157), the drawn lines are right and the stored `faces` leave them out: a ridge that stops just short of the edge closes no face in the page's `facesFor`, so the truth is two faces across a ridge and a reading that honours the ridge scores as wrong (`data/preview/cases/drawn_lines_vs_stored_faces.jpg`). How many of the 33 failures are this is not counted yet.
  - *Next:* rebuild the scoring faces from the drawn lines with loose ends carried to what they point at (the build already joins ends within 1 m, `SOLAR_DANGLE_JOIN_M`), then re-measure all three rows. Until then line F is the more faithful measure of "matches the drawing".

- **Draft-and-check: the drafts are not close (23 Nov, owner's verdict after 3 roofs: "way off", "not even close").** Against the owner's corrections the draft held 0%, 27% and 24% of the drawn line length (within 0.5 m); roof edge IoU 0.69, 0.88, 0.75. What went wrong: a roof joined to a larger building read as one blob with no lines (39A Highview Terrace); a hip roof with no hips drawn to the corners (4 Lancewood Lane); a ridge that wanders and an edge that takes in the neighbour (16 Goldleaf Hill); a roof drawn on a cleared site (346 Frankton Road). Sheet `data/preview/cases/draft_vs_corrected.jpg`. The three corrections are in `roof_labels.json` (216 hand-drawn roofs). Drafts are parked until the reader is much better.
  - *Is more markup worth the owner's time: unmeasured.* Queued behind run P: the J reader taught with none and with half of the hand-drawn roofs outside fold 0 (`--hand-share`), scores to `data/line_set/runs/curve_scores.txt`. A flat curve says more markup will not help this model; a rising one says it will.
  - Hand-drawn roofs number 216 (168 in the held-out reader set), with 716 paid-reader readings beside them; "about 850 drawn roofs" in this session's notes was wrong.

- **Teaching the reader more: cheap options first (23 Nov, budget $100, spent under $1 of VM time).**
  - *Line direction as a target (run N, `SOLAR_LINES_DIR=1`): no gain.* Fold 0, 35 held-out drawn roofs, drawn edge: 0.782 / 18 right against J 0.795 / 21; own edge 0.730 / 13 against 0.741 / 14; best val line F1 0.822 against 0.832. The two direction maps are not yet used by the converter. Left off.
  - *RoofVIP (DLR, Zenodo 22015175, CC BY 4.0) as extra training roofs.* 10,245 Munich scenes at 0.2 m with hand-drawn roof planes; `tools/public_roofvip.py` writes each building wholly inside a scene in the reader's form: 2,386 roofs in `data/line_set/roofvip/pre` (line, core, outline, join, roof known; no line kinds). The polygon files are pickles: checked with pickletools to hold only numpy arrays before loading. Run P (fold 0, J's settings, 3,501 training roofs) is training on the Mac; scores land in `data/line_set/runs/P_scores.txt`.
  - *Draft-and-check markup.* The reader writes its lines with a kind (`line_reader.face_lines`); `build_label_bundle.py --seed X --seed-lines` opens a roof with outline and lines as a draft, counted as marked only once ticked complete. First batch: 23 unlabelled homes in frankton_arm (seed 23, 90 to 350 m2, not in the roof set or the test street), page `data/label_set/mark_draft.html`. Not yet checked by the owner; whether correcting is faster than drawing is unmeasured.
  - *Researched, not started:* a corners-and-edges model (HEAT, CVPR 2022: 1,601 training buildings, code non-commercial so reimplement); DINOv3 backbone (gated weights, "Built with DINOv3" attribution); 3DBAG + PDOK 8 cm + AHN as a larger, machine-labelled pre-training set; small vision-language models (no evidence at this data scale). Rented GPU: about $0.35 to $0.70 an hour for 48 GB (RunPod).

- **Straight lines by construction, and the build's invented lines traced (23 Nov).** Owner's verdict on the 13 Sunrise sheet: not close; lines wobble and curve, and the build adds lines that are not there.
  - *Where the invented lines came from.* `facets_from_selected_faces` dropped a read face whose returns are not one plane, and `residual_fill` recut the gap from the LiDAR partition. On 13 Sunrise three louvre strips (plane inlier 0.09 to 0.14) were dropped and five scraps added.
  - *`SOLAR_KEEP_READ_FACES=1`* (off by default): such a face stays as read and bare; residual fill is skipped when the reading covers 85% of the footprint; a bare face passes `repair_staircase_facets`. A read face over a few clean planes is still cut by the returns (`_clean_cut`: at most 4 parts, each 12 m2 or more with 0.70 on plane; 2 Sunrise's one read face gives parts of 53 to 63 m2, the louvre scraps are 6 to 11 m2).
  - *`SOLAR_LINE_STRAIGHT=1`* (`line_graph.straight_faces`, off by default): boundaries are cut into straight pieces, each fitted with a line, lines near the roof's two main directions are turned onto them and merged, and faces are the cells the lines cut. 168 held-out drawn roofs: drawn edge 0.733 / 77 right (0.739 / 78 before), own edge 0.682 / 54 (0.681 / 53). The score does not measure wobble; the renders are straight. Sliding lines onto the map crest (`SOLAR_ST_CREST`): 74 right, left off.
  - *Street L18 (both on) against the markup:* 13 Sunrise 0.64 -> 0.71 faces, edge 0.89 -> 0.91, no invented lines; 1 Sunrise 0.55 -> 0.55, edge 0.86 -> 0.89. Sheets `data/preview/cases/street_L18/`.
  - *Not done:* `SOLAR_KEEP_READ_FACES` is unmeasured on the drawn-roof benchmark (`tools/markup_benchmark.py`); the street round is not judged by the owner.
  - *What is left is the reading itself.* On 13 Sunrise the reader bends the ridge into the wing line and misses two small faces; on the 168 roofs faces are right on 77 with the drawn edge given. The converter cannot add a line the maps do not hold. Next: teach the reader more (line direction as a target, public roof wireframe sets for pretraining, LiDAR channels that are not blurred over 1.2 m).

**23 Nov, 13 Sunrise: the build loses what the reader reads. Open.**
- The reader's maps for 4729767 (dumped with `SOLAR_LINE_READER_DUMP`,
  `J_all.pt`) hold the drawn structure: the ridge, the wing join and the
  three strip lines, straight, and no cross lines.
- Faces straight from those maps (`faces_from_regions`, reader's own edge)
  match the drawn faces 0.78 (0.83 inside the drawn edge). The built facets
  of street L11 from the same reading match 0.64 and carry cross cuts on
  the wing that are in no map. The loss is between the reader's faces and
  the built facets. Next: find the build step that cuts a read face.
- Second loss, smaller: the reader's own edge has rounded corners and a
  bulge at the south-west.
- Line snapping (`SOLAR_LINE_SNAP`, off): lines between faces simplified
  and turned onto the roof's two main directions by least squares. On the
  168 held-out drawn roofs (J maps, drawn edge): 77 right at tolerance 3 px
  and 10 degrees, 72 at 8 px and 20 degrees, against 78 off. Street L12
  (gentle) and L13 (strong) against the markup: 13 Sunrise 0.63 and 0.61
  against 0.64; 1 Sunrise 0.54 and 0.57 against 0.55. It straightens the
  ridge on 13 Sunrise by eye; the scores do not move. Left off until the
  build keeps the reader's faces.

**23 Nov, self-training on unmarked roofs: no gain.**
- Teacher `J_fold0.pt` read 4,319 unmarked roofs (held-back 30 excluded);
  the 1,000 most confident (confidence 0.934 to 0.954) became the kind
  `typed_set9/pseudo0`. `M_fold0.pt` trained with them added, ViT-B, 16
  epochs, scored on the 35 fold-0 drawn roofs.
- Drawn edge: face IoU 0.790, 16 right (J 0.795, 21). Own edge: 0.742, 15
  right (J 0.741, 14). Val F1 0.824 (J 0.832). Not carried forward: the
  most confident roofs are the simple ones the reader already gets right.

**23 Nov, 1 and 13 Sunrise Lane drawn; L11 scored against the markup.**
- Owner's verdict on street L11: better than L10 but not great; 4729286
  (1 Sunrise) and 4729767 (13 Sunrise) are the main problems. 1 Sunrise is a
  rare roof shape and is not a tuning target; 13 Sunrise is.
- Both drawn with outline and lines (markup page built with
  `build_label_bundle.py --ids ... --artifact` on the VM; faces derived by
  the page's own `facesFor`). They are no longer unseen test roofs; the other
  17 street roofs still are.
- Area-weighted best face IoU against the drawn faces, and roof edge IoU:
  13 Sunrise L10 0.52 / 0.75, L11 0.64 / 0.89 (8 faces drawn, 7 built);
  1 Sunrise L10 0.68 / 0.89, L11 0.55 / 0.86 (11 drawn, 11 built).
  Sheets `data/preview/cases/sunrise_drawn_<id>.jpg`.
- 13 Sunrise: every drawn line follows one of two perpendicular directions.
  L11 has the ridge slanted off the eave direction, wobbling edges, and the
  four parallel strips of the side wing cut crosswise. Next test: snap
  region edges to the roof's main directions.

**23 Nov, Sunrise Lane street rebuilt with the ViT-B all-roofs reader (`J_all.pt`, street L11 against L10).**
- None of the 19 street roofs is in the training sets. Sheets in
  `data/preview/cases/street_L11/`. Not judged by the owner yet; the agent's
  reading (not a measurement): hips and the missing faces now found on
  5371242, 4729434, 4729334 and 4729764; 4729286 gains lines but they
  wobble; 4729767 and 4729284 still wrong. Lines from the regions are not
  straight: straightening is the next visible loss.
- All five folds (168 held-out drawn roofs, `data/line_set/heldout_J`),
  ViT-B against ViT-S (run I): drawn edge given, face IoU 0.739 against
  0.737, faces right 78 against 70, lines near perfect 78 against 73, line
  F 0.773 against 0.794; own edge 0.681 against 0.666, faces right 53
  against 54, lines near perfect 77 against 66. Houses outside the town
  centre: 0.784 against 0.768 and 38 against 34 (own edge 0.740 against
  0.716, 26 and 26). Larger roofs 19 against 15 right. Validation line F1
  by fold 0.832/0.802/0.758/0.768/0.790 against 0.786/0.773/0.752/0.768/0.760.
  A modest gain: fold 0 (21 against 15) overstated it. ViT-B reads more
  faces (1447 against 1318, 1389 drawn).
- Merge barrier 0.35/0.45/0.55/0.65 and basin sigma 2/3 on the ViT-B maps:
  the defaults (0.35, 2) stay best (78; 77, 73, 63; sigma 3 lower each time).

**22 Nov (late night), ViT-B/14 reader ahead on fold 0; what the reader misses is valleys and drop edges.**
- Fold 0 (35 held-out drawn roofs), ViT-B (`J_fold0.pt`, batch 4, 16 epochs,
  no vision-only start) against ViT-S (run I): drawn edge given, face IoU
  0.795 against 0.759, faces right 21 against 15, line F 0.821 against 0.807;
  own edge 0.741 against 0.709, faces right 14 and 14. Validation line F1
  0.832 against 0.786 (ridge 0.80/0.74, valley 0.51/0.41, drop edge
  0.51/0.43, outline 0.73/0.71). One fold: the other four are to train.
- Missed drawn faces (run I, 1354 drawn, 637 found at IoU 0.6): of 548
  missed faces of 5 m2 or more, 356 are merged into a drawn neighbour, 210
  of those with a line map under 0.3 on the missing edge (the reader does
  not see the line). Drawn line pixels the reader sees (0.5 or more within
  2 px): ridge 81%, valley 68%, drop edge 59%.
- Line completion (`SOLAR_LINE_COMPLETE`, `line_graph.complete_lines`):
  74 -> 76 roofs right of 167, 7 better and 3 worse at the best setting.
  Off. Loose line ends are not the main loss.
- Sharp LiDAR channels (`SOLAR_LINES_SHARP`: unsmoothed height and the
  height step within 0.6 m): samples re-cut on the VM
  (`data/line_set/typed_sharp`, 9 channels); fold 0 on ViT-B
  (`K_fold0.pt`): no gain. Drawn edge given, face IoU 0.782 against 0.795
  and faces right 18 against 21; own edge 0.718 against 0.741, 14 and 14;
  validation line F1 0.820 against 0.832 (drop edge 0.54 against 0.51).
  Off. The ViT-B reader on the 7-channel set is the one trained on: an
  all-roofs model (`J_all.pt`), then folds 1-4.
- `data/line_set/lines_set/points` holds 4322 LiDAR plane-fit readings never
  used in the typed sets: a ready self-training set to test.

**22 Nov (late), five quick tests on the held-out drawn roofs (run I maps, drawn edge supplied).**
Default: face IoU 0.741, faces right 73-74 of 166-167. Scripts in the session
scratchpad (oracle.py, judge.py, repair.py), not in git.
- Candidates: 27 per roof (runs G, I, their mean; merge barrier 0.2/0.35/0.5;
  basin sigma 1/2/3.5). No single setting beats the default. Best per roof
  (a perfect judge): 0.789, 96 right. Houses 59 -> 71, larger 15 -> 25.
- Two readers averaged (G and I maps): 0.737, 74. No gain.
- LiDAR judge picking among the 27 (plane fit of the returns in each face,
  returns slid up to 1.5 m): 0.750, 79 right; better on 48 roofs, worse on
  25. About a quarter of what picking could give. The per-face penalty made
  no difference.
- LiDAR joining faces one plane fits (joint fit worse by under 0.015 m RMS),
  from the default or an over-split reading: 0.742, 76. It joins too much
  (863-1031 faces against 1347 drawn; 0.03 m and looser score worse).
- L10 street (`I_all.pt`): not visibly better than L9 on 13 and 5 Sunrise
  Lane; not sent.
- Where houses go wrong (4-11 drawn faces, IoU under 0.8, sheet by eye): the
  main ridges are read sharply; faces are lost where a line fades before it
  reaches the edge or another line, and the watershed then closes the face
  with a wobbly or slanted boundary. Houses by drawn faces: 2-3 faces 0.87,
  4-6 0.75, 7-11 0.72, 12+ 0.65.
- ViT-B/14 backbone (`SOLAR_LINES_ARCH=vitb14`): batch 8 needs 13.6 GB on
  MPS and stalls a 19 GB Mac; batch 4 runs at 0.87 s a step. Fold 0 training
  (`J_fold0.pt`, no vision-only start).

**22 Nov (night), outline pass complete; run I level with run G; the reader is the limit.**
- The owner checked the outline of all 150 earlier drawn roofs (91 changed,
  59 confirmed); lines reconciled (`tools/reconcile_outline_pass.py`; 42
  line ends on 27 roofs more than 1.5 m short were left). 178 of 211 drawn
  roofs carry a checked outline; all 168 in the training set teach the edge
  (`data/line_set/typed_set9`, samples re-cut on the VM).
- Fair baseline: run G read on the re-cut samples and scored against the
  corrected markup (`heldout_G9`): drawn edge given, face IoU 0.725, faces
  right 69, lines right 124; own edge 0.664, 54, 118; roof map against the
  taught roof 0.875 (0.9 or better on 98). Against the old markup the same
  reader scored 0.700 / 66 / 117: part of the counted error was the markup.
- Run I (`I_fold*.pt`, all 168 teaching the edge; `heldout_I`): drawn edge
  0.737, 70, lines right 132; own edge 0.666, 54, 125; roof map 0.867 (97).
  Lines a little better, faces and edge level. Teaching the edge on 168
  roofs instead of 35 did not move the edge; 11 more roofs of lines moved
  the lines a little. More markup of this kind is not what limits the reader.
- Sample framing against the build's reading, 167 roofs, G folds on the VM
  (ablation script kept in the session scratchpad, not in git): framed on
  the drawn roof, face IoU 0.727 / own edge 0.677 / edge IoU 0.90; framed
  on the build's edge 0.727 / 0.662 / 0.873; re-framed on the reader's edge
  0.729 / 0.662 / 0.869. The build's reading is not broken; re-framing is
  now off (`SOLAR_LINE_READER_REFRAME`). Build edge against drawn: 0.856.
- Larger roofs read in tiles at 0.07 or 0.1 m/px with the same reader: no
  gain (85 roofs 0.648 -> 0.653; 38 roofs 0.605 -> 0.585). Not trained on
  part-roofs, so untested rather than ruled out.
- The worst roof maps are flat commercial roofs with plant, car-park decks
  and multi-building blocks in the town centre, not houses (houses: roof
  map 0.89, faces right on about half).
- Next: a stronger reader (larger backbone is a download and needs the
  owner's OK); `I_all.pt` (all drawn roofs) for the street.

**22 Nov (evening), run G scored: the 11 new hard roofs help a little.**
- Run G (`data/line_set/runs/G_fold*.pt`, `typed_set5`, fixed folds): each
  roof read by the fold model that never saw it, faces by
  `tools/experiments/face_score.py` on `data/line_set/heldout_G`.
- The 157 earlier roofs, against run D (`heldout_D8`): drawn edge supplied,
  face IoU 0.694 (0.680), lines right 106 (103), near perfect 59 (56); the
  reader's own edge, 0.630 (0.620), 102 (103), 52 (48). A small gain,
  within what a retrain alone can move.
- The 11 new roofs, held out, against the reader trained without any of
  them: drawn edge 0.778 (0.743), faces right 7; own edge 0.734 (0.688),
  faces right 6. Lines right on all 11.
- Larger roofs remain the weak group (56 roofs: face IoU 0.618, faces right
  12). Still unexplained: the same 11 roofs read in the wild scored 0.54.
- Run H (17 corrected outlines, 35 roofs teaching the edge) follows.

**22 Nov (later), 11 hard roofs drawn; the outline was not being taught.**
- The owner drew 11 of the 20 hard roofs (3 more flagged not a building, 6
  not done: very complex roofs). In `data/roof_labels.json`; samples in
  `data/line_set/typed_set5` (168 drawn roofs), fixed folds in
  `data/line_set/folds.json`, the new ones listed in `new11.json`.
- Before (the reader that never saw them, framed on the build's edge, as
  the map would read them): outline IoU 0.77, face IoU 0.54, faces right on
  1 of 11, outline 0.9 or better on 2.
- The same reader given the picture centred on the drawn roof (the training
  framing, drawn edge supplied) scores face IoU 0.74 and lines right on 9
  of 11: much of the loss in the wild is not the lines. Reading again in a
  picture framed on the reader's own edge (`line_reader.REFRAME`) recovers
  little of it (face IoU 0.554 to 0.578, outline 0.753 to 0.774 on the 11,
  VM): the rest is unexplained and is the next thing to find.
- The owner, 22 Nov: on the roofs drawn earlier the outline was generally
  left as surveyed. So 144 of the 168 drawn roofs were teaching the surveyed
  outline (balconies and decks included) as the roof's edge. `line_targets`
  now marks the edge and roof maps as known only where the outline was drawn
  or corrected (24 roofs); the 0.86 edge overlap measured on the 157 was
  partly agreement with the survey, not with the roof.
- A no-panel face is not roof in the targets (67 faces on 37 roofs).
- Outline pass (`build_label_bundle.py --outline-pass`, page in
  `data/preview/outline_pass/`, 150 earlier roofs, local only: 33 MB): the
  owner checked 17, changed the outline on 14. Earlier drop edges were drawn
  where the roof really ends (in front of a balcony). Lines and faces are
  reconciled to the new outline by `tools/reconcile_outline_pass.py`
  (lines along the new outline dropped, ends carried to it up to 1.5 m,
  faces rebuilt; 4 line ends over 1.5 m short were left). Set
  `data/line_set/typed_set7`: 35 drawn roofs now teach the edge. Run H
  (`runs/H_fold*.pt`) follows run G on it. 133 roofs of the pass remain.
- Running: five folds on typed_set5 (`runs/G_fold*.pt`), then held-out maps
  for all 168 and the face score, old 157 against run D and the new 11
  against the before.
- Marking page: a second LINZ flight of each roof on V (`reference_imagery`),
  for looking only; the main photo is the map's (`imagery` equals the
  display tiles, checked by eye on two roofs).

**22 Nov, like-for-like benchmark; the reader's own roof edge; owner's street verdicts.**
- Build benchmark (179 drawn roofs, VM, each roof read by the fold model
  that never saw it, the build's outline, `~/ab/bench_L7`): face IoU 0.629,
  line F 0.65, lines right 96, faces right 34. The build before it: 0.627,
  92, 43. The typed reader with region faces ties the old build; it is not
  a step up on this score.
- Where the loss is: the faces step given the DRAWN maps scores face IoU
  0.929, 137 of 157 faces right. Given the reader's maps, 0.68. The reader's
  maps are the limit, not the conversion. Basins-then-merge
  (`line_graph._basins`), 8-view reading (`line_reader.maps`), and every
  threshold tried move the held-out score by under 0.01.
- Roof edge: the reader's roof map, carried onto its edge map and
  straightened (`line_graph.roof_outline`, `line_reader.reader_edge`),
  overlaps the drawn edge 0.86 on the 157 held-out roofs with no slide
  (0.9 or better on 61). It leaves out balconies and decks the build's edge
  takes in. End to end with it (`face_score.py ... regions_own`): face IoU
  0.620, lines right 103.
- Street L8 (reader's edge), owner's verdicts (logged per roof in
  `data/roof_cases.json`): better on 15, 7, 6 (#4729573), 4 Sunrise and both
  sheds (3 Sunrise #4729554 "seems perfect"); worse on 84 Panorama,
  2 Sunrise (obstruction too big, line not straight), 3 Sunrise #4729550,
  6 Sunrise #4729764 (balcony taken in); 13 Sunrise "still terrible";
  5 Sunrise lines wrong on both; chamfered corners on #5371242.
  L9 (short slanted edges dropped, shared edges simplified to 8 px): not
  visibly better by eye, not shown as progress.
- Benchmark with the reader's edge and the straighter faces (L9 code,
  `~/ab/bench_L9`): line F 0.67, lines right 99, faces right 38, face IoU
  0.613, outline IoU 0.87 (the build's edge, slid by the benchmark: 0.897).
  Lines a little better than L7's run (0.65, 96), faces no better.
- 784 px training on the Mac did not finish one epoch in 47 minutes
  (stopped); 588 px (42 x 42 patches) is running instead
  (`F588_fold0.log`).
- 588 px on fold 0, from the 392 px start: 0.660 then 0.640 after two
  epochs against 0.691 and 0.708 at 392 px, at ten times the time per epoch
  (1,400 s). Stopped: more detail in the reader is not the cheap gain.
- 20 hard roofs out for marking (`data/label_set/mark20_picked.json`, the
  reader's own edge and faces kept in `mark20_seed.json` for a before and
  after): picked from 545 houses read across the district, by the reader's
  uncertainty, drop edges, and disagreement with the surveyed outline.
- Was running: the reader retrained at 784 px (56 x 56 patches, `SOLAR_LINES_SIZE`)
  on fold 0, against D_fold0's 0.755 (`data/line_set/runs/F784_fold0.log`).
  If it helps: all folds, held-out face score, street. If not, the remaining
  levers are more drawn roofs (126 drawn roofs took fold 0 from 0.687 to
  0.755) and a larger backbone (a download: needs the owner's OK).
- `tests/test_call_sites` fails on `src/face_regions.py:152,162` (net()
  called with an argument) before and after this work: not from it.

**21 Nov (night), faces seeded from the face-interior map.** All five folds
trained (`D_fold0-4.pt`); every drawn roof read by a model that never saw it
(`data/line_set/heldout_D`, `tools/experiments/heldout_maps.py`) and scored
by FACES (`tools/experiments/face_score.py`, drawn outline supplied):

| 157 held-out drawn roofs | face IoU | faces right | lines right | near perfect |
|---|---|---|---|---|
| joins-and-lines (`faces_from_maps`) | 0.516 | 20 | 53 | 21 |
| regions (`faces_from_regions`) | 0.678 | 53 | 99 | 48 |

Regions, by kind: houses outside the town centre 60 roofs, lines right 47,
near perfect 22, faces right 18; town-centre houses 42: 27, 17, 22; larger
55: 25, 9, 13. The three thresholds barely move the score (0.669-0.678).
The reader finds 962 faces where 1,296 are drawn: missed faces are now the
reader's, not the conversion's. Street L7 (`data/preview/cases/street_L7`):
mixed by eye, not judged by the owner. Not comparable with the 179-roof
build benchmark (0.627, 43, 92) until run through it with the build's own
outline: do that next, on the VM.


**21 Nov (late), LiDAR alignment in the training set; street not yet better.**
- The first export left the LiDAR channels off the photo: few buildings
  outside the pilot have a recorded drawing shift. Aligned by the label
  (`tools/align_lidar_channels.py`, `data/line_set/typed_set3`): 100 of 157
  drawn roofs and 392 of 716 readings moved more than 0.5 m.
- Fold 0 (32 unseen drawn roofs, 0.75 m), reader retrained on the aligned set
  (`D_fold0.pt`): raw line map 0.743 with the LiDAR as it comes, 0.775 read
  twice (pass 1 photo alone, LiDAR slid onto its lines, pass 2), 0.776 aligned
  by the label. Drawing F 0.757; 0.9+ on 12 of 32 (reader A: 6).
- Final model on all labels: `data/line_set/runs/E_all.pt`. Build-side reader:
  `src/line_reader.py`, `SOLAR_LINE_READER=graph tools/line_reader_faces.py`.
- Street (L2-L6, `data/preview/cases/street_L*`): not better than L1 and not
  sent. Three causes found: (1) a slide estimate moved the roof edge off 1
  Sunrise Lane; the edge is no longer moved by the slide; (2) the
  joins-and-lines drawing leaves lines that close no face: on fold 0 it reads
  247 faces where 419 are drawn and gets the face count right on 9 of 32
  roofs, although its line F is 0.69-0.76. Line F hid this: score FACES
  (count, IoU) on held-out roofs before the next street run; (3) the old
  region conversion with the new model (L6) is no better by eye.
- Next: closed faces from the maps (the core map seeds every face, the line
  and join maps place straight edges between them), judged by a face score
  on the five folds, then the street.


**21 Nov, reader learns everything the markup records.** The markup gives each
line a kind (ridge, valley, cliff), the outer edge and the join points; the
first reader trained on "a line between faces" only, with the outer edge
erased. `tools/line_targets.py` now writes eight target maps
(`data/line_set/typed_set2`), `tools/train_roof_lines.py` trains them, and
`src/line_graph.py` rebuilds a roof as joins connected by straight typed
lines (from the markup's own maps: line F 0.91 at 0.75 m, 128 of 157 at 0.9+).
Fold 0 of 5 (32 drawn roofs the model never saw, 0.75 m): reader A 0.687 ->
with drawn roofs in training 0.716 (first-target scoring); with the corrected
target, raw line map 0.735, joins-and-lines drawing 0.729. Typed maps at 2 px:
ridge 0.62, cliff 0.47, valley 0.37, outline 0.55, join 0.49. Adding 4,322
LiDAR-derived roofs to training (run B) did not help (0.620 vs 0.637).
Open: outline from the roof map is wobbly (needs straight edges between
corner joins); missed joins; folds 1-4; final model on all labels; street.


- **21 Nov: owner's direction: roof lines first, building outlines second,
  everything else after.** "It's relatively easy to see and mark these up
  visually as a human, so I see no reason we can't make AI good at that."
  A new reader is being trained: DINOv2 ViT-S/14 photo encoder (weights
  already on the Mac) with a LiDAR side branch, boundary and core maps at
  392 px (`tools/train_roof_lines.py`), on `data/line_set/lines_set`
  (`tools/export_roof_lines.py`, map-photo frame, 384 px): 716 paid readings
  rated 0.5 or over, 4,322 LiDAR point-roof readings whose planes hold 95%
  of their returns within 0.15 m (of 9,800 tried), 157 hand-drawn roofs kept
  out as the test; the 30 held-back roofs are not read. Open: scores; maps
  to faces through `face_regions.straight_faces`; the street side by side.
- **21 Nov: three panel-side fixes from the street marks, parked behind the
  line work.** (1) Obstructions: `CRISP_PEAK` and `CRISP_LARGE`
  (`src/obstruction_detection.py`), on by default after the bench (103
  marked roofs: small marks found 37.8% -> 64.6%, small detections on a
  mark 29.2% -> 32.5%, area recall 0.322 -> 0.355, precision 0.338 ->
  0.344); the edge rule (`CRISP_EDGE_M`) added after 15H Sunrise Lane
  over-fired is not yet benched. (2) The shady side is laid out and ranked
  after the sunny side (`SHADY_SIDE_PANELS`). (3) Readings get
  `straighten_faces` after the weld: neutral on 179 drawn roofs (line F
  0.638, 92 right, 43 faces right). Dropped: `SOLAR_LINE_MERGE_OFF=0.8`
  (faces right 43 -> 39). Street `street_r7` against all marks: missed
  obstructions 13 of 32 (was 2), panels should go here 10 of 12 (was 4),
  over an obstruction 2 of 4. Not sent as a round.
- **21 Nov: placement on the photo checked; it was not the fault.** The
  entry below compared the map's photo with the SURVEYED outline. Against the
  drawn faces the recorded shifts hold: on the 19 street roofs the
  photo-to-photo match (roof only) is about (-0.8, +0.7) m and the LiDAR
  roof's lean in the survey-year photo about (+0.6, -0.6) m, which sum to
  the small recorded shifts; drawn at the recorded shift the point faces sit
  on the roof in the map's photo (#4729434, #4729764; agent's eye;
  `tools/experiments/survey_vs_map_photo.py`, scratch `place.py`). So on the
  13 unchanged roofs the faults are in the lines. #4729434: a real
  two-ridge roof read nearly right, with a jogged seam where two parallel
  fold lines 0.5 m apart both survived, and a hip end read as a sliver.
  Trial `street_r5`, `SOLAR_LINE_MERGE_OFF=0.8` (parallel candidate lines
  within 0.8 m are one line; was 0.35): 3 roofs change (#4729329 4 -> 3
  faces, #4729434 jog gone, #4729292 15 -> 14 faces); on #4729434 panels
  went 25 -> 38 and some look to sit across the gutter strip, not checked.
  Not adopted, not benchmarked. `SOLAR_POINT_FACES_DIR` lets a trial write
  and read its own readings. Open: why the hip end is lost (plane too small
  to grow, or merged by the seam cost), the panels on #4729434 in r5, and
  the 6 changed roofs.
- **21 Nov: the 19 test-street roofs, survey-year photo against the map's
  photo.** Sheets in `data/preview/cases/change_r4/` (2021 photo, current
  photo, returns by height, surveyed outline, the owner's real-edge clicks;
  script `tools/experiments/survey_vs_map_photo.py`). Read by the agent's
  eye, not measured: 6 of 19 are not the roof the survey saw (#4729767 and
  #5371242 rebuilt larger, #4729554, #4729550 and #4729287 a different roof,
  #4729452 under scaffolding in 2021). `roof_change` does not separate them:
  edge correlation is under 0.25 on all but one of the 19, and brightness
  change over 60 on 3. On the other 13 the 2021 photo sits on the outline and
  the returns, and the current photo shows the roof up to about 1.5 m away
  (#4729434, #4729288, #4729334, #4729764, #4729435), while the recorded
  drawing shifts on the street are all under 0.5 m (`image_shift.json`; the
  point-roof lean replaces the photo-to-photo match). Open: (1) compare the
  photo-to-photo match (`register_imagery.measure`) with the point-roof lean
  on these 13 and on the drawn roofs; (2) a changed-roof test that works
  (footprint of the current photo against the returns), and what a changed
  roof is built from.
- **21 Nov: round 4 judged not fixed; what the first roofs show.** Owner on
  round 4: nothing visibly fixed (marks `data/fault_marks/street_r4.json`).
  The weld moves lines by centimetres; the faults are metres. Evidence
  renders (photo beside every return by height, surveyed outline, fitted
  edge, faces, the owner's real-edge clicks: `data/preview/cases/evidence_r4/`):
  13 Sunrise Lane (#5371242): the returns show a low roof the size of the
  surveyed outline (32 m2); the map's photo shows a hip roof about twice
  that, and the owner's four corner clicks sit 1-3 m outside the outline over
  ground-height returns. The 2021 survey and the 2026 photo are not the same
  roof. 1 Sunrise Lane (#4729286): faces follow the returns closely but not
  the photo roof; moving the drawing (+0.9, -0.8) m did not line it up, so it
  is not a slide. Recorded leans on the street are all under 0.5 m. Not yet
  checked: the survey-year photo against the map's photo for the 19 roofs
  (`register_imagery.roof_change`), which would say how many were built or
  extended after the survey. Street rebuilt with the point roof off
  (`SOLAR_POINT_ROOF=0`, `street_photo`: the photo-reading model leads on
  the 10 roofs that have one): real-edge clicks met 4 of 7 (round 4 marks)
  and 1 of 14 (round 3), both roofs once ticked right changed; by the
  agent's eye not clearly better on #4729286. Not sent as a round.
- **21 Nov: round 3 marks (106 spots, 46 comments) and round 4: one line
  between faces.** Marks in `data/fault_marks/street_r3.json`. What the
  comments say, by count of roofs: doubled or tangled lines (7), outline off
  the photo roof (6), balcony or deck drawn as roof (4), missed hips and
  ridges that are plain in the photo (4), obstructions missed (15 spots) or
  far too large (1). Measured: a "doubled line" is two near-parallel edges of
  different faces 0.08-1.0 m apart over 1 m or more; 47 pairs on the round 3
  street, on every roof marked for it, none on five roofs not marked for it.
  `src/face_weld.py` (on by default, `SOLAR_WELD_FACES=0` off): a lapped
  edge is cut, a gap between faces under 0.9 m goes to the face beside it.
  Street round 4 (`street_r4`, built with `SOLAR_KEEP_UNREAD_FACE=1` like
  round 3): 47 pairs -> 10; panels 474 -> 506. Drawn-roof benchmark (179,
  blind, run before the spike tidy): line F 0.629 -> 0.639, roofs with lines
  right 88 -> 92, faces right 43 -> 42, panels 20,335 -> 20,586 (drawn
  19,370). Against the marks nothing else moved: ridges 2 of 6, obstructions
  over 0 of 4, missed obstructions 0 of 17 and 2 of 15, real roof edge 2 of
  14. Seen on #4729288, not measured: the oversized obstruction is gone and
  a panel now sits on the small object it was drawn around. Not touched:
  outline against the photo, balconies (flat faces well below the main roof),
  missed hips, sliver faces under 1.7 m (the 10 pairs left are mostly these),
  obstructions. Sheet `data/preview/cases/street_r4/`, marking page
  `data/preview/cases/mark_street_r4/`.
- **21 Nov: how fault marks become rules.** `tools/mark_faults.py` now
  has `measure` (every panel on the marked roofs measured the same way,
  marked or not; per fault, the measurement and threshold that takes every
  marked panel and the fewest unmarked) and `score-all` (a rebuilt street
  against every marks file so far). The page groups faults into five
  categories, adds "real roof edge is here" (scored: the drawn outer edge
  within 0.5 m of the click) and comments pinned to a spot. On the v85
  marks (484 panels, 35 marked): "should not be here" separates on face
  width (<= 1.63 m takes all 18 and 5 of 449 unmarked), which is the round 1
  rule; over a ridge, over an obstruction and off the roof do not separate
  on anything the snapshot holds (best: 104, 155 and 62 unmarked caught), so
  those need the returns and the photo measured at each mark before a rule.
  55 of the 68 line marks sit within 0.5 m of the outer edge. Open: add
  LiDAR and photo measurements to `measure` (runs on the VM); a second
  street of another kind as the check that rules hold where they were not
  tuned.
- **20 Nov: test street round 3 and the drawn-roof benchmark.** Benchmark
  (179 drawn roofs, blind): rounds 1-2 change no face on any of them (line
  F 0.629, 88 roofs with lines right, both runs; panels 20,422 -> 20,335):
  no harm, and no measured gain, because the form swap never met a reading
  there. `SOLAR_KEEP_UNREAD_FACE=1` (a point-reading face that is not one
  plane stays bare instead of being recut by residual fill): line F 0.629,
  lines right 88 -> 87, panels 20,335 -> 19,605 (drawn total 19,370), 18
  roofs changed, two large roofs lose most panels (#5372220 858 -> 481,
  #4747637 419 -> 101). On the street it changes four roofs, clears the
  stray triangles at #4729452 and the deck row at #4729292 (6 of 7 "off
  the roof" marks). Left OFF in the code: mixed on the drawn roofs. Shown
  to the owner as round 3 with a fresh marking page
  (`data/preview/cases/mark_street_r3/`, before/after
  `data/preview/cases/street_r3/`); it goes on, perhaps for homes only,
  if the owner's marks say so. Still open: outer edges (35 marks: outline
  against the photo), ridge and obstruction marks, missed obstructions.

- **20 Nov: test street round 2 (roof lines).** Cause found for the
  staircase ridge at #4750879: `structured_roof.maybe_structured` swapped
  the point reading's nine straight faces for a "wings" form with 26- and
  30-corner faces. A reading now keeps its lines there as it does in the
  reshape stages (60c476d3; `SOLAR_FORM_OVER_READING=1` swaps as before).
  On the street it changes #4750879 and #5371242 only. The 68 line marks
  split 35 on the outer edge (outline off the roof in the photo: decks and
  pergolas inside the outline, and the photo's lean), 30 on inner lines,
  3 away from any line. Seen in the LiDAR evidence renders
  (scratch `evidence.py`: photo, candidate lines, returns by plane),
  unjudged: #4729452's reading has two faces the build drops (plane inlier
  0.15 and 0.22 over a flat roof and pergola) and residual fill replaces
  them with stray triangles; #4729286 and #4729550 have the outline 1 m or
  more off the photo roof. `mark_faults.py score` cannot judge a moved
  line (a line 0.3 m off still lies within 0.5 m of the mark): line
  changes go back to the owner on a fresh marking page. Drawn-roof
  benchmark before/after running on the VM (`~/mb_before.score`,
  `~/mb_after.score`). Renders `data/preview/cases/street_r2/`.

- **20 Nov: test street round 1, scored against the owner's marks.** Marks
  (`data/fault_marks/street_v85.json`, 127 on 17 of 19 roofs, 2 roofs marked
  right): roof line or edge wrong 68, should not be here 18, obstruction not
  marked 17, off the roof 7, panels should go here 7, over a ridge 6, over
  an obstruction 4. Loop: `tools/street_loop.py <label> ~/street_cases.json`
  on the VM (reproduces v85 exactly at baseline), then
  `tools/mark_faults.py score`. Round 1 (fa93a3d9): no panels on a face
  under 1.7 m wide (`NARROW_FACE_M`), and height-rule drops that lie on
  their face's plane go back (`gate_panels.restore_on_plane`). Score: 18 of
  18 "should not be here", 1 of 7 "panels should go here", both right roofs
  unchanged; nothing else moved. Unmarked side effects for the owner to
  judge: #4729550 -2 and #4729292 -3 panels (faces 1.4 and 1.5 m wide).
  Renders `data/preview/cases/street_r1/`. Not in a build yet. Open, in
  order of marks: roof lines (68; the reading itself), missed obstructions
  (17; vents, skylights, a ridge strip), off the roof (7; six on a 2.2 m
  face over a deck at #4729292), ridge (6), remaining "panels should go
  here" (6; faces left empty at #4729287, #4729764).

- **20 Nov: fault marking page.** `tools/mark_faults.py page <out> <snapshot>`
  draws every panel of a snapshot as a clickable shape on the 0.05 m photo;
  the owner tags panels (over a ridge, over an obstruction, off the roof,
  wrong way round, stray, other) and pins spots (panels should go here,
  obstruction not marked, marked obstruction is not one, line or edge
  wrong). Marks carry the panel index and NZTM coordinates; save pasted
  marks as `data/fault_marks/<label>.json` (`mark_faults.py read`). First
  page: the 19-roof test street, `data/preview/cases/mark_street_v85/`
  (serve with the `solar-map-static` preview, port 8010). Next: a scorer
  that re-lays the street (`tools/layout_ab.py --ids`) and counts marks
  resolved, so each rule change is judged against the marks.

- **20 Nov: small test street for panel placement.** Sunrise Lane (17 roofs,
  frankton_arm) plus 26 Earnslaw Terrace and 84 Panorama Terrace: 19 roofs,
  refined until the owner calls each right, then widened. Baseline renders
  (v85): `data/preview/cases/street_v85/`. VM working folder `~/streettool`
  (cases file `~/street_cases.json`); per-roof re-layout with
  `tools/layout_ab.py frankton_arm --ids ...`. Four v85 reports logged as
  cases: #4740972, #4750879, #4729452, #4729434. Faults seen in the
  baseline, unjudged: arrays left ragged where the LiDAR gate and the
  obstruction mask remove single panels; panels across ridges where face
  lines sit off the photo ridge; a portrait row on a narrow strip face;
  panels past the eave where the outline is wider than the roof; vents not
  marked.

- **20 Nov: v85 published past the failed gate, on the owner's go-ahead.**
  `gs://solar-potential-map-tiles/v85/`, main 252e05d2. Still open from the
  gate: point-roof faces that end with no panels (#4732192, #4751244 and
  seven more zeroed roofs), 77 roofs down over 30% not yet judged.

- **19 Nov: Queenstown rebuilt (v85 candidate), gate FAILED, not published.**
  Build 01:23 to 07:44 UTC at 2e081948, no stage failed; VM up 6 h 51 min,
  stopped. Gate against v84: 9 roofs lost every panel, 77 lost over 30%,
  2 newly withheld, panels on the map -0.4%. Renders, v84 beside v85, one
  3600 px image per roof: `data/preview/cases/cases_v85/` (54 reported
  roofs; 7 changed layout) and `data/preview/cases/gate_v85/` (the 9 zeroed
  and the 15 largest drops). Seen in four of the gate renders, unjudged:
  two big drops come from a reader roof that marks skylight strips and a
  terrace as no-go; two zeroed roofs (#4732192, #4751244) have point-roof
  faces drawn and no panels placed. Next: find why a point-roof face ends
  with no panels (all nine zeroed have no reader file on the four checked),
  fix generally, rebuild only the affected regions, then ask about
  publishing.

- **RULE: the paid reader is not the production method (owner, 19 Nov).**
  Reading every Queenstown house (about US$1,800) is ruled out, and the
  method must scale nationally at compute cost only. The reader supplies
  training labels and evaluation samples in small batches. The roughly
  1,050 readings already bought are the label set for a local model
  (`data/models/face_regions_v3.pt` was trained on far fewer and is
  untested outside central Queenstown). Next: retrain the local model on
  all of them, hold some out, and put it beside the reader and the point
  roof on the reported roofs (`tools/cases_sheet.py`).

- **Compute costs reviewed (19 Nov).** Both stored 600 GB disk images
  deleted on the owner's instruction (`solar-vm-20261019`, `solar-worker`;
  about US$35-45 a month at list price): `tools/vm_start.sh --clone` needs
  `tools/fleet.sh image` run again first. Open, largest first: rebuild only
  the roofs a change touches (any hashed-code change marks all 23 regions
  full, 6.5 h); a small machine type for light jobs through the capped
  start script; the one-core stages before the first region (plan took 38
  min on 18 Nov); a cheaper reader (cheaper model, or only roofs whose
  point roof fails a check), to be trialled on about 50 houses; idle stop
  30 to 10 min. Buckets are under 9 GB in all.

- **Reported roofs are logged and redrawn every version (19 Nov).**
  `data/roof_cases.json` now holds 54 roofs (16 added from the owner's v83
  and v84 reviews; it had lapsed since 8 Nov). After every build:
  `tools/cases_sheet.py snap <label>` then `sheet <out> <previous> <label>`
  gives one 3600 px image a roof, previous version beside new, over the
  map's photo at zoom 21, and an index page; send it with the gate result.
  Baseline: v84, `data/preview/cases/cases_v84/index.html` (53 roofs; the
  Wanaka case #4727237 is outside the kept Queenstown layouts). Snapshots
  are on the VM under `~/casetool/data/case_snapshots` until the build
  ends and the checkout can be synced. A v84 roof led by a photo reading is
  drawn at the shift on file, which can differ from the map by its
  reading's slide.

- **Queenstown build with the reader roofs launched (19 Nov, VM
  `~/qt_build3.out`).** The 23 point-face regions at 2e081948: 394
  confident reader readings copied into the VM's `data/vision_faces`
  (379 from the 502-house batch, 15 from the two streets; 658 to 1,051
  files), the reader leading, the slide bound and the thin-point rule.
  v84's layouts and shifts are kept in `~/v84_layouts` for the before/after.
- **OPEN: the slider reaching every face needs the map page too.** Laying
  panels on away-from-sun faces and ranking them last (as pocket panels
  are) is not enough on its own: the map's default for a home is
  `fill_order <= 28` and for anything else every panel
  (`rooftop-solar.html` `withinSize`, `emit_region._panel_areas`), so a home
  with fewer than 28 sunny-side panels and every non-home would show the
  shady-side panels by default, and `derive_solar_potential` and
  `bake_density_deciles` would count them in the default totals. It needs
  a shipped flag on those panels that the default sizing, the totals and
  the card's slider all read. Not in this build.

- **The 502-house reader batch is back (19 Nov).** 489 readings, 13
  failed, US$85.56 ($0.175 a reading returned; the 29-house batch was
  $0.14). The reader rated 387 (79%) at 0.5 or over, median 0.55, 4 under
  0.3; 379 became a roof on ingest (`~/reader_q500_faces` on the VM, not
  yet in `data/vision_faces`). 40 of those, drawn at random, beside v84:
  `docs/review/reader_q500_sample_1..5.jpg` (awaiting the owner's
  verdict). Agent's reading of 16 of the 40: the reader's outline sits on
  the eaves and its faces follow the ridges on all 16, and it is at least
  as good as v84 on each; v84 was already close on about half. It marks
  existing solar arrays and skylights as obstructions. At this rate all
  10,280 eligible Queenstown houses would cost about US$1,800 and give
  about 8,000 confident roofs.

- **Owner's verdict on the two-street trial (19 Nov): the reader looks
  better than live.** Acted on: (1) `vision_roof.reader_leads` again lets
  the reader lead wherever it has a reading (18ebc5f0; the 12-face limit
  stays as `SOLAR_READER_LEADS_OVER_FACES`, off); (2) 502 random
  Queenstown houses sent to the reader as 23 batches (outline 80-400 m2,
  not held back, no markup, no reading yet, shared over the 23 regions by
  their number of such houses, seed 41; 10,280 houses are eligible in
  all). Crops, `picked.json` and each folder's `batch.json` are in
  `data/reader_trials/reader_q500/` on this Mac; collect with
  `src/vision_roof.py batch-collect <folder>`. Estimate US$85 at the
  tool's $0.17 a roof; the 29-house batch came to $0.14 a roof. Not yet
  done: ingest on the VM (the slide onto the LiDAR needs the returns),
  copy the 14 confident two-street readings and these into
  `data/vision_faces` there, rebuild. Reading all 10,280 eligible houses
  would be about US$1,450 at $0.14: owner's decision. Also waiting for the
  next build: the slide limit, the thin-reading rule, and panels on every
  face for the slider (23 Wakatipu Heights; not written).

- **Paid reader on two streets, beside v84 (19 Nov;
  `docs/review/reader_vs_live_19nov_1..4.jpg`,
  `tools/experiments/reader_vs_live.py`; awaiting the owner's verdict).**
  All 29 buildings of 40 m2 or more on Wakatipu Heights and Bolton Lane
  (none held back), `claude-fable-5-2`, effort high, Batch API: 29
  readings, US$4.01 (about $0.14 a roof). The reader rated 14 at 0.5 or
  over and 15 under (deep shadow, trees). Readings kept at any confidence
  for the sheets (`--min-confidence 0`), in a trial folder on the VM
  (`~/reader_streets_faces`), not in `data/vision_faces`; crops and raw
  readings in `data/reader_trials/reader_streets/`. Agent's reading:
  reader clearly better than v84 on about 17 (1, 3, 5, 6, 8, 10, 12, 15,
  17, 20, 22, 23, 25 = 33 Wakatipu Heights, 26 = 35, 27 = 37, 28, 29);
  poor on about 10 (2 = 5 Bolton Lane, half the building unread; 4, 7,
  9, 11, 14, 16, 18, 19, 21, 24), 8 of them rated under 0.5 by the reader
  itself. So its confidence sorts good from bad here, and a reading at 0.5
  or over beat the point faces on simple roofs too: the "reader leads only
  over 12 faces" rule of 18 Nov (`vision_roof.reader_leads`) needs
  revisiting once the owner has judged these.

- **Owner's review of v84 on the live map (19 Nov): seven more failures on
  two streets, none fixed.** Wakatipu Heights 23 (#4751005: the south face
  bare, the slider stops at 27 panels; owner: the default may sit near
  14 kW but the slider must reach every place a panel fits), 33 (#4751072:
  panels off the roof and across a step), 35 (#4751237: panels the wrong
  way round across the hips), 37 (3 panels on a large roof); 1/3 Bolton
  Lane (outline and roof lines well off the photo); 5 Bolton Lane (panels
  over obstructions and empty space, scattered). The three Wakatipu
  Heights roofs traced are point readings of 2-3 faces with a fitted edge
  (frankton_arm_lake); the others are not traced. One street, nearly every
  house wrong: the rules added since v82 have not made ordinary houses
  right.
- **The v84 losses traced (19 Nov): thin scans.** #4747990, #4738759 and
  #4738589 have a one-face point reading with no fitted edge that v84 put
  first; v83's other reading (8, 2 and 4 faces) drew them well
  (`docs/review/thin_point_19nov_v83.jpg` against `thin_point_19nov.jpg`).
  #4723372 was slid (2.5, 1.5) m, further than a photo can lean on a
  single-storey house, and the photo check kept it. Two rules, committed
  (c4356a60), fast tests pass, not in a build: a slide longer than
  0.4 m per m of roof height plus 0.5 m is dropped
  (`point_roof.write_faces`; #4723372 now unslid); a one-face point
  reading with no fitted edge gives way to a later reading of two faces or
  more (`roof_partition.selected_doc`; the three now lead with the other
  reading). Tried and dropped: choosing between the two readings by which
  agrees with the photo better, right on 7 of 12 known cases
  (scratch `pick.py`).

- **v84 is live (19 Nov): published on the owner's instruction although
  the gate failed.** Next: trace the three clear losses (#4723372,
  #4747990, #4738759) and look at a sample of the leans the neighbours'
  median replaced. The entry as written before publishing:
- **Queenstown build with the checks and the new reading order is built and
  NOT published (19 Nov, `point-roof` 7f9ac465; served set on the VM and
  pulled to this Mac's `data/`).** 23 regions in 6 h 28 min; panels
  1,327,680 -> 1,329,719. Gate against v83 FAILED: 2 zeroed (5 and 6
  panels: one under trees, one on a cleared site), 16 big drops, none
  newly withheld, 10 of 38 case roofs changed
  (`docs/review/gate_v84_{drops,cases}.jpg`). Agent's reading of the drops:
  clear losses on good roofs #4723372 (77 -> 17, faces drawn off the
  roof), #4747990 (58 -> 21), #4738759 (57 -> 26); partial on #4738589,
  #4742844; the rest more faces or a building site. Causes not traced.
  Same houses, v83 beside this build: `docs/review/build84_v83_1..6.jpg`,
  `build84_new_1..6.jpg`: 3 Kerry Drive, 7 Leeds Lane and #4721959 now on
  their roofs; 46 Goldfield Heights and 50 Andrews Road better; 9 Kent
  Street loses its curved corner. The lean check replaced 60 leans in the
  town centre and 118 in Frankton Arm (about one roof in ten there): few
  of those were looked at. To publish: `.venv/bin/python
  tools/publish_served.py 84`, then `site-config.js` on main to v84
  (owner's go-ahead needed past a failed gate).

- **Slide check, lean check and a new reading order are in the build
  (18 Nov, `point-roof` 7f9ac465; Queenstown build running, not live).**
  (1) `point_roof.write_faces`: a slide onto the returns of 1 m or more is
  kept only when its roof matches the photo at least as sharply as the
  unslid roof; the 1.5 returns/m2 cut-off is removed. (2)
  `register_imagery._point_leans`: a lean at the search limit, or over
  0.2 m per m from the median of 4 or more sharp neighbours within 150 m,
  takes that median. (3) `vision_roof.reader_leads`: the paid reader leads
  only a roof it reads as more than 12 faces; `selected_doc`,
  `build_keys.reading_hash` and the drawing shifts follow it. Fast tests
  pass. NOT built in from the experiment: each corner moved by its own
  height (the map still moves a building as one piece; `emit_region.py`
  has someone else's uncommitted work in this checkout) and walls snapped
  to photo edges (moved few walls, little). Not done: the owner's
  lone-panel rule (the cut is by `fill_order` in the map page and
  `emit_region`), balconies, roofs built since the survey.

- **Fused roof edge: two checks added after the owner's verdict (18 Nov).**
  Owner on the 40-house sheets: fused looks better, some way off (#4721959,
  2.6 m off its roof). Cause: its lean came out at the corner of the search
  (0.4, -0.4 m per m), on the building's own shadow edge. Added in
  `tools/experiments/fused_edge.py`: (1) a slide onto the returns of 1 m or
  more is kept only when the roof it gives matches the photo at least as
  sharply as the unslid roof; (2) a lean at the search limit, or over
  0.2 m per m from the median lean of the sharp roofs within 150 m, takes
  that median (no lean when there are too few neighbours). Rerun on the
  same 40 plus 3 Kerry Drive (sheets replaced, `fused_vs_live_18nov_1..6`;
  numbering moved by one after house 5): 7 of 41 caught: slides dropped on
  5, 6 (3 Kerry Drive, 2.9 m), 8 and 11; lean replaced on 13, 20
  (#4721959) and 22. Agent's reading: 20, 6, 5 and 8 now sit on their
  roofs. Not yet in the build.

- **Fused roof edge beside v83 on 40 random unmarked houses (18 Nov,
  `tools/experiments/fused_vs_live.py`, eight regions, five each,
  `docs/review/fused_vs_live_18nov_1..5.jpg`; awaiting the owner's
  verdict).** 38 of 40 got a fused edge; 33 and 38 have no faces from the
  returns (built since the 2021 survey). Agent's reading: fused clearly
  better on about 10 (3, 7, 12, 13, 16, 22, 23, 34, 39 and 2: v83 drew
  nothing on 3, 22, 23 and 34), much the same on about 24 (v83 already has
  point faces and the roof edge there), fused worse or absent on about 6
  (33 and 38 nothing; 19 slid off its roof by the slide onto the returns,
  as 3 Kerry Drive; 10, 37 and 5 odd faces or edge). Open: a guard on the
  slide onto the returns; what a roof with no point faces falls back to;
  balconies and other no-go areas; panels on the fused roof.

- **Fused roof edge: surveyed outline + returns + photo (18 Nov,
  experiment, `tools/experiments/fused_edge.py`,
  `docs/review/fused_edge_18nov_{1,2}.jpg`; awaiting the owner's verdict).**
  Owner's direction: the LiDAR roof edge reconciled against the photo and
  the outline together. Per building: point faces, each wall moved to where
  the returns stop (`roof_edge`), every corner moved by the lean times its
  own height (`photo_lean.leaned`), then each wall slid up to 0.8 m onto
  the photo edge along it when one stands out by 3 robust standard
  deviations. On the three houses and nine of the owner's v83 failures,
  agent's reading: on the roof with straight edges and sensible ridges on 8
  (36 Stanley Street, 15B Frankton Road, 1 Shotover Street, 7 Leeds Lane,
  9 Kent Street, 9 Vancouver Drive, 32 Highview Terrace, 50 Andrews Road);
  poor on 4: 3 Kerry Drive (the slide onto the returns, -1.5, 2.5 m, is
  wrong), 46 Goldfield Heights and #4729407 (changed since the 2021
  survey; balconies not separated), #5371259 busy. The photo snap moved
  few walls and little: most of the gain over the live map is point faces
  + roof edge + lean per corner being used at all, where v83 used a photo
  reading or markup placed by a photo-to-photo shift.

- **Method survey and a photo-outline prototype (18 Nov; nothing in the
  build).** Owner asked for a better way that scales.
  *Survey (agent web research, primary sources read by the agent, not
  re-checked here):* (1) `roofer`, the 3DBAG engine (GPL-3.0, v1.0.0 Apr
  2026, CLI + Python), reconstructs roof planes from classified LAS plus
  one roof polygon per building; run on about 10.8 M Dutch buildings at
  about 10 pts/m2; it does NOT correct a polygon that is off the point
  cloud, and reports per-building RMSE, no-data share and a
  point-cloud-unusable flag. No published run outside the Netherlands.
  (2) Google Solar API: Queenstown, Frankton, Arrowtown, Wanaka, Hawea
  and Cromwell are in none of its coverage files (6 May 2026); roof
  segments are bounding boxes; results may be cached 30 days: not usable.
  (3) Otago Regional Council (June 2026): region-wide LiDAR, first
  Queenstown-Lakes datasets public from late 2026. (4) Roof planes from
  photos alone: best published AP50 about 0.57, no released weights.
  (5) Outline-from-photo models with open weights and licences: Pix2Poly,
  HiSup (MIT), FFL (BSD-3).
  *Prototype (`tools/experiments/photo_outline.py`, SAM ViT-B already on
  the Mac, box prompt from the surveyed outline, untuned;
  `docs/review/photo_outline_18nov_{1,2}.jpg`), agent's reading on 12
  roofs:* good on about 7 (9 Kent Street with its curve, 36 Stanley Street
  on the eaves, 50 Andrews Road without its deck, 46 Goldfield Heights
  with the part the surveyed outline lacks); leaks onto ground-level
  surfaces on 4 (car parks, paths, decks); balconies not separated; edges
  ragged. Leaks are all onto surfaces the returns put at ground height.
  *Design this points to:* roof polygon = photo mask cut by the returns'
  roof-height footprint (photo wins where the two disagree, flagged);
  planes from the returns inside it (`roofer` or `point_roof`); the
  surveyed outline only names the building. Next: `roofer` on the three
  houses against `point_roof` (needs the owner's OK to install it).

- **Owner's review of v83 on the live map (18 Nov): ten failures reported,
  none fixed yet.** What the build held for each (VM, 18 Nov):
  - *3 Kerry Drive #4735154* (outline and panels off the roof): point
    faces, slid onto the returns by (-1.5, 2.5) m by `point_roof.register`
    on a multi-level building; lean sharpness 0.8. The surveyed outline,
    unslid, fits the photo better. Same on v82.
  - *7 Leeds Lane #4750959* (outline, ridges and panels wrong, a diagonal
    run of panels): led by a paid photo reading, placed by the
    photo-to-photo shift (1.3, 0.1) m. Its point faces with the roof edge,
    at their own lean (0.69, -0.49), sit on the roof with the hips right
    (agent's reading of `roof_edge_sheet`).
  - *9 Kent Street #4735373* and *9 Vancouver Drive #4751255* (a lone
    panel): the map shows panels by `fill_order` up to the slider or the
    14 kW home cap; the order does not keep the shown set in whole arrays,
    so the cut strands one panel. Owner's rule: when the cap would add a
    single panel, stop one short or go one over, to a whole array.
  - *32 Highview Terrace #4729348* (outline about 1.5 m off): point faces,
    no slide; not traced further.
  - *#4729407 Kelvin Heights* (panels over balconies; flagged "roof may
    have changed"): two point faces, 362 + 57 panels, 2 obstructions.
    Owner: read what a person sees in the photo, LiDAR or not.
  - *50 Andrews Road #4729783* (one face panelled, room for more): not
    traced.
  - *46 Goldfield Heights* (outline nowhere near the building) and
    *#5371259* (a long roof cut into dozens of slivers): not traced.
  Owner's direction (18 Nov): rely less on the surveyed outline and more
  on the photo itself for the outline and for where panels cannot go.
  That is what the paid photo reader does (`src/vision_roof.py`; 13 Nov
  pinned notes had point-roof houses right on 2 of 24); it has read 563
  roofs, costs about US$0.17 a roof by batch, and its API credit is spent.
- **The 26 big drops on roofs with the new edge are the panel packer's
  thresholds, not the edge.** #4721870 (flat, 9.0 x 19.7 m): the surveyed
  rectangle packs 70 at the tight edge gap; the fitted edge is 0.12 m
  shorter, ten columns no longer fit, and the wide edge gap (0.4 m,
  `EDGE_GAP_KEEP_FRACTION` 0.75) then keeps 48 of 63 = 0.76 and wins.
  Searching both grid phases together changed nothing and was not kept.
- **Round joins in `extend_to_edge` replaced by mitred ones** (a
  rectangular face had come out with 104 vertices); not in a build.

- **v83 is live (18 Nov): published on the owner's instruction, to judge
  on the map, although the gate failed.** Hour cap: the owner said the
  monthly hours may be raised (18 Nov); not yet raised. The entry as
  written before publishing:
- **Queenstown build with the roof edge is built and NOT published (18 Nov,
  `point-roof` a41dc41e; the served set is on the VM and pulled to this
  Mac's `data/`).** 23 regions rebuilt in 6 h 12 min on one VM; the map's
  panels 1,287,611 -> 1,327,680. Gate against v82 FAILED: 5 zeroed (5-7
  panels each: small buildings under trees), 38 big drops, 1 newly
  withheld, 13 of 38 case roofs changed. Renders, before and after:
  `docs/review/gate_v83_{zeroed,drops1,drops2,cases}.jpg`. Of the 38
  drops, 26 are point roofs with the new edge and 12 are roofs under 1.5
  returns/m2 that lost their point faces and fell back to another reading
  (#5371543 74 -> 12, #4718798 78 -> 42 are clear losses on good roofs).
  Publishing a failed gate needs the owner's go-ahead. To publish:
  `.venv/bin/python tools/publish_served.py 83`, then `site-config.js` on
  main to v83. The sparse-roof rule wants replacing before the next build:
  keep the point faces and drop only the slide onto the returns.

- **Roof edge from the returns is in the build (17-18 Nov, `point-roof`
  a41dc41e; Queenstown build running, not live).** `src/roof_edge.py`
  (moved from experiments): point faces run out to the fitted edge, the
  doc carries it as `outline`, `outline_fit.fitted_outlines` uses it.
  Three things found on the way, each from a four-suburb build (town
  centre, Fernhill, Kelvin Heights, Hanley's Farm):
  (1) the outline now follows the reading that gives the faces: a
  photo-traced outline had clipped point faces on about 350 of 1,270
  town-centre buildings; (2) a roof under 1.5 returns/m2 (built since the
  2021 survey) is not read from the returns; (3) walls are not fitted on
  sparse roofs (strip expects under 10 returns), so about one point roof
  in three still has the surveyed outline (roof edge used: town centre
  605 of 818 point roofs, Hanley's 437 of 551, Kelvin Heights 554 of
  1,058, Fernhill 1,192 of 1,278). Same 20 houses before and after:
  `docs/review/roof_edge_before_1..3.jpg`, `roof_edge_after_1..3.jpg`.
  Agent's reading: better on about six (edge reaches wings and eaves the
  surveyed outline missed; one house 2 m off now on its roof), same on
  most, five town-centre roofs unchanged because a photo reading leads
  them, one rebuilt-since-the-scan house wrong both times. Awaiting the
  owner's verdict.
- **While this is worked on, only Queenstown is rebuilt** (owner, 17 Nov):
  the 23 regions with point faces. Wanaka, Hawea, Cromwell and the rest
  stay on the map as v82 built them.
- **Still flat:** the map moves a whole building by its lean at mean
  height; the three-house images moved each corner by its own height. On
  a house the difference is about 0.1-0.2 m; on a tall building more.
- **Not looked into:** why Kelvin Heights fits an edge on only half its
  point roofs when 57 of 64 random houses over 60 m2 fitted.

- **40 random unmarked houses as v82 draws them (17 Nov,
  `docs/review/placement_v82_1..5.jpg`, `tools/experiments/placement_sheet.py`;
  awaiting the owner's verdict).** Yellow surveyed outline, red faces, cyan
  panels, at the shift on file. Agent's reading, not a measurement: about
  half sit on the roof with sensible lines; the largest group of misses
  (about a quarter: 11, 12, 14, 15, 19, 21, 22, 31, 34, 36, 40) is a roof
  whose real edge is not the surveyed outline (eaves beyond it, a wing
  missing, a different shape), which no slide can fix; about six are the
  right shape slid by 0.5-1 m (5, 9, 17, 26, 28, 38); about four have
  wrong inner lines (18, 20, 32, 39). **The roof edge from the returns and
  `extend_to_edge` (owner preferred it on the three houses) is still not
  in the build: that is the next thing to build.**
- **Regions with no point faces at all:** Cromwell east and west,
  Bannockburn, Arrowtown hills, Glenorchy (both), Kingston, Kinloch: about
  6,500 buildings on the older method; Arrowtown East has them for 167 of
  416. Cause not looked into.
- **Photo placement now runs for every roof with point faces**
  (`register_imagery._lean_pass`, not yet in a build). It had run only over
  buildings the photo-to-photo match measured. On 15 random Wanaka and
  Hawea houses the lean reads 0.0-0.2 m and the roofs already sat right, so
  this was not the cause of the misses there.

- **Placement on the photo, checked 17 Nov (v82 live).** By eye on the live
  map, four suburbs: most roofs carry their panels, but in every view one or
  two houses have panels over an eave or across a ridge by 1-2 m. Test
  (`tools/experiments/lean_neighbours.py`, 37 marked pilot roofs whose point
  lines match the markup at F >= 0.6, truth = best slide of lines onto drawn
  lines): no slide 0.71 m median error; the roof's own lean (the build's
  rule) 0.21 m, 59% within 0.3 m, 75% within 0.5 m, 2% over 1 m; the
  neighbours' median lean x own height 0.57 m, 18% within 0.3 m; own
  reading with the prior centred on the neighbours' lean, same as own.
  Pooling a lean over neighbours is DROPPED (second time it has lost). Where
  the lines are right the placement is within 0.5 m on three roofs in four,
  so the misses seen on the map are more likely roofs whose lines are wrong
  than roofs put in the wrong place. Not yet measured: what share of
  unmarked houses that is. Next: a sheet of ~40 random unmarked houses,
  faces and panels over the map photo, each miss sorted into wrong lines /
  wrong place / panel over the edge.
- **Point fallback is NOT live.** The full re-lay was held on 17 Nov: 178 of
  205 VM hours used, one re-lay costs 12-16, and any further `src` fix needs
  its own re-lay, so the fallback (3 roofs regained) waits to ship with the
  next roof fix.

- **v82 is live (17 Nov 01:40 UTC): marked town-centre roofs that borrowed
  a neighbour's shift are placed by their own lean.** 19 Camp Street
  (#5372566) was drawn 2.3 m off its roof on v81: its photo-to-photo match
  was weak, it took its neighbours' 1.0 m east, 0.7 m south, and its own
  leans give 0.98 m west, 0.56 m north (`register_imagery._point_leans`).
  Seven marked pilot roofs moved; the gate passed against v81 with nothing
  zeroed, dropped or withheld; checked on the live map. Applying the lean
  difference to every marked pilot roof was tried first and dropped: of the
  8 that moved most, 3 looked clearly worse by render (leans under 3.5
  sharpness in one photo). Other regions built with the commit before; the
  rule changes nothing there (their markup is drawn on the map's photo).
- **The 36 roofs v81 left with no panels are three groups, none fixed.**
  6 are under the 0.45 confidence gate on point-roof faces (#4718821 0.25,
  #4738149 0.42, #5372248 0.37, #4749869, #5374014, #5372361); 7 are
  `too_small`; 23 carry `low_confidence` only as the fallback label: the
  layout places a few panels and the panel gate drops them (#4737116 placed
  7, #4748214 placed 3, rebuilt alone with `tools/layout_ab.py`). **The
  first group has a rule, built and not yet in a district build
  (17 Nov, `SOLAR_POINT_FALLBACK`, build_layout_geojson POINT FALLBACK):**
  a roof whose point faces fall under the confidence gate is built again
  from the next reading and that build kept when it clears the gate. The
  six roofs rebuilt alone on the VM, rule off and on (panels before the
  panel gate): #4738149 0 -> 85 (confidence 0.42 -> 0.85), #4718821 0 -> 49
  (0.25 -> 0.76), #5372248 0 -> 39 (0.37 -> 0.81); #5372361 clears the gate
  (0.86) but is 25 m2 and takes no panel; #4749869 and #5374014 have no
  other reading and stay withheld. How many roofs it changes district-wide
  is unmeasured until the next full re-lay. A roof that falls back keeps
  the photo lean of its point faces as its drawing shift
  (register_imagery), not its fallback reading's slide: unchecked. The
  second and third groups have no rule yet.
- **v81 is live (17 Nov 00:09 UTC): the point roof and the photo lean on
  all 35 regions.** 32,838 buildings, 1,287,610 panels (v79: 1,238,166).
  Built from `point-roof` at a7acbaeb on four machines in 4 h 6 min
  (19:29 to 23:35 UTC 16 Nov): the build VM on the four Wanaka-area regions,
  three n2-standard-16 spot clones (`tools/vm_start.sh --clone`, branch
  `vm-spending-limits`, image `solar-worker`) on 9, 9 and 13 regions; each
  clone uploaded what it wrote to
  `gs://solar-potential-map-data/split_v81/<clone>/` and deleted itself; the
  shares were unpacked on the build VM, then `combine_regions.py`.
  - **Gate failed and was reviewed by render**, not judged against markup:
    36 roofs lose all panels, 140 lose over 30%, 14 case roofs changed
    (`docs/review/gate_v81_*.jpg`: 14 zeroed, 54 drops, 14 cases rendered).
    The zeroed roofs looked at (4718821, 4738149) have well-drawn faces and
    are withheld by the confidence stage as `low_confidence` (0.25, 0.42):
    the confidence score has not been checked against point-roof faces.
    Drops looked at lose a whole face (5370629: an 18 degree face toward
    155 degrees gets none). Both are open.
  - **The clones had no LINZ key** (`add_addresses` failed on all 31 of
    their regions); addresses and emit were re-run on the build VM. A clone
    job needs the key from Secret Manager or the `.env`.
  - **Limits found.** The fleet (`tools/fleet.sh`) could not be used: no
    queue exists in the bucket, `up` asks for a 400 GB pd-balanced disk
    (image is 600 GB, SSD quota 500 GB), and `src/build_region.sh` runs the
    layout with `--skip-done`, which skips a re-lay on old markers. c2d spot
    had no capacity in zone -a. The CPU quota (`CPUS_ALL_REGIONS`) was 32
    and was raised by the owner. Clone limits (6 alive, 12 h each, monthly
    cap counting live clones) are in `data/vm_budget.json` on that branch;
    the VM-start hook also blocks `instances create`, the fleet's `up`,
    bulk create and instance groups.
  - **Still to do:** merge `point-roof` into main (main serves data its code
    did not build; draft PR #67 is behind the branch); re-record the golden
    and synthetic references on the VM; delete `split_v81/` and the
    `solar-worker` image when no longer wanted; v80 was never served.
  - The first launch of this build was lost for ten hours to a watcher
    whose `pgrep -f` matched its own ssh command; `tools/watch_vm_build.sh`
    replaces it.

- **The lean holds on the map's own photo, on regions it was never tuned
  on (16 Nov, VM, `tools/experiments/lean_check_regions.py`).** 75 marked
  roofs in 22 regions outside pilot, traced on the map's photo, point roof
  scored against the markup's faces and strokes at 0.3 m: as placed
  median 0.31, 12 roofs at 0.7 or over; leaned 0.64, 32-33 roofs (prior
  0.5 / 1.0 / 1.5: 33 / 32 / 33); with the markup's own best slide 0.69,
  37. The slide there is a median 0.56 m, p90 1.05 m. Pilot on the same
  run: 5 -> 28 (prior 1.0), 32 with the best slide. `SOLAR_LEAN_PRIOR`
  stays 1.0. The VM had no PyMaxflow (`point_roof`'s graph cut): installed
  1.3.2, the Mac's version, and declared it in `requirements.txt` and the
  lock. `point_roof` gives one roof 180 s before it keeps its other
  readings.
- **v80 uploaded, site not switched (16 Nov).** The reading-fix build
  (35 regions, 1,239,069 panels, +0.1%) is at
  `gs://solar-potential-map-tiles/v80/`. Gate listed 15 of 32,838 roofs
  (2 zeroed, 11 big drops, 2 case roofs changed), rendered in
  `docs/review/gate_v80_flagged_roofs.jpg`: about five are worse, a large
  obstruction patch taking a face's panels (5372246, 5370362, 5374095,
  4740583, 4751063). The push of `site-config.js` to main was refused by
  the session's permission check; main still serves v79. v77-v79 are
  still in the bucket (no `--keep`).

- **Point roof and the lean wired into the district build (16 Nov, code on
  `point-roof`, on by default; no region built with it yet).**
  `build_plan.PREPARE` runs `point_roof` first for every region (16 jobs,
  a roof rewritten only when `point_roof.py` changed; faces carry their
  planes). `register_imagery._point_leans` replaces the shift of every roof
  built from point faces with `photo_lean.drawing_shift` read off the
  map's own tiles (0.2 s a roof; `SOLAR_PHOTO_LEAN=0` turns it off;
  `SOLAR_LEAN_PRIOR` 1.0: no cost on the pilot check, 28 of 50, and fewer
  far misses on the tiles). A free-model reading no longer moves the
  drawing of a roof that point faces lead. `build_keys.reading_hash`
  follows the new order. Reader against point roof on equal terms
  (`tools/experiments/fair_compare_reader.py`, 23 marked roofs with a
  reader reading): reader better on 12, point roof on 5, same 6; on the 17
  with 12 faces or fewer 6 / 5 / 6. The reader keeps first place.
  1 Shotover Street on the map's tiles: the lean gives a move of (0.0,
  0.37) m where the map applies (-0.2, 1.1) today. Before the district
  build: the lean check on the 68 marked roofs outside pilot, on the VM.

- **Faces from the returns lead the free model in the build (16 Nov, code
  on `point-roof`; `SOLAR_POINT_ROOF` still off by default, no region
  built with it).** Fair comparison first
  (`tools/experiments/fair_compare.py`: 29 benchmark roofs the free model
  never trained on, each method's faces slid as one piece to its best
  match with the markup's faces and strokes): line F at 0.3 m median 0.82
  point roof against 0.69 free model, roofs at 0.7 or over 18 against 14,
  point roof better on 15 and worse on 6. `roof_partition.selected_doc`
  now reads reader, then point faces, then free model; point faces are
  kept through the build like a reading (`from_reading`);
  `point_roof.py --jobs`. Through the build itself, 50 marked pilot roofs
  built blind (`SOLAR_HIDE_LABELS=1`, `tools/layout_ab.py`), scored the
  same way (scratchpad `three/builtscore.py`): as now 24 roofs right at
  0.3 m (median 0.69), 3,783 panels, 30% clean; with
  `SOLAR_POINT_ROOF=1` 32 roofs (0.79), 3,980 panels, 50% clean. To ship:
  point faces for every region (`point_roof.py <region> --jobs 16` on the
  VM), the switch on, a district re-lay (the geometry hash changes), and
  the lean for the drawing (entries above) or the roofs are right but
  drawn off the photo. Reader against point roof on equal terms is
  unmeasured.

- **Lean prior and the check for the map's photo (16 Nov).** The misses on
  the map's tiles are jumps of 2-3 m onto another edge (4735146: -2.5,
  -2.1 m). `SOLAR_LEAN_PRIOR` (default 0.5): on the map's tiles against
  the weak truth above, prior 0.5 / 1.0 / 1.5 / 2.5 leaves 31 / 22 / 14 /
  11% of 36 roofs over 1 m off (median 0.43 / 0.41 / 0.35 / 0.35 m); on
  the survey-year photo against the markup directly, roofs right at 0.3 m
  28 / 28 / 24 / 21 of 50. Sharpness of the peak does not separate the
  misses. `tools/experiments/lean_check_regions.py` scores every marked
  roof whose region is on the machine; the 68 marked roofs outside pilot
  (2-20 faces) were traced on the map's own photo and are the direct
  check: run it on the VM after the district build, before choosing the
  prior. VM cap for November raised 165 -> 205 h on the owner's word
  (`data/vm_budget.json`, branch `vm-spending-limits`, 5eeb19e3).

- **Lean on the MAP's photo: not ready (16 Nov).** The live map shows the
  LINZ Basemaps photo, not the survey-year photo the pilot markup was
  drawn on, so the lean has to be read off the map's tiles
  (`register_imagery._Tiles`). Scratchpad `three/maplean.py`, 36 marked
  pilot roofs, against the markup's slide plus `image_shift.json` (a sum of
  two measurements, a third of the shifts borrowed from neighbours, so a
  weak truth): what the map applies now is a median 0.72 m off (19% within
  0.5 m, 17% over 1 m); the lean read off the tiles 0.43 m (56% within
  0.5 m) but 31% over 1 m. Better typically, worse in the tail: do not
  ship as is. Next: accept the photo's lean only on a sharp peak and keep
  the present shift otherwise; a direct truth exists outside the pilot,
  where marked roofs were traced on the map's own photo, but those
  regions' LiDAR is on the VM only. 1 Shotover Street with the edge
  extended: 84% of drawn line length has a built line within 0.3 m, 98%
  within 0.75 m; what is left is the west side of the box on the
  south-west wing and the top 1.5 m of the long valley, 0.3-0.75 m off.

- **Roof edge from the returns: owner prefers it; faces extended, not
  re-partitioned; tree rule (16 Nov, experiment).** Owner's verdict on
  `docs/review/three_houses_16nov_roof_edge.jpg`: the edge from the LiDAR
  is better than the surveyed outline. Three rules added to
  `tools/experiments/roof_edge.py` since the entry below: (1) a wall is
  fitted only when its strip expects 10 or more returns (1 Shotover
  Street's 2.4 m wall expected 5 and moved 1 m inwards on noise); unfitted
  walls take the roof's median move. (2) `extend_to_edge`: the faces found
  on the surveyed outline are kept and run out to the fitted edge, the
  eave strip cut by each seam carried straight on; re-partitioning on the
  moved outline redrew a hip end on Shotover that was right. (3) Owner: a
  tree over the roof edge makes the returns a bad guide. A wall with
  vegetation returns at or above its roof height over 20% of its length,
  on the roof side, is not fitted: 46 of 525 walls on 14 of the 50 marked
  roofs (counting every vegetation return within reach stopped 192 of 365:
  garden shrubs). The tree rule is untested against a known overhang.
  Inner lines on the 50, surveyed outline / extended to the fitted edge:
  right at 0.3 m 28 / 24, at 0.75 m 33 / 33; the drop is seams carried
  through the eave strip, which the markup (outer edge = surveyed outline)
  does not have. Not in the build or the map.

- **Roof edge wall by wall from the returns (16 Nov, experiment; owner
  confirmed the markup's outer edge is the surveyed outline the tool gave,
  so the markup cannot judge roof edges).** `roof_edge.fit_edges`: the
  surveyed outline keeps its corners and directions, each wall of 1.5 m or
  more moves along its normal (1 m in to 2 m out) to where this roof's
  returns stop (last 0.4 m strip holding 0.4 of the roof's return density,
  then the 95th percentile of the returns in it, plus 0.1 m). 36 Stanley
  Street: 696 m2 against the 688 m2 drawn there by hand (surveyed outline
  561 m2). Walls on 1 Shotover Street move -1.0 to +0.9 m, on 15B Frankton
  Road -0.3 to +0.5 m. Inner lines on the 50 roofs, surveyed outline /
  fitted edge: right at 0.3 m 28 / 26, at 0.75 m 33 / 35
  (`docs/review/three_houses_16nov_roof_edge.jpg`). Agent's reading of
  that render: Stanley's edge and hips sit on the roof; Shotover's eaves
  are covered on the north and west but the east side gains a jog and a
  notch; Frankton gains a small extra face on the south side. A photo
  judge (strongest brightness change within 1.5 m of the leaned edge) was
  tried and dropped: on Stanley it locks on the gutter line 1 m inside the
  edge. Also in `photo_lean.py`: shared corners lean by one height (seams
  no longer bend), `absorb_slivers` (no effect on these three: the
  doubled lines on Shotover's south-west wing are the two sides of a step,
  which the lean separates as the photo does). Open on Shotover: lines
  (a)-(d) in the entry below.

- **1 Shotover Street line by line, and the roof edge (16 Nov).**
  `tools/experiments/line_by_line.py` (leaned point roof against the
  markup, 0.5 m pieces): 85% of the drawn line length has a built line
  within 0.3 m, 9% within 0.3-0.75 m, 6% none; of built lines 81 / 10 / 9%
  (`docs/review/three_houses_16nov_1_shotover_line_by_line.jpg`). The
  differences: (a) the long valley from the middle junction stops 1.5 m
  short of the top edge; (b) the small north-east gable has a built line
  along its lower side, where the returns are two planes, that the markup
  does not have; (c) the west side of the drawn box on the south-west wing
  is not built, the box's long sides run on to the roof edge instead; (d)
  line ends at the roof edge miss by up to 0.75 m; (e) leaning each face by
  its own plane bends a seam where two planes disagree at a shared corner:
  lean shared corners by one height. **Roof edge:** drawn edge within 0.3 m
  of the built edge on 44%. `tools/experiments/roof_edge.py` takes the edge
  from the returns of the planes that belong to the roof, straightened
  with `_regularise_machine_face`: 36 Stanley Street edge F at 0.3 m 0.00
  -> 0.74, area against drawn 0.81 -> 1.01, every hip and the top box on
  the markup (`..._36_stanley_lidar_edge.jpg`; what is left there is the
  gutter ring drawn 1 m inside the edge, not built). On the 50 marked
  roofs (`tools/experiments/roof_edge_check.py`) the edge from the returns
  scores under the surveyed outline (edge F at 0.3 m median 0.45 against
  0.69; lines unchanged, 27 against 28 roofs), but the comparison is not
  independent: the built-on-outline area is 1.00 of the drawn area at the
  median (p10 0.97), so on most marked roofs the markup's outer edge is the
  surveyed outline. The returns' edge is 1.01 of drawn at the median, p10
  0.86, p90 1.14: too ragged as it stands. Needs a judge for the edge that
  is not the markup (the photo's gradient across the leaned edge, or the
  owner's eye), then per-edge fitting.

- **Lean read off the photo, no markup: 5 -> 28 of 50 roofs right at 0.3 m
  (16 Nov).** `tools/experiments/photo_lean.py` (rule and measurement in its
  header): the built roof's seams and edge, each point moved by k times its
  height, are laid over the photo for every k within 0.4 m per metre, and
  the k where the photo's brightness changes across the lines is kept. End
  to end on the same 50 marked pilot roofs
  (`tools/experiments/photo_lean_check.py`; the markup scores, it does not
  place): line F at 0.3 m median 0.21 -> 0.73 (0.82 with the markup's own
  slide), roofs at F >= 0.7 5 -> 28 (33); at 0.75 m 24 -> 32. The three
  study houses, as placed / leaned: 1 Shotover Street 0.31 / 0.83, 15B
  Frankton Road 0.61 / 0.81, 36 Stanley Street 0.05 / 0.58
  (`docs/review/three_houses_16nov_leaned.jpg`). 36 Stanley Street is a
  truncated pyramid the point roof had right, drawn 2 m off; the note
  above calling it a miss is wrong. PRIOR and SIGMA_PX were picked on 36
  of these roofs; unmarked roofs and other towns are unmeasured. Left on
  the three (agent's reading of the render): the roof edge stops at the
  LINZ outline, 0.5-1 m inside the eave the photo shows (see Imagery,
  Eaves), and one sliver on 1 Shotover Street. Not in the build or the
  map. Next: roof edge from the returns; then the lean in the build's
  drawing step in place of `image_shift` where a roof has faces, for the
  map's photo.

- **The LiDAR roof is right far more often than scored; it is drawn off the
  photo (16 Nov).** 50 marked pilot roofs with 2-20 faces, none held back,
  `src/point_roof.py` against the markup's faces and strokes, line F at
  0.3 m (`tools/experiments/roof_photo_slide_from_markup.py`): median 0.21
  as built, 0.82 after one slide of the whole roof chosen per roof on the
  lines; roofs at F >= 0.7: 5 -> 33 of 50. The slide is a median 0.72 m,
  p90 1.42 m. `src/register_imagery.py` assumes the survey-year photo (the
  one the markup was drawn on) sits on the LiDAR; by this measure it does
  not. The slide is not predicted by neighbours: the median slide of the 6
  nearest marked roofs leaves 0.46 m (25% within 0.3 m), their lean per
  metre of height times the roof's own height 0.47 m (19%). Reading it off
  the photo with no markup, first attempt
  (`tools/experiments/roof_photo_slide_from_photo.py`: built seams and roof
  edge slid over the photo, keeping the place where the photo's gradient
  runs across them): median 0.34 m from the markup's slide, 42% within
  0.3 m, 58% within 0.5 m; the misses are jumps to another edge up to 3 m
  away. The per-roof slide is fitted on the markup, two numbers per roof,
  so 33 of 50 is an upper figure for an unmarked roof. Next: make the
  photo slide dependable (prefer the small slide, require a sharp peak,
  roof edge and seams agreeing), then draw the three study houses with it
  and check the map's own photo, which leans differently
  (`image_shift.json`). Likely the reason photo readings win blind picks:
  they are traced on the photo, so they sit on it.

- **Three houses first (16 Nov, owner's instruction): get 15B Frankton Road
  (4725546), 1 Shotover Street (4734696) and 36 Stanley Street (4735292)
  right before widening.** `src/point_roof.py` (planes grown on the returns,
  lines from plane intersections) against the markup's faces and strokes,
  drawn lines found / built lines real within 0.3 m
  (`tools/experiments/three_house_lean.py`, `three_house_view.py`):
  as compared until now 4734696 33 / 29%, 4725546 64 / 60%, 4735292 3 / 8%;
  after one slide of the whole roof chosen on the lines (0.25, -0.88 m;
  0.25, 0.50; 1.62, -1.25) 84 / 79%, 91 / 88%, 39 / 93%. A lean per metre of
  height fits as well (0.12-0.17 m/m). So on the first two the geometry is
  close and the comparison was misplaced: the markup is in the photo's
  frame, the build in the LiDAR's, and the census slide (best outline
  overlap) gave (0, 0) for both. `image_shift.json` holds (-0.2, 1.1) for
  4734696, the same slide with the sign turned, but (0.1, 0.0) for 4735292,
  a 12 m roof that needs 2 m. The 24 census roofs re-scored with the slide
  chosen on the lines (scratchpad `census/census_aligned.py`, after-fix
  build): found 52/64/72%, real 73/85/90% within 0.3/0.75/1.5 m (38/60/71
  and 57/84/90 before). Next: the same line-based slide in
  `tools/markup_benchmark`; check what the map draws for these three
  (lean applied or not); the remaining misses on the first two; why
  4735292 misses 61% (near-flat faces at 12 m). Render:
  `docs/review/three_houses_16nov_1_shotover_st.jpg` (its 3D row draws the
  red wireframe at the wrong height: view bug, not the roof).

- **The 24-roof yardstick under-counts, and where the real gap is (16 Nov).**
  The census (scratchpad `census/census.py`) and `tools/markup_benchmark._lines`
  score against the markup's closed `faces` only. The markup also holds
  open `lines` strokes (ridges, valleys): on the 24 census roofs 375 m of
  3,033 m of strokes lie on no face edge, so a built line on them counted
  as invented (4725546: 2 faces, 56 of 67 m of ridge strokes unscored;
  4735292 89 m; 5371183 99 m; 4726056 53 m). Counting the strokes
  (after-fix build): built lines that are real within 0.3/0.75/1.5 m
  57/84/90%; drawn lines found 38/60/71%. So invention is small; the gap is
  lines missed (29% of drawn length has nothing within 1.5 m) and placement
  (half the lines found are 0.3-1.5 m off). LiDAR check
  (`tools/experiments/line_evidence.py`: plane fitted to the returns within
  1.5 m each side of a line): 78% of drawn line samples show a fold over 8
  degrees or a step over 0.3 m; on 5372585, 5371176 and 4725546 the lines
  scored as invented show folds of 29, 19 and 22 degrees on 99-100% of
  samples. Render: `docs/review/census_16nov_lines_scored_invented.jpg`.
  To do: score strokes in `markup_benchmark`; a label-free score from the
  LiDAR (line on a fold or step, face on one plane, fold with no line) run
  on every roof; test whether placement error grows with height above the
  eave (photo lean is per metre of height, the census aligns outlines only).
- **Free model retrain on 714 roofs: worse, not adopted (16 Nov).** 146 new
  readings added to the 568: held-out line F / lines right / face IoU /
  faces right 0.528 / 16 / 0.643 / 10 against 0.626 / 21 / 0.697 / 13 for
  `face_regions_v3` (re-scored the same day, reproduced). Second run of
  each: 714 roofs 0.507 / 18 / 0.648 / 7; 568 roofs 0.559 / 18 / 0.655 /
  13. So one data set moves 0.07 in line F between runs, v3 was the better
  of two draws, and 146 more readings did not help (both 714 runs sit
  under both 568 runs). Parked: the three-house study comes first, and
  these scores use the outline slide shown above to be misplaced.

- **Reader readings for 234 more pilot homes, and why they hold fewer panels
  (16 Nov).** 299 pilot homes the free model had drawn were read by the paid
  reader (60 in session, 237 by batch, US$15.13); 234 rated 0.4 or over are
  in `data/vision_faces/` on the Mac, **not yet on the VM** (copy after the
  running build, then a patch build). Built both ways on the Mac
  (`tools/layout_ab.py`): free model 8,634 panels, reader 7,343. The split:
  reader lines without reader obstructions 8,137 (-6%, the traced roof edge
  holds 6% less roof area: 43,238 -> 40,571 m2); reader obstructions take
  the other 10% (obstructions on these roofs 735 -> 1,523). The reader's
  obstructions were scored against hand-drawn ones on the 15 census roofs
  that have both: 113 of 154 touch a drawn obstruction, median size 0.92 of
  the drawn one, total area 372 m2 against 628 m2 drawn. So they are
  mostly real and not oversized; the earlier count placed panels over
  skylights and vents the LiDAR detector does not see. Renders:
  `docs/review/reader_vs_free_model_16nov_random.jpg` (12 at random) and
  `..._most_panels_lost.jpg`. Open: (a) `vision_roof.ingest` drops a traced
  part more than 3 m from the rest as "another building" even when it lies
  inside the building's own outline (4750940, 4740468: 2 of 234, 43% of
  each roof lost) -- keep a part that sits inside the surveyed outline;
  (b) reader obstruction positions overlap the drawn ones by only 174 of
  372 m2, so placement is a few pixels off; (c) not judged by the owner yet.

- **Photo-first reading wired into the layout (14 Nov, behind
  `SOLAR_VISION_ROOF=1`, off; branch `point-roof`; awaiting the owner's
  blind picks).** `src/vision_roof.py`: `prep` writes gridded crops, a
  reader (PROMPT) traces faces, obstructions and not-roof areas, `ingest`
  turns a reading into `data/vision_faces/<id>.json`. The reading leads
  every machine reading (`roof_partition.selected_doc`), its traced roof
  edge replaces the surveyed outline (`outline_fit.fitted_outlines`), its
  obstructions are added to the detector's (`build_layout_geojson`), and it
  is slid onto the LiDAR for pitch; hand markup still wins. Run on the 24
  noted houses with readers in the session: 19 readings used, 5 rated under
  0.4 fell back to point faces. The 0.5 bar from the benchmark test did not
  carry over: this run's prompt asked for an honest confidence and the
  ratings came out about 0.1 lower, so 0.4 was used; the bar needs setting
  against markup with the final prompt. Blind per-aspect page against
  production, each drawn where the map would draw it:
  https://claude.ai/artifact/L5GMXXbg9tANuwgZCC7rV6 (key
  `data/blind_check/answer_key_14nov_photo_first_houses.json`; the agent
  called photo-first better on lines on 17, same on 6, production on 1).
  **Owner's blind picks (14 Nov,
  `data/blind_check/owner_14nov_photo_first_houses.json`), photo-first /
  production / same of 24: roof lines 20 / 3 / 1, obstructions 16 / 3 / 5,
  panel layout 21 / 3 / 0** (point faces against production on the same
  houses, 13 Nov: 12 / 8 / 4, 3 / 4 / 13, 8 / 9 / 7). On the 19 houses built
  from a photo reading: lines 16 / 2 / 1, panels 17 / 2. Production won all
  three on 4740401 and 5371209. The 5 point-face fallbacks also won 4 on
  lines, where they had not on 13 Nov: the only change for them is the
  drawing moved back onto the photo. The agent's lines call matched the
  owner on 15 of 24. This says better than production, not right: the
  count of roofs with nothing wrong (2 of 24 for point faces) is not yet
  measured for photo-first, and these 24 houses were the development set.
  **Fresh houses (14 Nov, awaiting picks):** 24 random pilot `home`
  outlines over 60 m2, none used before, same prompt and 0.4 bar: 16 photo
  readings, 8 fell back to point faces. Page
  https://claude.ai/artifact/RqdBtssi2zt7n8TVgVMvMA, key
  `data/blind_check/answer_key_14nov_photo_first_fresh.json`; the agent
  called lines photo-first 10, same 13, production 1. Seen in the renders:
  4750932 takes no panels on its main roof under the photo reading.
  **Owner's picks on the fresh 24
  (`data/blind_check/owner_14nov_photo_first_fresh.json`), photo-first /
  production / same: roof lines 20 / 0 / 4, obstructions 16 / 0 / 7 (1
  unsure), panel layout 16 / 0 / 7 (1 unsure).** On the 16 built from a
  photo reading: lines 16 of 16, obstructions and panels 15 of 16. The 8
  point-face fallbacks: lines 4 better, 4 same; six of them noted "both
  terrible" or "both bad" — the unread photos are the open gap. Also noted:
  panels not lined up with each other across faces (4725495), empty space
  left without panels (4750932). Agent's lines call matched 12 of 24.
  **Which reader, and what it costs (14 Nov, the same 24 hand-drawn dev
  roofs, line F / lines right of 24):** through the API
  (`src/vision_roof.py read`, effort high): `claude-fable-5-2` 0.727 / 16 at
  $0.335 a roof (4.7k tokens in, 7.4k out); `claude-opus-5-5` 0.563 / 13 at
  $0.062. As agents in the session: Fable 0.664 / 15, Sonnet 0.487 / 11,
  Haiku 0.489 / 9. Production 0.575 / 11, point faces 0.621 / 11. Only the
  top model reads roofs better than production; the Batch API halves its
  price to about $0.17 a roof. Spent on this test: $9.64.
  **Does the small model want more labels?** `tools/train_face_regions.py`
  from scratch, 80 epochs, on 24 / 48 / 96 hand-drawn roofs, same 35 held
  out: boundary F1 0.146 / 0.216 / 0.246. Still rising, slowly, from a low
  base: a from-scratch U-Net is not the student.
  **Open-model survey (agent web research, 14 Nov, not verified here):** no
  published SAM fine-tune or open weights for roof planes at this
  resolution; the best published RGB-only roof-plane result is AP50 0.57
  (DINOv3 backbone, 2.1M Dutch 3DBAG masks). Suggested student: a pretrained
  DINOv2/DINOv3 backbone with instance and boundary heads and a LiDAR side
  branch, pretrained on free Dutch 3DBAG roof planes with 8 cm photos, then
  fine-tuned on a few thousand teacher labels; estimated 30-60 GPU hours.
  **A pretrained encoder lifts the student (14 Nov, scratchpad experiment,
  not in the repo yet).** Same data, loss, metric and 35 held-out roofs as
  `tools/train_face_regions.py`; ResNet-18 (ImageNet weights already on
  the Mac) as the photo encoder at 512 px, U-Net decoder, LiDAR channels in
  a side branch, 60 epochs: held-out boundary F1 0.413 on 96 hand-drawn
  roofs (0.349 on 24, 0.313 on 48: noisy at these sizes), against 0.280
  for the same network without pretrained weights and 0.246 for the old
  U-Net. Photo only: 0.400, so the LiDAR branch adds little as built.
  **500 pilot houses sent to the teacher (14 Nov):** `vision_roof.py
  batch-submit`, `claude-fable-5-2`, estimate $85 (batches
  msgbatch_01X5MiLBYLx8Dv2HKMp84mGA, msgbatch_019WPqbxFVTcvYQEtE2mJent).
  Result: 492 readings for $84.98; 318 rated 0.5 or over became training
  samples (photo-frame faces through `export_face_regions.roof_sample`).
  **Student scored as roof faces on the 35 held-out hand-drawn pilot roofs
  (maps -> `face_regions.learned_faces` -> benchmark arithmetic), line F /
  lines right / face IoU:** hand 96 only 0.434 / 12 / 0.613; teacher 318
  only 0.528 / 16 / 0.707; hand 96 + teacher 318 0.534 / 18 / 0.677.
  Production on the same roofs 0.562 / 18 / 0.687, point faces 0.609 / 19 /
  0.720. Teacher labels train the student as well as hand labels do, and
  318 of them moved it 0.10; it is still under production. 30 minutes of
  training on the Mac. Not yet tried: more labels (the pilot has only ~630
  houses; other towns' photos are on the VM), a stronger open backbone
  (DINOv2/DINOv3 need a download), the Dutch 3DBAG pretraining, the 174
  lower-confidence readings. Spend to date on this work: $94.62.
  **Direction channels fixed in augmentation, all paid labels used (14 Nov,
  no further spend).** `tools/train_face_regions.dihedral` flips and rotates
  the pixels but leaves the LiDAR downhill-direction channels (5, 6)
  pointing the old way, so 7 of 8 augmented copies teach a wrong slope
  direction. Fix (scratchpad `curve/pre.py`, mode `prefix`; not yet in the
  repo trainer): a flip sets c5 = 1 - c5, each quarter turn sets
  (c5, c6) = (1 - c6, c5). With the fix, same 35 held-out roofs, line F /
  lines right / face IoU / faces right: hand 96 + teacher 318 0.546 / 18 /
  0.662 / 11; hand 96 + 461 teacher readings rated 0.4 or over + session
  readings (568) **0.626 / 21 / 0.697 / 13**. That is above production
  (0.562 / 18 / 0.687) and point faces (0.609 / 19 / 0.720) on lines, between
  them on face IoU. Boundary F1 on the maps did not move (0.438, 0.430), so
  map F1 is a poor guide to the polygons. One training run each, 35 roofs:
  a difference of 3 roofs is within what a rerun could move; the owner's
  blind page decides. 40 minutes of training on the Mac, free to run per
  roof.
  **Blind page out, awaiting the owner (14 Nov):** 24 pilot homes the
  student never saw (131 unseen homes, seed 14), production against the
  student's faces through the vision-roof path (union of faces as roof edge,
  slid onto the LiDAR, no obstructions from the student; trial readings read
  through `SOLAR_VISION_FACES_DIR`). https://claude.ai/artifact/7w1gfP3rhP3vQUyajZ8hJq,
  key `data/blind_check/answer_key_14nov_free_model_houses.json`. Agent's
  line calls recorded first (`source_14nov_free_model_houses.json`): student
  14, same 9, production 1. Layout health on the 24, production -> student:
  panels 920 -> 875, clean roofs 50% -> 25% (12.6% of student panels count
  as off the building because the health check measures against the
  surveyed outline and the reading's roof edge is slid onto the LiDAR; an
  earlier note here had the two columns swapped). Student lines are raster-traced and wobble; they
  are not yet straightened or snapped to plane intersections. The student
  lives in the scratchpad (`curve/pre.py`, `pre_prefix_568.pt`); it moves
  into `tools/train_face_regions.py` and `src/face_regions.py` if the owner
  prefers it. DINOv2 ViT-S student: stopped unscored. At 644 px on the Mac
  it had not finished 5 of 40 epochs in 4 hours; it needs a GPU.
  **Owner's blind picks (14 Nov,
  `data/blind_check/owner_14nov_free_model_houses.json`), student /
  production / same: lines 13 / 6 / 5, obstructions 12 / 6 / 6, panels
  13 / 6 / 5.** The agent's line calls matched 13 of 24. For comparison the
  paid reader on its own fresh page won lines 20 / 0 / 4. So the free
  student is ahead of production but well short of its teacher, and the
  owner's notes say "not great" or "terrible" on 9 of the 24, including
  houses the student won. Production won 4725572, 4735022, 4735041, 4735396,
  5370893, 5371131: on the renders (agent's reading, not a measurement) the
  student's lines there wobble, or it split a plain face or merged two.
  More teacher labels are the paid route to close the gap to the reader.
  **Student in the build (14 Nov, uncommitted on `point-roof`).**
  `tools/train_face_regions.py`: `EncoderNet` and the direction-channel fix
  in `dihedral` (the training loop for EncoderNet is still the scratchpad
  `curve/pre.py`). `src/face_regions.py`: loads
  `data/models/face_regions_v3.pt` (57 MB, untracked; not yet on the VM or
  in a bucket), `straight_faces` (header there: 35 held-out drawn roofs,
  raster 0.626 / 21 / 0.697 / 13, straight 0.619 / 20 / 0.716 / 16, so
  neutral on lines and better on faces; a loose plane-intersection rule
  scored 0.560 and averaging over symmetries 0.553, both rejected).
  `tools/student_faces.py <region>` reads every home (zone class home,
  unmarked, no vision reading; 2.2 core-seconds a roof) into
  `data/student_faces/`. `SOLAR_VISION_ROOF` now defaults on: a vision
  reading, else a student reading, leads `selected_doc`, the roof edge and
  the build key, and `register_imagery.drawing_shifts` moves such a roof's
  drawing back by its own recorded slide. The 318 paid readings rated 0.5 or
  over are in `data/vision_faces/` on this Mac. Fast tests pass. Not judged:
  the straightened faces by the owner; any town but central Queenstown;
  non-homes (left on production).
  **District rebuild launched (14 Nov, 10:40 UTC):** the owner raised the
  month's VM cap from 120 to 150 hours (`data/vm_budget.json` on branch
  `vm-spending-limits`, not merged to main; 131 used at the start). Estimate
  about 15 h, NZ$15 (10.7 h re-lay measured for v72, readings, margin).
  `point-roof` pushed (bec030ce) and synced to the VM; `face_regions_v3.pt`
  and the 329 files of `data/vision_faces/` copied up. On the VM
  `/tmp/chain.sh` (log `~/solar-map/photo_roof_chain.out`) runs
  `tools/student_faces.py` on every served region, then
  `run_district_build.sh --force --regions "<data/out less akl_*>"`.
  **First launch failed (3.3 VM hours):** the VM's checkout had
  `src/face_rectify.py` deleted in its working tree, so
  `build_layout_geojson` failed at import in every region; the build stopped
  before the fan-in and nothing was combined. The readings finished (7,289
  student files). File restored with `git checkout`, build relaunched at
  13:58 UTC (`/tmp/chain2.sh`, log `photo_roof_chain2.out`). Check
  `git status` on the VM for deleted tracked files before a build.
  **Student coverage gaps seen in that run:** every home fails with "need at
  least one array to concatenate" in arrowtown_hills, glenorchy,
  glenorchy_north, kingston and kinloch, and many in arrowtown_east (176),
  wanaka_albert_town (121), hawea (67) and wanaka_town (85): cause not
  traced (no point-cloud returns for the roof is the likely one). Cromwell
  and Bannockburn have no buildings zoned "home", so none are read. All of
  these stay on the selected faces.
  **Build finished, gate failed, not published (15 Nov 00:31 UTC):** 35
  regions, 32,838 buildings, 1,236,935 panels (live v78: 1,256,226, -1.5%).
  Gate against v78: 21 roofs zeroed, 165 big drops, 3 newly withheld, 34 of
  38 case roofs changed. Of the zeroed, 19 use a student reading; of the big
  drops, 115 student, 19 vision, 31 neither (7,289 student and 329 vision
  readings in the build). Renders of all 21 zeroed and 30 of the drops:
  `docs/review/gate_15nov_zeroed.jpg`, `gate_15nov_drops_sample.jpg`. Agent's
  reading, not a measurement: several zeroed roofs are plain, well-lit
  houses with faces drawn and no panels (5374704, 4735665, 4720927); on
  others the student's faces sit off the building (4738118, 4735619,
  5372972) or are missing (4720448, 4720457); a share of the drops show the
  same off-building faces (4725815, 4727777, 4736995). Cause not traced: the
  recorded slide (`shift`) is the first suspect. The student reading scores
  1.0 always, so nothing competes with a bad one. The VM's served set is
  pulled into `data/` on this Mac: the whole build is viewable at
  `http://localhost:8000/solar-map/rooftop-solar.html?localdata=1`. VM
  stopped at 00:58 UTC after 14.4 h this start; month at about 145.5 of 150
  h.
  **Owner: fix first (15 Nov); a panel drop is not in itself bad, some
  roofs carried too many.** Three causes traced, three rules in
  `tools/student_faces.py` (no `src/` change, so only roofs whose reading
  changes rebuild):
  (1) the reading was slid by `point_roof.register`, which under trees slid
  it off the building (4735042, 4735619: a face over the wall at 57-67
  degrees); it now takes the build's accepted outline-fit slide. Pilot: 71
  of 368 homes change, renders in
  `docs/review/slide_fix_15nov_pilot_movers.jpg`; several remaining drops
  are south faces at 26-36 degrees that rightly hold no panels.
  (2) a reading gives way when its plane-fit share is over 0.20 below the
  incumbent reading's (68 of 368 pilot homes; on the owner's 24 blind homes
  5: 2 production wins, 2 same, 1 model win).
  (3) no reading under 1 building-class return per m2 (three zeroed Wanaka
  homes held 0.03-0.46; Kinloch has none at all, so it is not read).
  Month's cap raised to 165 h on the owner's word. Re-read and incremental
  build launched 01:42 UTC (`/tmp/chain3.sh`, log
  `photo_roof_chain3.out`); the 15 Nov layouts are kept in
  `~/v79a_layouts` on the VM for before/after renders. Still
  to do: `tools/deploy_from_vm.sh`, render the gate's list, `--push`, stop
  the VM, record the hours.
  **Second gate, 15 Nov 09:10 UTC: failed again, not published; live is
  still v78.** Build finished 08:50 UTC (10 regions clean, 12 patched,
  13 full): 32,838 buildings, 1,238,166 panels (v78 1,256,226, -1.4%);
  5,658 student readings kept (7,289 before the three rules). Gate:
  11 zeroed (was 21; 9 student, 2 no reading), 120 big drops (was 165;
  69 student, 19 vision, 32 no reading; 110 of the 120 are the same roofs
  as the first gate), 1 newly withheld (4721200, a glasshouse). So the three
  rules fixed the zeroed roofs they targeted but barely touched the drops.
  Renders against `~/v68_layouts` (the nearest saved layouts to v78; no v78
  layouts were kept): `docs/review/gate2_15nov_zeroed.jpg` (all 11) and
  `docs/review/gate2_15nov_drops_sample.jpg` (every fifth drop, 24). Not
  yet judged by the owner. Unmeasured reading of the sheets: several zeroed
  roofs are overgrown or a glasshouse, but 4720927 (plain hip garage),
  4734693, 5371115 lose panels a plain roof should hold; many drops keep
  the same faces and place fewer panels on them (4742404 52->22, 4735028
  44->21, 4733218 48->26), cause not yet found; 32 drops have no photo
  reading at all, so something else on this branch changed them since v78.
  **Published as v79 on the owner's word (15 Nov), gate failed and
  reviewed;** `site-config.js` on main points at v79 (commit 24c44ff3), roll
  back by pointing it at v78. Main does not yet hold the code that built
  v79 (branch `point-roof`).
  **Where the lost panels went (measured on this Mac, 15 Nov).** On the 120
  flagged roofs the face area is unchanged from v78 (median ratio 1.00) but
  panels cover a median 27% of it against 44%. 19 flagged pilot roofs with
  a paid reading, rebuilt three ways (`tools/layout_ab.py`): no reading
  1,310 panels; the reading's faces without its obstructions 1,010; the
  full reading 749. So about half the loss is the reading's face shapes and
  half the obstructions it names (`vision_obstructions`, which the LiDAR
  checks never test). Two mechanisms seen in renders, not yet judged by the
  owner: (a) v78 packs rows to within 0.11-0.15 m of the face edge, so a
  ridge drawn 0.4 m off drops a whole row (4735028: a 4.0 m face became
  3.59 m, 22 -> 11); (b) one small obstruction mid-face leaves the far half
  of the face empty (4735028 other face 22 -> 10; 4735398 three named
  strips, 35 -> 21, and the photo shows nothing under two of them). Not the
  cause: height-step splitting (SOLAR_STEP_SPLIT 0 and 1 give the same
  counts on four no-reading roofs). Still unexplained: the 32 drops with no
  reading; 10 of them carry hand markup, and 4725599 builds 199 here but
  132 on the VM. Next: decide whether photo-named obstructions need a LiDAR
  or size check, and why the fitter abandons the far side of an obstruction.
  **Owner's verdict on v79 (16 Nov): panel placement is still not an order
  of magnitude better.** Examples: 9 Melbourne St (4725494) has a staggered
  array and an empty far side; 7 Melbourne St has staggered panels on its
  sawtooth bays ("solar installers would never install staggered like
  this"). Traced on 4725494: the 183 m2 face carries 15 obstructions
  totalling 62 m2 and the grid keeps every free slot around them, hence the
  stagger (55 panels on v78, 38 now); the 133 m2 south-east face (25 deg,
  aspect 133) is emptied by `away_from_sun` at 0.74 of the roof's best 0.96,
  as it was on v78. Also measured: on 329 paid-reading roofs the drawn seam
  sits a median 0.35 m from where the two LiDAR planes meet (343 of 922
  seams over 0.5 m). The two small fitter fixes were stopped before any
  code changed; a plan for panel placement was put to the owner instead
  (array-first placement, rows on each face's own eave, obstructions held
  to a measured standard, seams on plane intersections, and a benchmark of
  owner-drawn layouts to iterate against on this Mac).
  **Error census on the drawn roofs (16 Nov, this Mac, pilot only: the
  other regions hold no imagery here; held-back roofs excluded).** Each
  drawn roof built blind (SOLAR_HIDE_LABELS=1) and sorted by what is wrong;
  "right" is line F >= 0.7 at 0.75 m and face IoU >= 0.8.
  LiDAR path alone, 70 roofs: 19 right; 20 have the right lines placed
  0.3-1.5 m off; 13 invent lines; 6 miss lines; 12 mixed or other. 35% of
  its line length matches no drawn line within 1.5 m. By size: 1-2 faces 9
  of 25 right, 3-4 faces 6 of 12, 5-8 faces 3 of 17, 9+ faces 1 of 16.
  Paid reader on the 24 it read on 14 Nov, same roofs three ways: the
  reading as read 10 right (lines within 0.3 / 0.75 / 1.5 m: 45 / 68 / 78%;
  87% of its lines real); the LiDAR path 6 right; **the same readings
  after the build 4 right** (35 / 58 / 71%). Of the 10 read right, 6 come
  out of the build worse: 4735378 and 5371118 are two-face roofs whose
  straight ridge (line F 1.0 and 0.89) is rebuilt as a zig-zag (0.03 and
  0.41); 5370320 goes from 2 faces to 5. Renders:
  `docs/review/census_16nov_reader_as_read.jpg`,
  `docs/review/census_16nov_reader_after_build.jpg`. Caveats: the markup
  was traced on a leaning photo, so some of the 0.3 m misses are the
  ruler; the free model was trained on these roofs so it cannot be scored
  on them; these 70 are mostly central-town buildings, not houses. The paid
  reader could not be run on the other 46: the API key's credit is spent
  (no charge made). Next: find the build stage that bends a reading's
  seams and let a reading through intact; then the reader on all 70.
  **Readings now pass through the build intact (16 Nov, code on
  `point-roof`, not yet in a district build).** Three stages were damaging
  them, each traced on the six roofs above. (1) The LiDAR reshape stages in
  `build_layout_geojson` (`split_steps`, `split_lower_levels`, then
  `merge_coplanar_faces`) cut a face where the returns step and merged the
  piece into the face across the ridge: 4735378's two 52 m2 faces left as
  63 and 40 m2. A roof holding reading faces now skips them, as a plain
  form does; planes are still refreshed. (2) The like-plane merge at the end
  of `_attach_building_geometry` merged faces the reader drew apart
  (5371137: 20 faces read, 13 left). Reading faces now stand through it as
  drawn faces do. (3) The trimmed plane fit starts from least squares, so
  plant or a tree over a third of a flat face tilts it and the face is
  thrown away as "not one plane" and re-cut (5370320: 9 deg, 23% on plane,
  where a 1 deg plane holds 64% and the rest stand above). A reading face
  that fails is retried on the plane most returns lie on, and kept when
  under 15% of returns fall below it (`_dominant_plane`); a missed ridge
  still fails (4735104: 41% below). `SOLAR_KEEP_READINGS=0` turns (1) and
  (2) off. Same 24 roofs, built blind: **4 right before, 9 after; the
  readings as read score 10.** Lines within 0.3 / 0.75 / 1.5 m: 35 / 58 /
  71% before, 42 / 67 / 78% after (as read 45 / 68 / 78%). Panels on the 24:
  2,413 to 2,598. The one still lost is 4735104, where the reader missed a
  ridge and residual fill places it badly. Renders:
  `docs/review/readings_16nov_before_fix.jpg`,
  `docs/review/readings_16nov_after_fix.jpg`. Not measured: the 5,658
  student-read homes on the live map (trained on these roofs, so no fair
  score here; needs a district build and a blind check), and whether the
  student's readings deserve the same trust as the paid reader's.
  Tests: fast suite passes. The full suite fails on this branch with or
  without this change, identically (28 golden buildings and the synthetic
  region, 606 -> 415 panels): the references predate the branch's
  panel-fitting and reading work and have not been re-recorded. To do:
  re-record on the VM once the branch's layouts are accepted.
  **District build with the fix launched (15 Nov 23:12 UTC = 16 Nov midday
  NZ)** on the owner's word. VM started 23:09 UTC through `vm_start.sh`
  (about 153.4 of 165 h used before). `point-roof` at cc9334eb synced. Every
  changed line acts only on faces marked `from_reading`, so
  `tools/rekey_unaffected.py --from-hash 0cd1aeb44b88 --apply` carried the
  build keys of the 26,851 buildings with no photo reading to the new code
  hash (bfbc016ffcd4); the 5,987 with a reading rebuild. Keys before the
  carry are in `~/v79b_keys` on the VM; the published layouts in
  `~/v79b_layouts`. `run_district_build.sh --regions "<data/out less
  akl_*>"`, log `~/readings_fix_build.out`. Regions over a tenth stale build
  in full (about 20,700 buildings), so the estimate is 6-8 h. Still to do:
  the deploy gate against v79, renders of what it flags, the owner's word
  before any publish, stop the VM, record the hours.
  **Reader extended to the pilot homes the student drew (16 Nov, in
  progress).** The owner's blind picks on fresh houses put the reader's
  lines ahead of production on 20 of 24 and the student's on 13 of 24, so
  the student's homes are being re-read by the reader, run as agents in the
  session (no API charge; about 19k tokens a roof, six roofs to an agent).
  First 60 of the 299 pilot homes holding a student reading: 45 rated 0.4 or
  over and ingested, 15 under and left on the student. Built both ways
  (student -> reader): panels on the 45, 1,535 -> 1,353; sample render
  `docs/review/reader_vs_free_model_16nov_sample.jpg` (agent's reading, not
  a measurement: the reader's lines are cleaner on most, and it finds
  ridges and hips the student misses; some of its obstruction outlines are
  too large). The other 239 are being read in waves. Readings are in the
  scratchpad (`teach1/`, `teach2/`) until all are in; then into
  `data/vision_faces/`, up to the VM, and a patch build. Tried and dropped
  the same day: moving a reading's seams onto the LiDAR plane crossings
  (`seams_to_plane_lines` on the 24 census roofs: lines within 0.3 / 0.75 /
  1.5 m unchanged at 42 / 67 / 78%).
  New layouts kept in `~/v79b_layouts` on the VM. VM stopped 09:29 UTC:
  7.9 h this start, about 153.4 of the month's 165.
  **Pilot built locally for a preview (14 Nov):** every stage of the plan
  run through `src/run_stage.py`, then `emit_region` and `combine_regions`
  (23 minutes; `tools/pipeline.py` stops at preflight here because the GDAL
  command-line tools are not installed on this Mac). 318 homes from vision
  readings, 368 from the student, the rest as before. View with the
  `solar-preview` server at
  `http://localhost:8000/solar-map/rooftop-solar.html?localdata=1`: on a
  local server `?localdata=1` reads the data beside the page instead of the
  published release (`rooftop-solar.html`, DATA_BASE). The other 23 regions
  in that local set are older local copies, not the live v78.
  **Cost rules out a reader call per building** (owner, 14 Nov: millions of
  buildings nationally; roughly 5-10 cents each, unchecked against the
  price list). Direction: the reader labels a few thousand roofs once and a
  small local model is trained on those labels and run free on the VM;
  whether the small model keeps the reader's quality is untested.
  Not done: lines snapped to LiDAR plane intersections; `emit_region` moving
  a vision roof's drawing back by its stored slide (the review renders do);
  a reader that calls the API instead of session agents (paid; estimate
  before any district run); other towns. Fast tests pass.
- **Roof read from the photo by a vision model (14 Nov, first test).** Owner's pinned notes on the 24 point-roof houses
  (`data/blind_check/owner_notes_13nov_point_roof_houses.json`): 2 of 24
  right; wrong roof lines on 15, an obstruction missed or a panel over one
  on 12, panels over empty space, a balcony, a valley or a ridge on 9, the
  outline off the photo on 8. Two causes found for the outline: the review
  page drew the layout in the LiDAR frame without moving it back onto the
  photo (emit does this from `image_shift.json`; `tools/layout_ab.py` output
  does not), and `point_roof.register` slid 4734808 1.5 m where the measured
  lean is 0.7 m. Test of the photo-first route: a Claude vision reader traced
  24 hand-drawn pilot dev roofs from a gridded photo crop alone (never shown
  the markup), scored with the benchmark's arithmetic: line F 0.664 (lines
  right 15) against point faces 0.621 (11) and production 0.575 (11); face
  IoU 0.655 / 0.665 / 0.644. The reader's own confidence separates its
  results: at 0.5 or over (15 roofs) line F 0.81, 11 right; under 0.5 (9
  roofs: dark, blurred, shadowed or overexposed photos) 0.41, where point
  faces score 0.56. Vision where confident and point faces elsewhere: 0.72,
  14 right. One untuned prompt, one read per roof, no snapping to LiDAR or
  image edges. Next: snap traced lines to the LiDAR plane intersections and
  take pitch from the returns inside each traced face; use the reader's
  obstructions and not-roof areas; wire as a reading and judge blind on
  houses. A district-wide run is a paid API cost to confirm first.

- **Faces straight from the raw LiDAR points (13 Nov, behind
  `SOLAR_POINT_ROOF=1`, off; branch `point-roof`).** `src/point_roof.py`:
  slide the outline onto the roof-height returns; grow planes on the returns
  (not the rasterised grid); roof lines are the planes' exact intersections
  plus fitted step lines; cut the outline by every line; one graph cut gives
  each cell a plane or "no roof here"; flat planes that meet without a step
  are one deck. No trained model, no photo, about 0.3 s a roof for the
  faces. `python src/point_roof.py <region> --ids ...` writes
  `data/point_faces/<id>.json` (selected-faces schema plus the slide);
  `roof_partition.selected_doc` reads it first and
  `outline_fit.fitted_outlines` applies its slide. The survey supports it:
  9 returns/m2, about 2 cm of noise across a plane. Blind on the 70 drawn
  pilot roofs through `tools/layout_ab.py`, production -> switch on: line F
  0.584 -> 0.614, lines right 33 -> 36, faces right 25 -> 24, face IoU
  0.651 -> 0.674; by roof, line F better on 21, worse on 21. Layout of the
  70: 335 s -> 87 s. A wash on the benchmark. Its smoothness weight was
  picked on these 70, and production's detectors trained on many of them;
  other towns and the held-back 30 are unscored (their point clouds are on
  the VM). Blind side-by-side for the owner, the 30 roofs whose seams differ
  most: https://claude.ai/artifact/JZUYsLVV85GS4yQuX95t8b (answers in its
  `answers` collection; key and the agent's calls, recorded first, in
  `data/blind_check/answer_key_13nov_point_roof.json`: points 19,
  production 5, same 6).
  Owner's verdict (13 Nov, `data/blind_check/owner_13nov_point_roof.json`):
  points better on 14 (2 of them from the scores, no pick made), production
  on 3, same on 12, unsure 1. Mean score out of 10 on the 24 roofs scored
  both ways: production 2.3, points 4.1; points scored higher on 16, lower
  on 1, equal on 7. The agent agreed on 13 of the 17 decided. On r30
  (5371108) the pick says production and the scores say points (3 vs 5).
  Fault tags, production / points, of 24: obstructions 14 / 10, roof lines
  14 / 8, panels across a ridge 3 / 5, outline 3 / 3, over empty area 2 / 0.
  So the owner prefers the point faces where the benchmark called a wash
  (line F better on 21, worse on 21), and at 4.1 out of 10 they are still
  far from good: obstructions are now the most common fault, then lines.
  Second page, as the owner asked (the first had too many commercial roofs,
  and one overall pick was hard where one drawing had the better panels and
  the other the better lines): 24 random pilot houses (zone class home,
  70-350 m2, seed 1311), one pick each for roof lines, obstructions and
  panel layout (`tools/review_page.py --aspects`):
  https://claude.ai/artifact/A38LDAsCTByYVNhBz5xXni (key
  `data/blind_check/answer_key_13nov_point_roof_houses.json`; picks in
  `owner_13nov_point_roof_houses.json`). Owner's picks, points / production
  / same: roof lines 12 / 8 / 4; obstructions 3 / 4 / 13 (4 can't tell);
  panel layout 8 / 9 / 7. On houses the point faces have a small edge on
  lines and none on panels. The agent called 20 of the 24 "same" from a
  contact sheet and matched the owner's lines pick on 6: thumbnails do not
  show what the owner sees.
  A pick does not say what is wrong, so the same 24 houses are on a page
  where the owner pins the fault on the point build's drawing and describes
  it (`tools/annotate_page.py`, pins as image fractions, map bounds in
  `data/blind_check/notes_key_13nov_point_roof_houses.json`):
  https://claude.ai/artifact/DbWrnP9P7qBQfBpUux872M (`notes` collection).
  The 8 houses where production's lines won come first. Awaiting notes.
- **The benchmark's truth drops drawn lines (13 Nov).** `markup_benchmark`
  takes the roof's lines from the label's derived faces, and a drawn line
  that closes no face is not in them. Over 150 drawn roofs (held-back
  excluded) 22% of drawn line length is missing from the truth; 45 roofs
  lose over 20%, 17 over half (15B Frankton Rd 4725546: 10 lines drawn, 2
  faces). A build that finds those lines is scored down. Score against the
  lines as drawn as well (`evalrecon.py` `dl_f`: production 0.620, prototype
  0.671 on the 70), and repair face derivation for open-ended lines.

- **Faces messier than real roofs (11 Nov, five Wakatipu Heights houses).**
  All five readings scored under the 0.60 trust line (four ended on the
  LiDAR path, one on SAM), so faces follow DSM pixels: jagged edges,
  slivers, ridges off the walls, where the photo shows plain gables and
  hips. Benchmark, 178 drawn roofs (lines right = line F >= 0.7, faces
  right = face IoU >= 0.8):

  | Arm | line F | lines right | faces right |
  | --- | --- | --- | --- |
  | production | 0.573 | 79 | 43 |
  | simple form where confident | 0.575 | 79 | 44 |
  | simple form forced everywhere (`SOLAR_HYP_FORCE=1`, trust 0) | 0.504 | 52 | 36 |

  Straight seams (`src/face_rectify.py`, 11 Nov, off: SOLAR_RECTIFY_FACES=1).
  Stage probe on the five: the faces leave segmentation already traced,
  `fit_seams` multiplies their vertices (36 -> 528 on 4750978) and
  `straighten_faces` refuses three of the five outright. The new last stage
  paints the faces on a 0.1 m grid, fits each shared seam with straight
  lines (split only at a real bend, snapped to the walls or 45 deg),
  re-cuts the roof along them, and keeps the result only if every face
  stays near its area and the LiDAR fits no worse. It straightens two of
  the five (4751237: 55 -> 27 vertices, one straight ridge); on the other
  three the faces themselves are wrong and it refuses. Benchmark, same
  178 roofs, off -> on: line F 0.590 -> 0.591, lines right 82 -> 82, faces
  right 43 -> 42; it changed 104 roofs and cut their vertices 29% (5,865
  -> 4,149). Line F counts a seam within 0.75 m as right, so it does not
  see wobble; whether it reads as less messy needs a blind side-by-side.
  The larger error is face structure, not seam wobble.

  Ceiling of per-wall roof forms (12 Nov, drawn roofs less the 30 held
  back, 155 scored). Each outline wall either rises as an eave or ends as a
  gable, every slope at one pitch, the roof the lower envelope of those
  slopes; the eave/gable choice is made per roof by an oracle that sees the
  markup, so this is the best such a model can do. Lines right / faces
  right, production vs ceiling:

  | Drawn roofs | n | production | ceiling |
  | --- | --- | --- | --- |
  | one level (no drawn step) | 46 | 25 / 24 | 36 / 25 |
  | 1-3 steps | 33 | 17 / 11 | 4 / 6 |
  | 4+ steps | 76 | 29 / 4 | 11 / 6 |

  So forms fitted to the outline can add at most ~11 roofs, all single-level;
  109 of 155 drawn roofs have steps between levels, where production already
  beats any outline form. On the 4+ step roofs production is under-split
  (22 of 76 built with under two-thirds of the drawn faces; face IoU 0.53).
  Drawn line found within 0.75 m by production, by kind: ridge 64% of
  7,224 m, valley 53% of 3,401 m, step 47% of 5,275 m (a step drawn on the
  outline counts as missed here, so the step figure is a floor). Steps are
  a third of all drawn line and are height jumps the LiDAR sees directly.

  Step split (`src/face_steps.py`, 12 Nov, on by default, SOLAR_STEP_SPLIT=0
  off): a face whose returns lie on two planes at least 0.45 m apart along
  their boundary is cut there. Blind, 178 drawn roofs, vs without: line F
  0.590 -> 0.595, faces right 43 -> 46, lines right 82 -> 81; 37 roofs moved
  (line F up 20 / down 8, face IoU up 20 / down 6). Folds as well
  (SOLAR_STEP_SPLIT=2) add nothing. Where the drawn steps go (drawn roofs
  less the held-back, 0.5 m samples, built roof tested 0.75 m each side):
  found 2,354 m; roof both sides but no seam 1,592 m; roof on one side only
  676 m; no roof either side 295 m. Of the steps inside one built face
  (1,098 m measured), half show under 0.3 m of height change in the LiDAR
  (each side's local plane carried to the line): invisible in this survey.
  Gate counts on the stepped drawn roofs: 660 faces read as one plane, so
  faces rarely span a visible step. One-sided steps: 523 m border drawn
  roof the build leaves out, but drawn roof missing from the build is 4.4%
  of drawn area (3,892 of 88,223 m2) and half of it is three large pilot
  roofs (4725584, 4740503, 4726050); 374 m are drawn on the outline. So no
  step rule gives a large gain; the larger measured lever is still choosing
  the better reading (below: best reading already drawn 77 roofs right vs
  the pick's 48).
  Golden roofs (`tests/test_golden.py`, recorded for v52 on Linux) fail 28 of
  28 with or without this change: stale since before 12 Nov, re-record on
  the VM at the next build.

  One flat/gable/hip/pyramid per rectangular part is too crude to lead:
  real roofs join forms (gable plus hip ends, dormers, L and T ridges) that
  it does not model. Next: keep the readings and regularise their faces
  (straight edges, ridges and valleys snapped to wall directions, slivers
  merged), and extend the simple form to joined parts, judged one rule at a
  time on the benchmark and renders.
- **Flat commercial roofs cut into many faces (13 Beach St, #4734679,
  case opened 8 Nov: "This panel layout is terrible").** v72 has 19 faces
  on it: a SAM reading scored 0.37 (under the 0.60 trust line) and the
  LiDAR path both cut the decks along roofing seams, parapets and plant,
  plus slivers at 9-46 degrees over walls. Flat faces already rack along
  the building's walls (`panel_fitting._edge_aligned_axes`), so the angles
  agree; the damage is that each face is packed alone with its own
  setbacks, so one deck becomes 10 arrays of 4-22 panels with stepped
  edges, some in strips between walls and plant. Same family as 24, 48 and
  93 Beach St. Next: on flat decks at the same level (within
  `MERGE_MAX_STEP_M`), pack one grid across the deck and clip it by the
  obstructions instead of by face seams; judge on the case roofs and the
  CBD drawn roofs with `tools/layout_ab.py`, then blind.

- **Use the better reading.** On Josh's 131 drawn roofs the pipeline's pick
  scores line F 0.537 (48 roofs right); the best candidate it already drew
  scores 0.688 (77). Trusting the photo reading plus overlap-clip-only
  coherence (switches `SOLAR_SELECTED_TRUST`/`MIN_SCORE`,
  `SOLAR_FACET_COHERENCE`) scores 64 roofs / 0.601, but breaks messy
  commercial roofs (12 Stanley St, 42 Suburb St, 4734994, 5372596). No score
  or shape statistic separates good readings from bad. Vision referee
  (`tools/vision_referee.py`, photo + LiDAR relief, choosing among up to 4
  readings), scored on 130 drawn roofs (roofs with line F >= 0.7): pipeline
  pick 47, Sonnet 5.5 58 (35 better, 19 worse), Opus 5.5 at low effort 60
  (35 better, 13 worse; mean line F 0.536 -> 0.594; $1.79, about $0.014 a
  roof), best reading shown 73. Gating on its stated confidence makes it
  worse. In the build behind `SOLAR_READING_REFEREE=1`
  (`src/reading_referee.py`; `tools/vision_referee.py apply` writes the
  picks to `data/referee_faces/`): built blind with today's code on the
  drawn roofs, it makes no gain (line F 0.586 -> 0.582, 63 roofs right
  both ways, faces right 33 -> 36); of the 64 roofs it changes, 14 better,
  20 worse. The picks were made from candidates dumped on 24 Oct, and
  today's own pick (63) already beats that day's (47), so the referee was
  choosing against an older final. Re-asked on candidates from today's
  build ($1.79): its pick scores 62 roofs right against the build's own 63
  (best shown 78); built blind with the switch on, line F 0.586 -> 0.591,
  63 roofs right both ways, faces right 33 -> 36; of the 48 roofs it
  changes, 14 better, 15 worse. No gain: the switch stays off. The build's
  own pick has caught up with what the referee adds; the gap left is
  between the pick and the best drawing shown (63 vs 78), which neither
  finds. Head to head (`vision_referee.py pair`, Opus 5.5 at medium effort):
  on the 47 roofs where the four-way pick differed from the build's, the
  build's faces against that pick, asked twice with the order swapped, the
  pick taking the roof only if it wins both ($1.93, $0.045 a roof). Scored
  on the same candidates: line F 0.586 -> 0.598, roofs right 63 -> 64; of
  the 33 roofs it changes, 18 better, 11 worse (four-way: 19 better, 19
  worse). The two orders agreed on 42 of 47, and the first-shown drawing
  won 46 of 94, so there is no order lean; where they split, the challenger
  was worse on 3 of 4. Kept as a tool, not wired in: one roof gained, at
  about $0.03 a roof across a district. The gap to the best drawing shown
  (64 vs 78) is not one a referee closes.
- **Faces that don't meet in 3D.** `tools/layout_health.py` `seam_step`
  flags shared edges where the two faces' planes step over 0.4 m apart and
  the DSM shows one continuous roof. On the live Queenstown layouts: 6.8% of
  edges (20% of roofs) in the LiDAR frame, 14.5% (37%) at the faces the
  map draws, because `buildings3d.js` samples the DSM at faces moved by the
  photo lean (`img_dx`/`img_dy`) without taking it off. Next: sample at the
  unshifted position. Moving flagged edges to where the planes cross makes
  roof lines worse against the markup (line F 0.656 -> 0.593, 1 roof better,
  15 worse), and the step score does not separate good readings from bad
  (Spearman 0.06 vs line F); re-test with the point cloud and
  `SOLAR_MARKUP_FRAME=lidar` before using either.
- **Seam fixes behind switches, judged on the Mac.** The dangle join and
  DSM box tops are on; the empty-face refit and curved split are off.
  - `SOLAR_DANGLE_JOIN_M` (default 1.0, on; `src/roof_line_source.py`): a drawn end within 1 m of another drawn line
    is joined to it; each part of the cut must fit its own plane (70% of
    returns within 0.15 m). On the 54 marked roofs with such an end, 9
    change: drawn lines found rise on 8, seam steps 12 -> 10, panels
    2,096 -> 2,123. 19 Camp St's triangle becomes its own 1.1 deg face.
  - DSM box tops in the 3D view (on in this deployment: `site-config.js`
    `obstTopFromDsm: true`; `?SOLAR_OBST_TOP_DSM=1` elsewhere): over 6,254 boxes in three regions the
    box top's distance from the DSM falls from 0.80 to 0.49 m (area-weighted).
    Still to be looked at in the 3D view.
  - `SOLAR_EMPTY_FACE_REFIT=1` (default off): no panel change; 3 of 450 sampled roofs change
    before the 20 m2 floor, seam steps 10 -> 9. Low value; fine to turn on.
  - `SOLAR_CURVED_SPLIT=1` (default off): fires on 19 Camp St only, of about 456 roofs; the
    cut is a straight line across the face that nobody drew. Leave off.
- **Composite roofs.** `src/composite_roof.py` (a house as its wings, joined
  with straight valleys) is off (`SOLAR_COMPOSITE_ROOFS`). On 139 Shotover
  houses it explains a median 51 points fewer returns than the current faces.
  Needs proper wing fitting first.
- **Still wrong:** 14 Ballarat St (flat roof cut by skylight strips);
  4725584 (keeps a 148-piece reading); facade-top strips on 4740503's east
  block; 4 Kent St reads as a 14.6° gable in the LiDAR (Josh: flat);
  32 Frankton Rd layout order; 4728022 and 5372844 (stray small faces).
- **Verify:** 13 Plantation Rd (4727237), Kingston counts, and the cases
  awaiting a verdict (`tools/cases.py check`).
- **Open-ended drawn lines:** nine marked roofs need patching for the
  line-extension rule (`tools/patch_labelled.py`).
- **arrowtown_hills** builds 50 buildings and estimates none.

## Obstructions

- **Photo obstruction model in LiDAR towns.** On held-out towns the trained
  model (`data/models/photo_obstruct_v1.pt`) scores object recall 0.68 /
  precision 0.36 against the colour detector's 0.30 / 0.30. It is only used
  where there is no LiDAR. Retrain with the benchmark roofs held out, try it
  as the photo path (or referee for colour blobs) in LiDAR towns, and judge
  on `tools/markup_benchmark.py`. The colour detector draws 2/3 of the false
  obstruction area.
- **Small marks missed.** 97 of 163 small marks are missed (54 have contrast
  under 5 in the photo) and 254 small detections touch no mark. Run
  `tools/obstruction_bench.py` on the VM for all 98 complete roofs.
- **Over-carving:** colour blobs on a clean white flat roof (4725716) and a
  19.5 m² "height" obstruction only 0.15–0.23 m proud (4731172).
- **Obstructions with too few returns to judge** (50% on the CBD sample)
  need a photo check.
- **Watch:** 4735290 places panels over dark rectangles (skylights or
  existing panels).
- **Hips and valleys.** An overreach separated from its true face by roof
  with no returns cannot be judged. Colour-only blobs sitting on the plane at
  a fold are shading, but a flush skylight looks the same to the LiDAR: any
  fix must use the blob's shape or position, not its height. Check real
  roofs with `tools/explain_obstructions.py <id>`.

## Imagery

- **Weak but self-consistent lean (4 Dec, not shipped).** A match under
  `SHARP_MIN` borrows its neighbours' median even when its own window and the
  roof-only look agree. 32 Frankton Rd: own (0.1, -1.2) at 3.6, roof look
  (0.1, -1.3) at 3.8, shipped borrowed (0.0, -0.4). 36 Stanley St: own
  (-0.8, 0.6) at 3.5, roof look (-0.8, 0.5) at 3.3, shipped (0.1, 0.0). A
  rule "own and roof look agree within `ROBUST_M`, both at sharpness >= 3.0,
  within `SECOND_LOOK_MAX_M` of the neighbours" passes 103 of pilot's 215 weak
  roofs and moves 20 by more than 0.5 m. The agent's blind calls on a
  render sheet of those 20 chose the new shift on 4 of 10 decided: not
  evidence for it. Needs the owner's blind verdicts (sheet
  `docs/review/lean_blind_4dec.jpg`, key `data/blind_check/lean_4dec_key.json`). Separately, 36 Stanley St's layout faces sit (0.6, -0.7) m
  from its LINZ outline in the LiDAR frame, while `outline_fit` records a
  (-1.0, -0.5) slide: find which stage moves them before judging the lean.
  32 Suburb St's lean is trusted (0.9, -1.0 at 6.0) and sits on the photo
  roof in the cached tiles; the photo roof is larger than the LINZ outline
  on its north and west sides (eaves, below).
- **Survey-year photo for markup and image steps.** Measured on 98 roofs:
  more precise (0.335 vs 0.328) but finds a fifth fewer small objects. Retry
  with the vent contrast threshold tuned per photo
  (`SOLAR_MARKUP_FRAME=lidar`, `SOLAR_PIPELINE_PHOTO=reference`).
- **One shift per building is not enough on big roofs.** 32 Frankton Rd
  (4,000 m²) leans unevenly.
- **Eaves.** 6.6–18.8% of roof-height returns fall outside the LINZ
  footprint, by up to 2 m, so roof area is understated. Needs per-edge
  treatment judged against the drawn outlines.

## Model

- **Calibration point.** Re-check the SolarView cloud factor against the
  Queenstown Aero normal.
- **System derate.** Recalibrated to 13.79% (5 Nov, glass reflection
  folded in; 16.4% total with the inverter, `config.PV_ASSUMPTIONS`). The
  map sits about 5% above PVGIS (1,276 vs 1,215 kWh/kWp,
  `src/validate_against_pvgis.py`), deliberately: PVGIS uses generic
  temperature and system losses. A derate-only change is a `--yield-only`
  rebuild; it leaves each panel's stored shading_factor valid.
- **Low-solar runs: station-corrected in Central Otago; the rest of NZ needs
  stations.** Each valley cell within 0.5° of a pyranometer in
  `climate/stations.json` has its days mapped onto the nearest station
  (`tools/station_qmap.py <dir of DataHub CSVs>`): Queenstown Aero, Cromwell
  (26381), Alexandra (43904), Wānaka (41237, also Hāwea and Makarora). All 35
  built Otago regions use a station (`tools/sunlight_coverage.py`). Measured,
  May-July 2016-2025: Cromwell's pyranometer has days under a fifth of the
  year's average on 22.9% of days, ERA5 10.2%; longest run 13 days (8-26 Jun
  2023) against ERA5's 4. On a north roof through the page's own code,
  2007-2025, low days: sensor 1.9%, ERA5 before 1.1%, after 2.1%. Audit, 25
  Nov 2026:
  - **The measured runs hold up.** NIWA's June 2023 summary puts an
    inversion over inland basins from 6 to 25 June and Cromwell's lowest June
    sunshine since 1979 (54 hours). The four Central Otago sensors agree on
    90% of winter days (dark = under half the month's average, 2019-2025);
    Cromwell is the foggiest (16.9% of winter days, five runs of 5+ days),
    Alexandra 13.8% with none.
  - **Every station's sensor is now checked** (`read_station_audited`):
    Wānaka's is shaded on clear winter mornings (9-10 am at 16-31% of its
    midday level, Apr-Aug); those hours are taken out. Its clear June days
    still read 0.78-0.80 of the satellite against 0.89 in summer: more shade
    in the low-sun hours the check does not judge. Cromwell, Alexandra and
    Wānaka read 5-11% under the satellite on clear days in every month
    (Queenstown Aero 0.96-1.00): a calibration offset. It does not touch the
    maps (shares of the month), but it does touch any yearly figure taken
    from these sensors. Lauder's low 1992-94 is Pinatubo haze.
  - **No independent weather reports here:** the Iowa State METAR archive
    has no NZ airports, NOAA's ISD only Queenstown and Tara Hills.
  - **The longest spells stay short.** The map cannot add a fog spell ERA5's
    sequence lacks (the 13-day spell maps to about 5). Tried and not enough:
    the Himawari satellite (r 0.98 at Queenstown, blind to most basin fog),
    a regression on ERA5's daily and hourly weather (r 0.79, longest run 5),
    a second table for days after a dark day.
  - **The low-day threshold** stays at 20% (decided 25 Nov 2026). At 20% the
    June 2023 spell (3.5-6.3 kWh a day on a test roof whose clear June day is
    24.5) reads as runs of 3-4; at 25-30% the sensor shows 9.
  - **Next, for the rest of NZ:** (1) every DataHub global-radiation
    station, hourly, into `data/stations/`, listed in `climate/stations.json`;
    (2) daily sunshine hours for Cromwell (1979 on) and Alexandra: a longer,
    independent record to test the maps' 86-year runs, and the denser network
    for towns with no pyranometer; (3) `tools/fetch_era5_cells.py --region`
    for each new region; (4) with stations outside the inland basins, test
    whether a satellite map is a safe fallback there (inside them it is not).
    12431 (1996-2012, likely Clyde) is not listed: position unknown, and a
    50-day run under clearness 0.4 ending 6 Sep 2012 no other station has.
  - **Frost and snow on panels** in freezing fog are not modelled.
- **Wānaka and Hāwea yearly sunlight is calibrated to Queenstown Aero, but
  Wānaka's own pyranometer (41237, 2015-2026) measures 1,341 kWh/m2 a year
  against Queenstown's 1,470 (-9%), June 0.96 against 1.34 kWh/m2/day
  (-29%).** Cromwell (1,446) and Alexandra (1,377) sit near the Clyde normal
  the model uses. Adding these stations to `NIWA_MEASURED_GHI_STATIONS` in
  `src/solar_model.py` changes every panel's kWh there and the beam share in
  `shading_factor`: a full rebuild, fixture regenerated. **Held until the
  station records are audited:** Wānaka's sensor reads clear June days ~28%
  under the Himawari pixel (shading at the site), and Cromwell and Alexandra
  read 5-9% under it in every month (sensor offset). Measured with the rows
  as computed (Wānaka with its shaded 9-10 am hours taken out), kWh/kWp on
  every v78 panel: Wānaka and Hāwea -9.4 to -9.9%, Cromwell and Bannockburn
  +2.4 to +3.1%, every other region unchanged.
- **Fog-aware dark days from public data: MODIS fog + ERA5 (research, 4 Dec
  2026; `tools/research/fog_modis/README.md`).** A 0.02 degree cell is fogged
  when NASA MODIS shows it bright and grey on both overpasses (about 10:30
  and 13:30) under a warm cloud top (band 31 at 264 K or more; frontal tops
  read about 240 K). An ERA5 cell is fogged when half its valley floor is,
  and its clearness is capped at 0.20. May–July 2016–2025, dark share /
  longest run: Cromwell 20% / 9 (sensor 23% / 13, ERA5 10% / 4), Wānaka
  17% / 6 (24% / 9, shaded sensor), Queenstown 11% / 3 (11% / 4). Day-to-day
  correlation with Cromwell's sensor rises from 0.60 to 0.74. ERA5, BARRA2
  and Himawari all miss basin fog. Licences: ERA5, BARRA2, NASA GIBS and
  Copernicus DEM allow public derived use; Himawari (JAXA) and PVOutput do
  not. Earth Sciences NZ DataHub says derived "Outputs" need written
  consent, which may cover the station quantile maps the map already ships
  (ask them). Done: whole-NZ daily features for May–July 2016–2025 on the
  VM (`nz_daily.py`, `~/fog/out`); the 2002–2025 all-month fetch is running
  there. A quantile map cannot carry fog: it keeps ERA5's order of days
  (Cromwell 22% / 6, correlation unchanged). Next: (1) when the fetch ends,
  write a per-day fog mask per valley ERA5 cell for July 2002 on, plus a
  quantile map for the years before; (2) `low_solar.js` caps a masked day's
  clearness at 0.20 in cells with no station map, with a test; (3) check
  against any station outside Otago before calling it national.
- **NREL Himawari sunlight (optional).** The NSRDB Himawari files are public
  on AWS (2015–2020; CC BY 3.0 US), but Himawari's sunlight retrieval misses
  basin fog (above), so it adds little over ERA5 for dark days.
- **No-LiDAR towns** (Cromwell, Glenorchy): tell gables from hips with the
  roof-line model on the photo; pick pitch per building type; add Pisa
  Moorings (~450 outlines) if wanted. If these towns grow, retest photo-only
  roof reading on panel counts rather than sunshine.

## Map

- **At the next build: detailed building types from OpenStreetMap (16 Nov;
  code done, not built).** `classify` now reads
  `data/regions/<r>/building_uses.json` (churches, marae, emergency, sport,
  accommodation, retail, office, farm) ahead of the zone and the size, and
  the video offers one building type on its own. No region shows any of it
  until, on the VM: `python tools/fetch_osm_uses.py` (every region; it
  needs internet, retries the public Overpass servers and keeps a day's
  answer), then a re-emit and combine. Do it as part of the next build
  that re-emits anyway; no VM run was started for this on its own. Measured
  on the Wakatipu regions only: 11 places of worship, 8 emergency, 12
  community, 187 accommodation, 237 shops; Wanaka and Upper Clutha are
  unmeasured. After the build, check the churches by name against the map
  (one "place of worship" is named Literacy Aotearoa) and that the type
  chips and the "Other" dashboard row read sensibly with fourteen types.
- **At the next major build: panels one zoom level further out (16 Nov;
  open).** Below zoom 13 the map says "Zoom in to see panel layouts"
  because the panel-area tiles start at z13 (`src/emit_region.py`, the
  `_layout_lo` pass, 13-14). Showing them from z12 means cutting that pass
  from 12, re-emitting every region, and moving the front end's matching
  limits (`panel-areas-fill` minzoom, the zoom hint; the totals switch at
  `BUILDING_MIN_Z` is separate). Expected gain is small: at z12 a pixel is
  about 13 m and a home's panels are 7-8 m across, so homes are specks and
  only large roofs read as panels. Not worth a re-emit on its own; do it
  with a build that re-emits everything anyway, check the z12 tile sizes
  against the 200 kB per-region budget, and judge it by a render.
- **Panels skewed on the map by tile rounding (11 Nov; fixed, v78 live).** Built panels are square in the layouts, but the map drew
  many as rhombi. Cause: the z15-16 panel tiles were cut at tippecanoe's
  default detail (12), about 0.1 m per tile unit at z16, and the map
  overzooms z16, so each corner was rounded and simplified by up to
  0.1 m. On frankton_arm_lake 71% of panels came out more than 2 deg off
  square (up to 10 deg). `src/emit_region.py` now cuts that pass at
  `--full-detail=16` (0.007 m): over the 35 re-emitted regions 2.9% of
  panels are off by more than 2 deg (panels cut at a tile edge), for 13%
  more bytes (panel_layouts.pmtiles 80.1 MB). Served from v78 (11 Nov).
- **Buildings with no outline: pressed flat in the 3D ground (11 Nov; v77
  live).** The large block on Beach St / Rees St,
  Queenstown CBD (NZTM ~1258205, 5004375; a finished flat roof with a glass
  skylight today) has no LINZ outline: the outlines come from the 2021
  photos, which show it under construction with a tower crane. No outline,
  no solid, and `flatten_buildings` pressed only outlined footprints, so
  the 3D view draped the 2021 survey there, crane and scaffold included, as
  spikes. Not glass: the skylight did not exist when the survey was flown.
  `unoutlined_structures` (tools/build_terrain_tiles.py) now finds such
  structures by a top that is flat at 5 m, walled, raised, unoutlined and
  not green in the photo, and presses it to the ground beside it. On pilot
  it finds 6, all real (two construction sites, three houses, a moored
  boat); without the photo test it found 61, mostly tree crowns.
  `flatten_buildings` also falls back to ground up to 15 m out when a
  footprint's 2-5 m ring is all other buildings (none on pilot).
  v76 (live 11 Nov) carried the first version: 341 structures over the 35
  served regions, but on the Beach St block it pressed only the flat
  patch, leaving the rim and the crane core 8-15 m up, still spiky in 3D,
  and one patch's 1-4 m ground ring sat on the deck's own rim (ground
  324.7 m, street ~316 m). The structure now grows from the patch through
  connected raised, unoutlined, non-green cells, widened 12 m to 48 m in
  6 m steps until a step adds under 5% (walled; a slope keeps growing and
  keeps the 12 m shape), and its ground is read 3-10 m outside the whole
  shape. On pilot the block is pressed whole to 315.3 m; the other five
  sites are unchanged in kind. Tests: tests/test_terrain_ground.py (9).
  v77 (live 11 Nov) is v76 with terrain_ground rebuilt this way
  (`tools/build_terrain_tiles.py --ground --out <dir> <served regions>`):
  335 structures over the 35 served regions; the block samples flat at
  315.3 m in the served tiles (324.7-329.7 m in v76) and renders flat in
  3D. Next: draw such a
  structure as a plain box solid rather than leave it flat; an estimate
  needs an outline (the roof may have changed since the survey).
- **Zoomed-out savings: live in v75 (11 Nov).** Cells carry money groups
  (`mg`); the total prices them below zoom 13. Live: $14.95M/yr over ~14,966
  roofs at zoom 11.5 over Queenstown; $37.2M (zoom 8.5) and $37.3M (zoom 5.5)
  over the district's 31,611 roofs. Each cell size ships only at its band's
  zooms (building_cells.pmtiles 7.9 MB); one zoom-9 tile over central
  Queenstown is 780 kB, the largest. v75 re-emitted v74's layouts: no roof
  changed. Re-emit directly (emit_region per region, then combine_regions),
  not through run_district_build.sh, while every building is stale.
- **Waiting for the next full rebuild (not yield-only)**: the sunlight
  calibration fix (flat roof now reproduces SolarView's 1,362.5 kWh/m2;
  v71 is 1.9% high flat, 3.5% high on north faces at 25 deg, in the
  Queenstown district), the heat map shading like panels, sys_kwh_N by fill
  order, and the PV notes' 16.4% losses. A yield-only rebuild would keep
  each panel's stored shading_factor, whose beam share comes from the old
  sun model; rebuild in full. Since v74 (8 Nov) the geometry code changed
  too (edge gap and both frame-search fixes on by default, the drawn-outline
  markup), so on 10 Nov tools/patch_stale_selected.py marked every building
  in all 35 served regions stale: the next build is a full re-lay of every
  region, many VM hours, not a patch. Plan it at the start of a month's VM
  budget (data/vm_budget.json).
- **Judgement calls from the independent review, not yet acted on:**
  terrain shading is nearly inert in the yield model (pilot horizon on vs
  open: -0.4% flat, -0.8% north at 25 deg) because one monthly cloud factor
  and Erbs put ~95% of low-sun light in diffuse; per-town pricing for
  Wanaka and Cromwell (EA region 35) where the map now uses Queenstown's;
  the coverage ladder uses plan area against true panel density (about 10%
  conservative on a 25 deg roof); the three horizon products reach 20 or
  30 km; colours and economic size ignore a saved battery.
- **Browser checks before a front-end release: one command (29 Nov).**
  `node tools/browser_checks.js` serves the checkout, opens a roof in
  headless Chromium and runs all six checks at desktop and phone width
  (about three minutes; needs the playwright package and the network). On
  v89 with this checkout: all pass. It also fails on a script error and on
  the page's own "[money]" log.
  - *Fixed with it:* selecting another roof re-rendered the roof being left
    (`syncModeUI`, reached through `selectBuilding` before the new panel is
    shown) against the new selection's state: the old card showed mixed
    figures until the new one replaced it, each change of roof paid for a
    whole extra card and curve render, and the "[money] card 350, map 8500"
    log fired three times a click, so nobody could read it. The recompute
    now runs only when the open panel's roof is the selected one; a change
    of map mode still recomputes the open card.
  - `tools/money_check.js` clicked the average of a roof's corners, which is
    off an L-shaped roof ("card did not open"); it now clicks a point it
    has checked is on that roof.
  - Not in CI: it needs a browser and the published data. Not covered: the
    dark theme at phone width as a separate pass, Heat Map mode, the
    lightboxes (A day in each season, Resilience, How this map is made).

- **3D view.** Solids are drawn over the map, so a hill or tree between the
  camera and a building does not hide it. Cars in the DSM stand as blobs.
  The sun simulation's shade comes from the LiDAR survey, so a building built
  or removed since the survey casts (or blocks) nothing new; the photo under
  the 2D shade carries its own shadows from the day it was flown.

## Scale

- **National, with fast roof updates: the plan (11 Nov).** Measured on the
  Queenstown district (35 regions, 32,838 buildings, one 16-core VM): a full
  re-lay took 10.7 h (v72), about 14 core-seconds a building. Wanaka
  (8,565 buildings) by stage: layout 2,400-2,900 s, gate_panels ~1,800 s,
  heat-map raster ~2,300 s, emit ~550 s. At that rate New Zealand's ~2M
  buildings are ~7,800 core-hours a full re-lay, about NZ$490 of spot VMs,
  plus the face readings (predict_faces, ~10 s a building in one process)
  once. Two things make a roof change take hours, not days:
  1. **Re-run only what a change touches.** Today one build key per
     building covers all the geometry code, so any change re-lays everything
     (on 10 Nov every building was stale). The heat-map raster reads only
     the LiDAR and the building's shading, not the faces (its header), so a
     roof-line change should not re-run it; the panel gate's LiDAR checks
     belong at fit time. Give each stage its own key per building and skip a
     building whose new faces equal its stored faces: a roof-line change then
     re-lays only the roofs whose faces moved, and only layout and emit run.
  2. **Run it on the fleet.** `tools/fleet.sh` + `src/gcs_queue.py` spread
     regions over spot workers; the regional CPU quota (100) caps it at six
     16-core workers, ~80 h for a national full re-lay. A quota request (e.g.
     800 CPUs) brings that to ~10 h at the same cost. The fleet has never
     run (dress rehearsal below).
  Rollout of a roof change: the drawn roofs blind (minutes), one district
  (hours), then national in the background, busiest areas first; each
  building already carries its model version (`mv`), so a half-rolled-out
  map stays consistent per building.
- **Dress rehearsal on one city** (docs/ai-agents/archive/national-rehearsal.md). The fleet
  (`tools/fleet.sh`, `src/gcs_queue.py`) has never run as a fleet. LINZ and
  OpenTopography fetch rates are unknown (`tools/measure_fetch_rate.py`). The
  real region-pack ratio is unmeasured (`src/pack_region.py` prints it).
- **Bucket serving** is untested at national scale.
- **Git history** still holds 2.3 GB of old data. A rewrite needs Josh and
  Cameron to agree, and everyone re-clones.
- **The VM cannot upload** (read-only storage scope), so publishing runs
  from a laptop or the "Build and publish the map" GitHub Action.

## Product

- Email updates (Buttondown) wait until the leaderboard has real change data.

## Standing rules

- Hand-drawn markup always wins over fitted geometry.
- Judge changes by measurement against the markup or by the render, never by
  totals alone.
- Nothing at district scale is built on a laptop. The VM builds; the laptop
  only relays through `tools/deploy_from_vm.sh`.
