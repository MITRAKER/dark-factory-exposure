# Stage 1 verification results

## Revision 5e67f7813e7a633aae28041b229f20209cf15e64
- Harness: `python -m harness run --track exposure --repo .../result --stage 1 --out checks/rv-a` -> stage 1 pass, stage 2 fail (expected), "claimed stage: 1".
- probe.py (all sections, local run from `git archive HEAD`): 241 checks ok, 0 fail (order of checks, validation matrices, days, tokens, releases/advisories, scans/changes, exposure lifecycle, pagination, weights/summary, idempotency, concurrency, plans, export/import).
- durability.sh (docker build from the archive, SIGKILL + start, then `docker restart`): replay, tokens, highest day, exposures, summary survive; health in ~2 s.
- plan_check.py (random fleets, seeds 1 and 7 full volume 300 deployments/3000 releases/600 advisories): exposure set equals the oracle; plans violate neither rule 3 nor rule 4; plan time about 0.6-0.7 s at full volume.
- Full-volume export 1.9 MB in 0.03 s, import in 0.13 s, restart after SIGKILL 2 s.
- Readings: `{"role": "feed"}` without team_id is accepted (shipped sample wiring); key reuse after a 422 is not stored (a retry with the same key and a valid body runs).
- Note: make_plan already uses a heuristic better than the section 14 baseline (R11 asked for the baseline first); rules 3 and 4 hold in all random checks.

## Revision ec7996628cb55888db88fb618308cd595f0389b1 (stage-1/ identical at 67791e0)
Tested from a clean `git clone` of the repository (the shared working tree was being modified by a second implementer session: an uncommitted Dockerfile pointing at an untracked `stage-1/app/`, which made a first run in the shared tree, rv-b, fail with `No module named 'planner'`; that run is not about the committed revision).
- Harness `--stage 1 --mode isolated` on the clean clone (out checks/rv-c): stage 1 pass, stage 2 fail (expected), "claimed stage: 1".
- probe.py: 241 ok, 0 fail. durability.sh (SIGKILL + start, docker restart): 0 fail.
- plan_check.py seeds 1, 7, 11 at full volume and seed 5 small: exposure set equals the oracle, 0 rule 3/4 violations, no plan slower than 0.6 s.
