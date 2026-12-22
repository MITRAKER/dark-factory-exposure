# Exposure service, stage 4

Pure Python 3.12 standard library: no packages are installed, and nothing is fetched at run time.
The base image `python:3.12-slim` is pulled during `docker build`.

Build and start (from this folder):

    docker build -t exposure-stage4 . && docker run -d --name exposure -e PORT=8080 -p 8080:8080 exposure-stage4

Check: `curl -i http://localhost:8080/health` returns 200.

State is kept in `/data` inside the container (an append-only, fsynced journal), so
`docker restart exposure` and a SIGKILL of the process both keep every answered request.
To keep state if the container is removed, add `-v exposure-data:/data` to `docker run`.
Environment: `PORT` (default 8080), `DATA_DIR` (default `/data`).

Stage 3 adds ecosystems (plain, wren, heron, crane), yanks, freezes, slot-sharing plans, import
of a stage-1 export, and `GET /dashboard` (a self-contained page; no token to load it, no
external hosts). State written by a stage-1 container is not read from `/data`; use
`GET /_test/export` on stage 1 and `POST /_test/import` on stage 3.

Stage 3 adds release `requires`, `via` on exposures, dependency-aware plans (rule 3 for sets of
upgrades), `as_of` on `GET /exposures`, `/summary` and `/deployments/{id}` (history is replayed
from the journalled requests), and import of a stage-2 export. Exports of this stage have
`"version": 3` and import back.

Stage 4 adds amendments/withdrawals (`POST /advisories/{id}/amendments|withdrawal`), `since` on
exploited flags, a time-aware exposure model (exposures are recomputed from a timeline of scans and
advisory events, so scans up to 14 days late are accepted), `known` on `GET /exposures` and
`/summary`, `POST /acceptances` (accepted risk), and import of stage-1..3 exports. Exports of this
stage have `"version": 4`.
