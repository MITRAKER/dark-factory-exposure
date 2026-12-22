import os, json
from p2lib import *
import p2lib
S3 = "http://127.0.0.1:18082"; S4 = "http://127.0.0.1:18081"
def at(base):
    p2lib.BASE = base; p2lib.U = p2lib.urllib.parse.urlparse(base)
at(S3)
DW = [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]}]
reset(DW)
for v in ["1.0.0", "1.1.0"]: rel("libz", v)
adv("A1", "libz", [R(None, "1.1.0")], sev=75, day=2)
scan("d1", 10, [(None, "libz", "1.0.0")])
first = P("/releases", {"package": "x", "version": "1.0.0", "day": 12}, "feed", "same-key"); print("resp", first)
r = G("/_test/export", "ops"); print("export", r[0]); exp = r[1] if r[0] == 200 else call("GET", "/_test/export")[1]
at(S4)
r = call("POST", "/_test/import", exp); print("import ->", r[0], str(r[1])[:200])
eq("import ok", r[0] in (200, 204), True)
# tokens kept from export
tk = exp.get("tokens", {}) if isinstance(exp, dict) else {}
print("export keys", list(exp)[:12])
T["feed"] = tk.get("feed", T["feed"]); T["ops"] = tk.get("ops", T["ops"]); T["scanner"] = tk.get("scanner", T["scanner"]); T["t1"] = tk.get("teams", {}).get("t1", T["t1"])
a = G("/advisories/A1"); print("A1", a)
eq("amended_day null after import", a[1]["advisory"].get("amended_day", "M"), None)
eq("withdrawn_day null after import", a[1]["advisory"].get("withdrawn_day", "M"), None)
r = call("POST", "/releases", {"package": "x", "version": "1.0.0", "day": 12}, T["feed"], "same-key"); print("replay", r); eq("replay exact", r, first)
# highest day is 12
eq("stale scan day 11 -> 409", (scan("d1", 11, [(None, "libz", "1.0.0")])[0]), 409)
eq("scan at 12 ok", scan("d1", 12, [(None, "libz", "1.0.0")])[0], 200)
eq("known=11 -> 422", G("/exposures?as_of=5&known=11")[0], 422)
eq("known=12 ok", G("/exposures?as_of=5&known=12")[0], 200)
eq("exposure present", len(exposures()) , 1)
r = P("/advisories/A1/amendments", {"day": 13, "severity": 10}, "feed"); eq("amend after import", r[0], 200)
print(done())
