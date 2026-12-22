# Quiet Factory: the Exposure service, built by a three-seat agent factory

![stage](https://img.shields.io/badge/stage-4%20of%204-blue)
![shipped checks](https://img.shields.io/badge/shipped%20checks-stages%201%20to%204%20pass-brightgreen)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

Entry for the Dark Factory Hackathon (Starfield Labs), Exposure track. Team: Quiet Factory.

Three Claude Code seats in a Band room build each stage from a single job message.
No person wrote or edited anything in `stage-1/` to `stage-4/` or `verification/`.

**Demo video (2.5 minutes):** https://youtu.be/LOpcS4HVc38. It was recorded after stage 1
and before the later stages, so it shows the stage 1 room and says that stage 2 was not built yet.

## Status at a glance

| | |
|---|---|
| Stage reached | **4 of 4** on the supplied checks (`claimed stage: 4` in a clean container) |
| Stage 1 | Built and reviewed on 21 December in 16 minutes 44 seconds. The Reviewer rejected the last revision with five findings, and a plan limit ended the run before the fix. `stage-1/` has not changed since. |
| Stage 2 | Built, reviewed and accepted on 22 December, 15 minutes after its job message, in a room of its own. The Reviewer rejected two things, the Implementer fixed both, and the Coordinator declared revision `074d633` final on the Reviewer's verdict, with no open defects. |
| Stage 3 | Built, reviewed and declared final on 22 December, 13 minutes after its job message, in a third room. The Reviewer accepted the first working revision. The Coordinator then had the plan timing compared with stage 2, found it about six times slower, had the Implementer fix it and had the Reviewer check the new revision before it declared `b5728a6` final. |
| Stage 4 | Built, reviewed and declared final on 22 December, 8 minutes after its job message, in a fourth room. The Reviewer ran the supplied checks itself on two revisions and its own probes against 12 of the 13 numbered requirements, and accepted revision `03e1596`. No rejection. |
| Dashboard | Stage 2 adds the operations dashboard at `GET /dashboard`, one self-contained page. The Reviewer tested it in headless Chromium. |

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
| Implementer | Builds the stage | `stage-1/` to `stage-4/` |
| Reviewer | Tests a clean clone with its own black-box probes and reports by requirement number | `verification/` |

Each seat is Claude Code with `claude-sonnet-5-5`. Its standing instructions are in `mandates/`.
The whole conversation is in `room-1.json` to `room-4.json`, one room per stage.
`FACTORY.md` explains the design and the reasons for it.

## Quick start

From `stage-4/`, as its `RUN.md` says:

```sh
docker build -t exposure-stage4 . && docker run -d --name exposure -e PORT=8080 -p 8080:8080 exposure-stage4
curl -i http://localhost:8080/health
```

The dashboard is at `http://localhost:8080/dashboard`. The service is pure Python 3.12 standard
library. Nothing is installed and nothing is fetched at run time.

## Verify

From the kickoff repository, with its virtual environment active:

```sh
python -m harness check <THIS_REPOSITORY> --track exposure
python -m harness run --track exposure --repo <THIS_REPOSITORY> --stage 4 --mode isolated --out <NEW_FOLDER>
```

The first command reports no problems. The second ends with
`claimed stage: 4 on the shipped checks`.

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

**Stage 3.** There was no rejection. The Reviewer accepted the first working revision, `79868e4`,
after its own check run and probes. The Coordinator then had the same plan request timed
on the stage 2 code: stage 3 was about six times slower at full volume (0.89 s against
0.15 s). The Implementer found a lost early exit and fixed it in `b5728a6`. The Reviewer
found the plans byte-identical to the first revision on its test worlds and accepted the
new one. One gap is still open: in the Reviewer's most extreme test world a plan with 1000
slots takes about 1.8 s, over the 1 s limit. The probes and results are in
`verification/stage-3/`.

**Stage 4.** There was no rejection. According to the Coordinator's final entry, the Implementer's
first check run failed one stage 4 test, and the Implementer fixed it in `03e1596` before
review. The Reviewer ran the supplied checks on both revisions and its own probes against
12 of the 13 numbered requirements, and accepted `03e1596`. It could not test requirement
10 (a failed upgrade) directly, because the specification names no endpoint for it. The
probes and results are in `verification/stage-4/`.

## Measured cost

| Run | Sessions | Output tokens | Cache-read tokens |
|---|---|---|---|
| Stage 1, 21 December | 6 (every seat ran twice, by a setup mistake) | 339,218 | 34,213,874 |
| The stage 2, stage 3 and stage 4 runs, 22 December | 9 (one per seat and room) | 270,248 | 37,140,859 |

The numbers come from `usage.json`, written by `python -m harness usage`.

## Repository layout

| Path | What it is | Written by |
|---|---|---|
| `stage-1/` | The Exposure service, stage 1 | The Implementer seat |
| `stage-2/` | The Exposure service, stage 2, with the operations dashboard | The Implementer seat |
| `stage-3/` | The Exposure service, stage 3 | The Implementer seat |
| `stage-4/` | The Exposure service, stage 4 | The Implementer seat |
| `verification/` | The Reviewer's own probes, checklists and results, one folder per stage | The Reviewer seat |
| `mandates/` | The three seats' standing instructions | Me |
| `room-1.json` to `room-4.json` | The full downloads of the four Band rooms, unchanged | Band |
| `usage.json` | Token use, from `python -m harness usage` | The harness |
| `FACTORY.md` | How the factory works, what it cost, what failed | Me |

The seats' commits are pushed as they made them, with no rewriting.

## Known limits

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
