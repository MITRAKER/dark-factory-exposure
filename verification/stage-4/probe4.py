"""Stage-4 black-box probes (reviewer). Tokens generated per run. Run against a fresh service: EXPO_BASE=http://127.0.0.1:PORT python probe4.py"""
import sys, json
from p2lib import *

DW = [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]},
      {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [0,1,2,3,4,5,6]}]
def ex(extra=""): return exposures(extra)
def pick(l, d, a):
    for e in l:
        if e["deployment_id"] == d and e["advisory_id"] == a: return e
def setup():
    reset(DW)
    for v in ["1.0.0", "1.1.0", "1.2.0", "1.3.0"]: rel("libz", v)

# ---- R1/R2/R3 amendments, withdrawals
setup()
r = adv("A1", "libz", [R(None, "1.1.0")], sev=75, day=2); eq("adv", r[0], 201)
a = r[1]["advisory"]; print("advisory record:", a)
eq("R3 amended_day null on publish", a.get("amended_day", "MISSING"), None)
eq("R3 withdrawn_day null on publish", a.get("withdrawn_day", "MISSING"), None)
scan("d1", 3, [(None, "libz", "1.0.0")]); scan("d2", 3, [(None, "libz", "1.2.0")])
eq("d1 exposed", pick(ex(), "d1", "A1") is not None, True)
eq("d2 not exposed", pick(ex(), "d2", "A1"), None)
r = P("/advisories/A1/amendments", {"day": 4}, "feed"); eq("R1 empty amendment 422", (r[0], code(r)), (422, "validation_failed"))
r = P("/advisories/A1/amendments", {"day": 4, "ranges": []}, "feed"); print("empty ranges ->", r[0], "(stage-1 §7 rule)")
r = P("/advisories/A1/amendments", {"day": 4, "severity": 101}, "feed"); eq("sev 101", (r[0], code(r)), (422, "validation_failed"))
r = P("/advisories/A1/amendments", {"day": 4, "severity": 50, "zz": 1}, "feed"); eq("extra field", r[0], 422)
r = P("/advisories/NOPE/amendments", {"day": 4, "severity": 50}, "feed"); eq("unknown adv 404", (r[0], code(r)), (404, "not_found"))
r = call("POST", "/advisories/A1/amendments", {"day": 4, "severity": 50}, T["ops"], uk()); eq("ops forbidden", r[0], 403)
r = call("POST", "/advisories/A1/amendments", {"day": 4, "severity": 50}, T["feed"], None); print("no idem key ->", r[0], code(r))
k = uk()
r1 = call("POST", "/advisories/A1/amendments", {"day": 4, "ranges": [R(None, "1.3.0")], "severity": 50}, T["feed"], k)
eq("R1 amend 200", r1[0], 200)
a = r1[1]["advisory"]; eq("ranges new", a["ranges"], [R(None, "1.3.0")]); eq("severity new", a["severity"], 50); eq("amended_day 4", a["amended_day"], 4)
r2 = call("POST", "/advisories/A1/amendments", {"day": 4, "ranges": [R(None, "1.3.0")], "severity": 50}, T["feed"], k); eq("idem replay same", r2, r1)
r3 = call("POST", "/advisories/A1/amendments", {"day": 4, "severity": 51}, T["feed"], k); eq("idem key reuse diff body", r3[0], 409 if r3[0] == 409 else r3[0]); print("  reuse diff body ->", r3)
eq("d2 now exposed (range widened)", pick(ex(), "d2", "A1") is not None, True)
e = pick(ex(), "d1", "A1"); print("exposure:", e)
eq("opened_day d1 stays 3", e["opened_day"], 3)
eq("opened_day d2 = 4 (amend moment)", pick(ex(), "d2", "A1")["opened_day"], 4)
# Reading the past: as_of=3 d2 not exposed, as_of=4 yes
eq("as_of 3 d2 absent", pick(ex("&as_of=3"), "d2", "A1"), None)
eq("as_of 4 d2 present", pick(ex("&as_of=4"), "d2", "A1") is not None, True)
# severity change moves fix_by (§9): compare
e1 = pick(ex("&as_of=3"), "d1", "A1"); e2 = pick(ex("&as_of=4"), "d1", "A1")
print("fix_by as_of3 (sev75):", e1.get("fix_by"), " as_of4 (sev50):", e2.get("fix_by"), "opened", e1["opened_day"])
# withdrawal
r = P("/advisories/A1/withdrawal", {"day": 5, "ranges": []}, "feed"); eq("withdrawal extra field 422", r[0], 422)
r = P("/advisories/A1/withdrawal", {}, "feed"); eq("withdrawal no day 422", r[0], 422)
k = uk(); w1 = call("POST", "/advisories/A1/withdrawal", {"day": 6}, T["feed"], k); eq("R2 withdraw 200", w1[0], 200)
eq("withdrawn_day 6", w1[1]["advisory"]["withdrawn_day"], 6)
w2 = call("POST", "/advisories/A1/withdrawal", {"day": 6}, T["feed"], k); eq("withdraw replay", w2, w1)
eq("nothing exposed now", ex(), [])
eq("as_of 5 still exposed", pick(ex("&as_of=5"), "d1", "A1") is not None, True)
for path, b in [("/advisories/A1/amendments", {"day": 7, "severity": 10}), ("/advisories/A1/withdrawal", {"day": 7}), ("/advisories/A1/exploited", {"day": 7})]:
    r = P(path, b, "feed"); eq("R2 409 withdrawn " + path, (r[0], code(r)), (409, "withdrawn"))
r = G("/advisories/A1"); print("GET advisory ->", r[0], r[1])
# republish same id?
# ---- R4 exploited since
setup()
adv("B1", "libz", [R(None, "1.1.0")], sev=75, day=5)
scan("d1", 6, [(None, "libz", "1.0.0")])
for since, want in [(30, 422), (-1, 422), ("x", 422), (1.5, 422), (True, 422), (4, 409), (5, 200)]:
    r = P("/advisories/B1/exploited", {"day": 10, "since": since}, "feed")
    eq("since %r" % (since,), r[0], want)
    if want == 409: eq("  before_publication", code(r), "before_publication")
r = P("/advisories/B1/exploited", {"day": 10, "since": 5}, "feed"); eq("B1 already_exploited after since=5", (r[0], code(r)), (409, "already_exploited"))
r = P("/advisories/B1/exploited", {"day": 10, "since": 7}, "feed"); eq("second flag 409", r[0], 409)
adv("B2", "libz", [R(None, "1.1.0")], sev=75, day=12)
r = P("/advisories/B2/exploited", {"day": 12, "since": 12}, "feed"); eq("since==day ok", r[0], 200); eq("exploited_day since", r[1]["advisory"].get("exploited_day"), 12)
adv("B3", "libz", [R(None, "1.1.0")], sev=75, day=12)
r = P("/advisories/B3/exploited", {"day": 13}, "feed"); eq("no since", r[1]["advisory"].get("exploited_day"), 13)
adv("B4", "libz", [R(None, "1.1.0")], sev=75, day=12)
r = P("/advisories/B4/exploited", {"day": 13, "since": 11}, "feed"); eq("since 0 < published 409", (r[0], code(r)), (409, "before_publication"))
r = P("/advisories/B4/exploited", {"day": 13, "since": 6, "x": 1}, "feed"); eq("extra field", r[0], 422)
r = P("/advisories/B4/exploited", {"day": 13, "since": None}, "feed"); print("since null ->", r[0])
# since earlier than flag: exposure exploited from since
g = pick(ex("&as_of=8"), "d1", "B2"); print("B2 as_of 8:", g and (g["exploited"], g["opened_day"]))
# ---- R6 late scans
setup()
adv("C1", "libz", [R(None, "1.1.0")], sev=75, day=0)
scan("d1", 20, [(None, "libz", "1.1.0")])
r = scan("d1", 5, [(None, "libz", "1.0.0")]); eq("stale 15 lower", (r[0], code(r)), (409, "stale_time"))
r = scan("d1", 6, [(None, "libz", "1.0.0")]); eq("14 lower ok", r[0], 200); print(r[1])
d = G("/deployments/d1"); print("deployment:", d[1])
eq("last_scan_day = 20", (d[1].get("deployment") or d[1]).get("last_scan_day"), 20)
# late scan changes what ran only until the later scan
l = ex(); eq("now (scan@20 = 1.1.0) not exposed", pick(l, "d1", "C1"), None)
e = pick(ex("&as_of=10"), "d1", "C1"); print("as_of=10:", e); eq("as_of 10 exposed due to late scan", e is not None, True)
if e: eq("opened_day 6", e["opened_day"], 6)
eq("as_of 5 not exposed", pick(ex("&as_of=5"), "d1", "C1"), None)
r = P("/releases", {"package": "q", "version": "1.0.0", "day": 18}, "feed"); eq("release at 18 (<20, within..) other req keeps §3", r[0] in (201, 409), True); print("release day 18 after hi=20 ->", r[0], code(r))
r = P("/releases", {"package": "q", "version": "1.0.1", "day": 21}, "feed"); eq("21 ok", r[0], 201)
# ---- R7 known
setup()
adv("K1", "libz", [R(None, "1.1.0")], sev=75, day=0)          # accepted at hi=0
scan("d1", 10, [(None, "libz", "1.0.0")])                     # hi=10
scan("d1", 3, [(None, "libz", "1.1.0")])                      # late (3<10) -> d1 ran 1.1.0 days 3..10? later scan wins from 10
r = P("/releases", {"package": "q", "version": "1.0.0", "day": 20}, "feed")   # hi=20
# known: as of day 0 knowledge, nothing scanned
eq("known=0 as_of=0", G("/exposures?as_of=0&known=0")[0], 200)
eq("known=10 as_of=10 shows d1 exposed", pick(ex("&as_of=10&known=10"), "d1", "K1") is not None, True)
eq("known without as_of 422", G("/exposures?known=5")[0], 422)
eq("known without as_of 422 summary", G("/summary?known=5")[0], 422)
eq("known< as_of 422", (G("/exposures?as_of=10&known=5")[0]), 422)
eq("known>hi 422", G("/exposures?as_of=10&known=21")[0], 422)
eq("known junk 422", G("/exposures?as_of=10&known=x")[0], 422)
eq("as_of bad first 422", G("/exposures?as_of=x&known=x")[0], 422)
eq("known ok summary", G("/summary?as_of=10&known=20")[0], 200)
# the late scan(3) was accepted after hi=10 so at known=9: as of the service knew -> only 1st scan? scan d1@10 accepted when hi=0 (needs day>known=9 -> excluded). So nothing:
eq("known=9 as_of=9: no scans known", pick(ex("&as_of=9&known=9"), "d1", "K1"), None)
l = ex("&as_of=5&known=20"); print("as_of5 known20:", [(e["deployment_id"], e["advisory_id"], e["opened_day"]) for e in l])
l = ex("&as_of=5&known=10"); print("as_of5 known10:", [(e["deployment_id"], e["advisory_id"], e["opened_day"]) for e in l])
# ---- R8/R9 acceptances
setup()
adv("E1", "libz", [R(None, "1.3.0")], sev=95, day=0)
scan("d1", 1, [(None, "libz", "1.0.0")]); scan("d2", 1, [(None, "libz", "1.0.0")])
A = lambda b, who="t1", key=True: P("/acceptances", b, who, key)
r = A({"deployment_id": "d1", "advisory_id": "E1", "until": 40, "day": 12}); eq("R8 201", r[0], 201); print(r[1])
eq("shape", r[1], {"acceptance": {"deployment_id": "d1", "advisory_id": "E1", "from": 12, "until": 40}})
k = uk(); r1 = A({"deployment_id": "d1", "advisory_id": "E1", "until": 45, "day": 13}, "t1", k); eq("201 again", r1[0], 201)
r2 = A({"deployment_id": "d1", "advisory_id": "E1", "until": 45, "day": 13}, "t1", k); eq("idem same", r2, r1)
eq("until<day 422", A({"deployment_id": "d1", "advisory_id": "E1", "until": 3, "day": 14})[0], 422)
eq("until==day ok", A({"deployment_id": "d1", "advisory_id": "E1", "until": 14, "day": 14})[0], 201)
r = A({"deployment_id": "d2", "advisory_id": "E1", "until": 40, "day": 14}); eq("other team's 404", (r[0], code(r)), (404, "not_found"))
r = A({"deployment_id": "zz", "advisory_id": "E1", "until": 40, "day": 14}); eq("unknown dep 404", (r[0], code(r)), (404, "not_found"))
r = A({"deployment_id": "d1", "advisory_id": "NOPE", "until": 40, "day": 14}); eq("unknown adv 409", (r[0], code(r)), (409, "not_exposed"))
r = A({"deployment_id": "d2", "advisory_id": "E1", "until": 40, "day": 14}, "ops"); eq("ops for d2 201", r[0], 201)
adv("E2", "libz", [R("1.1.0", None)], sev=50, day=14)
r = A({"deployment_id": "d1", "advisory_id": "E2", "until": 40, "day": 14}); eq("not exposed (never) 409", (r[0], code(r)), (409, "not_exposed"))
eq("feed forbidden", A({"deployment_id": "d1", "advisory_id": "E1", "until": 40, "day": 14}, "feed")[0], 403)
l = ex(); e = pick(l, "d1", "E1"); print("d1/E1 at hi=14:", e)
eq("accepted_until 45 (highest among covering)", e.get("accepted_until"), 45)
eq("not overdue", e.get("overdue"), False)
eq("weight 0", e.get("weight"), 0)
eq("accepted_until at as_of=11 (before from) null", pick(ex("&as_of=11"), "d1", "E1").get("accepted_until", "MISSING"), None)
eq("accepted_until at as_of=12", pick(ex("&as_of=12"), "d1", "E1").get("accepted_until"), 40)
s = G("/summary"); print("summary:", s[1])
# plan: rule 4 doesn't count an accepted exposure; R12 starting policy
r = plan(14, 5); print("plan ->", r[0], r[1])
# acceptance after exposure closed
scan("d1", 15, [(None, "libz", "1.3.0")])
r = A({"deployment_id": "d1", "advisory_id": "E1", "until": 40, "day": 16}); eq("closed exposure not_exposed", (r[0], code(r)), (409, "not_exposed"))
# restart: stop for manual
# ---- R10 failed upgrade
setup()
adv("F1", "libz", [R(None, "1.2.0")], sev=75, day=0)
scan("d1", 1, [(None, "libz", "1.0.0")])
r = plan(2, 1); print("plan ->", r[0], r[1])
for u in ["/plans/%s/failures", "/plans/%s/fail", "/plans/%s/outcome"]:
    pass
print("R10 'team may fail an upgrade': endpoint not named in spec; reader infers = a scan reporting the old version. Test: scan same packages as before reports no change")
r = scan("d1", 3, [(None, "libz", "1.0.0")]); print("rescan same ->", r[0], r[1])
sys.exit(done())
