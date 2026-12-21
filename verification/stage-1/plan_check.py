#!/usr/bin/env python3
"""Randomized plan validity checker (rules 3 and 4) + load. usage: plan_check.py URL [seed] [full]"""
import sys, random, json, time
sys.argv = [sys.argv[0], sys.argv[1]] + ["__none__"] + sys.argv[2:]
import importlib.util
spec = importlib.util.spec_from_file_location("probe", "/home/builder/work/band-work/review/probe.py"); pr = importlib.util.module_from_spec(spec)
sys.argv_saved = sys.argv; sys.argv = [sys.argv[0], sys.argv[1]]; spec.loader.exec_module(pr); sys.argv = sys.argv_saved
seed = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 1
full = "full" in sys.argv
rnd = random.Random(seed)
ver = lambda s: tuple(int(x) for x in s.split("."))
nteams, ndeps, npk, nrel, nadv = (20, 300, 100, 3000, 600) if full else (4, 12, 6, 40, 15)
teams = [{"team_id": "t%d" % i, "token": pr.TK["TT%d" % i]} for i in range(nteams)]
deps = [{"deployment_id": "d%03d" % i, "team_id": "t%d" % rnd.randrange(nteams), "criticality": rnd.randint(1, 5), "windows": sorted(rnd.sample(range(7), rnd.randint(1, 7)))} for i in range(ndeps)]
r = pr.call("POST", "/_test/reset", {"teams": teams, "deployments": deps, "feed_token": pr.TK["FEED"], "scanner_token": pr.TK["SCAN"], "ops_token": pr.TK["OPS"]}); assert r[0] == 204, r
pkgs = ["p%03d" % i for i in range(npk)]
rels = {p: set() for p in pkgs}
t0 = time.time(); n = 0
while n < nrel:
    p = rnd.choice(pkgs); v = "%d.%d.%d" % (rnd.randint(0, 4), rnd.randint(0, 12), rnd.randint(0, 12))
    if v in rels[p]: continue
    rels[p].add(v); assert pr.rel(p, v, 0)[0] == 201; n += 1
print("releases", time.time() - t0)
advs = []
for i in range(nadv):
    p = rnd.choice(pkgs); vs = sorted(rels[p], key=ver)
    if len(vs) < 2: continue
    rg = []
    for _ in range(rnd.randint(1, 3)):
        a, b = sorted(rnd.sample(range(len(vs)), 2)); rg.append({"introduced": rnd.choice([vs[a], None]) if rnd.random() < .2 else vs[a], "fixed": vs[b]})
    ok = pr.adv("A%03d" % i, p, rg, rnd.randint(0, 100), rnd.randint(0, 1000), 0)
    assert ok[0] in (201, 422), ok
    if ok[0] == 201: advs.append((("A%03d" % i), p, rg))
print("advisories", len(advs))
state = {}
for d in deps:
    ps = rnd.sample(pkgs, min(30, rnd.randint(1, 30) if full else 4)); lst = []
    for p in ps:
        if rels[p]: lst.append((p, rnd.choice(sorted(rels[p], key=ver))))
    t = time.time(); rr = pr.scan(d["deployment_id"], 1, lst); assert rr[0] == 200, rr
    if time.time() - t > 1: print("SLOW scan", time.time() - t)
    state[d["deployment_id"]] = dict(lst)
def inside(v, rg):
    return any((r["introduced"] is None or ver(v) >= ver(r["introduced"])) and (r["fixed"] is None or ver(v) < ver(r["fixed"])) for r in rg)
exp = []
for dep, run in state.items():
    for a, p, rg in advs:
        if p in run and inside(run[p], rg): exp.append((dep, a))
got = pr.G("/exposures?limit=500")
tot = []; after = None
while True:
    q = "/exposures?limit=500" + ("&after=" + after if after else ""); rr = pr.G(q)[1]; tot += [(x["deployment_id"], x["advisory_id"]) for x in rr["exposures"]]
    if not rr["has_more"]: break
    after = tot[-1][0] + "/" + tot[-1][1]
pr.eq("exposure set matches oracle", tot, sorted(exp))
bad = 0
for day in range(2, 9):
    slots = rnd.choice([0, 1, 3, 10, 1000])
    t = time.time(); r = pr.P("/plans", {"day": day, "slots": slots}); dt = time.time() - t
    assert r[0] == 201, r
    ups = r[1]["plan"]["upgrades"]; pr.chk("plan day %d fast (%.2fs)" % (day, dt), dt < 1.0)
    seen = set(); closing_chosen = 0
    for u in ups:
        d = next(x for x in deps if x["deployment_id"] == u["deployment_id"]); cur = state[u["deployment_id"]]
        c = day % 7 in d["windows"] and u["package"] in cur and u["version"] in rels[u["package"]] and ver(u["version"]) > ver(cur[u["package"]]) and (u["deployment_id"], u["package"]) not in seen
        seen.add((u["deployment_id"], u["package"]))
        if not c: bad += 1; print("RULE3 VIOLATION", day, u)
    if len(ups) > slots: bad += 1; print("TOO MANY", day, len(ups), slots)
    # rule 4: if fewer than slots, no remaining allowed upgrade closes an open exposure
    if len(ups) < slots:
        for d in deps:
            if day % 7 not in d["windows"]: continue
            for p, cv in state[d["deployment_id"]].items():
                if (d["deployment_id"], p) in seen: continue
                for nv in rels[p]:
                    if ver(nv) <= ver(cv): continue
                    for a, ap, rg in advs:
                        if ap == p and inside(cv, rg) and not inside(nv, rg):
                            bad += 1; print("RULE4 VIOLATION", day, d["deployment_id"], p, cv, "->", nv, "closes", a); break
                    else: continue
                    break
                else: continue
                break
print("plan violations:", bad); pr.chk("no plan rule violations", bad == 0)
print("FAILS", pr.FAILS)
