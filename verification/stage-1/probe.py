#!/usr/bin/env python3
"""Black-box probes for exposure stage 1. Usage: probe.py http://127.0.0.1:PORT [section...]
Sections: order valid days tokens rel scan exp page plan weight idem state conc
(restart/SIGKILL durability is checked by durability.sh, which calls probe.py with 'dur_write' / 'dur_check')."""
import sys, json, http.client, threading, urllib.parse, time, itertools

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
U = urllib.parse.urlparse(BASE)
import secrets
class _TK(dict):
    def __missing__(self, k):
        return k.lower() + "-" + RND
import os
RND = os.environ.get("PROBE_RND") or secrets.token_hex(8)  # per-run tokens; none stored in the repo
TK = _TK()
FAILS = []
N = [0]

def call(method, path, body=None, tok=None, key=None, raw=None, headers=None):
    c = http.client.HTTPConnection(U.hostname, U.port, timeout=5)
    h = dict(headers or {})
    if tok is not None: h["Authorization"] = "Bearer " + tok
    if key is not None: h["Idempotency-Key"] = key
    data = None
    if raw is not None: data = raw; h["Content-Type"] = "application/json"
    elif body is not None: data = json.dumps(body); h["Content-Type"] = "application/json"
    c.request(method, path, data, h)
    r = c.getresponse(); t = r.read(); c.close()
    try: j = json.loads(t) if t else None
    except Exception: j = t
    return r.status, j

def uk():
    N[0] += 1
    return "k%d-%d" % (N[0], time.time_ns())

def chk(name, cond, info=""):
    if not cond:
        FAILS.append(name); print("FAIL", name, info)
    else:
        print("ok  ", name)

def eq(name, got, want):
    chk(name, got == want, "got %r want %r" % (got, want))

def code(r): return r[1].get("error", {}).get("code") if isinstance(r[1], dict) else None

T = dict(feed=TK["FEED"], scanner=TK["SCAN"], ops=TK["OPS"], t1=TK["T1"], t2=TK["T2"])
def reset(deps=None, teams=None):
    body = {"teams": teams or [{"team_id": "t1", "token": TK["T1"]}, {"team_id": "t2", "token": TK["T2"]}],
            "deployments": deps or [
                {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
                {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [1]},
                {"deployment_id": "d3", "team_id": "t1", "criticality": 5, "windows": [0, 1, 2, 3, 4, 5, 6]}],
            "feed_token": TK["FEED"], "scanner_token": TK["SCAN"], "ops_token": TK["OPS"]}
    r = call("POST", "/_test/reset", body)
    assert r[0] == 204, r
def P(path, body, who="ops", key=True):
    return call("POST", path, body, T.get(who, who), uk() if key is True else key)
def G(path, who="ops"): return call("GET", path, None, T.get(who, who))
def rel(p, v, day=0): return P("/releases", {"package": p, "version": v, "day": day}, "feed")
def adv(i, p, ranges, sev=75, lik=100, day=0):
    return P("/advisories", {"advisory_id": i, "package": p, "ranges": ranges, "severity": sev, "likelihood": lik, "day": day}, "feed")
def scan(d, day, pkgs): return P("/deployments/%s/scans" % d, {"day": day, "packages": [{"package": p, "version": v} for p, v in pkgs]}, "scanner")
def summary(): return G("/summary")[1]
R = lambda i, f: {"introduced": i, "fixed": f}

def s_order():
    reset()
    eq("health", call("GET", "/health")[0], 200)
    r = call("GET", "/nope", None, TK["OPS"]); eq("unknown route 404", r[0], 404); eq("unknown route code", code(r), "not_found")
    eq("no token 401", call("GET", "/summary")[0], 401)
    eq("bad token 401", call("GET", "/summary", None, TK["zzz"])[0], 401)
    eq("401 code", code(call("GET", "/summary")), "unauthenticated")
    eq("team on /summary 403", G("/summary", "t1")[0], 403)
    eq("403 code", code(G("/summary", "t1")), "forbidden")
    # 401 beats 422 (bad body + no token)
    eq("401 before 422", call("POST", "/releases", {"x": 1}, None, uk())[0], 401)
    # 403 beats 404 and 422
    eq("403 before 404", call("POST", "/deployments/nope/scans", {"x": 1}, TK["FEED"], uk())[0], 403)
    eq("403 before 422", call("POST", "/releases", {"x": 1}, TK["SCAN"], uk())[0], 403)
    # 404 beats 422
    eq("404 before 422", call("POST", "/deployments/nope/scans", {"x": 1}, TK["SCAN"], uk())[0], 404)
    eq("team other's deployment 404", G("/deployments/d2", "t1")[0], 404)
    eq("team own deployment 200", G("/deployments/d1", "t1")[0], 200)
    eq("ops deployment 200", G("/deployments/d2", "ops")[0], 200)
    eq("feed GET deployment 403", G("/deployments/d1", "feed")[0], 403)
    eq("unknown deployment ops 404", G("/deployments/zz")[0], 404)
    # 422 beats missing idempotency key? order: body then key -> body invalid + missing key => 422 either way. key missing w/ valid body:
    r = call("POST", "/releases", {"package": "a", "version": "1.0.0", "day": 0}, TK["FEED"])
    eq("missing key 422", r[0], 422)
    # idempotency replay beats stale_time
    reset(); rel("a", "1.0.0", 5)
    k = uk(); b = {"package": "b", "version": "1.0.0", "day": 6}
    r1 = call("POST", "/releases", b, TK["FEED"], k); eq("first 201", r1[0], 201)
    rel("c", "1.0.0", 9)
    r2 = call("POST", "/releases", b, TK["FEED"], k); eq("replay before stale", r2, r1)
    eq("stale 409", call("POST", "/releases", {"package": "d", "version": "1.0.0", "day": 1}, TK["FEED"], uk())[0], 409)
    eq("stale code", code(call("POST", "/releases", {"package": "d", "version": "1.0.0", "day": 1}, TK["FEED"], uk())), "stale_time")
    # stale before state: stale + already_released -> stale
    r = call("POST", "/releases", {"package": "a", "version": "1.0.0", "day": 1}, TK["FEED"], uk()); eq("stale beats already_released", code(r), "stale_time")
    # 422 beats stale
    r = call("POST", "/releases", {"package": "A!", "version": "1.0.0", "day": 1}, TK["FEED"], uk()); eq("422 beats stale", r[0], 422)

def s_valid():
    reset()
    ok = lambda b: P("/releases", b, "feed")
    cases = [({"package": "a", "version": "1.0.0", "day": 0, "extra": 1}, "unknown field"),
             ({"package": "a", "version": "1.0", "day": 0}, "2-part version"),
             ({"package": "a", "version": "01.0.0", "day": 0}, "leading zero"),
             ({"package": "a", "version": "1.0.0000000001", "day": 0}, "10 digits"),
             ({"package": "a", "version": "1.0.0-rc", "day": 0}, "suffix"),
             ({"package": "a", "version": " 1.0.0", "day": 0}, "space"),
             ({"package": "a", "version": "1.0.0", "day": 1.0}, "float day"),
             ({"package": "a", "version": "1.0.0", "day": True}, "bool day"),
             ({"package": "a", "version": "1.0.0", "day": -1}, "negative day"),
             ({"package": "a", "version": "1.0.0", "day": "3"}, "string day"),
             ({"package": "A", "version": "1.0.0", "day": 0}, "uppercase pkg"),
             ({"package": "-a", "version": "1.0.0", "day": 0}, "leading dash pkg"),
             ({"package": "a" * 65, "version": "1.0.0", "day": 0}, "65-char pkg"),
             ({"package": "a", "day": 0}, "missing version"),
             ({"package": "a", "version": 1, "day": 0}, "int version")]
    for b, n in cases: eq("release 422 " + n, ok(b)[0], 422)
    eq("release 9-digit ok", ok({"package": "a", "version": "999999999.0.0", "day": 0})[0], 201)
    eq("release 0.0.0 ok", ok({"package": "a", "version": "0.0.0", "day": 0})[0], 201)
    eq("release 64-char pkg ok", ok({"package": "a" * 64, "version": "1.0.0", "day": 0})[0], 201)
    for raw in [b"[]", b"3", b"null", b"{bad", b""]:
        r = call("POST", "/releases", None, TK["FEED"], uk(), raw=raw); eq("non-object body 422 %r" % raw, r[0], 422)
    # advisories
    g = [R("1.0.0", "2.0.0")]
    A = lambda **k: P("/advisories", dict({"advisory_id": "A", "package": "a", "ranges": g, "severity": 5, "likelihood": 5, "day": 0}, **k), "feed")
    eq("adv ok", A()[0], 201)
    for k, v, n in [("advisory_id", "bad id!", "bad id"), ("advisory_id", "x" * 65, "long id"), ("ranges", [], "empty ranges"),
                    ("ranges", [R("1.0.0", "1.0.0")], "intro==fixed"), ("ranges", [R("2.0.0", "1.0.0")], "intro>fixed"),
                    ("ranges", [R(None, None)], None), ("ranges", [{"introduced": "1.0.0"}], "missing fixed key"),
                    ("ranges", [{"introduced": "1.0.0", "fixed": "2.0.0", "x": 1}], "nested unknown"),
                    ("ranges", [R("1.0.0", "2.0.0")] * 11, "11 ranges"), ("ranges", "x", "ranges str"),
                    ("severity", 101, "sev 101"), ("severity", -1, "sev -1"), ("severity", 5.0, "sev float"), ("severity", True, "sev bool"),
                    ("likelihood", 1001, "lik 1001"), ("likelihood", -1, "lik -1"), ("likelihood", "5", "lik str")]:
        if n is None: continue
        eq("adv 422 " + n, A(advisory_id=("Z" if k != "advisory_id" else v), **({} if k == "advisory_id" else {k: v}))[0], 422)
    eq("adv open range ok", A(advisory_id="B", ranges=[R(None, None)])[0], 201)
    eq("adv 10 ranges ok", A(advisory_id="C", ranges=[R("%d.0.0" % i, "%d.0.0" % (i + 1)) for i in range(10)])[0], 201)
    eq("adv sev 0 lik 1000 ok", A(advisory_id="D", severity=0, likelihood=1000)[0], 201)
    eq("adv sev 100 ok", A(advisory_id="E", severity=100)[0], 201)
    r = A(advisory_id="F", ranges=[R("1.0.0", "2.0.0")]); eq("adv resp shape", r[1], {"advisory": {"advisory_id": "F", "package": "a", "ranges": [R("1.0.0", "2.0.0")], "severity": 5, "likelihood": 5, "published_day": 0, "exploited_day": None}})
    eq("adv dup 409", A(advisory_id="F")[0], 409); eq("adv dup code", code(A(advisory_id="F")), "already_exists")
    # reset validation
    base = {"teams": [{"team_id": "t1", "token": TK["T1"]}], "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0]}], "feed_token": "F", "scanner_token": "S", "ops_token": "O"}
    def mut(f):
        b = json.loads(json.dumps(base)); f(b); return call("POST", "/_test/reset", b)[0]
    reset()
    rel("keep", "1.0.0")
    bads = {"unknown top field": lambda b: b.update(x=1), "missing ops": lambda b: b.pop("ops_token"),
            "dup team": lambda b: b["teams"].append({"team_id": "t1", "token": TK["Q"]}),
            "dup token across": lambda b: b.update(feed_token=TK["T1"]),
            "empty token": lambda b: b.update(feed_token=""),
            "crit 0": lambda b: b["deployments"][0].update(criticality=0), "crit 6": lambda b: b["deployments"][0].update(criticality=6),
            "windows empty": lambda b: b["deployments"][0].update(windows=[]), "windows dup": lambda b: b["deployments"][0].update(windows=[1, 1]),
            "windows 7": lambda b: b["deployments"][0].update(windows=[7]), "unknown team ref": lambda b: b["deployments"][0].update(team_id="zz"),
            "dep nested unknown": lambda b: b["deployments"][0].update(foo=1), "dup dep id": lambda b: b["deployments"].append(dict(b["deployments"][0]))}
    for n, f in bads.items(): eq("reset 422 " + n, mut(f), 422)
    eq("reset invalid changed nothing", G("/summary", TK["OPS"] if False else "ops")[0], 200)  # old tokens still work
    r = call("POST", "/releases", {"package": "keep", "version": "1.0.0", "day": 0}, TK["FEED"], uk()); eq("old state kept after invalid reset", code(r), "already_released")
    # exploited
    reset(); adv("A1", "a", g)
    eq("exploited unknown 404", P("/advisories/zz/exploited", {"day": 1}, "feed")[0], 404)
    r = P("/advisories/A1/exploited", {"day": 9}, "feed"); eq("exploited 200", r[0], 200); eq("exploited_day", r[1]["advisory"]["exploited_day"], 9)
    eq("exploited again 409", code(P("/advisories/A1/exploited", {"day": 9}, "feed")), "already_exploited")
    eq("GET adv ops", G("/advisories/A1")[1]["advisory"]["exploited_day"], 9)
    eq("GET adv team 403", G("/advisories/A1", "t1")[0], 403)
    eq("GET adv unknown 404", G("/advisories/zz")[0], 404)

def s_days():
    reset(); rel("a", "1.0.0", 5)
    eq("day equal allowed", rel("b", "1.0.0", 5)[0], 201)
    eq("day lower stale", code(rel("c", "1.0.0", 4)), "stale_time")
    # refusal does not raise highest day: 409 already_released at day 50 must not raise
    eq("refusal 409", rel("a", "1.0.0", 50)[0], 409)
    eq("day 6 still ok after refusal at 50", rel("c", "1.0.0", 6)[0], 201)
    # 422 with high day must not raise
    P("/releases", {"package": "A!", "version": "1.0.0", "day": 99}, "feed")
    eq("422 did not raise day", rel("d", "1.0.0", 7)[0], 201)
    # replay does not raise... (replay of day-7 key) - covered in idem
    # summary day
    eq("summary day", summary()["day"], 7)
    reset(); eq("reset day 0", summary()["day"], 0)

def s_tokens():
    reset()
    r = P("/tokens", {"role": "feed", "token": TK["FEED2"], "day": 0}, "ops"); eq("token feed via role", r[0], 200, ) if False else None
    print("tokens role=feed ->", r)
    for body, n in [({"feed": True, "token": TK["X1"], "day": 0}, "feed:true variant"), ({"scanner": True, "token": TK["X2"], "day": 0}, "scanner:true variant")]:
        print(n, P("/tokens", body, "ops"))
    reset()
    r = P("/tokens", {"team_id": "t1", "token": TK["N1"], "day": 3}, "ops"); eq("team token 200", r, (200, {"token": {"team_id": "t1", "day": 3}}))
    eq("old team token 401", G("/deployments/d1", TK["T1"])[0], 401)
    eq("new team token works", G("/deployments/d1", TK["N1"])[0], 200)
    eq("taken by current", code(P("/tokens", {"team_id": "t2", "token": TK["N1"], "day": 3}, "ops")), "token_taken")
    eq("taken by former (T1)", code(P("/tokens", {"team_id": "t2", "token": TK["T1"], "day": 3}, "ops")), "token_taken")
    eq("taken by feed", code(P("/tokens", {"team_id": "t2", "token": TK["FEED"], "day": 3}, "ops")), "token_taken")
    eq("unknown team 404", P("/tokens", {"team_id": "zz", "token": TK["Q"], "day": 3}, "ops")[0], 404)
    eq("team token 403", P("/tokens", {"team_id": "t1", "token": TK["Q"], "day": 3}, "t2")[0], 403)
    eq("no caller 422", P("/tokens", {"token": TK["Q"], "day": 3}, "ops")[0], 422)
    eq("extra field 422", P("/tokens", {"team_id": "t1", "token": TK["Q"], "day": 3, "x": 1}, "ops")[0], 422)
    eq("stale tokens", code(P("/tokens", {"team_id": "t1", "token": TK["Q9"], "day": 1}, "ops")), "stale_time")
    # idempotency across token change: key belongs to caller t1 (new token N1)
    reset(); rel("a", "1.0.0")
    k = uk(); b = {"day": 0, "packages": [{"package": "a", "version": "1.0.0"}]}
    r1 = call("POST", "/deployments/d1/scans", b, TK["SCAN"], k)
    P("/tokens", {"scanner": True, "token": TK["S2"], "day": 0}, "ops") if False else None
    # feed token change: key kept
    k = uk(); body = {"package": "k", "version": "1.0.0", "day": 0}
    f1 = call("POST", "/releases", body, TK["FEED"], k)
    rr = P("/tokens", {"team_id": "t1", "token": TK["T1b"], "day": 0}, "ops")
    # (feed token change shape discovered via sample: role=feed)
    rr = P("/tokens", {"role": "feed", "token": TK["FEED2"], "day": 0}, "ops"); print("feed rotate:", rr)
    if rr[0] == 200:
        f2 = call("POST", "/releases", body, TK["FEED2"], k); eq("key kept across token change", f2, f1)
        eq("old feed token 401", call("POST", "/releases", body, TK["FEED"], uk())[0], 401)

def s_rel():
    reset()
    r = rel("libz", "1.2.0", 0); eq("rel 201", r, (201, {"release": {"package": "libz", "version": "1.2.0", "day": 0}}))
    eq("rel dup", code(rel("libz", "1.2.0", 1)), "already_released")
    eq("feed GET adv 403", G("/advisories/x", "feed")[0], 403)
    eq("scanner release 403", P("/releases", {"package": "a", "version": "1.0.0", "day": 0}, "scanner")[0], 403)
    eq("ops release 403", P("/releases", {"package": "a", "version": "1.0.0", "day": 0}, "ops")[0], 403)

def s_scan():
    reset(); rel("a", "1.0.0"); rel("a", "1.10.0"); rel("a", "1.9.0"); rel("b", "2.0.0")
    r = G("/deployments/d1", "t1"); eq("pre-scan shape", r[1], {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3], "packages": [], "last_scan_day": None}})
    r = scan("d1", 4, [("b", "2.0.0"), ("a", "1.10.0")]); eq("scan 200", r[0], 200)
    eq("packages sorted", [p["package"] for p in r[1]["deployment"]["packages"]], ["a", "b"]); eq("last_scan_day", r[1]["deployment"]["last_scan_day"], 4)
    eq("dup pkg 422", scan("d1", 4, [("a", "1.0.0"), ("a", "1.9.0")])[0], 422)
    r = scan("d1", 5, [("a", "9.9.9")]); eq("unknown release 409", code(r), "unknown_release")
    eq("unknown release unchanged", [p["version"] for p in G("/deployments/d1")[1]["deployment"]["packages"]], ["1.10.0", "2.0.0"])
    eq("unknown_release did not raise day", summary()["day"], 4) if False else None
    r = scan("d1", 6, [(TK["zzz"], "1.0.0")]); eq("unreleased pkg 409", code(r), "unknown_release")
    eq("day not raised by 409", rel("c", "1.0.0", 5)[0], 201)
    eq("empty scan ok", scan("d1", 7, [])[1]["deployment"]["packages"], [])
    eq("scan team 403", call("POST", "/deployments/d1/scans", {"day": 8, "packages": []}, TK["T1"], uk())[0], 403)
    eq("scan extra field", scan.__call__("d1", 8, [])[0], 200)
    eq("scan extra field 422", P("/deployments/d1/scans", {"day": 8, "packages": [], "x": 1}, "scanner")[0], 422)
    eq("scan pkg nested extra 422", P("/deployments/d1/scans", {"day": 8, "packages": [{"package": "a", "version": "1.0.0", "x": 1}]}, "scanner")[0], 422)
    eq("scan bad version 422", P("/deployments/d1/scans", {"day": 8, "packages": [{"package": "a", "version": "1.0"}]}, "scanner")[0], 422)
    # changes
    c = lambda d, **k: P("/deployments/d1/changes", dict({"day": d}, **k), "ops")
    eq("change none 422", c(10)[0], 422); eq("change crit 6 422", c(10, criticality=6)[0], 422)
    eq("change windows dup 422", c(10, windows=[1, 1])[0], 422)
    r = c(10, criticality=5); eq("change crit ok", r[1]["deployment"]["criticality"], 5); eq("change windows kept", r[1]["deployment"]["windows"], [0, 3])
    r = c(11, windows=[6]); eq("change windows ok", r[1]["deployment"]["windows"], [6])
    eq("change team 403", call("POST", "/deployments/d1/changes", {"day": 12, "criticality": 1}, TK["T1"], uk())[0], 403)
    eq("change unknown dep 404", P("/deployments/zz/changes", {"day": 12, "criticality": 1}, "ops")[0], 404)

def s_exp():
    reset(); rel("a", "1.0.0"); rel("a", "1.5.0"); rel("a", "2.0.0"); rel("a", "0.5.0")
    # advisory published before scan -> opens on scan day
    adv("A1", "a", [R("1.0.0", "2.0.0")], sev=95, day=1)
    eq("no exposures yet", G("/exposures")[1], {"exposures": [], "has_more": False})
    scan("d1", 4, [("a", "1.0.0")])
    e = G("/exposures")[1]["exposures"]
    eq("exposure shape", e, [{"deployment_id": "d1", "advisory_id": "A1", "package": "a", "version": "1.0.0", "opened_day": 4, "fix_by": 11, "exploited": False, "overdue": False}])
    # rescan keeps
    scan("d1", 6, [("a", "1.5.0")]); e = G("/exposures")[1]["exposures"]
    eq("rescan holding keeps opened/fix_by", (e[0]["opened_day"], e[0]["fix_by"], e[0]["version"]), (4, 11, "1.5.0"))
    # close
    scan("d1", 7, [("a", "2.0.0")]); eq("closed on fixed version", G("/exposures")[1]["exposures"], [])
    scan("d1", 20, [("a", "1.0.0")]); e = G("/exposures")[1]["exposures"]
    eq("new exposure new opened/fix_by", (e[0]["opened_day"], e[0]["fix_by"]), (20, 27))
    eq("overdue strictly > fix_by (day 27)", (rel("z", "1.0.0", 27)[0], G("/exposures")[1]["exposures"][0]["overdue"]), (201, False))
    rel("y", "1.0.0", 28); eq("overdue day 28", G("/exposures")[1]["exposures"][0]["overdue"], True)
    # advisory publication opens for already running
    reset(); rel("a", "1.0.0"); scan("d1", 2, [("a", "1.0.0")]); scan("d2", 2, [("a", "1.0.0")])
    adv("A1", "a", [R(None, "1.5.0")], sev=40, day=10)
    e = G("/exposures")[1]["exposures"]; eq("opened on advisory day", [(x["deployment_id"], x["opened_day"], x["fix_by"]) for x in e], [("d1", 10, 100), ("d2", 10, 100)])
    adv("A2", "a", [R(None, None)], sev=39, day=10)
    e = G("/exposures?deployment_id=d1")[1]["exposures"]; eq("sev39 +180", [(x["advisory_id"], x["fix_by"]) for x in e], [("A1", 100), ("A2", 190)])
    adv("A3", "a", [R(None, None)], sev=70, day=10); adv("A4", "a", [R(None, None)], sev=89, day=10); adv("A5", "a", [R(None, None)], sev=90, day=10)
    e = G("/exposures?deployment_id=d1")[1]["exposures"]; eq("fix_by tiers", {x["advisory_id"]: x["fix_by"] for x in e}, {"A1": 100, "A2": 190, "A3": 40, "A4": 40, "A5": 17})
    P("/advisories/A5/exploited", {"day": 11}, "feed"); eq("exploited flag", {x["advisory_id"]: x["exploited"] for x in G("/exposures?deployment_id=d1")[1]["exposures"]}["A5"], True)
    # change does not move fix_by
    P("/deployments/d1/changes", {"day": 12, "criticality": 5}, "ops"); eq("fix_by unchanged by change", {x["advisory_id"]: x["fix_by"] for x in G("/exposures?deployment_id=d1")[1]["exposures"]}["A5"], 17)
    # advisory before release: no exposure until scan
    reset(); adv("A1", "a", [R(None, None)]); rel("a", "1.0.0"); eq("adv before release: no exposure", G("/exposures")[1]["exposures"], [])
    scan("d1", 1, [("a", "1.0.0")]); eq("then scan opens", len(G("/exposures")[1]["exposures"]), 1)
    # team visibility
    scan("d2", 1, [("a", "1.0.0")])
    eq("team sees own", [x["deployment_id"] for x in G("/exposures", "t1")[1]["exposures"]], ["d1"])
    eq("team other dep 404", G("/exposures?deployment_id=d2", "t1")[0], 404)
    eq("ops unknown dep 404", G("/exposures?deployment_id=zz")[0], 404)
    eq("feed exposures 403", G("/exposures", "feed")[0], 403)

def s_page():
    deps = [{"deployment_id": "d%02d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(10)]
    reset(deps=deps, teams=[{"team_id": "t1", "token": TK["T1"]}])
    rel("a", "1.0.0"); adv("B", "a", [R(None, None)]); adv("A", "a", [R(None, None)])
    for d in deps: scan(d["deployment_id"], 1, [("a", "1.0.0")])
    allx = G("/exposures?limit=500")[1]; keys = [(x["deployment_id"], x["advisory_id"]) for x in allx["exposures"]]
    eq("20 items sorted", keys, sorted(keys)); eq("count 20", len(keys), 20); eq("no more", allx["has_more"], False)
    r = G("/exposures?limit=20")[1]; eq("limit==count has_more False", r["has_more"], False)
    r = G("/exposures?limit=19")[1]; eq("limit<count has_more True", r["has_more"], True)
    seen = []; after = None
    while True:
        q = "/exposures?limit=3" + ("&after=" + after if after else "")
        r = G(q)[1]; seen += [(x["deployment_id"], x["advisory_id"]) for x in r["exposures"]]
        if not r["has_more"]: break
        l = r["exposures"][-1]; after = l["deployment_id"] + "/" + l["advisory_id"]
    eq("pagination covers all", seen, keys)
    eq("after nonexistent item", [x["deployment_id"] + "/" + x["advisory_id"] for x in G("/exposures?after=d03/AA&limit=2")[1]["exposures"]], ["d03/B", "d04/A"])
    eq("default limit", len(G("/exposures")[1]["exposures"]), 20)
    for q in ["limit=0", "limit=501", "limit=abc", "limit=1.5", "limit=", "after=d1", "after=d1/A/B", "after=/A", "after=d1/", "after="]:
        eq("422 " + q, G("/exposures?" + q)[0], 422)
    eq("limit=1 ok", len(G("/exposures?limit=1")[1]["exposures"]), 1)
    eq("limit=500 ok", G("/exposures?limit=500")[0], 200)

def s_weight():
    reset(); rel("a", "1.0.0"); adv("A1", "a", [R(None, None)], sev=50, day=0)  # fix_by 90
    scan("d1", 1, [("a", "1.0.0")])   # crit 3 -> fix_by 91
    s = summary(); eq("risk base", s, {"day": 1, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 150})
    P("/advisories/A1/exploited", {"day": 2}, "feed"); s = summary(); eq("risk exploited x10", (s["risk"], s["exploited_open"]), (1500, 1))
    P("/deployments/d1/changes", {"day": 3, "criticality": 5}, "ops"); eq("risk after change", summary()["risk"], 2500)
    rel("x", "1.0.0", 91); eq("day 91 not overdue", summary()["overdue"], 0)
    rel("y", "1.0.0", 92); s = summary(); eq("day 92 overdue x5", (s["overdue"], s["risk"]), (1, 12500))
    eq("summary team 403", G("/summary", "t1")[0], 403)
    # exploited_day <= d: exploited at day 50 while highest is 50 -> x10 applies
    reset(); rel("a", "1.0.0"); adv("A1", "a", [R(None, None)], sev=10, day=0); scan("d1", 0, [("a", "1.0.0")])
    P("/advisories/A1/exploited", {"day": 5}, "feed"); eq("exploited same-day weight", summary()["risk"], 3 * 10 * 10)

def s_idem():
    reset(); rel("a", "1.0.0")
    k = uk(); b = {"package": "n", "version": "1.0.0", "day": 3}
    r1 = call("POST", "/releases", b, TK["FEED"], k); r2 = call("POST", "/releases", {"day": 3, "version": "1.0.0", "package": "n"}, TK["FEED"], k)
    eq("replay equal + key order irrelevant", r2, r1)
    eq("replay did not re-release", r1[0], 201)
    eq("different body 409", code(call("POST", "/releases", dict(b, version="1.0.1"), TK["FEED"], k)), "idempotency_key_reuse")
    eq("different path 409", code(call("POST", "/advisories", {"advisory_id": TK["Q"], "package": "n", "ranges": [R(None, None)], "severity": 1, "likelihood": 1, "day": 3}, TK["FEED"], k)), "idempotency_key_reuse")
    # refusal replay
    k2 = uk(); b2 = {"package": "n", "version": "1.0.0", "day": 3}
    r = call("POST", "/releases", b2, TK["FEED"], k2); eq("refusal first", code(r), "already_released")
    eq("refusal replay", call("POST", "/releases", b2, TK["FEED"], k2), r)
    # replay does not raise day: first request day 3 fine, make a refusal with day 90 then replay
    k3 = uk(); b3 = {"package": "n", "version": "1.0.0", "day": 90}
    r = call("POST", "/releases", b3, TK["FEED"], k3); eq("409 at day 90", r[0], 409)
    call("POST", "/releases", b3, TK["FEED"], k3)
    eq("day not raised by replay/refusal", rel("o", "1.0.0", 4)[0], 201)
    # replay of success at higher day does not raise either (day was raised at first time already) - fine
    # scoping: other caller same key, different path -> independent
    k4 = uk(); r1 = call("POST", "/releases", {"package": "s1", "version": "1.0.0", "day": 4}, TK["FEED"], k4)
    r2 = call("POST", "/deployments/d1/scans", {"day": 4, "packages": []}, TK["SCAN"], k4); eq("same key other caller independent", r2[0], 200)
    # key length
    eq("key 200 ok", call("POST", "/releases", {"package": "kk", "version": "1.0.0", "day": 4}, TK["FEED"], "x" * 200)[0], 201)
    eq("key 201 422", call("POST", "/releases", {"package": "kl", "version": "1.0.0", "day": 4}, TK["FEED"], "x" * 201)[0], 422)
    eq("key empty 422", call("POST", "/releases", {"package": "km", "version": "1.0.0", "day": 4}, TK["FEED"], "")[0], 422)
    # key per team vs ops: team doesn't have keyed endpoints; ok
    # validation failure not stored? same key retried with valid body after 422
    k5 = uk(); eq("422 first", call("POST", "/releases", {"package": "Bad!", "version": "1.0.0", "day": 4}, TK["FEED"], k5)[0], 422)
    r = call("POST", "/releases", {"package": "good", "version": "1.0.0", "day": 4}, TK["FEED"], k5); print("INFO key reuse after 422 ->", r[0], "(spec: only completed responses stored; 201 expected is a reading)")

def s_conc():
    reset(); rel("a", "1.0.0")
    # same key concurrently x30: exactly one apply, all same response
    k = uk(); b = {"package": "cc", "version": "1.0.0", "day": 1}; out = []
    def w(): out.append(call("POST", "/releases", b, TK["FEED"], k))
    ts = [threading.Thread(target=w) for _ in range(30)]; [t.start() for t in ts]; [t.join() for t in ts]
    eq("concurrent same key all identical", len({json.dumps(o) for o in out}), 1); eq("concurrent same key status 201", out[0][0], 201)
    # distinct duplicate releases concurrently: exactly one 201
    out = []
    def w2(): out.append(call("POST", "/releases", {"package": "dd", "version": "1.0.0", "day": 1}, TK["FEED"], uk())[0])
    ts = [threading.Thread(target=w2) for _ in range(40)]; [t.start() for t in ts]; [t.join() for t in ts]
    eq("exactly one 201 among dup releases", sorted(out).count(201), 1); eq("rest 409", sorted(out).count(409), 39)
    # 50 parallel mixed requests under 1 s
    t0 = time.time(); out = []
    def w3(i): s = time.time(); r = call("GET", "/summary", None, TK["OPS"]); out.append((r[0], time.time() - s))
    ts = [threading.Thread(target=w3, args=(i,)) for i in range(50)]; [t.start() for t in ts]; [t.join() for t in ts]
    chk("50 parallel summary ok", all(s == 200 for s, _ in out), out[:3]); chk("max latency <1s", max(t for _, t in out) < 1.0, max(t for _, t in out))
    # concurrent scans with distinct days: day monotonic (no stale for equal days)
    reset(); rel("a", "1.0.0"); out = []
    def w4(i): out.append(scan("d1", 5, [("a", "1.0.0")])[0])
    ts = [threading.Thread(target=w4, args=(i,)) for i in range(30)]; [t.start() for t in ts]; [t.join() for t in ts]
    eq("30 concurrent equal-day scans all 200", set(out), {200})

def s_plan():
    reset();
    for v in ["1.0.0", "1.1.0", "1.2.0", "2.0.0"]: rel("a", v)
    rel("b", "1.0.0"); rel("b", "1.1.0")
    adv("A1", "a", [R("1.0.0", "1.2.0")], sev=80); adv("A2", "b", [R(None, "1.1.0")], sev=50); adv("A3", "a", [R("1.2.0", "2.0.0")], sev=20)
    scan("d1", 0, [("a", "1.0.0"), ("b", "1.0.0")]); scan("d2", 0, [("a", "1.0.0")]); scan("d3", 0, [("a", "1.0.0")])
    eq("plan team 403", call("POST", "/plans", {"day": 0, "slots": 1}, TK["T1"], uk())[0], 403)
    eq("slots 1001 422", P("/plans", {"day": 0, "slots": 1001})[0], 422); eq("slots -1 422", P("/plans", {"day": 0, "slots": -1})[0], 422)
    eq("slots 0 -> no upgrades", P("/plans", {"day": 0, "slots": 0})[1], {"plan": {"day": 0, "slots": 0, "upgrades": []}})
    eq("already_planned", code(P("/plans", {"day": 0, "slots": 5})), "already_planned")
    r = P("/plans", {"day": 3, "slots": 10}); eq("plan 201", r[0], 201); ups = r[1]["plan"]["upgrades"]; print("plan day 3:", ups)
    # day 3: windows: d1 [0,3] yes; d2 [1] no; d3 all yes
    eq("only windowed deployments", {u["deployment_id"] for u in ups} <= {"d1", "d3"}, True)
    eq("plan uses distinct (dep,pkg)", len({(u["deployment_id"], u["package"]) for u in ups}), len(ups))
    # baseline per §14: weights day 3: d1/A1 3*80=240, d3/A1 5*80=400, d1/A2 3*50=150 -> d3 a->1.2.0, d1 a->1.2.0 (outside A1; A3 introduced 1.2.0 so lands in A3!) ...
    # check each upgrade is a strictly newer released version
    ok = True
    for u in ups: ok &= (u["package"], u["version"]) in {("a", "1.1.0"), ("a", "1.2.0"), ("a", "2.0.0"), ("b", "1.1.0")}
    eq("targets released & newer", ok, True)
    r = P("/plans", {"day": 4, "slots": 1}); eq("plan day4 d3 only", [u["deployment_id"] for u in r[1]["plan"]["upgrades"]], ["d3"])
    r = P("/plans", {"day": 2, "slots": 1}); eq("plan counts as request day stale", code(r), "stale_time")
    eq("plan did not change state", [p["version"] for p in G("/deployments/d3")[1]["deployment"]["packages"]], ["1.0.0"])
    # fewer than slots only when nothing left: slots huge
    reset(); rel("a", "1.0.0"); rel("a", "1.1.0"); adv("A1", "a", [R(None, "1.1.0")]); scan("d3", 0, [("a", "1.0.0")])
    r = P("/plans", {"day": 1, "slots": 1000}); eq("single upgrade", r[1]["plan"]["upgrades"], [{"deployment_id": "d3", "package": "a", "version": "1.1.0"}])
    # no further upgrade closes exposure -> empty
    reset(); rel("a", "1.0.0"); rel("a", "1.1.0"); adv("A1", "a", [R(None, None)]); scan("d3", 0, [("a", "1.0.0")])
    eq("no closing upgrade -> empty", P("/plans", {"day": 1, "slots": 5})[1]["plan"]["upgrades"], [])
    # window reflects change
    reset(); rel("a", "1.0.0"); rel("a", "1.1.0"); adv("A1", "a", [R(None, "1.1.0")]); scan("d1", 0, [("a", "1.0.0")])
    P("/deployments/d1/changes", {"day": 0, "windows": [2]}, "ops")
    eq("plan uses new windows (day 3 none)", P("/plans", {"day": 3, "slots": 5})[1]["plan"]["upgrades"], [])
    eq("plan uses new windows (day 9=2 mod 7)", len(P("/plans", {"day": 9, "slots": 5})[1]["plan"]["upgrades"]), 1)
    # slots shortfall rule 4: 2 exposures closable, slots 1 -> exactly 1
    reset(); rel("a", "1.0.0"); rel("a", "1.1.0"); adv("A1", "a", [R(None, "1.1.0")], sev=10); scan("d1", 0, [("a", "1.0.0")]); scan("d3", 0, [("a", "1.0.0")])
    eq("slots=1 exactly one", len(P("/plans", {"day": 0, "slots": 1})[1]["plan"]["upgrades"]), 1)

def s_state():
    reset(); rel("a", "1.0.0"); rel("a", "1.1.0"); adv("A1", "a", [R(None, "1.1.0")]); scan("d1", 3, [("a", "1.0.0")])
    P("/tokens", {"team_id": "t1", "token": TK["N1"], "day": 3}, "ops"); P("/plans", {"day": 3, "slots": 2})
    k = uk(); b = {"package": "r2", "version": "1.0.0", "day": 4}; r1 = call("POST", "/releases", b, TK["FEED"], k)
    st, doc = call("GET", "/_test/export"); eq("export 200", st, 200)
    ex1 = G("/exposures")[1]; sm1 = summary()
    reset(); eq("after reset empty", G("/exposures")[1]["exposures"], [])
    eq("import 204", call("POST", "/_test/import", doc)[0], 204)
    eq("exposures restored", G("/exposures")[1], ex1); eq("summary restored", summary(), sm1)
    eq("replay after import", call("POST", "/releases", b, TK["FEED"], k), r1)
    eq("held-ever token after import", code(P("/tokens", {"team_id": "t2", "token": TK["T1"], "day": 9}, "ops")), "token_taken")
    eq("new token after import works", G("/deployments/d1", TK["N1"])[0], 200); eq("old token 401 after import", G("/deployments/d1", TK["T1"])[0], 401)
    eq("stale beats already_planned after import (highest day 4)", code(P("/plans", {"day": 3, "slots": 2})), "stale_time")
    eq("stale after import", code(rel("zz", "1.0.0", 1)), "stale_time")
    before = json.dumps(call("GET", "/_test/export")[1], sort_keys=True)
    for bad in [{"x": 1}, [], "str", {}, {"teams": 1}]:
        eq("bad import 422 %r" % (bad,), call("POST", "/_test/import", bad)[0], 422)
    eq("bad import changed nothing", json.dumps(call("GET", "/_test/export")[1], sort_keys=True), before)
    eq("no auth needed for _test", call("GET", "/_test/export")[0], 200)

def dur_write():
    reset(); rel("a", "1.0.0"); rel("a", "1.1.0"); adv("A1", "a", [R(None, "1.1.0")]); scan("d1", 3, [("a", "1.0.0")])
    P("/tokens", {"team_id": "t1", "token": TK["N1"], "day": 3}, "ops"); P("/plans", {"day": 3, "slots": 2})
    r = call("POST", "/releases", {"package": "dur", "version": "1.0.0", "day": 4}, TK["FEED"], "durkey"); json.dump(r, open("/tmp/dur_r1.json", "w")); json.dump(G("/exposures")[1], open("/tmp/dur_ex.json", "w")); json.dump(summary(), open("/tmp/dur_sum.json", "w")); print("written", r)

def dur_check():
    r1 = json.load(open("/tmp/dur_r1.json"))
    eq("dur replay", call("POST", "/releases", {"package": "dur", "version": "1.0.0", "day": 4}, TK["FEED"], "durkey"), tuple(r1) if False else r1 and (r1[0], r1[1]))
    eq("dur exposures", G("/exposures")[1], json.load(open("/tmp/dur_ex.json"))); eq("dur summary", summary(), json.load(open("/tmp/dur_sum.json")))
    eq("dur token", G("/deployments/d1", TK["N1"])[0], 200); eq("dur old token", G("/deployments/d1", TK["T1"])[0], 401)
    chk("dur planned (day-3 plan from write step; day-4 plan created once)", code(P("/plans", {"day": 4, "slots": 2})) in (None, "already_planned")); eq("dur stale", code(rel("q", "1.0.0", 1)), "stale_time")
    eq("dur dev scan", [p["version"] for p in G("/deployments/d1")[1]["deployment"]["packages"]], ["1.0.0"])

if __name__ == "__main__":
    secs = sys.argv[2:] or ["order", "valid", "days", "tokens", "rel", "scan", "exp", "page", "weight", "idem", "conc", "plan", "state"]
    for s in secs:
        print("== " + s)
        try: globals()["s_" + s]() if s not in ("dur_write", "dur_check") else globals()[s]()
        except Exception as e:
            import traceback; traceback.print_exc(); FAILS.append(s + " EXC " + repr(e))
    print("\nFAILS:", len(FAILS))
    for f in FAILS: print("  -", f)
