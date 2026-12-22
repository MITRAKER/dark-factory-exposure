# Stage 4 results — revision 03e1596 (re-run after 0736be9 passed too)
- Harness (checks/rev4a): stages 1-4 pass; "claimed stage: 4".
- probe4.py / probe4b.py / probe4c.py / probe4d.py / probe_import4.py run against a service built from `git archive` of 0736be9:
  amendments (validation, idempotent replay, key reuse 409), withdrawal (409 withdrawn on amend/withdraw/flag), amended_day/withdrawn_day present, since validation and before_publication, late scans (14 ok, 15 stale_time, last_scan_day, as_of history shows late scan), known validation/ordering, acceptances (roles, 404/409, accepted_until, overdue false, risk 0, plan skips accepted), SIGKILL restart identical, own re-import, stage-3 import (replay exact, stale_time floor, known floor). All pass; the only FAILs seen during development were probe mistakes (fixed in probe).
- Not directly verifiable: R10 has no endpoint in the spec; only checked that an unchanged rescan is accepted and keeps state. Weight is not a field of an exposure record; checked through /summary risk.
- Stage 1-3 folders and verification/ unchanged vs 741fa12; stage-4 has Dockerfile, RUN.md, app.py, .gitignore, no __pycache__.

Re-run on 03e1596: harness checks/rev4b stages 1-4 pass, claimed stage: 4. Probes all pass except three known probe-script mistakes in probe4.py (B4 advisory published at a stale day so 404; 'weight' is not an exposure field) — since-before-publication is covered by the earlier 'since 4' case (409 before_publication) which passes.
