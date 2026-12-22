from p2lib import *
DW = [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]},
      {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": [0,1,2,3,4,5,6]}]
def pick(l, d, a):
    for e in l:
        if e["deployment_id"] == d and e["advisory_id"] == a: return e
reset(DW)
for v in ["1.0.0", "1.1.0"]: rel("libz", v)
adv("A1", "libz", [R(None, "1.1.0")], sev=90, day=1)
adv("A2", "libz", [R(None, "1.1.0")], sev=20, day=1)
scan("d1", 2, [(None, "libz", "1.0.0")]); scan("d2", 2, [(None, "libz", "1.0.0")])
r = plan(3, 1); print("plan no accept:", r[1]["plan"]["upgrades"])
# accept both advisories on d1 until 10 and d2 only A1
for adid in ("A1", "A2"):
    eq("accept d1 " + adid, P("/acceptances", {"deployment_id": "d1", "advisory_id": adid, "until": 10, "day": 3}, "t1")[0], 201)
r = plan(4, 1); print(r); print("plan d1 accepted:", r[1]["plan"]["upgrades"]); eq("plan picks d2", [u["deployment_id"] for u in r[1]["plan"]["upgrades"]], ["d2"])
r = plan(12, 1); print("plan after until:", r[1]["plan"]["upgrades"])
s = G("/summary"); print("summary day", s[1])
e = exposures(); print([(x["deployment_id"], x["advisory_id"], x["overdue"], x["accepted_until"]) for x in e])
# accepted exposure overdue after until
s = G("/summary?as_of=3"); print("summary as_of 3", s[1])
# amendment before publication day? day < published
r = P("/advisories/A1/amendments", {"day": 0, "severity": 10}, "feed"); print("amend day 0 (stale vs hi=11) ->", r[0], code(r))
# withdrawal exposures vanish and acceptances not_exposed
P("/advisories/A2/withdrawal", {"day": 12}, "feed")
r = P("/acceptances", {"deployment_id": "d2", "advisory_id": "A2", "until": 20, "day": 13}, "t1"); eq("accept withdrawn adv -> not_exposed", (r[0], code(r)), (409, "not_exposed"))
# team token, team cannot see; second team
r = call("POST", "/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 30, "day": 13}, T["t2"], uk()); print("t2 token (unknown team?) ->", r[0])
# validation
for b in [{"deployment_id": "d1", "advisory_id": "A1", "until": "x", "day": 13}, {"deployment_id": "d1", "advisory_id": "A1", "day": 13}, {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 13, "q": 1}]:
    eq("bad %s" % list(b), P("/acceptances", b, "t1")[0], 422)
print(done())
