import os, sys, random, time
os.environ.setdefault("EXPO_BASE", "http://127.0.0.1:18311")
from p2lib import *
rnd = random.Random(7); PL = []
teams = [{"team_id": "t%d" % i, "token": "tk%d-" % i + RND} for i in range(20)]
deps = [{"deployment_id": "d%03d" % i, "team_id": "t%d" % (i % 20), "criticality": rnd.randint(1,5), "windows": list(range(7))} for i in range(300)]
reset(deps, teams)
pk = ["pkg%02d" % i for i in range(100)]; eco = "wren"
t0 = time.time()
for p in pk:
    for v in range(30):
        req = []
        for q in rnd.sample([x for x in pk if x != p], rnd.randint(0, 3)):
            lo = rnd.randint(0, 25); req.append({"package": q, "range": {"introduced": "1.%d.0" % lo, "fixed": "1.%d.0" % (lo + rnd.randint(1, 10))}})
        r = P("/releases", {"package": p, "version": "1.%d.0" % v, "day": 0, "ecosystem": eco, "requires": req}, "feed"); assert r[0] == 201, r
print("releases", time.time() - t0)
for i in range(600):
    r = adv("A%03d" % i, rnd.choice(pk), [R(None, "1.%d.0" % rnd.randint(5, 25))], sev=rnd.randint(1, 100), eco=eco); assert r[0] == 201, r
for d in deps:
    ps = rnd.sample(pk, 30); r = scan(d["deployment_id"], 1, [(eco, p, "1.%d.0" % rnd.randint(0, 6)) for p in ps]); assert r[0] == 200, r
print("setup", time.time() - t0)
ex = exposures(); print("exposures", len(ex), ex[0]["via"])
for day, slots in [(2, 5), (3, 30), (4, 1000)]:
    t = time.time(); r = plan(day, slots); dt = time.time() - t
    PL.append(r[1]); print("plan", day, slots, r[0], dt, len(r[1]["plan"]["upgrades"]) if r[0]==201 else r)
t = time.time(); r = G("/summary?as_of=1"); print("summary as_of", r[0], time.time() - t)
t = time.time(); r = G("/exposures?as_of=1&limit=500"); print("exposures as_of", r[0], time.time() - t)
t = time.time(); r = G("/deployments/d001?as_of=1"); print("dep as_of", r[0], time.time() - t)
t = time.time(); r = call("GET", "/_test/export"); print("export", r[0], time.time() - t)

import json
if os.environ.get('PLAN_OUT'): json.dump(PL, open(os.environ['PLAN_OUT'], 'w'), sort_keys=True)
