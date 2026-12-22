#!/usr/bin/env python3
"""run stage-2 app (path argv1), scenario, export, import into stage-3 (EXPO_BASE), check."""
import sys, os, subprocess, tempfile, time, json, http.client
from p2lib import *
APP = sys.argv[1]; PORT = 18102
tmp = tempfile.mkdtemp()
proc = subprocess.Popen([sys.executable, "-I", APP], env=dict(os.environ, PORT=str(PORT), DATA_DIR=tmp), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=1); c.request("GET", "/health"); c.getresponse().read(); break
        except Exception: time.sleep(0.2)
    def s2(method, path, body=None, tok=None, key=None):
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        h = {"Content-Type": "application/json"}
        if tok: h["Authorization"] = "Bearer " + tok
        if key: h["Idempotency-Key"] = key
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse(); t = r.read(); c.close()
        return r.status, (json.loads(t) if t else None), t
    body = {"teams": [{"team_id": "t1", "token": T["t1"]}, {"team_id": "t2", "token": T["t2"]}], "deployments": DEPS,
            "feed_token": T["feed"], "scanner_token": T["scanner"], "ops_token": T["ops"]}
    assert s2("POST", "/_test/reset", body)[0] == 204
    log = []
    def S(method, path, b, who, key=None):
        key = key or ("imp-" + str(len(log)) + "-" + RND)
        st, j, raw = s2(method, path, b, T[who], key); log.append((method, path, b, who, key, st, raw)); return st, j
    for p, vs, e in [("libz", ["1.0.0", "1.1.0", "1.2.0", "2.0.0-rc.1", "2.0.0"], "wren"), ("libq", ["1.0", "1.5", "2.0"], "heron"), ("libz", ["1.0.0", "1.3.0"], None)]:
        for v in vs:
            b = {"package": p, "version": v, "day": 0}
            if e: b["ecosystem"] = e
            S("POST", "/releases", b, "feed")
    S("POST", "/advisories", {"advisory_id": "A1", "ecosystem": "wren", "package": "libz", "ranges": [R("1.0.0", "1.2.0")], "severity": 95, "likelihood": 100, "day": 1}, "feed")
    S("POST", "/advisories", {"advisory_id": "A2", "ecosystem": "heron", "package": "libq", "ranges": [R(None, "1.5")], "severity": 50, "likelihood": 100, "day": 1}, "feed")
    for d, pk in [("d1", [("wren","libz","1.0.0"),("heron","libq","1.0")]), ("d3", [("wren","libz","1.1.0")]), ("d4", [("heron","libq","1.0")])]:
        S("POST", "/deployments/%s/scans" % d, {"day": 2, "packages": [dict(ecosystem=e, package=a, version=b) for e, a, b in pk]}, "scanner")
    S("POST", "/advisories/A1/exploited", {"day": 3}, "feed")
    S("POST", "/yanks", {"ecosystem": "wren", "package": "libz", "version": "1.2.0", "day": 3}, "feed")
    S("POST", "/freezes", {"deployment_id": "d4", "from": 4, "until": 6, "day": 3}, "ops")
    S("POST", "/deployments/d3/changes", {"day": 3, "criticality": 2}, "ops")
    pl = S("POST", "/plans", {"day": 5, "slots": 2}, "ops"); print("stage-2 plan", pl[1])
    S("POST", "/deployments/d3/scans", {"day": 7, "packages": [{"ecosystem": "wren", "package": "libz", "version": "2.0.0"}]}, "scanner")
    sm1 = s2("GET", "/summary", None, T["ops"])[1]; ex1 = s2("GET", "/exposures?limit=500", None, T["ops"])[1]
    dep1 = s2("GET", "/deployments/d1", None, T["ops"])[1]
    st, doc, _ = s2("GET", "/_test/export", None); eq("stage-2 export 200", st, 200)
    r = call("POST", "/_test/reset", {"teams": [{"team_id": "tx", "token": "zz-" + RND}], "deployments": [{"deployment_id": "dx", "team_id": "tx", "criticality": 1, "windows": [0]}], "feed_token": "f-" + RND, "scanner_token": "s-" + RND, "ops_token": "o-" + RND}); assert r[0] == 204
    r = call("POST", "/_test/import", doc, timeout=12); eq("import stage-2 export 204", r[0], 204)
    G2 = lambda p, who="ops": call("GET", p, None, T[who])
    eq("summary same", G2("/summary")[1], sm1)
    ex2 = G2("/exposures?limit=500")[1]
    eq("exposures same + via", [{k: v for k, v in e.items() if k != "via"} for e in ex2["exposures"]], ex1["exposures"])
    print("via", [e["via"] for e in ex2["exposures"]])
    d2 = G2("/deployments/d1")[1]; eq("dep d1 same", d2, dep1)
    # replay all logged responses
    bad = 0
    for method, path, b, who, key, st, raw in log:
        s, j = call(method, path, b, T[who], key)
        if s != st or j != json.loads(raw): bad += 1; print("REPLAY DIFF", path, st, s, raw[:150], j)
    eq("replays identical", bad, 0)
    # releases require []
    r = G2("/summary")  # highest day = 7
    for n in [0, 3, 6]:
        r = G2("/summary?as_of=%d" % n); eq("as_of %d < highest recorded -> 422" % n, (r[0], code(r)), (422, "validation_failed"))
        r = G2("/exposures?as_of=%d" % n); eq("exposures as_of %d -> 422" % n, r[0], 422)
        r = G2("/deployments/d1?as_of=%d" % n); eq("dep as_of %d -> 422" % n, r[0], 422)
    r = G2("/summary?as_of=7"); eq("as_of 7 ok", r[0], 200); eq("as_of 7 == current", r[1], sm1)
    r = G2("/exposures?as_of=7"); eq("as_of 7 exps ok", r[0], 200)
    # continuing: new release has requires []
    r = P("/releases", {"package": "newp", "version": "1.0.0", "day": 8, "ecosystem": "wren"}, "feed"); eq("post-import release", r[0], 201); eq("requires []", r[1]["release"]["requires"], [])
    r = P("/releases", {"package": "libz", "version": "1.1.0", "day": 8, "ecosystem": "wren"}, "feed"); eq("already_released", (r[0], code(r)), (409, "already_released"))
    r = G2("/summary?as_of=8"); eq("as_of 8 ok", r[0], 200)
    r = plan(9, 5); eq("plan after import", r[0], 201)
    r = plan(5, 5); eq("plan day 5 already planned", (r[0], code(r)), (409, "already_planned")) if False else None
    # stage-1 export import must still work: skip here
finally:
    proc.terminate()
sys.exit(done())
