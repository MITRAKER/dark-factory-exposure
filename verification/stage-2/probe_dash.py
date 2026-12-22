#!/usr/bin/env python3
"""Dashboard probe with a real headless browser (run with the harness venv python). EXPO_BASE=... python probe_dash.py"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p2lib import *
from playwright.sync_api import sync_playwright

deps = [{"deployment_id": "dep:1.x", "team_id": "t1", "criticality": 5, "windows": [0]}, {"deployment_id": "d2", "team_id": "t1", "criticality": 3, "windows": [0]}]
for i in range(30): deps.append({"deployment_id": "e%02d" % i, "team_id": "t2", "criticality": 4, "windows": [0, 1]})
reset(deps)
rel("libz", "1.0", 0, "heron"); rel("libz", "9.0", 0, "heron"); rel("libw", "1.0.0", 0, "wren"); rel("libw", "2.0.0", 0, "wren"); rel("libc", "1.0-1", 0, "crane"); rel("libc", "2.0", 0, "crane"); rel("libp", "1.0.0", 0); rel("libp", "2.0.0", 0)
adv("A_1", "libz", [R(None, "9.0")], 95, 10, 0, "heron")      # exploited later (sev 95: fix_by +7)
adv("B2", "libw", [R(None, "2.0.0")], 50, 10, 0, "wren")
adv("C3", "libc", [R(None, "2.0")], 10, 10, 0, "crane")
adv("P4", "libp", [R(None, "2.0.0")], 80, 10, 0)
P("/advisories/A_1/exploited", {"day": 1}, "feed")
scan("dep:1.x", 1, [("heron", "libz", "1.0"), ("wren", "libw", "1.0.0")])
scan("d2", 1, [("wren", "libw", "1.0.0"), ("crane", "libc", "1.0-1")])
for i in range(30): scan("e%02d" % i, 1, [(None, "libp", "1.0.0"), ("wren", "libw", "1.0.0")])
# make the clock pass fix_by of B2? opened day 1 + 90; A_1 +7=8; make day 20 -> A_1 overdue(exploited anyway). Add overdue-not-exploited: P4 sev80 -> +30 => day 31.
rel("libp", "3.0.0", 40)   # raises highest day to 40 -> P4 overdue (fix_by 31); B2 fix_by 91 open
summary = G("/summary")[1]; print("summary", summary)
allx = exposures(); print("exposures total", len(allx))
first50 = G("/exposures?limit=50")[1]["exposures"]
html = call("GET", "/dashboard")
chk("dashboard 200 no token", html[0] == 200)
src = html[1] if isinstance(html[1], str) else (html[1] or b"").decode("utf8", "replace") if isinstance(html[1], bytes) else json.dumps(html[1])
hosts = re.findall(r"(?:src|href|action)\s*=\s*[\"']?(https?:)?//[^\"' >]+", src, re.I) + re.findall(r"https?://[^\s\"'<>)]+", src)
chk("no external http(s) URLs in HTML source", not [h for h in re.findall(r"https?://[^\s\"'<>)]+", src) if "127.0.0.1" not in h and "localhost" not in h], str(re.findall(r"https?://[^\s\"'<>)]+", src)))
tid = lambda n: '[data-testid="%s"]' % n
with sync_playwright() as pw:
    b = pw.chromium.launch(); ctx = b.new_context(base_url=BASE); page = ctx.new_page()
    reqs = []; page.on("request", lambda r: reqs.append(r.url))
    page.goto("/dashboard")
    for n in ["dashboard-token", "dashboard-open", "dashboard-refresh", "exposures-ecosystem"]:
        chk("present " + n, page.locator(tid(n)).count() >= 1)
    chk("before open: no summary visible", not any(page.locator(tid(n)).count() and page.locator(tid(n)).first.is_visible() for n in ["summary-day", "summary-open-exposures", "summary-overdue", "summary-exploited-open", "summary-risk"]))
    chk("before open: no exposure row visible", not any(l.is_visible() for l in page.locator('[data-testid^="exposure-"]').all()))
    chk("before open: no error visible", page.locator(tid("dashboard-error")).count() == 0 or not page.locator(tid("dashboard-error")).first.is_visible())
    def opened(token):
        page.fill(tid("dashboard-token"), token); page.click(tid("dashboard-open"))
        page.locator("%s:visible, %s:visible" % (tid("summary-day"), tid("dashboard-error"))).first.wait_for(timeout=5000)
    # wrong token
    opened("nope-" + RND)
    chk("wrong token: error visible w/ message", page.locator(tid("dashboard-error")).is_visible() and page.locator(tid("dashboard-error")).inner_text().strip() != "")
    chk("wrong token: no fleet", not page.locator(tid("summary-day")).count() or not page.locator(tid("summary-day")).first.is_visible())
    chk("wrong token: no rows visible", not any(l.is_visible() for l in page.locator('[data-testid^="exposure-"]').all()))
    opened(T["t1"])   # a team token
    chk("team token: error visible", page.locator(tid("dashboard-error")).is_visible())
    chk("team token: no fleet", not any(l.is_visible() for l in page.locator('[data-testid^="summary-"], [data-testid^="exposure-"]').all()))
    opened(T["ops"])
    chk("ops: error not visible", page.locator(tid("dashboard-error")).count() == 0 or not page.locator(tid("dashboard-error")).first.is_visible())
    for k, n in [("day", "summary-day"), ("open_exposures", "summary-open-exposures"), ("overdue", "summary-overdue"), ("exploited_open", "summary-exploited-open"), ("risk", "summary-risk")]:
        txt = page.locator(tid(n)).inner_text().strip(); eq("%s shows %s" % (n, summary[k]), txt, str(summary[k]))
    rows = page.locator(tid("exposures")).locator(":scope > *").all()
    eq("exposures container children == 50 rows", len(rows), 50)
    ids = [r.get_attribute("data-testid") for r in rows]
    eq("rows in /exposures order (first 50)", ids, ["exposure-%s/%s" % (e["deployment_id"], e["advisory_id"]) for e in first50])
    bad = 0
    for e in first50:
        base = "exposure-%s/%s" % (e["deployment_id"], e["advisory_id"])
        def tx(suffix): return page.locator('[data-testid="%s%s"]' % (base, suffix)).inner_text().strip()
        want_state = "exploited" if e["exploited"] else "overdue" if e["overdue"] else "open"
        got = (tx("-package"), tx("-version"), tx("-due"), tx("-state"))
        want = ("%s %s" % (e["ecosystem"], e["package"]), e["version"], str(e["fix_by"]), want_state)
        if got != want: bad += 1; print("ROW MISMATCH", base, got, want)
    eq("row fields all match", bad, 0)
    states = {page.locator('[data-testid="%s-state"]' % ("exposure-%s/%s" % (e["deployment_id"], e["advisory_id"]))).inner_text().strip() for e in first50}
    print("states seen", states)
    # ecosystem select
    opts = page.locator(tid("exposures-ecosystem") + " option").evaluate_all("els => els.map(e => e.value)")
    eq("select option values", opts, ["", "plain", "wren", "heron", "crane"])
    for eco in ["heron", "crane", "plain", "wren", ""]:
        page.select_option(tid("exposures-ecosystem"), eco)
        want = G("/exposures?limit=50" + ("&ecosystem=" + eco if eco else ""))[1]["exposures"]
        page.wait_for_timeout(600)
        got = [r.get_attribute("data-testid") for r in page.locator(tid("exposures")).locator(":scope > *").all()]
        eq("filter %r rows" % eco, got, ["exposure-%s/%s" % (e["deployment_id"], e["advisory_id"]) for e in want])
    page.select_option(tid("exposures-ecosystem"), "crane")
    # refresh keeps token + filter and picks up new data
    scan("d2", 40, [("wren", "libw", "1.0.0"), ("crane", "libc", "2.0")])   # closes crane exposure
    page.click(tid("dashboard-refresh")); page.wait_for_timeout(800)
    eq("refresh keeps filter", page.locator(tid("exposures-ecosystem")).input_value(), "crane")
    eq("refresh updated: crane exposures", [r.get_attribute("data-testid") for r in page.locator(tid("exposures")).locator(":scope > *").all()], ["exposure-%s/%s" % (e["deployment_id"], e["advisory_id"]) for e in G("/exposures?limit=50&ecosystem=crane")[1]["exposures"]])
    eq("refresh updated summary", page.locator(tid("summary-open-exposures")).inner_text().strip(), str(G("/summary")[1]["open_exposures"]))
    eq("token kept in input", page.locator(tid("dashboard-token")).input_value(), T["ops"])
    chk("no error after refresh", page.locator(tid("dashboard-error")).count() == 0 or not page.locator(tid("dashboard-error")).first.is_visible())
    # after a bad token, error again and fleet gone
    page.fill(tid("dashboard-token"), "bad-" + RND); page.click(tid("dashboard-open")); page.wait_for_timeout(800)
    chk("bad after good: error visible", page.locator(tid("dashboard-error")).is_visible())
    chk("bad after good: fleet hidden", not any(l.is_visible() for l in page.locator('[data-testid^="summary-"], [data-testid^="exposure-"]').all()))
    # fresh page, empty token
    page.goto("/dashboard"); page.click(tid("dashboard-open")); page.wait_for_timeout(800)
    chk("empty token: error visible", page.locator(tid("dashboard-error")).is_visible())
    ext = [u for u in reqs if not u.startswith(BASE) and not u.startswith("data:")]
    chk("no request to any other host", not ext, str(ext))
    print("requests:", sorted(set(u.replace(BASE, "") for u in reqs)))
    b.close()
sys.exit(done())
