import os, subprocess, time, signal, json
from p2lib import *
reset([{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]}])
rel("libz","1.0.0"); rel("libz","1.1.0"); rel("libz","1.2.0")
adv("A1", "libz", [R(None, "1.1.0")], sev=90, day=1)
scan("d1", 10, [(None, "libz", "1.1.0")]); scan("d1", 4, [(None, "libz", "1.0.0")])
P("/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 30, "day": 5}, "t1")
P("/advisories/A1/amendments", {"day": 11, "severity": 20}, "feed")
def snap():
    return [json.dumps([G(p)[1] for p in ["/exposures?as_of=%d&known=%d" % (a, k) for a in (4, 6, 10) for k in (10, 11)] + ["/summary?as_of=6", "/summary", "/advisories/A1", "/deployments/d1"]], sort_keys=True)]
before = snap(); print(before[0][:300])
pid = int(open("/tmp/rv4/pid").read())
os.kill(pid, signal.SIGKILL); time.sleep(0.5)
p = subprocess.Popen(["python3", "app.py"], cwd="/tmp/rv4/stage-4", env=dict(os.environ, PORT="18081", DATA_DIR="/tmp/rv4/data3"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
open("/tmp/rv4/pid", "w").write(str(p.pid)); time.sleep(1.5)
after = snap(); eq("state identical after SIGKILL+restart", before, after)
exp = call("GET", "/_test/export", None, T["ops"]); print("export", exp[0], list(exp[1])[:5] if isinstance(exp[1], dict) else exp[1])
exp = exp[1] if exp[0] == 200 else call("GET", "/_test/export")[1]
r = call("POST", "/_test/import", exp); print("re-import own export", r[0])
eq("after re-import identical", before, snap())
print(done())
