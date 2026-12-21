# Reviewer checklist (stage 1) — R1..R15; probes in probe.py sections
R1 delivery: durability.sh (build from `git archive HEAD`, --network none run, health<60s); no .git/symlink/submodule in stage-1/; RUN.md works verbatim.
R2 durability: durability.sh (SIGKILL + docker restart; replay, token, plan, day, exposures)
R3 order/auth: probe order
R4 validation: probe valid
R5 days: probe days
R6 tokens: probe tokens (garbled role/feed/scanner: sample uses {"role":"feed",...})
R7 rel/adv: probe rel, valid
R8 scans/deployments/changes: probe scan
R9 exposures: probe exp
R10 pagination: probe page
R11 plans: probe plan + brute-force checker (TODO plan_check.py: rules 3,4)
R12 weights/summary: probe weight
R13 idempotency: probe idem, conc
R14 state transfer: probe state
R15 concurrency/perf: probe conc + full-volume load (TODO load.py)
Source scan: no special-casing of test names/sample values; no credentials committed.
