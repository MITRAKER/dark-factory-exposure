import sys
from p2lib import *
def rq(p, i=None, f=None): return {"package": p, "range": {"introduced": i, "fixed": f}}
def relr(p, v, req=None, day=0, eco="wren"):
    b = {"package": p, "version": v, "day": day, "ecosystem": eco}
    if req is not None: b["requires"] = req
    return P("/releases", b, "feed")
D = [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]}]
reset(D)
# chain a->b->c, cycle x<->y, z standalone; c vulnerable
for p, req in [("a",[rq("b")]),("b",[rq("c")]),("c",[]),("x",[rq("y")]),("y",[rq("x"),rq("c")]),("z",[]),("m",[rq("c","9.0.0")])]:
    relr(p, "1.0.0", req)
relr("c", "1.0.1", []); relr("c", "2.0.0", [])
adv("A1", "c", [R(None, "2.0.0")], sev=50, eco="wren")
adv("A2", "x", [R(None, "2.0.0")], sev=50, eco="wren")
adv("A3", "z", [R(None, "2.0.0")], sev=50, eco="wren")
scan("d1", 1, [("wren", p, "1.0.0") for p in "abcxyzm"])
ex = {(e["advisory_id"]): e for e in exposures()}
eq("c via (m's req doesn't hold, so m is top-level too)", ex["A1"]["via"], ["a", "m"] if False else ["a"])  # m requires c@>=9 which doesn't hold -> m not an edge
print({k: v["via"] for k, v in ex.items()})
eq("x in cycle with y: y requires x, x requires y; y requires c holds => nobody top-level for x", ex["A2"]["via"], [])
eq("z top-level itself", ex["A3"]["via"], ["z"])
# top-level c itself
reset(D)
relr("c", "1.0.0", []); adv("A1", "c", [R(None, "2.0.0")], eco="wren"); scan("d1", 1, [("wren","c","1.0.0")])
eq("c itself via", exposures()[0]["via"], ["c"])
# cross ecosystem: requirement names same-ecosystem only
reset(D)
relr("c", "1.0.0", [], eco="wren"); relr("c", "1.0.0", [], eco="crane") if False else None
P("/releases", {"package": "p", "version": "1.0.0", "day": 0, "ecosystem": "heron"}, "feed")
P("/releases", {"package": "c", "version": "1.0", "day": 0, "ecosystem": "heron"}, "feed")
r = P("/releases", {"package": "q", "version": "1.0", "day": 0, "ecosystem": "heron", "requires": [rq("c", "1.0", None)]}, "feed"); print("heron requires", r)
adv("A1", "c", [R(None, "2.0")], eco="heron"); scan("d1", 1, [("heron","c","1.0"),("heron","q","1.0")])
eq("heron via", [e["via"] for e in exposures()], [["q"]])
# a requirement on a package that does not hold due to version -> not edge
reset(D)
relr("top", "1.0.0", [rq("c", "5.0.0", None)]); relr("c", "1.0.0", [])
adv("A1", "c", [R(None, "2.0.0")], eco="wren"); scan("d1", 1, [("wren","top","1.0.0"),("wren","c","1.0.0")])
eq("unheld req => c top-level itself", exposures()[0]["via"], ["c"])
# a package required by two via order
reset(D)
relr("c", "1.0.0", []); relr("zz", "1.0.0", [rq("c")]); relr("aa", "1.0.0", [rq("c")]); relr("mid", "1.0.0", [rq("c")]); relr("top", "1.0.0", [rq("mid")])
adv("A1", "c", [R(None, "2.0.0")], eco="wren"); scan("d1", 1, [("wren",p,"1.0.0") for p in ["c","zz","aa","mid","top"]])
eq("via order, no dups", exposures()[0]["via"], ["aa","top","zz"])
sys.exit(done())
