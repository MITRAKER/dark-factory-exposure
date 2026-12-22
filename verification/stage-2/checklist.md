# Reviewer checklist (stage 2) — R1..R10 from the coordinator handoff; probes in review2/ (copied to verification/stage-2/)
R1  stage-2/ = copy of stage-1 widened; stage-1 behaviour: supplied harness run --stage 2 (includes stage-1 checks) + review (stage-1) probe.py against stage-2. Layout: Dockerfile, RUN.md, app.py; no .git, no pycache, no credentials; stage-1/ + verification/stage-1/ unchanged (git diff vs b2b93dc).
R2  ecosystems/records/sorting/unknown eco 422: probe2.py eco
R3  GET /exposures ecosystem filter + 422: probe2.py eco
R4  version syntax tables (valid/invalid, 64 chars) probe2.py valid; ordering differential vs my own comparator (cross-checked 6063 cases against shipped world_2.order, 0 diffs) probe2.py order; equivalence/keep-text probe2.py same
R5  slot sharing: probe2.py plan (S1,S2,S4,S4b,S5,S6) + plan_check2.py (random: exposure oracle, rule 3, rule 4 with slots)
R6  yanks: probe2.py yank, same
R7  freezes: probe2.py freeze
R8  import of a stage-1 export: probe_import.py (runs committed stage-1 app locally, exports, imports into stage-2 under test, replays every logged request byte-for-byte)
R9  dashboard in real headless chromium: probe_dash.py (all testids, error cases, filter, refresh, external requests)
R10 starting policy exact replica (weights, ties, oldest closing version fitting slots, pass over, as-released): plan_check2.py POLICY DIFF counter; full volume `full` mode
Cross: durability2.sh (docker build from git archive of the revision, SIGKILL + restart + docker restart); probe2.py misc (export/import roundtrip of yanks/freezes, 50 concurrent same-key / distinct, latency)
Defects found in review: wren numeric-vs-alnum pre-release order (fixed in 074d633); tracked __pycache__ (fixed in 074d633).
