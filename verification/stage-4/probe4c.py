from p2lib import *
reset([{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0,1,2,3,4,5,6]}])
rel("libz","1.0.0"); rel("libz","1.1.0")
adv("A1", "libz", [R(None, "1.1.0")], sev=90, day=1)
scan("d1", 2, [(None, "libz", "1.0.0")])
print(plan(3,1))
print(P("/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 10, "day": 3}, "t1"))
print(plan(3,1))
print(plan(4,1))
