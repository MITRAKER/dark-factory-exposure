#!/usr/bin/env python3
"""Run a stage-1 service (from the committed stage-1/ folder) locally, play a scenario, export, import into the
stage-2 service under test (EXPO_BASE) and check continuation + idempotency replay. usage: probe_import.py <stage1 app.py path>"""
import sys, os, subprocess, tempfile, time, json, http.client
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p2lib as L
from p2lib import *
APP = sys.argv[1]
S1PORT = 18101
tmp = tempfile.mkdtemp()
env = dict(os.environ, PORT=str(S1PORT), DATA_DIR=tmp)
proc = subprocess.Popen([sys.executable, "-I", APP], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            c = http.client.HTTPConnection("127.0.0.1", S1PORT, timeout=1); c.request("GET", "/health"); c.getresponse().read(); break
        except Exception: time.sleep(0.2)
    def s1(method, path, body=None, tok=None, key=None):
        c = http.client.HTTPConnection("127.0.0.1", S1PORT, timeout=10)
        h = {"Content-Type": "application/json"}
        if tok: h["Authorization"] = "Bearer " + tok
        if key: h["Idempotency-Key"] = key
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse(); t = r.read(); c.close()
        return r.status, (json.loads(t) if t else None), t
    body = {"teams": [{"team_id": "t1", "token": T["t1"]}, {"team_id": "t2", "token": T["t2"]}], "deployments": DEPS,
            "feed_token": T["feed"], "scanner_token": T["scanner"], "ops_token": T["ops"]}
    assert s1("POST", "/_test/reset", body)[0] == 204
    log = []   # (method, path, body, tok, key, status, rawbytes)
    def S(method, path, b, who, key=None):
        key = key or ("imp-" + str(len(log)) + "-" + RND)
        st, j, raw = s1(method, path, b, T[who], key)
        log.append((method, path, b, who, key, st, raw)); return st, j
    for p, vs in [("libz", ["1.0.0", "1.1.0", "1.2.0", "2.0.0"]), ("libq", ["1.0.0", "1.5.0"])]:
        for v in vs: S("POST", "/releases", {"package": p, "version": v, "day": 0}, "feed")
    S("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}, "feed")       # 409 refusal recorded
    S("POST", "/advisories", {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 95, "likelihood": 100, "day": 1}, "feed")
    S("POST", "/advisories", {"advisory_id": "A2", "package": "libq", "ranges": [{"introduced": None, "fixed": "1.5.0"}], "severity": 50, "likelihood": 100, "day": 1}, "feed")
    for d, pk in [("d1", [("libz", "1.0.0"), ("libq", "1.0.0")]), ("d3", [("libz", "1.1.0")]), ("d4", [("libq", "1.0.0")])]:
        S("POST", "/deployments/%s/scans" % d, {"day": 2, "packages": [{"package": a, "version": b} for a, b in pk]}, "scanner")
    S("POST", "/advisories/A1/exploited", {"day": 3}, "feed")
    S("POST", "/deployments/d3/changes", {"day": 3, "criticality": 2}, "ops")
    S("POST", "/tokens", {"role": "feed", "token": "newfeed-" + RND, "day": 4}, "ops") if False else None
    st, j = S("POST", "/tokens", {"team_id": "t2", "token": "newt2-" + RND, "day": 4}, "ops")
    pl = S("POST", "/plans", {"day": 5, "slots": 1}, "ops")
    # carry the plan out
    ups = pl[1]["plan"]["upgrades"]
    print("stage-1 plan", ups)
    S("POST", "/deployments/d3/scans", {"day": 5, "packages": [{"package": "libz", "version": "1.2.0"}]}, "scanner")
    sm1 = s1("GET", "/summary", None, T["ops"])[1]; ex1 = s1("GET", "/exposures?limit=500", None, T["ops"])[1]
    dep1 = s1("GET", "/deployments/d1", None, T["ops"])[1]; adv1 = s1("GET", "/advisories/A1", None, T["ops"])[1]
    st, doc, _ = s1("GET", "/_test/export", None)
    eq("stage-1 export 200", st, 200)
    # stage 2
    r = call("POST", "/_test/reset", {"teams": [{"team_id": "tx", "token": "zz-" + RND}], "deployments": [{"deployment_id": "dx", "team_id": "tx", "criticality": 1, "windows": [0]}], "feed_token": "f-" + RND, "scanner_token": "s-" + RND, "ops_token": "o-" + RND}); assert r[0] == 204
    r = call("POST", "/_test/import", doc, timeout=12); eq("import stage-1 export 204", r[0], 204)
    G2 = lambda p, who="ops": call("GET", p, None, T[who] if who in T else who)
    eq("summary same", G2("/summary")[1], sm1)
    ex2 = G2("/exposures?limit=500")[1]
    strip = lambda e: {k: v for k, v in e.items() if k != "ecosystem"}
    eq("exposures same + plain ecosystem", ([strip(e) for e in ex2["exposures"]], {e.get("ecosystem") for e in ex2["exposures"]}, ex2["has_more"]), (ex1["exposures"], {"plain"}, ex1["has_more"]))
    d2 = G2("/deployments/d1")[1]["deployment"]
    eq("deployment same + plain", ([{k: v for k, v in p.items() if k != "ecosystem"} for p in d2["packages"]], {p.get("ecosystem") for p in d2["packages"]}, {k: v for k, v in d2.items() if k != "packages"}),
       (dep1["deployment"]["packages"], {"plain"}, {k: v for k, v in dep1["deployment"].items() if k != "packages"}))
    a2 = G2("/advisories/A1")[1]["advisory"]; eq("advisory same + plain", ({k: v for k, v in a2.items() if k != "ecosystem"}, a2.get("ecosystem")), (adv1["advisory"], "plain"))
    # replay every logged request
    badr = 0
    for (m, path, b, who, key, st, raw) in log:
        tok = {"t2": "newt2-" + RND}.get(who, T[who]); 
        r = call(m, path, b, T[who], key)
        # raw compare as JSON
        if r[0] != st or r[1] != (json.loads(raw) if raw else None):
            badr += 1; print("REPLAY MISMATCH", m, path, "stage1:", st, raw[:150], "now:", r)
    eq("all %d completed responses replay exactly" % len(log), badr, 0)
    r = call("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 5}, T["feed"], "diffbody-" + RND); eq("fresh key dup release 409 already_released", code(r), "already_released")
    k = log[0][4]; r = call("POST", log[0][1], dict(log[0][2], day=1), T["feed"], k); eq("same key diff body 409 reuse", code(r), "idempotency_key_reuse")
    # tokens: new t2 token works, old doesn't
    eq("new t2 token works", G2("/deployments/d2", "newt2-" + RND)[0], 200); eq("old t2 token 401", G2("/deployments/d2", T["t2"])[0], 401)
    # continuation
    r = plan(5, 3); eq("plan day 5 already_planned", code(r), "already_planned")
    r = rel("x", "1.0.0", 4); eq("stale (day 4 < 5)", code(r), "stale_time")
    r = plan(6, 10); eq("plan day 6 ok", r[0], 201)
    print("plan6", r[1])
    eq("plan 6 upgrades carry ecosystem plain", {u.get("ecosystem") for u in r[1]["plan"]["upgrades"]}, {"plain"} if r[1]["plan"]["upgrades"] else set())
    r = rel("libz", "3.0.0", 6, "wren"); eq("new wren release after import", r[0], 201)
    r = scan("d1", 6, [(None, "libz", "1.0.0"), ("wren", "libz", "3.0.0")]); eq("scan mixed after import", r[0], 200)
    # opened_day / fix_by preserved: A1 opened day 2 fix_by 9 for d1
    e = [x for x in G2("/exposures?deployment_id=d1")[1]["exposures"] if x["advisory_id"] == "A1"]
    eq("fix_by preserved (opened 2 + 7)", [(x["opened_day"], x["fix_by"], x["exploited"]) for x in e], [(2, 9, True)])
    # garbage import 422 changes nothing
    r = call("POST", "/_test/import", {"nonsense": 1}); eq("garbage import 422", r[0], 422)
    eq("state intact after bad import", G2("/exposures?deployment_id=d1")[0], 200)
finally:
    proc.terminate()
sys.exit(done())
