# Exposure service, stage 1

Pure Python 3.12 standard library: no packages are installed, and nothing is fetched at run time.
The base image `python:3.12-slim` is pulled during `docker build`.

Build and start (from this folder):

    docker build -t exposure-stage1 . && docker run -d --name exposure -e PORT=8080 -p 8080:8080 exposure-stage1

Check: `curl -i http://localhost:8080/health` returns 200.

State is kept in `/data` inside the container (an append-only, fsynced journal), so
`docker restart exposure` and a SIGKILL of the process both keep every answered request.
To keep state if the container is removed, add `-v exposure-data:/data` to `docker run`.
Environment: `PORT` (default 8080), `DATA_DIR` (default `/data`).
