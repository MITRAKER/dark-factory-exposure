# Dark Factory entry: Exposure, built by a three-seat band

Entry for the Dark Factory Hackathon (Starfield Labs), Exposure track. Team: Quiet Factory.

A band of three Claude Code seats in one Band room built `stage-1/` from one job message.
No person wrote or edited anything in `stage-1/` or `verification/`.

## Status

- **Stage reached: 1 of 4** on the supplied checks. A clean-container run of the harness
  reports `claimed stage: 1`.
- The band's own Reviewer rejected the last revision with five findings that the supplied
  checks do not cover. They are still open. `FACTORY.md` lists them.
- The run ended early: the Claude plan limit stopped all seats 22 minutes after the job
  was sent. Stages 2 to 4 were not started, so there is no dashboard.

## What is here

| Path | What it is | Written by |
|---|---|---|
| `stage-1/` | The Exposure service, stage 1: `app.py`, `Dockerfile`, `RUN.md` | The Implementer seat |
| `verification/stage-1/` | The Reviewer's own probes, checklist and results | The Reviewer seat |
| `mandates/` | The three seats' standing instructions | Me |
| `room.json` | The full download of the Band room, unchanged | Band |
| `usage.json` | Token use, from `python -m harness usage` | The harness |
| `FACTORY.md` | How the factory works, what it cost, what failed | Me |

## Run stage 1

From `stage-1/`, as its `RUN.md` says:

```sh
docker build -t exposure-stage1 . && docker run -d --name exposure -e PORT=8080 -p 8080:8080 exposure-stage1
curl -i http://localhost:8080/health
```

The service is pure Python 3.12 standard library. Nothing is installed and nothing is
fetched at run time.

## Check it

From the kickoff repository, with its virtual environment active:

```sh
python -m harness check <THIS_REPOSITORY> --track exposure
python -m harness run --track exposure --repo <THIS_REPOSITORY> --stage 1 --mode isolated --out <NEW_FOLDER>
```

The second command ends with `claimed stage: 1 on the shipped checks`. Its stage 2 line
fails, as expected.

## More

`FACTORY.md` has the seats, the loop, the setup commands, the design choices, the measured
cost and time, the bad result the factory caught, and what failed in this run.
