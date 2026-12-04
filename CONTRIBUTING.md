# Contributing

The map gets better in two ways: more hand-marked roofs to measure against,
and changes to how roofs are read that are proved against that markup. You
can help with either, starting from a link.

## Pick how you want to help

| I want to | I need | Start here |
| --- | --- | --- |
| Mark up roofs | A browser | [mark_roofs.html](https://rewiring-nz.github.io/nz-solar-potential/mark_roofs.html): draw, then **Download labels** and send the file or open a PR |
| Judge roof drawings | A review link from a maintainer | Pick the better side for each aspect, then **Copy my answers** |
| Report a roof that looks wrong | The [map](https://rewiring-nz.github.io/nz-solar-potential/) | Open the roof and press **Report a wrong layout**, or **Report an issue** for anything else. It becomes an issue labelled [`reported`](https://github.com/rewiring-nz/nz-solar-potential/issues?q=label%3Areported) within about 15 minutes, and shows under How the map is made > Reported issues |
| Change the code | A clone, and [local setup](docs/data-maintainers/local-setup.md) | [Docs index](docs/index.md), [AGENTS.md](AGENTS.md), then an issue on the [project board](https://github.com/orgs/rewiring-nz/projects/5) (`good first issue`, `help wanted`) |
| Test a new way of reading roofs | A clone, and no cloud access | `python tools/roof_benchmark.py fetch`: the 168 hand-drawn roofs as photo and LiDAR tiles plus the current reader's baseline (public, ~190 MB). Skill `roof-method-change` |
| Build or publish areas | Access to the shared Google Cloud project | [Team access](docs/data-maintainers/team-access.md) |

## Working with Claude Code

Open this repository in [Claude Code](https://claude.com/claude-code) and
its project skills load on their own, from `.claude/skills/`:

| Skill | For |
| --- | --- |
| `onboard` | "I'm new, how can I help?": asks what you want to do and points you to the right path |
| `mark-roofs` | Marking roofs, making markup batches, bringing labels back in |
| `blind-review` | Building a blind side-by-side review, publishing it, decoding the answers (`tools/score_review.py`) |
| `roof-cases` | Logging a reported roof and showing every reported roof with each version |
| `roof-method-change` | The loop for changing roof geometry or panel layout: three houses, the 100-roof ledger, a blind review, the held-back roofs |

Just describe what you want ("I'd like to mark some roofs", "I have
review answers to decode"). `/onboard` starts the welcome directly.
[AGENTS.md](AGENTS.md) holds the rules every agent works by. `CLAUDE.md`
loads it.

A Claude session in the browser (claude.ai/code) has the code but none of
the built data, LiDAR or cloud access. Use it for code changes checked by
`bash tests/run_all.sh --fast`.

## The rules that matter most

- **Hand-drawn markup wins** over fitted geometry, and is the test every
  roof change is scored against.
- **Judge by renders and against the markup**, never by panel or face
  counts.
- **A fix is general.** No special cases by building id.
- **Never study the 30 held-back roofs** (`data/roof_set.json` `holdout`).
  They are scored once, at the end.
- **District builds run on the shared build VM**, which costs money. Every
  command that would start it shows an estimate and needs a typed `yes`.
- **Never commit keys.** The LINZ key goes in `.env`, which Git ignores.

## Pull requests

Run `bash tests/run_all.sh` (or `--fast`) before pushing. Link the issue
with `Fixes #N`. PRs written by an AI agent carry the `ai-generated` label
and open with "Written by Claude (AI)". For a roof-method change, include
before/after renders of the roofs it moved and its effect on the 100-roof
ledger.
