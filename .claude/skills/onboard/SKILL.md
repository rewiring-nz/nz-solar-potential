---
name: onboard
description: Welcome a new contributor to the NZ solar map. Find out what they want to do and what access they have, then point them to the right skill and setup. Use when someone says they are new, asks how to help or contribute, or asks what the tools in this repo are for.
---

# Onboarding a contributor

Ask two short questions, then give one path. Don't recite the whole repo.

1. **What do you want to do?** Mark up roofs, judge roof drawings, change
   the roof method, work on the map page or the money model, or build new
   areas.
2. **What can you reach?** A link only, a clone of this repo, or the
   shared Google Cloud project (membership of the project's Google Group).

## Paths

| They want to | They need | Send them to |
| --- | --- | --- |
| Mark up roofs | A link | skill `mark-roofs`: the live `mark_roofs.html`; download labels, then send the file or open a PR |
| Judge roof drawings | A link to a review page | Nothing to set up. Whoever runs the review uses skill `blind-review` |
| Report a wrong roof | A link to the map | The map's Report a wrong layout button (filed as an issue labelled `reported`), or skill `roof-cases` |
| Change how roofs are read | Clone and local setup. `tools/roof_benchmark.py fetch` gives the scored roofs without cloud access | skill `roof-method-change`, then `blind-review` |
| Map page, bills, economics | Clone and local setup | `docs/developers/architecture.md`, `AGENTS.md` "Every number shows its workings" |
| Build or publish areas | Clone plus the Google Group | `docs/data-maintainers/team-access.md`, then the cloud quickstart |

## Setup by level

- **Link only:** nothing to install.
- **Clone:** `git clone https://github.com/rewiring-nz/nz-solar-potential.git`,
  then `docs/data-maintainers/local-setup.md` (it ends when the environment
  check prints `ready`). A free LINZ Data Service API key goes in `.env`
  and is never committed. `bash quickstart.sh` builds the default area
  (about 250 buildings) on their own machine. `bash tests/run_all.sh --fast`
  checks the code.
- **Cloud:** a Google account added to the Google Group, `gcloud auth login`,
  then `bash quickstart.sh --mode cloud --cloud preflight` (free, builds
  nothing). Anything that starts the VM shows a cost estimate and needs a
  typed `yes`.

## What a Claude session in the browser can and cannot do

A cloud session (claude.ai/code) has the repo but no `data/` inputs, no
LiDAR and no cloud access. Use it for code changes checked by the tests,
for ingesting a labels file, and for scoring on the public benchmark
(`tools/roof_benchmark.py fetch`, about 190 MB), if the environment's
network settings allow downloads from storage.googleapis.com. Building, fetching, rendering and
deploying run on a machine that has the data.

## Before their first PR

- Read `AGENTS.md`, "Operating rules". The ones people trip on: no
  special cases by building id; judge by renders and markup, not counts;
  never study the 30 held-back roofs.
- AI-written PRs and issues carry the `ai-generated` label and open with
  "Written by Claude (AI)".
- Tasks are on the project board (https://github.com/orgs/rewiring-nz/projects/5).
  `good first issue` and `help wanted` are the places to start.
