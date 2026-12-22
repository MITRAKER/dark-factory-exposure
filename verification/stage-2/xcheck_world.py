import sys, random, itertools
sys.path.insert(0, "/home/builder/work/starfield-buildathon-2026"); sys.path.insert(0, "/home/builder/work/starfield-buildathon-2026/challenges/exposure/test"); sys.path.insert(1, ".")
import world_2 as w, refver as rv
import probe2_tables as t
bad = 0; n = 0
for e in t.ECOS:
    ok, badl = t.VALID[e]
    for v in ok + badl + t.cases(e) + t.EXTRA_BOUNDS[e]:
        mine = rv.parse_ver(e, v) is not None
        try: w.order(e, v); theirs = True
        except ValueError: theirs = False
        n += 1
        if mine != theirs: bad += 1; print("VALIDITY DIFF", e, repr(v), "mine", mine, "world", theirs)
    vs = [v for v in dict.fromkeys(ok + t.cases(e) + t.EXTRA_BOUNDS[e]) if rv.parse_ver(e, v) is not None]
    for a, b in itertools.product(vs, vs):
        ca = rv.cmp_ver(e, a, b); oa, ob = w.order(e, a), w.order(e, b); cb = (oa > ob) - (oa < ob)
        n += 1
        if ca != cb: bad += 1; print("ORDER DIFF", e, a, b, "mine", ca, "world", cb)
print("compared", n, "diffs", bad)
