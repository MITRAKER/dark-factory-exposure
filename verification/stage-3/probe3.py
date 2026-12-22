import sys, json
from p2lib import *
def rq(p, i=None, f=None): return {"package": p, "range": {"introduced": i, "fixed": f}}
def relr(p, v, req=None, day=0, eco="wren", extra=None):
    b = {"package": p, "version": v, "day": day, "ecosystem": eco}
    if req is not None: b["requires"] = req
    if extra: b.update(extra)
    return P("/releases", b, "feed")
DW = [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]},
      {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": [0,1,2,3,4,5,6]}]
reset(DW)
# --- validation
r = relr("a", "1.0.0"); eq("requires default []", r[1]["release"].get("requires"), []) ; eq("201", r[0], 201)
r = P("/releases", {"package": "pl", "version": "1.0.0", "day": 0}, "feed"); eq("plain requires []", r[1]["release"].get("requires"), [])
bad = {
 "self": [rq("b1")], "dup": [rq("x", "1.0.0"), rq("x", None, "2.0.0")],
 "gt10": [rq("p%d" % i) for i in range(11)], "badver": [rq("x", "1.0")], "notlist": "x",
 "nopkg": [{"range": {"introduced": None, "fixed": None}}], "extra": [{"package": "x", "range": {"introduced": None, "fixed": None}, "zz": 1}],
 "badrange": [rq("x", "2.0.0", "1.0.0")], "badname": [rq("Bad_Name")], "norange": [{"package": "x"}],
 "badeco_key": [{"package": "x", "ecosystem": "wren", "range": {"introduced": None, "fixed": None}}],
 "nonobj": ["x"], "rangeextra": [{"package": "x", "range": {"introduced": None, "fixed": None, "q": 1}}],
}
for k, v in bad.items():
    r = relr("b1", "1.0.0", v); eq("bad requires " + k, (r[0], code(r)), (422, "validation_failed"))
r = relr("b1", "1.0.0", [rq("p%d" % i) for i in range(10)]); eq("10 requires ok", r[0], 201)
eq("10 shown", len(r[1]["release"]["requires"]), 10)
r = relr("rng", "1.0.0", [{"package": "x", "range": {"introduced": "1.0.0-rc.1", "fixed": None}}]); eq("wren range prerelease ok", r[0], 201)
r = relr("rng", "1.0.1", [{"package": "x", "range": {}}]); print("empty range obj ->", r[0], "(stage-1: ?)")
r = relr("req_null", "1.0.0", None, extra={"requires": None}); print("requires null ->", r[0])
# stale/unknown-release fine
# --- spec example
reset(DW)
for p, v, req in [("libz","1.0.0",[]),("libz","1.1.0",[]),("libz","2.0.0",[]),
                  ("api","1.0.0",[rq("libz",None,"1.1.0")]),("worker","1.0.0",[rq("libz",None,"1.1.0")]),
                  ("api","2.0.0",[rq("libz","1.1.0",None)]),("worker","2.0.0",[rq("libz","1.1.0","2.0.0")])]:
    r = relr(p, v, req); eq("rel %s %s" % (p, v), r[0], 201)
r = adv("A1", "libz", [R(None, "1.1.0")], sev=80, eco="wren"); eq("adv", r[0], 201)
r = scan("d1", 1, [("wren","libz","1.0.0"),("wren","api","1.0.0"),("wren","worker","1.0.0")]); eq("scan", r[0], 200)
ex = exposures(); print(ex)
eq("one exposure", len(ex), 1); eq("via", ex[0].get("via"), ["api","worker"])
r = G("/exposures?as_of=1"); eq("as_of=1", r[0], 200); eq("as_of via", r[1]["exposures"][0]["via"], ["api","worker"])
r = plan(2, 2); eq("2 slots plan empty", r[1]["plan"]["upgrades"], []) if r[0]==201 else print("plan fail", r)
r = plan(3, 3); eq("3 slots plan", r[0], 201)
ups = sorted((u["package"], u["version"]) for u in r[1]["plan"]["upgrades"]) if r[0]==201 else None
eq("3 upgrades", ups, [("api","2.0.0"),("libz","1.1.0"),("worker","2.0.0")])
r = plan(4, 10); eq("plan4 ok", r[0], 201)
# --- as_of
reset(DW)
for v in ["1.0.0","1.1.0"]: relr("libz", v, [])
adv("A1", "libz", [R(None, "1.1.0")], sev=95, day=2, eco="wren")
adv("A2", "libz", [R("1.0.0", None)], sev=10, day=2, eco="wren")
scan("d1", 3, [("wren","libz","1.0.0")])
P("/deployments/d1/changes", {"day": 4, "criticality": 5, "windows": [1]}, "ops")
r = P("/advisories/A1/exploited", {"day": 5}, "feed"); eq("exploited", r[0], 200)
scan("d1", 6, [("wren","libz","1.1.0")])
scan("d2", 6, [("wren","libz","1.0.0")])
r = P("/releases", {"package": "late", "version": "1.0.0", "day": 8, "ecosystem": "wren"}, "feed"); eq("hi day 8", r[0], 201)
def ao(n, extra=""): return G("/exposures?as_of=%s%s" % (n, extra))
def show(n):
    r = ao(n); print("as_of", n, r[0], [(e["deployment_id"], e["advisory_id"], e["version"], e["exploited"], e["overdue"], e["opened_day"]) for e in r[1].get("exposures", [])] if r[0]==200 else r[1])
for n in [0, 2, 3, 4, 5, 6, 7, 8]: show(n)
eq("as_of 2 empty", ao(2)[1]["exposures"], [])
e3 = ao(3)[1]["exposures"]; eq("as_of 3 count", len(e3), 2); eq("as_of3 not exploited", [e["exploited"] for e in e3], [False, False])
e5 = ao(5)[1]["exposures"]; eq("as_of 5 A1 exploited", [(e["advisory_id"], e["exploited"]) for e in e5], [("A1", True), ("A2", False)])
e6 = ao(6)[1]["exposures"]; eq("as_of 6", [(e["deployment_id"], e["advisory_id"]) for e in e6], [("d1","A2"),("d2","A1"),("d2","A2")])
# overdue: A1 sev95 opened day 3 -> fix_by 10; as_of 8 not overdue; sev 10 -> 183
s = G("/summary?as_of=5"); print("summary 5", s)
eq("summary as_of day", s[1]["day"], 5)
# weights day 5: d1 crit 5 (change day 4): A1 5*95*10=4750 ; A2 5*10=50 -> 4800
eq("summary 5 risk", s[1]["risk"], 4800); eq("summary5 counts", (s[1]["open_exposures"], s[1]["exploited_open"], s[1]["overdue"]), (2, 1, 0))
s3 = G("/summary?as_of=3"); eq("summary 3 risk (crit 3)", s3[1]["risk"], 3*95+3*10)
sn = G("/summary"); eq("summary current day 8", sn[1]["day"], 8)
for bad in ["9", "-1", "x", "", "1.5", "1e1", "+1", "99999999999999999999"]:
    r = G("/summary?as_of=" + bad); eq("summary as_of=%r 422" % bad, (r[0], code(r)), (422, "validation_failed"))
    r = G("/exposures?as_of=" + bad); eq("exposures as_of=%r 422" % bad, (r[0], code(r)), (422, "validation_failed"))
    r = G("/deployments/d1?as_of=" + bad); eq("deployments as_of=%r 422" % bad, (r[0], code(r)), (422, "validation_failed"))
r = G("/exposures?limit=0&as_of=zz"); eq("limit before as_of", (r[0], code(r)), (422, "validation_failed"))
r = G("/exposures?as_of=3&deployment_id=zzz"); eq("unknown dep 404 with as_of", r[0], 404)
r = G("/exposures?as_of=3&deployment_id=d1"); eq("filter dep", [e["deployment_id"] for e in r[1]["exposures"]], ["d1","d1"])
r = G("/exposures?as_of=6&ecosystem=wren&limit=1"); eq("limit applies", (len(r[1]["exposures"]), r[1]["has_more"]), (1, True))
r = G("/exposures?as_of=6&limit=1&after=d1/A2"); eq("after applies", [(e["deployment_id"],e["advisory_id"]) for e in r[1]["exposures"]], [("d2","A1")])
# team
r = call("GET", "/exposures?as_of=6", None, T["t2"]); eq("team t2 sees none", (r[0], r[1]["exposures"]), (200, []))
r = call("GET", "/summary?as_of=6", None, T["t1"]); eq("team summary forbidden", r[0], 403)
# deployments as_of
for n in [0, 3, 4, 5, 6, 8]:
    r = G("/deployments/d1?as_of=%d" % n); d = r[1]["deployment"]; print("dep as_of", n, d["criticality"], d["windows"], d["packages"], d["last_scan_day"])
d = G("/deployments/d1?as_of=2")[1]["deployment"]; eq("dep as_of 2", (d["criticality"], d["windows"], d["packages"], d["last_scan_day"]), (3, [0,1,2,3,4,5,6], [], None))
d = G("/deployments/d1?as_of=3")[1]["deployment"]; eq("dep as_of 3", (d["criticality"], d["last_scan_day"], [p["version"] for p in d["packages"]]), (3, 3, ["1.0.0"]))
d = G("/deployments/d1?as_of=5")[1]["deployment"]; eq("dep as_of 5", (d["criticality"], d["windows"], d["last_scan_day"]), (5, [1], 3))
d = G("/deployments/d1?as_of=6")[1]["deployment"]; eq("dep as_of 6", (d["last_scan_day"], d["packages"][0]["version"]), (6, "1.1.0"))
r = call("GET", "/deployments/d2?as_of=3", None, T["t1"]); eq("team own dep as_of", r[0], 200)
r = call("GET", "/deployments/d2?as_of=3", None, T["t2"]); eq("team other dep 404", r[0], 404)
r = G("/deployments/nope?as_of=bad"); eq("path 404 before query 422", r[0], 404)
# export roundtrip
ex1 = call("GET", "/_test/export", None)[1]
r = call("POST", "/_test/import", ex1); eq("import own export", r[0], 204)
for n in [3, 5, 6]:
    eq("same as_of %d after import" % n, ao(n)[1]["exposures"], {3: e3, 5: e5, 6: e6}[n])
eq("dep as_of 5 after import", G("/deployments/d1?as_of=5")[1]["deployment"]["last_scan_day"], 3)
r = G("/releases") ; 
sys.exit(done())
