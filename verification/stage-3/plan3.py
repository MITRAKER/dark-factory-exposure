"""random small-world check of rules 3/4 (stage 3) on a single always-open deployment, plain ecosystem."""
import sys, random, itertools
from p2lib import *
seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
rnd = random.Random(seed); NT = int(sys.argv[2]) if len(sys.argv) > 2 else 60
D = [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]}]
def inr(v, r):
    return (r[0] is None or v >= r[0]) and (r[1] is None or v < r[1])
bad = 0; nonempty = 0; OUT = []
for trial in range(NT):
    pk = ["p%d" % i for i in range(rnd.randint(2, 4))]
    vs = {p: sorted(rnd.sample(range(1, 6), rnd.randint(2, 4))) for p in pk}   # minor numbers
    ver = lambda m: "1.%d.0" % m
    reqs = {}   # (p, m) -> list of (q, lo, hi)
    for p in pk:
        for m in vs[p]:
            L = []
            for q in rnd.sample([x for x in pk if x != p], rnd.randint(0, min(2, len(pk) - 1))):
                lo = rnd.choice([None] + vs[q]); hi = rnd.choice([None] + [x for x in vs[q] if lo is None or x > lo]) if True else None
                if lo is not None and hi is not None and lo >= hi: hi = None
                L.append((q, lo, hi))
            reqs[(p, m)] = L
    yanked = set()
    cur = {p: rnd.choice(vs[p][:max(1, len(vs[p]) - 1)]) for p in pk}
    advs = []
    for i in range(rnd.randint(1, 3)):
        p = rnd.choice(pk); hi = rnd.choice(vs[p]); advs.append(("A%d" % i, p, (None, hi)))
    S = rnd.randint(0, 4)
    reset(D)
    for p in pk:
        for m in vs[p]:
            body = [{"package": q, "range": {"introduced": (ver(lo) if lo is not None else None), "fixed": (ver(hi) if hi is not None else None)}} for q, lo, hi in reqs[(p, m)]]
            r = P("/releases", {"package": p, "version": ver(m), "day": 0, "requires": body}, "feed"); assert r[0] == 201, r
    for a, p, (lo, hi) in advs:
        r = adv(a, p, [R(None, ver(hi))], sev=50); assert r[0] == 201, r
    r = scan("d1", 0, [(None, p, ver(cur[p])) for p in pk]); assert r[0] == 200, r
    r = plan(1, S); assert r[0] == 201, r
    OUT.append(r[1]['plan'])
    ups = {u["package"]: int(u["version"].split(".")[1]) for u in r[1]["plan"]["upgrades"]}
    def valid(Q):
        if len(Q) > S: return False
        for p, m in Q.items():
            if m not in vs[p] or m <= cur[p]: return False
        post = {p: Q.get(p, cur[p]) for p in pk}
        for p in Q:
            for (q, lo, hi) in reqs[(p, Q[p])]:
                if not (inr(post[q], (lo, hi))): return False
        for y in pk:
            for (q, lo, hi) in reqs[(y, post[y])]:
                if q in Q and not inr(post[q], (lo, hi)): return False
        return True
    if not valid(ups): bad += 1; print("INVALID PLAN seed", seed, trial, ups, "S", S, "cur", cur, reqs, vs); continue
    if ups: nonempty += 1
    if len(ups) < S:
        # closes exposure: adv on p open if cur[p] in range; upgraded closes if post not in range
        opened = [(a, p, hi) for a, p, (lo, hi) in advs if cur[p] < hi]
        base_closed = {(a) for a, p, hi in opened if p in ups and ups[p] >= hi}
        free = [p for p in pk if p not in ups]
        opts = [[None] + [m for m in vs[p] if m > cur[p]] for p in free]
        for combo in itertools.product(*opts):
            add = {p: m for p, m in zip(free, combo) if m is not None}
            if not add: continue
            Q = dict(ups); Q.update(add)
            if not valid(Q): continue
            newly = [a for a, p, hi in opened if a not in base_closed and Q.get(p, 0) >= hi and p in Q]
            if newly:
                bad += 1; print("RULE4 VIOLATION seed", seed, trial, "plan", ups, "could add", add, "closing", newly, "S", S, "cur", cur, reqs, advs); break
print("seed", seed, "trials", NT, "nonempty plans", nonempty, "bad", bad)

import json, os
if os.environ.get('PLAN_OUT'): json.dump(OUT, open(os.environ['PLAN_OUT'], 'w'), sort_keys=True)
sys.exit(1 if bad else 0)
