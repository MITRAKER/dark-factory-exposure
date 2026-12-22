# Stage 4 results — revision 0736be9 (stage-4 folder unchanged since)
- Harness (checks/rev4a): stages 1-4 pass; "claimed stage: 4".
- probe4.py / probe4b.py / probe4c.py / probe4d.py / probe_import4.py run against a service built from `git archive` of 0736be9:
  amendments (validation, idempotent replay, key reuse 409), withdrawal (409 withdrawn on amend/withdraw/flag), amended_day/withdrawn_day present, since validation and before_publication, late scans (14 ok, 15 stale_time, last_scan_day, as_of history shows late scan), known validation/ordering, acceptances (roles, 404/409, accepted_until, overdue false, risk 0, plan skips accepted), SIGKILL restart identical, own re-import, stage-3 import (replay exact, stale_time floor, known floor). All pass; the only FAILs seen during development were probe mistakes (fixed in probe).
- Not directly verifiable: R10 has no endpoint in the spec; only checked that an unchanged rescan is accepted and keeps state. Weight is not a field of an exposure record; checked through /summary risk.
- Stage 1-3 folders and verification/ unchanged vs 741fa12; stage-4 has Dockerfile, RUN.md, app.py, .gitignore, no __pycache__.
