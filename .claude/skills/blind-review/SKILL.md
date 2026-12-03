---
name: blind-review
description: Run a blind side-by-side review of roof drawings for the NZ solar map. Build the page, record the agent's own calls first, publish it, then decode the reviewer's answers. Use when a roof-method change needs a human verdict, or when someone pastes "Review answers (...)" text.
---

# Blind review

An agent's reading of a render is not a measurement. "Better" and "worse"
come from the markup (scored blind, `tools/markup_benchmark.py`) or from a
person's verdict in a blind side-by-side. A blind review shows each roof
drawn twice, by two versions, with the sides shuffled and no counts or
labels, so the reviewer judges the roof and not the version.

## 1. Choose the roofs

- **Mostly homes**: sample on `zone_class == "home"`, seeded and random,
  unless the change is about commercial roofs. Samples picked as "most
  different" skew commercial, because methods disagree most there.
- Never use the 30 held-back roofs (`data/roof_set.json` `holdout`).
- Include roofs the change made worse by your own measure, not only the
  ones it improved.
- 5 to 30 roofs. A short set that gets answered beats a long one that
  doesn't.

## 2. Render both versions

From two builds of the same roofs (two `data/regions` copies, or
`tools/layout_ab.py` off and on):

```bash
python tools/render_built.py --ids 4725474 4725513 ... \
  --before <old>/  --now data/regions  --tiles review_tiles/
```

This writes `<id>_before.jpg` and `<id>_now.jpg`: one large image per roof
per version. Reviewers need to see each roof clearly, so don't use
contact sheets.

## 3. Write pairs.json, recording your own call first

```json
[{"id": 4725474, "a": "review_tiles/4725474_before.jpg", "a_label": "v85",
  "b": "review_tiles/4725474_now.jpg", "b_label": "candidate", "mine": "candidate"}]
```

`mine` is your call (a version label, or `same`) made **before** anyone
judges. Agreement between your calls and the reviewer's is reported with
the result, and it is the only evidence of how far your own eye can be
trusted.

## 4. Build and publish the page

```bash
python tools/review_page.py --pairs pairs.json --out ~/review_<name> --title "<name>" --aspects
```

Use `--aspects`, which gives one pick each for outline, roof lines,
obstructions and panel layout. One overall winner is hard to call when one
side has the better panels and the other the better lines. Leave it off
to get a score out of 10 and fault tags per drawing of a pair instead.

For a one-drawing accuracy review of the live map, leave `b` out of each
pair: every aspect is then rated right, small fault or wrong. On any page a
click on a drawing drops a numbered point with a kind (missing roof line,
missed obstruction, ...) and a comment; `tools/score_review.py` lists them
per roof with their position as fractions of the image.

Publish `index.html` with `img/` as supporting files and the `db`
capability (load the `artifact-capabilities` skill first). Answers are saved
to the page's `answers` collection and in the reviewer's browser. **Never
publish `answer_key.json`**: keep it beside the page and commit it to
`data/blind_check/answer_key_<name>.json`.

## 5. Decode the answers

The reviewer presses **Copy my answers** and pastes the text into the chat.

```bash
pbpaste | python tools/score_review.py ~/review_<name>/answer_key.json -
python tools/score_review.py answer_key.json answers.txt --json > data/blind_check/<reviewer>_<name>.json
```

Report it per aspect, with your agreement rate beside each, then the notes
(a note's "A"/"B" are the page's sides, not the versions).

## Reading the result

- A blind win says which side is **less bad**, not that either is good.
  Report absolute quality too: scores, fault tags, notes.
- If one of your measures decided what was kept or dropped, check it
  against the verdicts. A measure that disagrees with the reviewer is
  measuring the wrong thing.
- Rank work by the owner's priorities: outline and roof faces/lines first,
  then panel placement, and obstructions after. Don't rank by whichever
  score is lowest.
- A change whose movers have no markup ships only after a blind verdict,
  or is labelled unverified in the release.
