# Stage 4 checklist (reviewer)
Requirements R1-R13 from coordinator handoff. Marked [S] = supplied harness likely samples thinly -> own probe in probe4.py.
- R1 amendments: validation (empty, bad severity, extra fields, unknown advisory, wrong role), idempotent replay, new values [S]
- R2 withdrawal: day only, exposes nothing after, 409 withdrawn on amend/withdraw/flag [S]
- R3 amended_day / withdrawn_day always present (null) [S]
- R4 since: 0..day integer else 422; < published_day 409 before_publication; exploited_day = since [S]
- R5 time-aware exposures: amendment/withdrawal/late scan change history; opened_day first moment; fix_by uses severity on day read; as_of replays [S]
- R6 late scans: 14 lower ok, 15 stale_time; other requests keep §3; last_scan_day = highest [S]
- R7 known: validation order (as_of first), range as_of..hi, knowledge replay [S]
- R8 acceptances: roles, 404/409 mapping, until>=day, idempotent [S]
- R9 accepted_until, overdue false, weight 0, rule 4 [S]
- R10 failed upgrades: scanner reports change only when there is one [S - spec has no endpoint; interpreted as a plan whose upgrade is not carried out; deployment keeps old version]
- R11 stage-3 import, stale_time floor, known floor [S]
- R12 starting policy excludes accepted exposures [S]
- R13 stages 1-3 still pass (harness), stage-4 self-contained: Dockerfile, RUN.md, app.py, no __pycache__/.git, no credentials
