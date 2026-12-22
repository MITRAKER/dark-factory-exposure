#!/bin/bash
# usage: durability2.sh <repo> <rev>   builds stage-2 from `git archive <rev>`, runs with --network none semantics, SIGKILL+restart checks
set -u
export PROBE_RND=$(head -c8 /dev/urandom | od -An -tx1 | tr -d " \n")
SRC=${1:-/home/builder/work/band-work/result}; REV=${2:-HEAD}
HERE="$(cd "$(dirname "$0")" && pwd)"
export EXPO_BASE=http://127.0.0.1:8099
T=$(mktemp -d); git -C "$SRC" archive "$REV" stage-2 | tar -x -C "$T"
docker build -t rv2-exposure "$T/stage-2" >/tmp/rv2-build.log 2>&1 || { echo BUILD FAIL; tail -20 /tmp/rv2-build.log; exit 1; }
docker rm -f rv2-exp >/dev/null 2>&1
docker run -d --name rv2-exp -e PORT=8099 -p 8099:8099 --cpus 2 --memory 3g rv2-exposure >/dev/null || exit 1
w() { for i in $(seq 1 60); do curl -sf localhost:8099/health >/dev/null && break; sleep 1; done; echo "healthy after ~${i}s"; }
w; python3 -I "$HERE/probe2.py" dur_write
docker kill -s KILL rv2-exp >/dev/null; docker start rv2-exp >/dev/null; w
echo "--- after SIGKILL+start"; python3 -I "$HERE/probe2.py" dur_check
docker restart rv2-exp >/dev/null; w
echo "--- after docker restart"; python3 -I "$HERE/probe2.py" dur_check
docker rm -f rv2-exp >/dev/null
