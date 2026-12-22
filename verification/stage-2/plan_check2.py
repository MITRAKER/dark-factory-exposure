#!/usr/bin/env python3
"""Randomized stage-2 plan checker: exposure oracle, rules 3/4 with slot counting, frozen/yanked, and exact
section-14 policy replica.  EXPO_BASE=... python3 -I plan_check2.py [seed] [full]"""
import sys, os, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p2lib import *
import refver as rv
seed = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1
full = "full" in sys.argv
rnd = random.Random(seed)
ECOS = ["plain", "wren", "heron", "crane"]
def gen(e):
    if e == "plain": return "%d.%d.%d" % (rnd.randint(0, 3), rnd.randint(0, 4), rnd.randint(0, 3))
    if e == "wren":
        v = "%d.%d.%d" % (rnd.randint(0, 2), rnd.randint(0, 2), rnd.randint(0, 2))
        if rnd.random() < .5: v += "-" + rnd.choice(["rc.1", "rc.2", "rc.10", "alpha", "alpha.1", "alpha.beta", "1", "2", "10", "beta-1", "x.y.z", "0"])
        if rnd.random() < .3: v += "+" + rnd.choice(["a", "b.1", "001"])
        return v
    if e == "heron":
        v = ("%d!" % rnd.randint(0, 1) if rnd.random() < .3 else "") + ".".join(str(rnd.randint(0, 2)) for _ in range(rnd.randint(1, 4)))
        r = rnd.random()
        if r < .15: v += "rc%d" % rnd.randint(0, 2)
        elif r < .25: v += "a%d" % rnd.randint(0, 2)
        elif r < .35: v += ".post%d" % rnd.randint(0, 2)
        elif r < .45: v += ".dev%d" % rnd.randint(0, 2)
        return v
    v = ("%d:" % rnd.randint(0, 1) if rnd.random() < .25 else "") + rnd.choice(["1", "01", "1.0", "1.00", "1.0~rc1", "1.0+dfsg", "1a", "1.0.1", "1.2", "1.10", "2", "1.0~", "1.0.", "0.9"])
    if rnd.random() < .5: v += "-" + rnd.choice(["0", "1", "01", "2", "10", "1~a", "a"])
    return v
def eqv(e, a, b): return rv.cmp_ver(e, a, b) == 0
nteams, ndeps, npk, nrel, nadv, maxpk = (20, 300, 100, 3000, 600, 30) if full else (3, 10, 8, 100, 20, 5)
teams = [{"team_id": "t%d" % i, "token": TK("TT%d" % i)} for i in range(nteams)]
deps = [{"deployment_id": "d%03d" % i, "team_id": "t%d" % rnd.randrange(nteams), "criticality": rnd.randint(1, 5), "windows": sorted(rnd.sample(range(7), rnd.randint(1, 7)))} for i in range(ndeps)]
reset(deps, teams)
pk = [(ECOS[i % 4] if i >= 4 else ECOS[i], "p%03d" % i) for i in range(npk)]
rels = {k: [] for k in pk}   # list of text as released
t0 = time.time(); n = 0; tries = 0
while n < nrel and tries < nrel * 4:
    tries += 1; k = rnd.choice(pk); v = gen(k[0])
    if any(eqv(k[0], v, x) for x in rels[k]):
        r = rel(k[1], v, 0, k[0]); assert r[0] == 409, ("dup should be 409", k, v, r); continue
    r = rel(k[1], v, 0, k[0]); assert r[0] == 201, (k, v, r); rels[k].append(v); n += 1
print("releases", n, "%.1fs" % (time.time() - t0))
advs = {}
for i in range(nadv):
    k = rnd.choice(pk); vs = rels[k]
    if len(vs) < 3: continue
    rg = []
    for _ in range(rnd.randint(1, 3)):
        a, b = rnd.sample(vs, 2)
        if rv.cmp_ver(k[0], a, b) > 0: a, b = b, a
        if rv.cmp_ver(k[0], a, b) == 0: continue
        rg.append({"introduced": a if rnd.random() > .2 else None, "fixed": b if rnd.random() > .1 else None})
    if not rg: continue
    ok = adv("A%03d" % i, k[1], rg, rnd.randint(0, 100), rnd.randint(0, 1000), 0, k[0])
    chk("adv accepted A%03d" % i, ok[0] == 201, str(ok)); 
    if ok[0] == 201: advs["A%03d" % i] = (k, rg)
print("advisories", len(advs))
def inside(e, v, rg):
    for r in rg:
        if (r["introduced"] is None or rv.cmp_ver(e, v, r["introduced"]) >= 0) and (r["fixed"] is None or rv.cmp_ver(e, v, r["fixed"]) < 0): return True
    return False
run = {}
for d in deps:
    ks = rnd.sample(pk, min(maxpk, len(pk), rnd.randint(1, maxpk))); lst = []
    for k in ks:
        if rels[k]: lst.append((k, rnd.choice(rels[k])))
    r = scan(d["deployment_id"], 1, [(k[0], k[1], v) for k, v in lst]); assert r[0] == 200, r
    run[d["deployment_id"]] = dict(lst)
yanked = set(); frozen = {}
for k in pk:
    if len(rels[k]) > 2 and rnd.random() < .25:
        v = rnd.choice(rels[k]); r = yank(k[1], v, 1, k[0]); assert r[0] == 200, r; yanked.add((k, v))
for d in deps:
    if rnd.random() < .2:
        a = rnd.randint(1, 12); b = a + rnd.randint(0, 5); r = freeze(d["deployment_id"], a, b, 1); assert r[0] == 201, r; frozen.setdefault(d["deployment_id"], []).append((a, b))
def oracle():
    s = set()
    for dep, rr in run.items():
        for a, (k, rg) in advs.items():
            if k in rr and inside(k[0], rr[k], rg): s.add((dep, a))
    return s
dmap = {d["deployment_id"]: d for d in deps}
bad = 0; diffs = 0
def isyanked(k, v): return any(kk == k and eqv(k[0], v, vv) for kk, vv in yanked)
for day in range(2, 12):
    exps = exposures()
    got = {(e["deployment_id"], e["advisory_id"]) for e in exps}
    chk("day %d exposure set matches oracle" % day, got == oracle(), "extra %s missing %s" % (sorted(got - oracle())[:5], sorted(oracle() - got)[:5]))
    ex = {(e["deployment_id"], e["advisory_id"]): e for e in exps}
    slots = rnd.choice([0, 1, 2, 3, 5, 10, 1000])
    t = time.time(); r = plan(day, slots); dt = time.time() - t
    assert r[0] == 201, r; ups = r[1]["plan"]["upgrades"]
    chk("plan day %d fast %.2fs" % (day, dt), dt < 1.0)
    # rule 3
    seen = set(); slotset = set(); plain_n = 0
    for u in ups:
        e = u["ecosystem"]; k = (e, u["package"]); d = dmap[u["deployment_id"]]
        okk = (day % 7 in d["windows"] and not any(a <= day <= b for a, b in frozen.get(d["deployment_id"], [])) and k in run[d["deployment_id"]]
               and any(x == u["version"] for x in rels[k]) and rv.cmp_ver(e, u["version"], run[d["deployment_id"]][k]) > 0 and not isyanked(k, u["version"]) and (d["deployment_id"], k) not in seen)
        seen.add((d["deployment_id"], k))
        if not okk: bad += 1; print("RULE3 VIOLATION", day, u)
        if e == "plain": plain_n += 1
        else: slotset.add((k, next(i for i, x in enumerate(sorted(rels[k], key=rv.key(e))) if eqv(e, x, u["version"]))))
    used = plain_n + len(slotset)
    if used > slots: bad += 1; print("TOO MANY SLOTS", day, used, slots)
    # rule 4
    if used < slots:
        for dep, d in dmap.items():
            if day % 7 not in d["windows"] or any(a <= day <= b for a, b in frozen.get(dep, [])): continue
            for k, cv in run[dep].items():
                if (dep, k) in seen: continue
                e = k[0]
                for nv in rels[k]:
                    if rv.cmp_ver(e, nv, cv) <= 0 or isyanked(k, nv): continue
                    if any((dep, a) in ex and advs[a][0] == k and not inside(e, nv, advs[a][1]) for a in advs):
                        bad += 1; print("RULE4 VIOLATION", day, dep, k, cv, "->", nv); break
                else: continue
                break
    # policy replica (section 14, stage 2)
    cand = []
    for (dep, a), e in ex.items():
        d = dmap[dep]
        if day % 7 not in d["windows"] or any(x <= day <= y for x, y in frozen.get(dep, [])): continue
        (k, rg) = advs[a]; sev = None
        cand.append((dep, a))
    # weights need severity/exploited from the service: fetch advisories
    advd = {}
    def adv_info(a):
        if a not in advd: advd[a] = G("/advisories/" + a)[1]["advisory"]
        return advd[a]
    def weight(dep, a, e):
        ad = adv_info(a)
        return dmap[dep]["criticality"] * ad["severity"] * (10 if ad["exploited_day"] is not None and ad["exploited_day"] <= day else 1) * (5 if day > e["fix_by"] else 1)
    cand.sort(key=lambda x: (-weight(x[0], x[1], ex[x]), x[0], x[1]))
    pl = {}; pslots = 0; shared = {}   # (dep,k)->version ; slot keys
    slotkeys = set()
    for dep, a in cand:
        k, rg = advs[a]; e = k[0]
        if (dep, k) in pl: continue
        cv = run[dep][k]
        opts = [v for v in rels[k] if rv.cmp_ver(e, v, cv) > 0 and not isyanked(k, v) and not inside(e, v, rg)]
        opts.sort(key=rv.key(e))
        for v in opts:
            if e == "plain": cost = 1; sk = None
            else:
                rep = next(x for x in sorted(rels[k], key=rv.key(e)) if eqv(e, x, v)); sk = (k, rep); cost = 0 if sk in slotkeys else 1
            if len(slotkeys) + (plain_pl if False else 0) + 0 >= 0 and (sum(1 for x in pl.values() if x[0] == "plain") + len(slotkeys) + cost) <= slots:
                pl[(dep, k)] = (e, v)
                if sk: slotkeys.add(sk)
                break
    want = {(dep, k[0], k[1]): v for (dep, k), (e, v) in pl.items()}
    gotp = {(u["deployment_id"], u["ecosystem"], u["package"]): u["version"] for u in ups}
    if want != gotp:
        diffs += 1; print("POLICY DIFF day %d slots %d: only-service %s only-policy %s" % (day, slots, sorted(set(gotp.items()) - set(want.items()))[:4], sorted(set(want.items()) - set(gotp.items()))[:4]))
    # carry out plan
    for u in ups:
        k = (u["ecosystem"], u["package"]); run[u["deployment_id"]][k] = u["version"]
    for dep in {u["deployment_id"] for u in ups}:
        lst = [(k[0], k[1], v) for k, v in run[dep].items()]
        r = scan(dep, day, lst); assert r[0] == 200, r
print("rule violations:", bad, "policy diffs:", diffs)
chk("no rule 3/4 violations", bad == 0)
chk("plan equals section-14 replica", diffs == 0)
sys.exit(done())
