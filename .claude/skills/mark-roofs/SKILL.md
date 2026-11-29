---
name: mark-roofs
description: Hand-mark roofs (ridges, valleys, cliffs, obstructions, outlines) for the NZ solar map and bring the labels back into the repo. Use when someone wants to mark up roofs, make a markup batch for other people, or has a roof_labels.json download to add.
---

# Mark up roofs

Hand-drawn markup is the project's ground truth. It governs the roofs it
covers in the build, and it is what every roof-method change is scored
against (`tools/markup_benchmark.py`, `tools/roof_ledger.py`). One wrong
label silently moves the number a model is measured against, so labels are
checked on the way in.

## Where the tool is

`mark_roofs.html` in the repo root, live at
https://rewiring-nz.github.io/nz-solar-potential/mark_roofs.html. It needs
no account, no install and no server: the imagery, the outline and the
neighbouring outlines are baked into the one file. Work is saved in the
browser as you go. **Download labels** (key `S`) saves `roof_labels.json`.

On Pages it reads `label_progress.json`, so roofs already collected show as
done and two people do not mark the same roof.

## The line kinds (keep this wording)

| Kind | What it is |
| --- | --- |
| Ridge | Any fold where the roof falls away on both sides, hips included. |
| Valley | Any other fold: internal corners and pitch changes. Not "where water collects". |
| Cliff | A height break: dormer sides, split levels, and where the roof stops short of the LINZ footprint. |
| Obstruction | Polygon, run, triangle or circle round anything panels cannot go on. |
| No panels | A tag on a face that should get no panels. |
| Outline | Correct the outer roof edge where the surveyed outline is wrong. A drawn outline replaces the surveyed and fitted one. |

Faces are worked out from the lines with the build's own construction, not
drawn. Tick a roof **complete** only when every line is in. A seeded draft
counts as marked only once ticked.

## Marking (anyone, with just a link)

1. Open the page and take roofs in queue order.
2. Draw on the photo, but judge height breaks against the neighbours: the
   target building is solid and neighbours are dashed. Never draw a line
   across the join into a neighbour.
3. Download the labels and send the file to a maintainer, or open a PR
   (below).

## Bringing labels in (repo checkout, no cloud access needed)

```bash
python tools/ingest_labels.py ~/Downloads/roof_labels.json --dry-run
python tools/ingest_labels.py ~/Downloads/roof_labels.json
```

It checks the CRS (NZTM, EPSG:2193), line kinds and rings. It **skips and
reports** anything suspect, never repairing it, and keeps the newer of two
labels for the same roof. It merges into `data/roof_labels.json` and
rewrites `label_progress.json`. Then:

- Read the skipped list out to the person who marked them. Don't drop it.
- `git add data/roof_labels.json label_progress.json` and open a PR.
  Name the marker and the number of roofs in the PR body.

## Making a batch for other people (needs built data: VM or a local build)

`tools/build_label_bundle.py` needs imagery and outlines under `data/`, so
it runs where a region has been built.

```bash
python tools/build_label_bundle.py --max 40 --out roofs_batch1.html   # from the sampled queue
python tools/build_label_bundle.py --ids 5371108 4735015               # chosen roofs
python tools/build_label_bundle.py --outline-pass                      # fix outlines only
python tools/build_label_bundle.py --artifact --out batch.html         # to publish as a Claude artifact
```

Choose roofs with `tools/sample_roofs_to_label.py`, which samples across
roof types so the batch is not all simple gables. Each roof adds about
40-60 KB to the file.

## Rules

- **Never put the 30 held-back roofs in a batch** (`data/roof_set.json`
  `holdout`). They are scored once, at the end, and nobody studies them.
- A new marker's first batch should include a few roofs the owner has
  already drawn, so their marking can be compared with the owner's before
  their labels are used for scoring. There is no tool for that comparison
  yet: compare the two by eye on a render and say so in the PR.
- Don't "improve" the line-kind definitions. They were settled over many
  rounds, and the build's face construction depends on them.
