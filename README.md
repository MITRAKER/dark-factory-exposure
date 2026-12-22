# Quiet Factory: the Exposure service, built by a three-seat agent factory

![stage](https://img.shields.io/badge/stage-2%20of%204-blue)
![shipped checks](https://img.shields.io/badge/shipped%20checks-stages%201%20and%202%20pass-brightgreen)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

Entry for the Dark Factory Hackathon (Starfield Labs), Exposure track. Team: Quiet Factory.

Three Claude Code seats in a Band room build each stage from a single job message.
No person wrote or edited anything in `stage-1/`, `stage-2/` or `verification/`.

**Demo video (2.5 minutes):** https://youtu.be/LOpcS4HVc38. It was recorded after stage 1
and before stage 2, so it shows the stage 1 room and says that stage 2 was not built yet.

## Status at a glance

| | |
|---|---|
| Stage reached | **2 of 4** on the supplied checks (`claimed stage: 2` in the seats' own runs of the supplied checks) |
| Stage 1 | Built and reviewed on 21 December in 16 minutes 44 seconds. The Reviewer rejected the last revision with five findings, and a plan limit ended the run before the fix. `stage-1/` has not changed since. |
| Stage 2 | Built, reviewed and accepted on 22 December, 15 minutes after its job message, in a room of its own. The Reviewer rejected two things, the Implementer fixed both, and the Coordinator declared revision `074d633` final on the Reviewer's verdict, with no open defects. |
| Dashboard | Stage 2 adds the operations dashboard at `GET /dashboard`, one self-contained page. The Reviewer tested it in headless Chromium. |
| Not built | Stages 3 and 4. A stage 3 run was dispatched on 22 December and was still going when this was written. |

## How the factory works

```mermaid
flowchart LR
    H([Human]) -- "one job message per stage" --> C[Coordinator]
    C -- "handoff with the full spec and numbered requirements" --> I[Implementer]
    C -- "same handoff" --> R[Reviewer]
    I -- "commits" --> G[(result repository)]
    G -- "clean clone" --> R
    R -- "findings by requirement number" --> C
    C -- "accept or reject with a fix list" --> I
```

| Seat | Job | Writes to |
|---|---|---|
| Coordinator | Reads the specification, numbers the requirements, decides open points, keeps the ledger, accepts or rejects | The room only |
| Implementer | Builds the stage | `stage-1/`, `stage-2/` |
| Reviewer | Tests a clean clone with its own black-box probes and reports by requirement number | `verification/` |

Each seat is Claude Code with `claude-sonnet-5-5`. Its standing instructions are in `mandates/`.
The whole conversation is in `room-1.json` (stage 1) and `room-2.json` (stage 2).
`FACTORY.md` explains the design and the reasons for it.

## Quick start

From `stage-2/`, as its `RUN.md` says:

```sh
docker build -t exposure-stage2 . && docker run -d --name exposure -e PORT=8080 -p 8080:8080 exposure-stage2
curl -i http://localhost:8080/health
```

The dashboard is at `http://localhost:8080/dashboard`. The service is pure Python 3.12 standard
library. Nothing is installed and nothing is fetched at run time.

## Verify

From the kickoff repository, with its virtual environment active:

```sh
python -m harness check <THIS_REPOSITORY> --track exposure
python -m harness run --track exposure --repo <THIS_REPOSITORY> --stage 2 --mode isolated --out <NEW_FOLDER>
```

The first command reports no problems. The Reviewer seat's own run of the second, without
`--mode isolated`, ended with `claimed stage: 2`.

## What the Reviewer caught

**Stage 1.** The supplied checks passed, but the Reviewer's own probes found five defects
in the last revision. The Coordinator rejected it and ordered the fixes. The run ended
before they were made, so they are still open in `stage-1/`.

| # | Requirement | Finding |
|---|---|---|
| 1 | R11, D1 | `POST /tokens` for a role returns `team_id: null` instead of the role |
| 2 | R20, D5 | `GET /exposures` with an unknown query parameter returns 200 instead of 422 |
| 3 | D2 | Plan upgrades are not sorted by deployment, then package |
| 4 | R24 | `POST /_test/import` accepts tampered documents with wrong nested types |
| 5 | R3 | With 50 plans in flight at full volume the slowest took 5.18 s |

**Stage 2.** The Reviewer ran the supplied checks itself and 778 probe checks of its own. During the
build it rejected two things, and the Implementer fixed both in revision `074d633`: the
order of pre-release versions in one ecosystem was wrong (the specification says a numeric
identifier is newer than an alphanumeric one), and a `__pycache__` folder was tracked. The
Coordinator then declared the revision final on the Reviewer's verdict, with no open defects. Its probes and results are in
`verification/stage-2/`.

## Measured cost

| Run | Sessions | Output tokens | Cache-read tokens |
|---|---|---|---|
| Stage 1, 21 December | 6 (every seat ran twice, by a setup mistake) | 339,218 | 34,213,874 |
| The stage 2 run, 22 December | 3 (one per seat and room) | 134,276 | 17,021,088 |

The numbers come from `usage.json`, written by `python -m harness usage`.

## Repository layout

| Path | What it is | Written by |
|---|---|---|
| `stage-1/` | The Exposure service, stage 1 | The Implementer seat |
| `stage-2/` | The Exposure service, stage 2, with the operations dashboard | The Implementer seat |
| `verification/` | The Reviewer's own probes, checklists and results, one folder per stage | The Reviewer seat |
| `mandates/` | The three seats' standing instructions | Me |
| `room-1.json`, `room-2.json` | The full downloads of the two Band rooms, unchanged | Band |
| `usage.json` | Token use, from `python -m harness usage` | The harness |
| `FACTORY.md` | How the factory works, what it cost, what failed | Me |

The seats' commits are pushed as they made them, with no rewriting.

## Known limits

- Stages 3 and 4 are not built. A stage 3 run was still going when this was written.
- The five stage 1 findings are still open in `stage-1/`. `stage-2/` started as a copy of that
  code, and I have not checked each of the five against the later stages.
- Only part of the checks ship. Behaviour that only the hidden checks cover is verified by
  the Reviewer's own probes and nothing else.
- In the stage 1 run every seat ran twice, because sessions from a practice room were still
  registered. The later runs used one session per seat.
- One subscription for three seats is fragile: the plan limit ended the stage 1 run.
- The video and the presentation were made after stage 1. They do not show the later stages.

## More

`FACTORY.md` has the seats, the loop, the setup commands, the design choices, the measured
cost and time, the bad results the factory caught, and what failed.

## License

MIT. See `LICENSE`.
