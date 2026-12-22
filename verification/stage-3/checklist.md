R1 copy+own Dockerfile/RUN.md (exposure-stage3), earlier stages untouched: checked (diff vs 9ba1b71 touches only stage-3/)
R2 requires validate/store/show/persist: probe3.py, dur3.py
R3/R4 requires, holds, via: probe3b.py, probe3.py
R5/R6 plans rule 3/4 and policy: plan3.py, probe3.py (spec example); policy ordering not independently checked
R7/R8 as_of exposures/summary/deployment: probe3.py
R9 imports and round trip: probe_import3.py, probe_import1.py, probe3.py
R10 earlier stages: harness stages 1-2 pass; dur3.py
