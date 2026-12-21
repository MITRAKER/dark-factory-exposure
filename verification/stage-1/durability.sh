#!/bin/bash
# usage: durability.sh <repo-dir-with-stage-1> ; builds image, runs, writes state, SIGKILL container, start, check; then docker restart, check
set -u
export PROBE_RND=$(head -c8 /dev/urandom | od -An -tx1 | tr -d " \n")
SRC=${1:-/home/builder/work/band-work/result}
cd "$(dirname "$0")"
T=$(mktemp -d); git -C "$SRC" archive HEAD stage-1 | tar -x -C "$T"
docker build -t rv-exposure "$T/stage-1" >/tmp/rv-build.log 2>&1 || { echo BUILD FAIL; tail -20 /tmp/rv-build.log; exit 1; }
docker rm -f rv-exp >/dev/null 2>&1
docker run -d --name rv-exp -e PORT=8099 -p 8099:8099 --cpus 2 --memory 3g rv-exposure >/dev/null || exit 1
# note: blocks published ports in some setups; fall back handled below
for i in $(seq 1 60); do curl -sf localhost:8099/health >/dev/null && break; sleep 1; done; echo "healthy after ~${i}s"
python3 -I probe.py http://127.0.0.1:8099 dur_write
docker kill -s KILL rv-exp >/dev/null; docker start rv-exp >/dev/null
for i in $(seq 1 60); do curl -sf localhost:8099/health >/dev/null && break; sleep 1; done
echo "--- after SIGKILL+start"; python3 -I probe.py http://127.0.0.1:8099 dur_check
docker restart rv-exp >/dev/null
for i in $(seq 1 60); do curl -sf localhost:8099/health >/dev/null && break; sleep 1; done
echo "--- after docker restart"; python3 -I probe.py http://127.0.0.1:8099 dur_check
docker rm -f rv-exp >/dev/null
