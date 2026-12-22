# Stage 2 verification — revision 074d633fbaf530c2e82dfe2618acf08cc9c84c5b

Tree clean at that revision (git status empty). Verdict: see room; all commands below were run by the reviewer.

| Command | Result |
|---|---|
| `python -m harness run --track exposure --repo .../result --stage 2 --out checks/rev-s2-a` | stage 1 pass, stage 2 pass, stage 3 fail (expected), claimed stage: 2 (run-harness.txt) |
| `durability2.sh result 074d633` (docker build from `git archive`, SIGKILL + start, docker restart) | healthy in ~2 s each time; yank, freeze, plan responses replay identically; state survives both |
| `probe2.py eco valid order same plan yank freeze misc` in the container | 778 checks ok, 0 FAIL (run-probe2.txt) |
| `probe_import.py` (stage-1 app exports, stage 2 imports) | 20 ok, 0 FAIL; every logged stage-1 response replays byte-identical (run-import.txt) |
| `probe_dash.py` (headless Chromium) | 38 ok, 0 FAIL; no request to another host (run-dashboard.txt) |
| `plan_check2.py` seeds 1-20 (small) + seed 1 `full` (3000 releases, 600 advisories, 300 deployments, 30 pkgs each) | 0 rule-3/4 violations, 0 diffs against an exact replica of the section-14 policy, every plan < 1 s |
| stage-1 `probe.py` against stage 2 | 4 differences, all the new `ecosystem` field in record shapes (expected by stage 2) |
| `xcheck_world.py` (my comparator vs shipped world_2.order) | 6063 comparisons, 0 differences |

Defects found during the stage (both fixed in 074d633): wren numeric pre-release identifier order; tracked `__pycache__`.
Readings chosen: `ecosystem=` (empty) on /exposures is 422; a freeze body is validated (422) before the deployment lookup (404).
