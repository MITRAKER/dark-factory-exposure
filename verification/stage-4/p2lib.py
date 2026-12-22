"""Shared helpers for the reviewer's stage-2 black-box probes (tokens are generated per run; none stored)."""
import sys, json, http.client, urllib.parse, time, os, secrets
BASE = os.environ.get("EXPO_BASE", "http://127.0.0.1:8080")
U = urllib.parse.urlparse(BASE)
RND = os.environ.get("PROBE_RND") or secrets.token_hex(8)
def TK(n): return n.lower() + "-" + RND
FAILS = []; N = [0]
def call(method, path, body=None, tok=None, key=None, raw=None, headers=None, timeout=10):
    c = http.client.HTTPConnection(U.hostname, U.port, timeout=timeout)
    h = dict(headers or {})
    if tok is not None: h["Authorization"] = "Bearer " + tok
    if key is not None: h["Idempotency-Key"] = key
    data = None
    if raw is not None: data = raw; h["Content-Type"] = "application/json"
    elif body is not None: data = json.dumps(body); h["Content-Type"] = "application/json"
    t0 = time.time(); c.request(method, path, data, h)
    r = c.getresponse(); t = r.read(); c.close()
    try: j = json.loads(t) if t else None
    except Exception: j = t
    call.last_dt = time.time() - t0
    return r.status, j
def uk():
    N[0] += 1; return "k%d-%d" % (N[0], time.time_ns())
def chk(name, cond, info=""):
    if not cond: FAILS.append(name); print("FAIL", name, info)
    else: print("ok  ", name)
def eq(name, got, want): chk(name, got == want, "got %r want %r" % (got, want))
def code(r): return r[1].get("error", {}).get("code") if isinstance(r[1], dict) else None
T = dict(feed=TK("FEED"), scanner=TK("SCAN"), ops=TK("OPS"), t1=TK("T1"), t2=TK("T2"))
DEPS = [
 {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
 {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [1]},
 {"deployment_id": "d3", "team_id": "t1", "criticality": 5, "windows": [0, 1, 2, 3, 4, 5, 6]},
 {"deployment_id": "d4", "team_id": "t2", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
 {"deployment_id": "d5", "team_id": "t1", "criticality": 4, "windows": [0, 1, 2, 3, 4, 5, 6]},
 {"deployment_id": "d6", "team_id": "t1", "criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]}]
def reset(deps=None, teams=None):
    body = {"teams": teams or [{"team_id": "t1", "token": T["t1"]}, {"team_id": "t2", "token": T["t2"]}],
            "deployments": deps or DEPS, "feed_token": T["feed"], "scanner_token": T["scanner"], "ops_token": T["ops"]}
    r = call("POST", "/_test/reset", body); assert r[0] == 204, r
def P(path, body, who="ops", key=True):
    return call("POST", path, body, T.get(who, who), uk() if key is True else key)
def G(path, who="ops"): return call("GET", path, None, T.get(who, who))
def rel(p, v, day=0, eco=None):
    b = {"package": p, "version": v, "day": day}
    if eco is not None: b["ecosystem"] = eco
    return P("/releases", b, "feed")
def adv(i, p, ranges, sev=75, lik=100, day=0, eco=None):
    b = {"advisory_id": i, "package": p, "ranges": ranges, "severity": sev, "likelihood": lik, "day": day}
    if eco is not None: b["ecosystem"] = eco
    return P("/advisories", b, "feed")
def scan(d, day, pkgs):
    """pkgs: (eco_or_None, pkg, ver)"""
    out = []
    for e, p, v in pkgs:
        x = {"package": p, "version": v}
        if e is not None: x["ecosystem"] = e
        out.append(x)
    return P("/deployments/%s/scans" % d, {"day": day, "packages": out}, "scanner")
def yank(p, v, day=0, eco=None, key=True):
    b = {"package": p, "version": v, "day": day}
    if eco is not None: b["ecosystem"] = eco
    return P("/yanks", b, "feed", key)
def freeze(d, f, u, day, who="ops", key=True):
    return P("/freezes", {"deployment_id": d, "from": f, "until": u, "day": day}, who, key)
def plan(day, slots): return P("/plans", {"day": day, "slots": slots})
R = lambda i, f: {"introduced": i, "fixed": f}
def exposures(extra=""):
    out = []; after = None
    while True:
        q = "/exposures?limit=500" + extra + ("&after=" + after if after else "")
        r = G(q); assert r[0] == 200, r
        out += r[1]["exposures"]
        if not r[1]["has_more"]: return out
        after = out[-1]["deployment_id"] + "/" + out[-1]["advisory_id"]
def done():
    print("FAILS", FAILS); return 1 if FAILS else 0
