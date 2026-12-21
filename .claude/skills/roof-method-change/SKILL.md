---
name: roof-method-change
description: The loop for changing how the NZ solar map reads roofs (outlines, faces, ridges, obstructions, panel placement). Start on three houses, then the 100-roof ledger, then a blind review, then the held-back roofs. Use before proposing, testing or shipping any change to roof geometry or panel layout.
---

# Changing the roof method

The target is automatic output equal to the owner's hand markup, on roofs
the method has never seen. Aggregate scores over dozens of roofs hid
fundamental faults, such as markup in the photo frame against a build in
the LiDAR frame up to 2 m apart. So a change is proved small first, then
widened.

## Priorities

Outline and roof faces/lines first, panel placement second, obstructions
after. A low score on one measure does not make that measure the next
thing to fix. A good roof shape on a good outline decides whether a layout
is usable at all.

## The loop

1. **Three houses.** Pick about 3 homes (not commercial, never from the
   holdout). Look at each with markup, LiDAR and 3D side by side. Fix
   what is wrong in **general** terms: no special cases by building id.
   Repeat until all three are right.
2. **The 100 development roofs.** `tools/roof_ledger.py round <label> <maps dir>`
   scores each roof as right or wrong on outline, lines and faces against
   the markup, within 0.5 m. `tools/roof_ledger.py diff <a> <b>` lists the
   roofs that changed state. No roof may regress. Each roof is read by a
   model that did not train on it (five folds, `data/line_set/folds.json`,
   which is on the VM and not in Git).
3. **Measure finely.** Compare roof by roof on continuous measures (face
   IoU, line F, merged, split or shifted faces) with a paired test, by roof
   class. A change of 3 roofs in 35 is noise. Try changes together as well
   as singly. Before a sweep, work out from the failures what information
   is missing.
4. **Blind review** (skill `blind-review`). The ledger's rules are an
   agent's rules. Send a small blind set, including roofs your measure
   dropped, and check the measure against the verdicts.
5. **Held-back roofs.** Score the 30 in `data/roof_set.json` `holdout`
   once, at the end (`tools/markup_benchmark.py score --set holdout`). A
   fix that helps the 100 and not the 30 fitted the 100. While fixing,
   leave the benchmark on its default set (`open`: no held-back roof).

Before a full build, also run the build's own code on a sample with the
change off and on (`tools/layout_ab.py`, each change behind a `SOLAR_*`
switch) and score both with `tools/layout_health.py`.

A change that only swaps one reading for another on some roofs (as
`tools/prism_pass.py` does for steep prism roofs) can be tried without
reading again: write the swapped readings to a new folder, point
`SOLAR_STUDENT_FACES_DIR` at it, and run `tools/markup_benchmark.py run` and
`score` with it off and on. Compare `score.json` roof by roof: the summary
moved 0.01 while two drawn roofs went from line F 1.00 to 0.00 (4 Dec 2026).

## Building a district with the method

- **One recipe, one place.** The switches of the reader-led build live in
  `tools/reader_build.sh` and nowhere else: it reads then builds each
  region, on the build VM or on each clone of a split run
  (`tools/split_reader.sh`). A switch that is not yet reviewed is passed in
  from the launch, never added to the recipe.
- **A test on live regions is saved first.**
  `tools/keep_regions.sh save <label> "<regions>"` before the build,
  `restore <label>` before any combine that is to be published. The combine
  publishes what is on disk, reviewed or not.
- **A new city is a new test.** The reader was trained on Queenstown roofs.
  Before a region in another city goes to a clone, read 16 of its roofs
  (`tools/line_reader_faces.py <region> --ids ...`) and check its sources
  ([howto-new-city.md](../../../docs/data-maintainers/howto-new-city.md)):
  a survey with no public point cloud reads nothing.
- The gate's lists name roofs to render. A changed reported roof is sent to
  the owner as a before/after sheet (`tools/cases_sheet.py`) whatever the
  counts say.

## Without cloud access: the public benchmark

`tools/roof_benchmark.py fetch` downloads the 168 hand-drawn roofs as
model-ready tiles (photo plus LiDAR), the five folds, the faces the ledger
scores against, and the current reader's unseen-roof maps (about 190 MB,
public, no account needed). The 30 held-back roofs are not in it.

```bash
python tools/roof_benchmark.py fetch
SOLAR_LINE_STRAIGHT=1 python tools/roof_ledger.py round baseline data/line_set/heldout_J
# expect: all 99 right 13, outline 31, lines 38, faces 24
```

A round with the surveyed outline slid onto the reader's edge
(`ROOF100_EDGE=regions_fit`) needs the surveyed outlines:
`data/regions/*/building_outlines.geojson`, then
`data/line_set/survey_outlines.geojson` for any roof those lack. A
maintainer writes that file with `python tools/roof_benchmark.py survey`
(`--also <dir>` adds region outline files copied from the VM; a checkout
holds only the regions built on it); it is not in benchmark v1. Without
either the round stops and says so. It gives 18 of 99 right against 14
with the reader's own edge. `python tools/experiments/outline_causes.py
data/line_set/heldout_J <score.json>` then says, roof by roof, why an
outline is still wrong: the survey's shape, where it was slid to, or
which edge was chosen. `python tools/experiments/outline_crest.py
data/line_set/heldout_J <score.json>` measures how far the reader's edge
map lies from the drawn edge, the ceiling of any rule that moves an
outline onto that map; measure a new reader with it first.

`python tools/roof_ledger.py ceiling <label>` runs the same round on the
drawn lines themselves, fed in as a perfect reading (51 of 99 with
`SOLAR_LINE_STRAIGHT=1`). A roof wrong there is lost by the maps-to-faces
step (`src/line_graph.py`), not by the reader, and can be worked on without
a model. `ROOF100_CLOSED=1` feeds in the edges of the reference faces
instead of the lines as drawn. A gain at the ceiling is not a gain: score
the same switch on `data/line_set/heldout_J` with
`tools/experiments/roof_compare.py` (three switches that took the ceiling
from 51 to 67 moved nothing there).

That baseline is what a change has to beat. To score your own method,
write one `<id>.npz` per roof holding `maps` (uint8, 8 x 384 x 384, in the
order of `tools/line_targets.py`), each roof read by a model that never saw
it (its fold in `data/line_set/folds.json`), then:

```bash
SOLAR_LINE_STRAIGHT=1 python tools/roof_ledger.py round mine <your maps dir>
python tools/roof_ledger.py diff baseline mine
python tools/experiments/roof_compare.py score <your maps dir> regions_own mine.json   # paired, per roof
```

To retrain the current reader, add `--training` to the fetch (another
540 MB of paid photo readings), then:

```bash
for k in 0 1 2 3 4; do
  python tools/train_roof_lines.py data/line_set/typed_sharp --train vision --val hand \
    --folds 5 --fold $k --fold-file data/line_set/folds.json --repeat-val-kind 3 \
    --epochs 16 --out runs/X_fold$k.pt
done
SOLAR_LINES_SET=data/line_set/typed_sharp SOLAR_LINES_FOLDS=data/line_set/folds.json \
  python tools/experiments/heldout_maps.py runs/X_fold{}.pt data/line_set/heldout_X
```

These flags reproduce the logged counts of the baseline's fold 0 (1,115
training roofs, 35 validation, 16 epochs), but the full five-fold recipe
has not been re-run from the bundle. A fold takes about 85 minutes on an
Apple-silicon Mac. The encoder is DINOv2 ViT-S/14, loaded from the local
torch hub cache (`~/.cache/torch/hub/facebookresearch_dinov2_main` and
`checkpoints/dinov2_vits14_pretrain.pth`). Fetch it once with
`torch.hub.load("facebookresearch/dinov2", "dinov2_vits14")`.

## Rules

- Hand-drawn markup always wins over fitted geometry.
- Judge by renders and against the markup, never by panel or face counts.
  Fewer panels can be the build correctly avoiding rooftop plant.
- The shipped method must cost close to nothing per roof: LiDAR, photo and
  a local model. The paid photo reader (`src/vision_roof.py`, about
  US$0.175 a roof) is for small batches of training labels and evaluation
  only. When comparing methods, state the cost per roof at national scale.
- District builds run on the build VM, never on a laptop. Small samples
  (a few roofs, one pilot region) can run locally.
