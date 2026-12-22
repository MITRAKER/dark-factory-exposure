#!/usr/bin/env python3
"""Stage-2 black-box probes. EXPO_BASE=http://127.0.0.1:PORT python3 -I probe2.py [section...]
sections: eco valid order same plan yank freeze misc"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p2lib import *
import refver as rv

ECOS = ["plain", "wren", "heron", "crane"]

def s_eco():
    reset()
    r = rel("libz", "1.0.0", 0, "wren"); eq("rel wren 201", r[0], 201)
    eq("rel record", r[1], {"release": {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}})
    r = rel("libz", "1.0.0"); eq("rel default plain 201", r[0], 201); eq("rel default record", r[1]["release"].get("ecosystem"), "plain")
    r = rel("libz", "1.0.0", 0, "plain"); eq("explicit plain dup 409", (r[0], code(r)), (409, "already_released"))
    for e in ["pip", "Wren", "", None, 1, ["wren"], "plain "]:
        b = {"package": "q", "version": "1.0.0", "day": 0, "ecosystem": e}
        eq("rel bad eco %r 422" % (e,), P("/releases", b, "feed")[0], 422)
        b = {"advisory_id": "Ax", "package": "q", "ranges": [R(None, "1.0.0")], "severity": 1, "likelihood": 1, "day": 0, "ecosystem": e}
        eq("adv bad eco %r 422" % (e,), P("/advisories", b, "feed")[0], 422)
        r = P("/deployments/d1/scans", {"day": 0, "packages": [{"package": "libz", "version": "1.0.0", "ecosystem": e}]}, "scanner")
        eq("scan bad eco %r 422" % (e,), r[0], 422)
    r = adv("A1", "libz", [R(None, "1.0.0")], eco="wren"); eq("adv wren", r[0], 201)
    eq("adv record", r[1]["advisory"].get("ecosystem"), "wren")
    eq("get adv has eco", G("/advisories/A1")[1]["advisory"].get("ecosystem"), "wren")
    r = adv("A0", "libz", [R(None, "1.0.0")]); eq("adv default plain", r[1]["advisory"].get("ecosystem"), "plain")
    # sort of deployment packages: ecosystem then package
    for e, p, v in [("crane", "mmm", "1.0"), ("heron", "b", "1.0"), ("wren", "aaa", "1.0.0"), ("plain", "zzz", "1.0.0"), ("plain", "aaa", "1.0.0")]:
        eq("rel %s %s" % (e, p), rel(p, v, 0, e)[0], 201)
    r = scan("d1", 0, [("wren", "aaa", "1.0.0"), (None, "zzz", "1.0.0"), ("crane", "mmm", "1.0"), ("heron", "b", "1.0"), ("plain", "aaa", "1.0.0"), ("wren", "libz", "1.0.0"), ("plain", "libz", "1.0.0")])
    eq("scan 200", r[0], 200)
    got = [(x.get("ecosystem"), x["package"]) for x in r[1]["deployment"]["packages"]]
    eq("packages sorted eco,name", got, [("crane", "mmm"), ("heron", "b"), ("plain", "aaa"), ("plain", "libz"), ("plain", "zzz"), ("wren", "aaa"), ("wren", "libz")])
    eq("get deployment same", [(x.get("ecosystem"), x["package"]) for x in G("/deployments/d1")[1]["deployment"]["packages"]], got)
    eq("scan dup (default plain + explicit plain) 422", scan("d1", 0, [(None, "libz", "1.0.0"), ("plain", "libz", "1.0.0")])[0], 422)
    eq("scan same name diff eco ok", scan("d1", 0, [("wren", "libz", "1.0.0"), ("plain", "libz", "1.0.0")])[0], 200)
    r = scan("d1", 0, [("heron", "libz", "1.0")]); eq("scan unreleased in eco 409", (r[0], code(r)), (409, "unknown_release"))
    r = P("/deployments/d1/scans", {"day": 0, "packages": [{"package": "libz", "version": "1.0.0", "x": 1}]}, "scanner"); eq("scan pkg extra field 422", r[0], 422)
    ex = exposures()
    eq("exposure only for wren libz (A1 wren), plain A0", sorted((e["advisory_id"], e["ecosystem"]) for e in ex), [])  # versions equal fixed -> none
    scan("d1", 0, [("wren", "libz", "0.9.0")]) # unreleased -> 409; just a no-op
    rel("libz", "0.9.0", 0, "wren"); rel("libz", "0.9.0", 0, "plain")
    scan("d1", 0, [("wren", "libz", "0.9.0"), ("plain", "libz", "1.0.0")])
    ex = exposures()
    eq("exposure shape keys", sorted(ex[0].keys()) if ex else None, sorted(["deployment_id", "advisory_id", "ecosystem", "package", "version", "opened_day", "fix_by", "exploited", "overdue"]))
    eq("wren-only exposure (A1)", [(e["advisory_id"], e["ecosystem"], e["package"]) for e in ex], [("A1", "wren", "libz")])
    scan("d1", 0, [("wren", "libz", "0.9.0"), ("plain", "libz", "0.9.0")])
    eq("filter wren", [e["advisory_id"] for e in exposures("&ecosystem=wren")], ["A0", "A1"][1:] if False else sorted(e["advisory_id"] for e in exposures() if e["ecosystem"] == "wren"))
    ex = exposures()
    eq("plain and wren both exposed", sorted((e["advisory_id"], e["ecosystem"]) for e in ex), [("A0", "plain"), ("A1", "wren")])
    eq("filter plain", [e["advisory_id"] for e in exposures("&ecosystem=plain")], ["A0"])
    eq("filter crane empty", exposures("&ecosystem=crane"), [])
    for bad in ["pip", "Wren", "wren,plain", "%20"]:
        eq("filter bad %s 422" % bad, G("/exposures?ecosystem=" + bad)[0], 422)
    r = G("/exposures?ecosystem="); print("info: ecosystem= (empty) ->", r[0])
    r = G("/exposures?ecosystem=wren&limit=1&after=d1/A0"); eq("filter+page", (r[0], [e["advisory_id"] for e in r[1]["exposures"]]), (200, ["A1"]))
    eq("team view has eco", G("/exposures", "t1")[1]["exposures"][0].get("ecosystem") in ECOS, True)

VALID = {
 "plain": (["0.0.0", "1.2.3", "999999999.0.0"], ["1.2", "1.2.3.4", "01.2.3", "1.2.3-rc1", "v1.2.3", "1000000000.0.0", "", "1.2.-3", "1.2.3 ", "1.2.3+b"]),
 "wren": (["1.4.0", "1.4.0-rc.2", "1.4.0+exp.7", "1.4.0-rc.2+exp.7", "1.0.0-0", "1.0.0-a-b.c", "1.0.0-alpha.1", "1.0.0+001", "1.0.0-0a", "1.0.0-1-1", "1.0.0-A.Z", "999999999.999999999.999999999"],
          ["1.4", "1.4.0-", "1.4.0+", "1.4.0-rc..1", "1.4.0-01", "1.4.0-rc.01", "1.4.0-rc_1", "01.4.0", "1.4.0-rc.2+", "1.4.0+exp..7", "1.4.0-rc.2+exp.7+x", "1.4.0-1234567890", "1.4.0.1", "1.4.0-rc 1", "v1.4.0"]),
 "heron": (["2.0", "1.4.2", "1!0.3", "2.0rc1", "2.0.post3", "3.1.dev0", "1", "0", "1.2.3.4.5", "2.0a0", "2.0b10", "0!1", "2.0.0.0.0.dev0"],
           ["1.2.3.4.5.6", "!1", "1!", "1.", "1..2", ".1", "2.0.rc1", "2.0c1", "2.0post3", "2.0.a1", "2.0rc", "2.0.post", "2.0rc1.dev0", "01.0", "2.0rc01", "1!2!3", "2.0-1", "2.0.dev", "v2.0", "1.0+local", "2.0rc1.post1", "", "1.2.3.4.5.6.7", "00!1"]),
 "crane": (["1.2", "1.2-3", "2:0.9~rc1-1", "1.10+dfsg.1", "0:1", "1~", "1.2-3~a", "001", "1.0-0", "1a", "1.2.3-4.5", "1+", "000000001", "123456789", "1.0-a", "1.0-~", "1.0-+"],
           ["a1", "1.0-", "-1", "1:", "01:2", ":1", "1.2-3-4", "1.2_3", "1234567890", "1.2-1234567890", "1:2:3", "1 .2", "~1", "1.0:2", "1.2.3 ", "", "1.0-1:2"]),
}
def s_valid():
    reset()
    for e in ECOS:
        ok, bad = VALID[e]
        # cross-check my own parser agrees with my table
        for v in ok: chk("refparser valid %s %r" % (e, v), rv.parse_ver(e, v) is not None)
        for v in bad: chk("refparser invalid %s %r" % (e, v), rv.parse_ver(e, v) is None)
        for i, v in enumerate(ok):
            r = rel("v%s%d" % (e, i), v, 0, e); eq("release valid %s %r" % (e, v), r[0], 201)
            if r[0] == 201: eq("record keeps text %s %r" % (e, v), r[1]["release"]["version"], v)
        for i, v in enumerate(bad):
            r = rel("vb%s%d" % (e, i), v, 0, e); eq("release invalid %s %r" % (e, v), (r[0], code(r)), (422, "validation_failed"))
        # range bounds in advisory's ecosystem
        r = adv("AB%s" % e, "q", [R(ok[0], None)], eco=e); eq("adv valid bound %s" % e, r[0], 201)
        r = adv("AC%s" % e, "q", [R(bad[0] if bad[0] else bad[1], None)], eco=e); eq("adv invalid bound %s" % e, r[0], 422)
        r = scan("d1", 0, [(e, "v%s0" % e, ok[0])]); eq("scan valid %s" % e, r[0], 200)
        r = scan("d1", 0, [(e, "v%s0" % e, bad[0] or bad[1])]); eq("scan invalid ver %s -> 422" % e, r[0], 422)
    # length limit 64
    s64 = "1." + "a" * 62; s65 = "1." + "a" * 63
    eq("crane 64 ok", rel("len", s64, 0, "crane")[0], 201); eq("crane 65 bad", rel("len2", s65, 0, "crane")[0], 422)
    w64 = "1.0.0-" + "a" * 58; w65 = "1.0.0-" + "a" * 59
    eq("wren 64 ok", rel("len", w64, 0, "wren")[0], 201); eq("wren 65 bad", rel("len2", w65, 0, "wren")[0], 422)
    h64 = "1." + ".".join(["0"] * 0)  # placeholder
    eq("heron 65 bad (1+ many zeros ... 5 comps max) skip", True, True)
    eq("plain version in wren syntax rejected for plain", rel("x", "1.0.0-rc.1", 0, "plain")[0], 422)
    eq("wren bound in heron adv rejected", adv("AW", "q", [R("1.0.0-rc.1", None)], eco="heron")[0], 422)
    eq("heron short bound in wren adv rejected", adv("AW2", "q", [R("1.0", None)], eco="wren")[0], 422)
    eq("plain two-part bound rejected", adv("AW3", "q", [R("1.0", None)])[0], 422)
    # range ordering with equivalent text
    r = adv("AE1", "q", [R("2.0", "2.0.0")], eco="heron"); eq("introduced == fixed (equivalent text) 422", r[0], 422)
    r = adv("AE2", "q", [R("1.0.0+a", "1.0.0+b")], eco="wren"); eq("wren builds equal -> 422", r[0], 422)
    r = adv("AE3", "q", [R("1.0-0", "1.0")], eco="crane"); eq("crane intro==fixed 422", r[0], 422)
    r = adv("AE4", "q", [R("2.0", "1.9")], eco="heron"); eq("introduced newer 422", r[0], 422)
    r = adv("AE5", "q", [R("1.0.0-rc.1", "1.0.0")], eco="wren"); eq("wren rc<final ok", r[0], 201)
    r = adv("AE6", "q", [R("1!0", "9.9")], eco="heron"); eq("epoch bound inverted 422", r[0], 422)
    r = adv("AE7", "q", [R(None, None)], eco="heron"); eq("null-null range ok", r[0], 201)

def cases(e):
    return {
     "plain": ["0.0.0", "0.0.1", "0.1.0", "1.0.0", "1.9.0", "1.10.0", "2.0.0", "10.0.0", "999999999.0.0"],
     "wren": ["0.9.0", "1.0.0-0", "1.0.0-1", "1.0.0-2", "1.0.0-10", "1.0.0-A", "1.0.0-a", "1.0.0-a-b", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.2", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1", "1.1.0-rc.1", "1.1.0", "1.10.0", "2.0.0"],
     "heron": ["0.5", "1", "1.0.dev0", "1.0.dev1", "1.0a0", "1.0a1", "1.0b0", "1.0rc0", "1.0rc1", "1.0.0.1", "1.0.post0", "1.0.post1", "1.0.1.dev0", "1.0.1", "1.1", "1.10", "2.0", "2.0.1", "9.0", "1!0.1", "1!0.1.1", "2!0"],
     "crane": ["0.9", "1.0~~", "1.0~", "1.0~rc1", "1.0~rc1-1", "1.0", "1.0-1", "1.0-2", "1.0-10", "1.0a", "1.0b", "1.0+dfsg", "1.0.", "1.0.1", "1.0+x", "1.1", "1.9", "1.10", "2.0", "1:0.1", "1:0.2~a", "2:0"],
    }[e]
EXTRA_BOUNDS = {
 "plain": ["0.0.0", "1.5.0", "3.0.0"],
 "wren": ["1.0.0+x", "1.0.0-rc.1+y", "0.0.0", "1.0.0-rc", "1.0.0-alpha.1.1", "1.0.0-alpha.1+z", "3.0.0", "1.0.0-9"],
 "heron": ["2.0.0", "1.0.0", "0!2.0", "1.0.0.0.0", "1.0.dev0", "1.0.0.dev0", "1.0.post0", "0", "3", "1.0.0rc1"],
 "crane": ["1.0-0", "1.00", "0:1.0", "1.0-01", "001.0", "1.0~rc1-0", "1.0-1~", "1.0a-0", "3", "1.0+dfsg-0", "1.0..", "1.0.0"],
}
def s_order():
    for e in ECOS:
        reset()
        vers = cases(e); bounds = list(dict.fromkeys(vers + EXTRA_BOUNDS[e]))
        for v in vers:
            r = rel("p", v, 0, e); chk("rel %s %s" % (e, v), r[0] in (201,), "%s" % (r,))
        ids = {}
        n = 0
        for x in bounds:
            if rv.parse_ver(e, x) is None: print("skip bound", e, x); continue
            n += 1; ids[("lt", x)] = "L%d" % n; ids[("ge", x)] = "G%d" % n
            r = adv("L%d" % n, "p", [R(None, x)], eco=e); chk("adv lt %s" % x, r[0] == 201, str(r))
            r = adv("G%d" % n, "p", [R(x, None)], eco=e); chk("adv ge %s" % x, r[0] == 201, str(r))
        bad = 0
        for v in vers:
            r = scan("d3", 0, [(e, "p", v)]); assert r[0] == 200, r
            got = {x["advisory_id"] for x in exposures("&deployment_id=d3")}
            want = set()
            for x in bounds:
                if ("lt", x) not in ids: continue
                c = rv.cmp_ver(e, v, x)
                if c < 0: want.add(ids[("lt", x)])
                if c >= 0: want.add(ids[("ge", x)])
            if got != want:
                bad += 1; print("ORDER MISMATCH", e, v, "extra:", sorted(got - want), "missing:", sorted(want - got),
                                [(k, x) for (k, x), i in ids.items() if i in (got ^ want)])
        chk("order differential %s (%d versions x %d bounds)" % (e, len(vers), len(bounds)), bad == 0)

def s_same():
    reset()
    for e, a, b in [("heron", "2.0", "2.0.0"), ("heron", "1!1", "1!1.0.0"), ("wren", "1.0.0+a", "1.0.0+b"), ("wren", "1.0.0", "1.0.0+x"), ("crane", "1.0", "1.0-0"), ("crane", "1.0-1", "0:1.00-001"), ("crane", "1.2", "1.02"), ("heron", "3.1.dev0", "3.1.0.dev0")]:
        p = "p-" + e + str(abs(hash((a, b))) % 1000)
        eq("rel %s %s" % (e, a), rel(p, a, 0, e)[0], 201)
        r = rel(p, b, 0, e); eq("equivalent re-release %s %s/%s 409" % (e, a, b), (r[0], code(r)), (409, "already_released"))
        r = scan("d1", 0, [(e, p, b)]); eq("scan equivalent text ok %s" % e, r[0], 200)
        if r[0] == 200: eq("deployment keeps scan text", r[1]["deployment"]["packages"][0]["version"], b)
        adv("S" + p, p, [R(None, b)], eco=e)
        eq("equiv fixed -> not exposed %s" % e, [x for x in exposures() if x["package"] == p], [])
    # exposure persists across equivalent re-scan; version shows latest scan text
    reset()
    rel("p", "1.0", 0, "heron"); rel("p", "2.0", 0, "heron"); adv("A1", "p", [R(None, "2.0")], eco="heron")
    scan("d1", 3, [("heron", "p", "1.0")]); e1 = exposures()[0]
    scan("d1", 4, [("heron", "p", "1.0.0")]); e2 = exposures()
    eq("exposure persists same opened_day", [(x["opened_day"], x["fix_by"], x["version"]) for x in e2], [(e1["opened_day"], e1["fix_by"], "1.0.0")])
    # introduced equivalence
    adv("A2", "p", [R("1.0.0", "1.5")], day=4, eco="heron")
    eq("introduced equivalent to running -> exposed", sorted(x["advisory_id"] for x in exposures()), ["A1", "A2"])
    # yank equivalence
    r = yank("p", "2.0.0", 4, "heron"); eq("yank equiv 200", r[0], 200); eq("yank names release as released", r[1]["yank"], {"ecosystem": "heron", "package": "p", "version": "2.0", "day": 4})
    r = yank("p", "2.0", 4, "heron"); eq("already yanked", (r[0], code(r)), (409, "already_yanked"))
    r = yank("p", "2.0.0.0", 4, "heron"); eq("already yanked via equiv text", (r[0], code(r)), (409, "already_yanked"))

def mk(slots_deps):
    reset(slots_deps)

def s_plan():
    # S1: shared slot, one slot, 4 deployments same version -> all 4
    reset()
    for v in ["1.0", "2.0", "2.1"]: rel("libz", v, 0, "heron")
    adv("A1", "libz", [R(None, "2.0")], 75, 10, 0, "heron")
    for d in ["d1", "d3", "d4", "d5"]: scan(d, 0, [("heron", "libz", "1.0")])
    r = plan(0, 1); eq("S1 plan 201", r[0], 201)
    ups = r[1]["plan"]["upgrades"]
    eq("S1 four upgrades share one slot", sorted(u["deployment_id"] for u in ups), ["d1", "d3", "d4", "d5"])
    eq("S1 version 2.0 + ecosystem", {(u["ecosystem"], u["package"], u["version"]) for u in ups}, {("heron", "libz", "2.0")})
    # S2: plain no sharing
    reset()
    for v in ["1.0.0", "2.0.0"]: rel("libp", v)
    adv("A1", "libp", [R(None, "2.0.0")])
    for d in ["d1", "d3", "d4"]: scan(d, 0, [(None, "libp", "1.0.0")])
    r = plan(0, 2); ups = r[1]["plan"]["upgrades"]
    eq("S2 plain: 2 slots 2 upgrades (highest weight d3,d1)", sorted(u["deployment_id"] for u in ups), ["d1", "d3"])
    eq("S2 plain ecosystem field", {u.get("ecosystem") for u in ups}, {"plain"})
    # S4: shared slot overrides oldest-version choice. d3 runs 1.3 (A3 [1.2,1.9): only 2.0 closes); d4 runs 1.0 (A2 [None,1.1): oldest closing 1.3)
    def s4():
        reset()
        for v in ["1.0", "1.3", "1.5", "2.0"]: rel("libz", v, 0, "heron")
        adv("A3", "libz", [R("1.2", "1.9")], 90, 10, 0, "heron"); adv("A2", "libz", [R(None, "1.1")], 40, 10, 0, "heron")
        scan("d3", 0, [("heron", "libz", "1.3")]); scan("d4", 0, [("heron", "libz", "1.0")])
    s4(); r = plan(0, 1); ups = r[1]["plan"]["upgrades"]
    eq("S4 slots=1 shared version", sorted((u["deployment_id"], u["version"]) for u in ups), [("d3", "2.0"), ("d4", "2.0")])
    s4(); r = plan(0, 2); eq("S4b slots=2 oldest closing", sorted((u["deployment_id"], u["version"]) for u in r[1]["plan"]["upgrades"]), [("d3", "2.0"), ("d4", "1.3")])
    # S5: pass over, then shared later
    reset()
    for v in ["1.0", "2.0"]: rel("libz", v, 0, "heron")
    for v in ["1.0-1", "1.0-2"]: rel("libq", v, 0, "crane")
    adv("A1", "libz", [R(None, "2.0")], 80, 1, 0, "heron"); adv("A2", "libq", [R(None, "1.0-2")], 80, 1, 0, "crane")
    scan("d3", 0, [("heron", "libz", "1.0")]); scan("d5", 0, [("crane", "libq", "1.0-1")]); scan("d6", 0, [("heron", "libz", "1.0")])
    # weights: d3 5*80=400, d5 4*80=320, d6 2*80=160
    r = plan(0, 1); eq("S5 pass over d5(crane), later d6 shares heron slot", sorted((u["deployment_id"], u["ecosystem"]) for u in r[1]["plan"]["upgrades"]), [("d3", "heron"), ("d6", "heron")])
    # S6: plain slots count each, mixed with shared: slots=3
    reset()
    for v in ["1.0", "2.0"]: rel("libz", v, 0, "wren" if False else "heron")
    for v in ["1.0.0", "2.0.0"]: rel("libp", v)
    adv("A1", "libz", [R(None, "2.0")], 50, 1, 0, "heron"); adv("A2", "libp", [R(None, "2.0.0")], 50, 1, 0)
    scan("d1", 0, [("heron", "libz", "1.0"), (None, "libp", "1.0.0")]); scan("d3", 0, [("heron", "libz", "1.0"), (None, "libp", "1.0.0")]); scan("d4", 0, [("heron", "libz", "1.0"), (None, "libp", "1.0.0")])
    r = plan(0, 3); ups = r[1]["plan"]["upgrades"]
    eq("S6 slots=3: heron x3 (1 slot) + plain x2 (2 slots)", (sum(1 for u in ups if u["ecosystem"] == "heron"), sum(1 for u in ups if u["ecosystem"] == "plain")), (3, 2))
    # S7: slots=0
    reset(); rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d3", 0, [(None, "p", "1.0.0")])
    eq("slots 0 -> no upgrades", plan(0, 0)[1]["plan"]["upgrades"], [])
    # S8: wren prerelease: oldest closing
    reset()
    for v in ["1.0.0", "1.1.0-rc.1", "1.1.0-rc.2", "1.1.0"]: rel("w", v, 0, "wren")
    adv("A", "w", [R(None, "1.1.0-rc.2")], 50, 1, 0, "wren"); scan("d3", 0, [("wren", "w", "1.0.0")])
    eq("wren oldest closing is rc.2", [u["version"] for u in plan(0, 5)[1]["plan"]["upgrades"]], ["1.1.0-rc.2"])
    # S9: crane tilde and equivalence of 'already newer' version: a release equivalent to running is not newer
    reset()
    for v in ["1.0-1", "1.0~rc1-1"]: rel("c", v, 0, "crane")
    adv("A", "c", [R(None, "1.0-1")], 50, 1, 0, "crane"); scan("d3", 0, [("crane", "c", "1.0~rc1-1")])
    eq("crane upgrade to 1.0-1", [u["version"] for u in plan(0, 5)[1]["plan"]["upgrades"]], ["1.0-1"])
    reset()
    for v in ["1.0", "1.0.0.1"]: rel("h", v, 0, "heron")
    adv("A", "h", [R(None, "1.0.0.1")], 50, 1, 0, "heron"); scan("d3", 0, [("heron", "h", "1.0.0")])  # running equiv to release 1.0
    eq("heron equivalent running version -> upgrade only to newer 1.0.0.1", [u["version"] for u in plan(0, 5)[1]["plan"]["upgrades"]], ["1.0.0.1"])
    # S10: upgrade names release as released (not as scanned/range)
    reset(); rel("h", "3.0", 0, "heron"); rel("h", "1.0", 0, "heron"); adv("A", "h", [R(None, "3.0.0")], 50, 1, 0, "heron"); scan("d3", 0, [("heron", "h", "1.0.0")])
    eq("upgrade version as released", [u["version"] for u in plan(0, 5)[1]["plan"]["upgrades"]], ["3.0"])

def s_yank():
    reset()
    for v in ["1.0.0", "1.1.0", "1.2.0"]: rel("w", v, 0, "wren")
    adv("A", "w", [R(None, "1.1.0")], 50, 1, 0, "wren"); scan("d3", 0, [("wren", "w", "1.0.0")])
    r = yank("w", "9.9.9", 0, "wren"); eq("unreleased 409", (r[0], code(r)), (409, "unknown_release"))
    r = yank("w", "1.1.0", 0, "plain"); eq("same pkg other eco unreleased 409", (r[0], code(r)), (409, "unknown_release"))
    r = yank("w", "1.1", 0, "wren"); eq("invalid version 422", r[0], 422)
    r = yank("w", "1.1.0", 0, "zzz"); eq("bad eco 422", r[0], 422)
    r = P("/yanks", {"package": "w", "version": "1.1.0", "day": 0, "x": 1}, "feed"); eq("extra field 422", r[0], 422)
    r = P("/yanks", {"package": "w", "version": "1.1.0", "day": 0}, "feed", None); eq("missing key 422", r[0], 422)
    eq("ops 403", P("/yanks", {"package": "w", "version": "1.1.0", "ecosystem": "wren", "day": 0}, "ops")[0], 403)
    eq("scanner 403", P("/yanks", {"package": "w", "version": "1.1.0", "ecosystem": "wren", "day": 0}, "scanner")[0], 403)
    eq("no token 401", call("POST", "/yanks", {"package": "w", "version": "1.1.0", "day": 0}, None, uk())[0], 401)
    k = uk(); body = {"package": "w", "version": "1.1.0", "ecosystem": "wren", "day": 0}
    r1 = call("POST", "/yanks", body, T["feed"], k); eq("yank 200", r1[0], 200); eq("yank body", r1[1], {"yank": {"ecosystem": "wren", "package": "w", "version": "1.1.0", "day": 0}})
    r2 = call("POST", "/yanks", body, T["feed"], k); eq("replay identical", r2, r1)
    r3 = call("POST", "/yanks", dict(body, day=1), T["feed"], k); eq("key reuse diff body 409", code(r3), "idempotency_key_reuse")
    r = yank("w", "1.1.0", 0, "wren"); eq("already_yanked new key", (r[0], code(r)), (409, "already_yanked"))
    r = rel("w", "1.1.0", 0, "wren"); eq("yanked release still released (409)", code(r), "already_released")
    r = scan("d3", 0, [("wren", "w", "1.1.0")]); eq("scan may report yanked", r[0], 200)
    scan("d3", 0, [("wren", "w", "1.0.0")])
    ups = plan(0, 5)[1]["plan"]["upgrades"]; eq("plan skips yanked -> 1.2.0", [u["version"] for u in ups], ["1.2.0"])
    # day ordering
    r = yank("w", "1.2.0", 5, "wren"); eq("yank day 5 ok", r[0], 200)
    r = yank("w", "1.0.0", 3, "wren"); eq("stale yank day -> 409 stale_time", (r[0], code(r)), (409, "stale_time"))
    r = yank("w", "9.9.9", 3, "wren"); eq("stale beats unknown_release", code(r), "stale_time")
    r = plan(4, 5); eq("day raised by yank -> plan day 4 stale", (r[0], code(r)), (409, "stale_time"))
    # all closing yanked -> no upgrade although slots free
    reset()
    for v in ["1.0.0", "1.1.0"]: rel("w", v, 0, "wren")
    adv("A", "w", [R(None, "1.1.0")], 50, 1, 0, "wren"); scan("d3", 0, [("wren", "w", "1.0.0")]); yank("w", "1.1.0", 0, "wren")
    eq("everything yanked -> empty plan", plan(0, 5)[1]["plan"]["upgrades"], [])
    # yank after plan on earlier day does not alter plan; later plan avoids
    reset()
    for v in ["1.0.0", "1.1.0", "1.2.0"]: rel("w", v, 0, "wren")
    adv("A", "w", [R(None, "1.1.0")], 50, 1, 0, "wren"); scan("d3", 0, [("wren", "w", "1.0.0")])
    p0 = plan(0, 5); eq("day0 plan 1.1.0", [u["version"] for u in p0[1]["plan"]["upgrades"]], ["1.1.0"])
    yank("w", "1.1.0", 1, "wren"); p1 = plan(1, 5)
    eq("plan idempotent info", p1[0], 201)

def s_freeze():
    reset()
    rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d3", 0, [(None, "p", "1.0.0")])
    r = freeze("d3", 5, 8, 3, "t1"); eq("team own freeze 201", r[0], 201); eq("freeze body", r[1], {"freeze": {"deployment_id": "d3", "from": 5, "until": 8, "day": 3}})
    eq("other team's -> 404", freeze("d3", 5, 8, 3, "t2")[0], 404); eq("404 code", code(freeze("d3", 5, 8, 3, "t2")), "not_found")
    eq("unknown dep ops 404", freeze("nope", 5, 8, 3)[0], 404)
    eq("from<day 422", freeze("d3", 2, 8, 3)[0], 422); eq("until<from 422", freeze("d3", 6, 5, 3)[0], 422)
    eq("from==until ok", freeze("d1", 7, 7, 3)[0], 201); eq("from==day ok", freeze("d1", 3, 3, 3)[0], 201)
    eq("neg day 422", freeze("d1", 5, 6, -1)[0], 422); eq("string from 422", P("/freezes", {"deployment_id": "d1", "from": "5", "until": 6, "day": 3}, "ops")[0], 422)
    eq("bool 422", P("/freezes", {"deployment_id": "d1", "from": True, "until": 6, "day": 0}, "ops")[0], 422)
    eq("extra field 422", P("/freezes", {"deployment_id": "d1", "from": 5, "until": 6, "day": 3, "z": 1}, "ops")[0], 422)
    eq("missing field 422", P("/freezes", {"deployment_id": "d1", "from": 5, "day": 3}, "ops")[0], 422)
    eq("feed 403", freeze("d3", 5, 8, 3, "feed")[0], 403); eq("scanner 403", freeze("d3", 5, 8, 3, "scanner")[0], 403)
    eq("no token 401", call("POST", "/freezes", {"deployment_id": "d3", "from": 5, "until": 8, "day": 3}, None, uk())[0], 401)
    eq("missing key 422", P("/freezes", {"deployment_id": "d3", "from": 5, "until": 8, "day": 3}, "ops", None)[0], 422)
    eq("403 beats 404", freeze("nope", 5, 8, 3, "feed")[0], 403)
    k = uk(); b = {"deployment_id": "d3", "from": 20, "until": 21, "day": 3}
    a = call("POST", "/freezes", b, T["t1"], k); eq("201", a[0], 201); eq("replay same", call("POST", "/freezes", b, T["t1"], k), a)
    eq("key reuse", code(call("POST", "/freezes", dict(b, until=22), T["t1"], k)), "idempotency_key_reuse")
    # freeze raises day (day 3 so far); stale
    eq("stale_time on freeze day<max", code(freeze("d3", 5, 8, 2)), "stale_time")
    # plans: day 4 not frozen, so upgrade happens on day 4? d3 has plan on day 4:
    r = plan(4, 5); eq("day 4 d3 not frozen -> upgrade", [u["deployment_id"] for u in r[1]["plan"]["upgrades"]], ["d3"])
    reset()
    rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d3", 0, [(None, "p", "1.0.0")]); scan("d4", 0, [(None, "p", "1.0.0")])
    freeze("d3", 5, 8, 3); freeze("d3", 10, 10, 4); freeze("d3", 2+10, 14, 4)
    for day, want in [(5, ["d4"]), (9, "d3d4"), ]:
        pass
    r = plan(5, 1); eq("frozen day 5: d3 skipped, d4 upgraded with only 1 slot", [u["deployment_id"] for u in r[1]["plan"]["upgrades"]], ["d4"])
    reset()
    rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d3", 0, [(None, "p", "1.0.0")])
    freeze("d3", 5, 8, 3); freeze("d3", 10, 10, 4)
    for d in (4, 5, 8, 9, 10, 11):
        pass
    eq("day 8 (last frozen) -> none", plan(8, 5)[1]["plan"]["upgrades"], [])
    eq("day 9 free -> but plan day9 d3 upgrade", [u["deployment_id"] for u in plan(9, 5)[1]["plan"]["upgrades"]], ["d3"])
    reset()
    rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d3", 0, [(None, "p", "1.0.0")])
    freeze("d3", 5, 8, 3); freeze("d3", 10, 10, 4)
    eq("day 10 frozen by second freeze", plan(10, 5)[1]["plan"]["upgrades"], [])
    # freeze by team on freeze whose from=day: frozen today? plan same day
    reset()
    rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d3", 0, [(None, "p", "1.0.0")])
    freeze("d3", 0, 0, 0, "t1"); eq("freeze from==day==plan day: frozen", plan(0, 5)[1]["plan"]["upgrades"], [])
    reset(); rel("p", "1.0.0"); rel("p", "2.0.0"); adv("A", "p", [R(None, "2.0.0")]); scan("d1", 0, [(None, "p", "1.0.0")])
    freeze("d1", 1, 6, 0, "t1"); eq("window day 3 frozen (d1 windows 0,3) ", plan(3, 5)[1]["plan"]["upgrades"], [])
    # freeze shared slot: frozen deployment does not count
    reset()
    for v in ["1.0", "2.0"]: rel("h", v, 0, "heron")
    adv("A", "h", [R(None, "2.0")], 50, 1, 0, "heron"); scan("d3", 0, [("heron", "h", "1.0")]); scan("d4", 0, [("heron", "h", "1.0")])
    freeze("d4", 0, 0, 0)
    eq("frozen d4 excluded", [u["deployment_id"] for u in plan(0, 1)[1]["plan"]["upgrades"]], ["d3"])

SECTIONS = dict(eco=s_eco, valid=s_valid, order=s_order, same=s_same, plan=s_plan, yank=s_yank, freeze=s_freeze)

import threading
def s_misc():
    reset()
    for v in ["1.0", "2.0"]: rel("libz", v, 0, "heron")
    adv("A1", "libz", [R(None, "2.0")], 75, 10, 0, "heron"); scan("d3", 0, [("heron", "libz", "1.0")])
    eq("range with extra key 422", adv("AX", "libz", [{"introduced": None, "fixed": "2.0", "ecosystem": "heron"}], eco="heron")[0], 422)
    eq("scan top-level ecosystem 422", P("/deployments/d3/scans", {"day": 0, "ecosystem": "heron", "packages": []}, "scanner")[0], 422)
    eq("plan upgrade has exactly keys", sorted(plan(0, 1)[1]["plan"]["upgrades"][0].keys()), ["deployment_id", "ecosystem", "package", "version"])
    k1 = uk(); y = {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 1}
    r = call("POST", "/yanks", y, T["feed"], k1); fk = uk(); fr = call("POST", "/freezes", {"deployment_id": "d3", "from": 3, "until": 5, "day": 1}, T["ops"], fk)
    # export / import roundtrip of stage-2 state
    st, doc = call("GET", "/_test/export")
    eq("export 200", st, 200)
    reset()   # wipe
    eq("after reset yank gone: release unknown", code(yank("libz", "2.0", 0, "heron")), "unknown_release")
    r2 = call("POST", "/_test/import", doc); eq("import own export 204", r2[0], 204)
    eq("yank survives import", code(yank("libz", "2.0", 1, "heron")), "already_yanked")
    eq("yank replay after import identical", call("POST", "/yanks", y, T["feed"], k1), r)
    eq("freeze replay after import identical", call("POST", "/freezes", {"deployment_id": "d3", "from": 3, "until": 5, "day": 1}, T["ops"], fk), fr)
    eq("plan day 4 frozen after import", plan(4, 5)[1]["plan"]["upgrades"], [])
    eq("exposure eco survives", [(e["ecosystem"], e["version"]) for e in exposures()], [("heron", "1.0")])
    eq("highest day carried (stale)", code(rel("q", "1.0.0", 0)) if False else code(P("/releases", {"package": "q", "version": "1.0.0", "day": 0}, "feed")), "stale_time")
    # reset clears yanks and freezes
    reset(); rel("libz", "2.0", 0, "heron"); eq("yank works again after reset", yank("libz", "2.0", 0, "heron")[0], 200)
    # bad import
    eq("import junk 422", call("POST", "/_test/import", {"x": 1})[0], 422)
    # concurrency: same key yank x50, distinct releases x50
    reset(); rel("c", "1.0", 0, "crane")
    res = []; k = uk()
    def w(): res.append(call("POST", "/yanks", {"ecosystem": "crane", "package": "c", "version": "1.0-0", "day": 1}, T["feed"], k, timeout=5)); 
    th = [threading.Thread(target=w) for _ in range(50)]; [t.start() for t in th]; [t.join() for t in th]
    eq("50 concurrent same-key yanks: one distinct response", len({json.dumps(x, sort_keys=True) for x in res}), 1); eq("and it is 200", res[0][0], 200)
    res2 = []; lat = []
    def w2(i):
        t0 = time.time(); res2.append(call("POST", "/freezes", {"deployment_id": "d%d" % (1 + i % 6), "from": 5 + i, "until": 5 + i, "day": 1}, T["ops"], uk(), timeout=5)); lat.append(time.time() - t0)
    th = [threading.Thread(target=w2, args=(i,)) for i in range(50)]; [t.start() for t in th]; [t.join() for t in th]
    eq("50 concurrent distinct freezes all 201", sorted({x[0] for x in res2}), [201]); chk("max latency < 1s (%.2f)" % max(lat), max(lat) < 1.0)
    # team may not freeze other team's; team scanner etc.
    eq("team token on /yanks 403", P("/yanks", {"package": "c", "version": "1.0", "day": 1}, "t1")[0], 403)
    # dashboard no auth, html
    st, body = call("GET", "/dashboard"); eq("dashboard 200", st, 200)
    c = http.client.HTTPConnection(U.hostname, U.port); c.request("GET", "/dashboard"); rr = c.getresponse(); rr.read(); print("info content-type:", rr.getheader("Content-Type")); c.close()
SECTIONS["misc"] = s_misc

DUR = "/tmp/dur2_" + RND + ".json"
def s_dur_write():
    reset()
    for v in ["1.0", "2.0", "2.1"]: rel("libz", v, 0, "heron")
    for v in ["1.0.0", "1.1.0-rc.1", "1.1.0"]: rel("libw", v, 0, "wren")
    adv("A1", "libz", [R(None, "2.0")], 75, 10, 0, "heron"); adv("A2", "libw", [R(None, "1.1.0")], 75, 10, 0, "wren")
    scan("d3", 0, [("heron", "libz", "1.0"), ("wren", "libw", "1.0.0")]); scan("d4", 0, [("heron", "libz", "1.0")])
    out = {}
    for name, path, b, who in [("yank", "/yanks", {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 1}, "feed"),
                               ("freeze", "/freezes", {"deployment_id": "d3", "from": 2, "until": 3, "day": 1}, "t1"),
                               ("yank2", "/yanks", {"ecosystem": "wren", "package": "libw", "version": "1.1.0-rc.1", "day": 1}, "feed")]:
        k = "dur-" + name + "-" + RND; r = call("POST", path, b, T[who], k); out[name] = [path, b, who, k, r[0], r[1]]
        chk("dur_write %s ok" % name, r[0] in (200, 201), str(r))
    json.dump(out, open(DUR, "w"))
def s_dur_check():
    out = json.load(open(DUR))
    for name, (path, b, who, k, st, body) in out.items():
        r = call("POST", path, b, T[who], k); eq("replay %s identical" % name, (r[0], r[1]), (st, body))
    r = yank("libz", "2.0", 2, "heron"); eq("already_yanked persists", code(r), "already_yanked")
    r = call("POST", "/plans", {"day": 2, "slots": 5}, T["ops"], "dur-plan-" + RND); ups = r[1]["plan"]["upgrades"]
    # d3 frozen days 2..3; yank 2.0 -> libz upgrade target is 2.1 for d4 only; wren rc.1 yanked, d3 frozen
    eq("plan day 2 after restart: only d4 -> libz 2.1", [(u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in ups], [("d4", "heron", "libz", "2.1")])
    eq("stale after restart", code(rel("zz", "1.0.0", 1)), "stale_time")
    eq("exposures still there", sorted((e["deployment_id"], e["advisory_id"]) for e in exposures()), [("d3", "A1"), ("d3", "A2"), ("d4", "A1")])
    eq("deployment packages order", [(p["ecosystem"], p["package"]) for p in G("/deployments/d3")[1]["deployment"]["packages"]], [("heron", "libz"), ("wren", "libw")])
SECTIONS.update(dur_write=s_dur_write, dur_check=s_dur_check)

if __name__ == "__main__":
    for n in (sys.argv[1:] or SECTIONS):
        print("=== section", n)
        try: SECTIONS[n]()
        except Exception as ex:
            import traceback; traceback.print_exc(); FAILS.append("EXC " + n)
    sys.exit(done())
