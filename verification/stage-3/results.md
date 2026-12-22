# Stage 3 verification, revision 79868e4 (reviewer)

Verdict: accept. Harness `--stage 3` on a fresh clone: stage 1, 2, 3 pass (6 passed in stage 3), "claimed stage: 3"; stage 4 fails as expected.

Probes (all black-box over HTTP, tokens generated per run; none stored):
- probe3.py: requires validation, spec example (3 slots closes libz/api/worker; 2 slots empty plan), as_of boundaries and 422 order, deployment as_of, export/import round trip. Pass. `as_of=01` accepted (reading chosen).
- probe3b.py: via on chains, cycles, itself, ordering. Two failures were my wrong expectations: "requires" is what the release lists, whether or not the range holds, so via follows listed requirements.
- probe_import3.py: real stage-2 export imported into stage 3; requires [], replays identical, as_of below the highest recorded day is 422. Pass. probe_import1.py (stage-1 export): only the expected added `via` field differs.
- plan3.py: brute-force rule 3/4 check on random small dependency worlds, seeds 1-6 (~440 worlds): 0 invalid plans, 0 rule-4 violations. Not covered: multi-deployment rule 4, wren slot sharing with requires.
- dur3.py: SIGKILL restart keeps as_of history and requires. Pass.
- perf3.py: full volume (about 52k exposures): plan 0.8 s (5 slots), 1.2 s (30), 1.9 s (1000); without requires 0.9 s for 5 slots. Reads with as_of <= 10 ms. Observation only.
