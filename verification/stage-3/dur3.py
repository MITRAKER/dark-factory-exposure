import os, sys, subprocess, tempfile, time, json, signal
os.environ["EXPO_BASE"] = "http://127.0.0.1:18312"
from p2lib import *
tmp = tempfile.mkdtemp(); APP = sys.argv[1]
def start():
    p = subprocess.Popen([sys.executable, "-I", APP], env=dict(os.environ, PORT="18312", DATA_DIR=tmp), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try: 
            if call("GET", "/health")[0] == 200: return p
        except Exception: time.sleep(0.2)
    raise SystemExit("no start")
p = start()
def rq(p, i=None, f=None): return {"package": p, "range": {"introduced": i, "fixed": f}}
reset([{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]}])
for pk, v, rr in [("libz","1.0.0",[]),("libz","1.1.0",[]),("api","1.0.0",[rq("libz",None,"1.1.0")]),("api","2.0.0",[rq("libz","1.1.0")])]:
    assert P("/releases", {"package": pk, "version": v, "day": 0, "ecosystem": "wren", "requires": rr}, "feed", "rel-"+pk+v)[0] == 201
adv("A1","libz",[R(None,"1.1.0")],sev=60,day=1,eco="wren")
scan("d1", 2, [("wren","libz","1.0.0"),("wren","api","1.0.0")])
P("/deployments/d1/changes", {"day": 3, "criticality": 4}, "ops")
pl = plan(4, 3); print(pl)
scan("d1", 5, [("wren","libz","1.1.0"),("wren","api","2.0.0")])
before = {n: (G("/exposures?as_of=%d" % n)[1], G("/summary?as_of=%d" % n)[1], G("/deployments/d1?as_of=%d" % n)[1]) for n in range(0, 6)}
rels = call("POST", "/releases", {"package": "api", "version": "2.0.0", "day": 5, "ecosystem": "wren"}, T["feed"], "rel-api2.0.0")
p.send_signal(signal.SIGKILL); p.wait(); p = start()
after = {n: (G("/exposures?as_of=%d" % n)[1], G("/summary?as_of=%d" % n)[1], G("/deployments/d1?as_of=%d" % n)[1]) for n in range(0, 6)}
eq("as_of identical after SIGKILL restart", before, after)
eq("release replay identical (requires kept)", call("POST", "/releases", {"package": "api", "version": "2.0.0", "day": 5, "ecosystem": "wren"}, T["feed"], "rel-api2.0.0"), rels)
print(rels)
r = P("/releases", {"package": "api", "version": "2.0.0", "day": 5, "ecosystem": "wren"}, "feed"); eq("already_released", code(r), "already_released")
eq("summary as_of 6 rejected? highest day 5", G("/summary?as_of=6")[0], 422)
p.terminate(); sys.exit(done())
