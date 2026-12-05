---
name: roof-cases
description: Log a building someone reports as wrong on the NZ solar map, and show every reported roof before and after with each new version. Use whenever a message points at a specific building that looks wrong, or after a build that is about to be shown or published.
---

# Reported roofs

A reported roof that lives only in a chat screenshot gets lost. Fixes were
claimed from a different render, never reached the map, or came back
broken. Every reported roof goes in `data/roof_cases.json` and stays there,
fixed or not, so a roof that breaks again shows up as a regression.

## When someone reports a building: log it first

Do this before any other work on it:

```bash
python tools/cases.py add <building id> "<their words about what is wrong>"
```

Use their words, not a paraphrase. A second report on the same roof adds
the quote and counts it again. Finding the region needs built data under
`data/regions`. Without it (cloud session, fresh clone), open an issue with
the id, address and words, and label it `roof-case`, so a maintainer can
add it.

## With every version that is shown or published

```bash
python tools/cases_sheet.py snap <label>                  # this build's reported roofs
python tools/cases_sheet.py sheet data/preview/cases <before label> <label>
```

This writes one large `<id>.jpg` per roof, previous version beside new, as
the map draws it (with the map's own shift), plus an `index.html`. Send the
sheets with the gate result **before** asking about publishing, without
waiting to be asked. Every roof appears every time: none is dropped for
being fixed.

For a saved build (`tools/keep_regions.sh`), `snap <label> --layouts <dir>`
reads its layouts. Run it with the readings folder and switches that build
had (`SOLAR_STUDENT_FACES_DIR`, `SOLAR_STUDENT_LEADS`): a roof built from a
reading is drawn by its reading's slide, which comes from those.

## Other commands

- `tools/cases.py check [--render]` re-measures every case against the
  current build and renders the ones that changed.
- `tools/cases.py verdict <id> fixed|wrong --note "..."` records a
  person's ruling. Only a person's ruling marks a roof fixed, never a
  score.

Reported roofs are part of the 100 development roofs
(`tools/make_roof_set.py`), and the map's "Where it fails" panel lists the
open ones.
