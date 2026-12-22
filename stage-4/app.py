"""Exposure service, stage 4 (amendments, withdrawals, late scans, `known`, accepted risk). Standard library only.

Stage 4 design: exposures are no longer maintained incrementally. The State keeps a TIMELINE (every
scan of every deployment, every published/amended/withdrawn event of every advisory, each stamped
(day, acceptance sequence)) and ensure() recomputes the open exposures from it when a read needs
them (cached until the next change). That gives "by moment" semantics for free, including late scans.
as_of / known views replay the journalled requests (subset by day / by acceptance prefix).

Design notes (for the next developer):
* All state lives in memory (class State) and is made durable by an append-only journal
  (DATA_DIR/journal.log). Every request that changes anything is turned into a list of
  deterministic "ops" plus an optional idempotency record; the record is appended and
  fsynced BEFORE the response is sent. Start-up replays the journal with the same
  apply function, so replay == live behaviour.
* reset/import write a fresh journal (one snapshot line) with an atomic rename.
* One global lock serialises every request: writes are consistent, a concurrent duplicate
  Idempotency-Key cannot apply twice. Handlers are O(small) so 50 in flight stays < 1 s.
"""
import copy
import json
import os
import re
import sys
import threading
import time
from functools import lru_cache
from bisect import bisect_left, bisect_right, insort
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
INT_RE = re.compile(r"[0-9]+")
ECOSYSTEMS = ("plain", "wren", "heron", "crane")
PK_RE = re.compile(r"(plain|wren|heron|crane)/[a-z0-9][a-z0-9-]{0,63}")

# ---- versions. parse_version(eco, text) -> a comparable key, or None when the text is not a
# version of that ecosystem. Two texts are "the same version" exactly when their keys are equal
# (==), and the keys order (<) as the ecosystem orders versions.
_N = r"(?:0|[1-9][0-9]{0,8})"
_PLAIN = re.compile("(%s)\\.(%s)\\.(%s)" % (_N, _N, _N))
_IDS = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"
_WREN = re.compile("(%s)\\.(%s)\\.(%s)(?:-(%s))?(?:\\+(%s))?" % (_N, _N, _N, _IDS, _IDS))
_HERON = re.compile("(?:(%s)!)?(%s(?:\\.%s){0,4})(?:(a|b|rc)(%s)|\\.(post|dev)(%s))?" % (_N, _N, _N, _N, _N))
_CRANE = re.compile("(?:(%s):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?" % _N)
_DIGITS = re.compile(r"[0-9]+")
_NUM = re.compile(_N)
_HSUF = {"dev": 0, "a": 1, "b": 2, "rc": 3, "": 4, "post": 5}


def _wren(t):
    m = _WREN.fullmatch(t)
    if not m:
        return None
    pre = ()
    if m.group(4) is None:
        pk = (1,)
    else:
        ids = []
        for x in m.group(4).split("."):
            if _DIGITS.fullmatch(x):
                if not _NUM.fullmatch(x):
                    return None
                ids.append((1, int(x)))  # numeric is NEWER than alphanumeric (spec)
            else:
                ids.append((0, x))
        pk = (0, tuple(ids))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pk)


def _heron(t):
    m = _HERON.fullmatch(t)
    if not m:
        return None
    rel = [int(x) for x in m.group(2).split(".")]
    while rel and rel[-1] == 0:
        rel.pop()  # shorter release = followed by zeros
    if m.group(3):
        suf, num = m.group(3), int(m.group(4))
    elif m.group(5):
        suf, num = m.group(5), int(m.group(6))
    else:
        suf, num = "", 0
    return (int(m.group(1) or 0), tuple(rel), _HSUF[suf], num)


_PAD = ((0,), 0)


def _cmp_pairs(a, b):
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else _PAD
        y = b[i] if i < len(b) else _PAD
        if x != y:
            return -1 if x < y else 1
    return 0


class PartKey(tuple):
    """A crane upstream/revision part: pairs (non-digit run key, digit run value), with the
    shorter part padded by empty runs when compared. Trailing empty pairs are stripped so ==
    (tuple equality) means 'same'."""
    __slots__ = ()

    def __lt__(self, o):
        return _cmp_pairs(self, o) < 0

    def __le__(self, o):
        return _cmp_pairs(self, o) <= 0

    def __gt__(self, o):
        return _cmp_pairs(self, o) > 0

    def __ge__(self, o):
        return _cmp_pairs(self, o) >= 0


def _crane_part(s):
    pairs = []
    i, n = 0, len(s)
    while i < n:
        j = i
        while j < n and not ("0" <= s[j] <= "9"):
            j += 1
        k = j
        while k < n and "0" <= s[k] <= "9":
            k += 1
        w = []
        for c in s[i:j]:
            w.append(-1 if c == "~" else 1000 if c == "." else 1001 if c == "+" else ord(c))
        w.append(0)
        pairs.append((tuple(w), int(s[j:k]) if k > j else 0))
        i = k
    while pairs and pairs[-1] == _PAD:
        pairs.pop()
    return PartKey(pairs)


def _crane(t):
    m = _CRANE.fullmatch(t)
    if not m:
        return None
    up, rev = m.group(2), m.group(3) if m.group(3) is not None else "0"
    for part in (up, rev):
        for r in _DIGITS.findall(part):
            if len(r) > 9:
                return None
    return (int(m.group(1) or 0), _crane_part(up), _crane_part(rev))


def _plain(t):
    m = _PLAIN.fullmatch(t)
    return None if not m else (int(m.group(1)), int(m.group(2)), int(m.group(3)))


_PARSERS = {"plain": _plain, "wren": _wren, "heron": _heron, "crane": _crane}


@lru_cache(maxsize=None)
def parse_version(eco, t):
    if len(t) > 64:
        return None
    return _PARSERS[eco](t)


def vk(eco, t):
    return parse_version(eco, t)


DATA_DIR = os.environ.get("DATA_DIR", "/data")
JOURNAL = os.path.join(DATA_DIR, "journal.log")


class ApiError(Exception):
    def __init__(self, status, code, message=""):
        self.status, self.code, self.message = status, code, message or code


@lru_cache(maxsize=None)
def vt(s):
    m = VER_RE.fullmatch(s)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def is_int(x):
    return type(x) is int


def is_day(x):
    return type(x) is int and x >= 0


def valid_version(eco, x):
    return isinstance(x, str) and parse_version(eco, x) is not None


def get_eco(obj):
    """Ecosystem of a request object; absent means plain."""
    e = obj.get("ecosystem", "plain")
    if not isinstance(e, str) or e not in ECOSYSTEMS:
        raise bad("ecosystem")
    return e


def pkey(eco, name):
    return eco + "/" + name


def bad(msg="invalid request"):
    return ApiError(422, "validation_failed", msg)


def check_keys(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise bad("object expected")
    for k in obj:
        if k not in required and k not in optional:
            raise bad("unknown field " + str(k)[:40])
    for k in required:
        if k not in obj:
            raise bad("missing field " + k)


def validate_config(body):
    """Validate a reset body; returns the body (already a plain JSON structure)."""
    check_keys(body, ["teams", "deployments", "feed_token", "scanner_token", "ops_token"])
    tokens = []
    for k in ("feed_token", "scanner_token", "ops_token"):
        if not isinstance(body[k], str) or not body[k]:
            raise bad(k)
        tokens.append(body[k])
    teams = body["teams"]
    if not isinstance(teams, list):
        raise bad("teams")
    team_ids = set()
    for t in teams:
        check_keys(t, ["team_id", "token"])
        if not isinstance(t["team_id"], str) or not ID_RE.fullmatch(t["team_id"]):
            raise bad("team_id")
        if not isinstance(t["token"], str) or not t["token"]:
            raise bad("token")
        if t["team_id"] in team_ids:
            raise bad("duplicate team")
        team_ids.add(t["team_id"])
        tokens.append(t["token"])
    if len(set(tokens)) != len(tokens):
        raise bad("tokens must be unique")
    deps = body["deployments"]
    if not isinstance(deps, list):
        raise bad("deployments")
    dep_ids = set()
    for d in deps:
        check_keys(d, ["deployment_id", "team_id", "criticality", "windows"])
        if not isinstance(d["deployment_id"], str) or not ID_RE.fullmatch(d["deployment_id"]):
            raise bad("deployment_id")
        if d["deployment_id"] in dep_ids:
            raise bad("duplicate deployment")
        dep_ids.add(d["deployment_id"])
        if not isinstance(d["team_id"], str) or d["team_id"] not in team_ids:
            raise bad("team_id")
        validate_crit(d["criticality"])
        validate_windows(d["windows"])
    return body


def validate_crit(c):
    if not is_int(c) or not 1 <= c <= 5:
        raise bad("criticality")


def validate_windows(w):
    if not isinstance(w, list) or not w or len(set(w)) != len(w):
        raise bad("windows")
    for x in w:
        if not is_int(x) or not 0 <= x <= 6:
            raise bad("windows")


def fix_days(severity):
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def in_ranges(eco, ranges, ver):
    v = vk(eco, ver)
    for r in ranges:
        if (r["introduced"] is None or v >= vk(eco, r["introduced"])) and \
           (r["fixed"] is None or v < vk(eco, r["fixed"])):
            return True
    return False


def adv_pkey(adv):
    return adv["ecosystem"] + "/" + adv["package"]


def convert_v1(st):
    """Turn the state of a stage-1 export (every package in plain) into the stage-2 layout."""
    if not isinstance(st, dict):
        raise ValueError
    out = dict(st)
    out["deployments"] = {}
    for did, d in st["deployments"].items():
        d = dict(d)
        d["packages"] = {"plain/" + p: v for p, v in d["packages"].items()}
        out["deployments"][did] = d
    out["releases"] = {"plain/" + p: v for p, v in st["releases"].items()}
    out["advisories"] = {}
    for aid, a in st["advisories"].items():
        a = dict(a)
        a["ecosystem"] = "plain"
        out["advisories"][aid] = a
    plans = {}
    for k, pl in st["plans"].items():
        pl = dict(pl)
        pl["upgrades"] = [{"deployment_id": u["deployment_id"], "ecosystem": "plain",
                           "package": u["package"], "version": u["version"]}
                          for u in pl["upgrades"]]
        plans[k] = pl
    out["plans"] = plans
    out["yanks"] = {}
    out["freezes"] = {}
    return out


def reqs_of(st, pk, ver):
    if not st.has_req:
        return ()
    return st.reqs.get(pk, {}).get(vk(pk.split("/", 1)[0], ver), ())


def req_holds(eco, lo, hi, v):
    if v is None:
        return False
    k = vk(eco, v)
    return (lo is None or k >= lo) and (hi is None or k < hi)


def violations(st, pkgs, upgraded):
    """Rule 3, third sentence: with `pkgs` the deployment's packages after the upgrades in
    `upgraded`, the (a, b) pairs where a's requirement on b does not hold although a or b is
    upgraded."""
    out = []
    if not st.has_req:
        return out
    for q, ver in pkgs.items():
        rs = reqs_of(st, q, ver)
        if not rs:
            continue
        eco = q.split("/", 1)[0]
        qu = q in upgraded
        for r, lo, hi in rs:
            if (qu or r in upgraded) and not req_holds(eco, lo, hi, pkgs.get(r)):
                out.append((q, r))
    return out


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        self.feed_token = cfg["feed_token"]
        self.scanner_token = cfg["scanner_token"]
        self.ops_token = cfg["ops_token"]
        self.team_tokens = {t["team_id"]: t["token"] for t in cfg["teams"]}
        self.held = set(self.team_tokens.values()) | {self.feed_token, self.scanner_token, self.ops_token}
        self.deployments = {
            d["deployment_id"]: {"deployment_id": d["deployment_id"], "team_id": d["team_id"],
                                 "criticality": d["criticality"], "windows": list(d["windows"]),
                                 "packages": {}, "last_scan_day": None}
            for d in cfg["deployments"]}
        # a package key is "<ecosystem>/<name>" (names have no "/"): plain string order of the
        # key equals the order "ecosystem, then name" because no ecosystem name prefixes another
        self.releases = {}      # pk -> {version text: day}
        self.rel_keys = {}      # pk -> sorted [version key]
        self.rel_texts = {}     # pk -> [version text] parallel to rel_keys
        self.yanks = {}         # pk -> {version text as released: day}
        self.yanked = {}        # pk -> {version key}
        self.freezes = {}       # deployment_id -> [[from, until]]
        self.advisories = {}    # id -> advisory dict
        self.adv_by_pkg = {}    # pk -> [advisory_id]
        self.deps_by_pkg = {}   # pk -> set(deployment_id)
        self.exposures = {}     # (dep, adv) -> [opened_day, fix_by]
        self.exp_keys = []      # sorted list of (dep, adv)
        self.plans = {}         # day -> plan dict
        self.idem = {}          # scope -> key -> [fingerprint, status, body]
        self.highest = 0
        self.token_index = {}
        # stage 3: requirements per release, history for as_of
        self.req_text = {}      # pk -> {version text: [[package name, introduced, fixed]]}
        self.reqs = {}          # pk -> {version key: [(required pk, lo key|None, hi key|None)]}
        self.has_req = False
        self.base = None        # json snapshot the history starts from (reset or import)
        self.hist = []          # [[day, ops]] of every accepted request since base
        self.min_as_of = 0
        self.asof_cache = {}
        # stage 4
        self.nreq = 0           # accepted requests so far (the sequence stamp of the next is nreq+1)
        self.scans = {}         # did -> sorted [(day, seq, {pk: version})]
        self.scans_by_pkg = {}  # pk -> set(did)
        self.adv_ev = {}        # aid -> [(day, seq, kind pub|amend|wd, ranges|None)]
        self.accepts = {}       # (did, aid) -> [(from, until)]
        self.accept_list = []
        self.base_open = {}     # (did, aid) -> opened_day of exposures that came with an import
        self.floor = 0          # highest day of an imported earlier-stage document
        self._exp_ok = False
        self.reindex_tokens()

    # ---- token lookup
    def reindex_tokens(self):
        idx = {self.feed_token: ("feed", None), self.scanner_token: ("scanner", None),
               self.ops_token: ("ops", None)}
        for t, tok in self.team_tokens.items():
            idx[tok] = ("team", t)
        self.token_index = idx

    # ---- serialisation
    def to_json(self, full=True):
        out = self._to_json()
        out["requires"] = self.req_text
        out["floor"] = self.floor
        out["timeline"] = {
            "nreq": self.nreq,
            "scans": {d: [[a, b, c] for a, b, c in v] for d, v in self.scans.items()},
            "adv_ev": {a: [list(e) for e in v] for a, v in self.adv_ev.items()},
            "accepts": [list(x) for x in self.accept_list],
            "base_open": [[d, a, o] for (d, a), o in self.base_open.items()]}
        if full:
            out["base"] = self.base
            out["hist"] = self.hist
            out["min_as_of"] = self.min_as_of
        return out

    def _to_json(self):
        self.ensure()
        return {
            "reset": self.cfg,
            "tokens": {"feed": self.feed_token, "scanner": self.scanner_token,
                       "ops": self.ops_token, "teams": self.team_tokens},
            "held": sorted(self.held),
            "deployments": self.deployments,
            "releases": self.releases,
            "yanks": self.yanks,
            "freezes": self.freezes,
            "advisories": self.advisories,
            "exposures": [[d, a, self.exposures[(d, a)][0], self.exposures[(d, a)][1]]
                          for (d, a) in self.exp_keys],
            "plans": {str(k): v for k, v in self.plans.items()},
            "idem": self.idem,
            "highest": self.highest,
        }

    @staticmethod
    def from_json(j, rebuild=False):
        cfg = validate_config(j["reset"])
        s = State(cfg)
        tk = j["tokens"]
        s.feed_token, s.scanner_token, s.ops_token = tk["feed"], tk["scanner"], tk["ops"]
        if not (isinstance(s.feed_token, str) and isinstance(s.scanner_token, str)
                and isinstance(s.ops_token, str)):
            raise ValueError
        if set(tk["teams"]) != set(s.team_tokens):
            raise ValueError
        s.team_tokens = {k: v for k, v in tk["teams"].items()}
        if not all(isinstance(v, str) for v in s.team_tokens.values()):
            raise ValueError
        s.held = set(j["held"])
        s.reindex_tokens()
        if set(j["deployments"]) != set(s.deployments):
            raise ValueError
        for did, d in j["deployments"].items():
            base = s.deployments[did]
            if d["team_id"] != base["team_id"]:
                raise ValueError
            validate_crit(d["criticality"])
            validate_windows(d["windows"])
            if not isinstance(d["packages"], dict):
                raise ValueError
            for p, v in d["packages"].items():
                if not PK_RE.fullmatch(p) or not valid_version(p.split("/")[0], v):
                    raise ValueError
            if d["last_scan_day"] is not None and not is_day(d["last_scan_day"]):
                raise ValueError
            base["criticality"], base["windows"] = d["criticality"], list(d["windows"])
            base["packages"] = dict(d["packages"])
            base["last_scan_day"] = d["last_scan_day"]
            for p in base["packages"]:
                s.deps_by_pkg.setdefault(p, set()).add(did)
        for p, vs in j["releases"].items():
            if not PK_RE.fullmatch(p) or not isinstance(vs, dict):
                raise ValueError
            for v, day in vs.items():
                if not valid_version(p.split("/")[0], v) or not is_day(day):
                    raise ValueError
                s.add_release(p, v, day, j.get("requires", {}).get(p, {}).get(v, ()))
        for p, vs in j["yanks"].items():
            if not PK_RE.fullmatch(p) or not isinstance(vs, dict):
                raise ValueError
            for v, day in vs.items():
                if v not in s.releases.get(p, {}) or not is_day(day):
                    raise ValueError
                s.add_yank(p, v, day)
        for did, fl in j["freezes"].items():
            if did not in s.deployments or not isinstance(fl, list):
                raise ValueError
            for fr in fl:
                if not (isinstance(fr, list) and len(fr) == 2 and is_day(fr[0]) and is_day(fr[1])):
                    raise ValueError
            s.freezes[did] = [list(fr) for fr in fl]
        for aid, a in j["advisories"].items():
            check_keys(a, ["advisory_id", "ecosystem", "package", "ranges", "severity",
                           "likelihood", "published_day", "exploited_day"],
                       ["amended_day", "withdrawn_day"])
            if a["advisory_id"] != aid:
                raise ValueError
            a.setdefault("amended_day", None)
            a.setdefault("withdrawn_day", None)
            validate_adv(a, a["published_day"])
            s.advisories[aid] = a
            s.adv_by_pkg.setdefault(adv_pkey(a), []).append(aid)
        for d, a, od, fb in j["exposures"]:
            if d not in s.deployments or a not in s.advisories or not is_day(od) or not is_int(fb):
                raise ValueError
            s.base_open[(d, a)] = od
        for k, v in j["plans"].items():
            if not is_day(int(k)) or v.get("day") != int(k):
                raise ValueError
            s.plans[int(k)] = v
        for scope, m in j["idem"].items():
            for key, ent in m.items():
                if not (isinstance(ent, list) and len(ent) == 3 and is_int(ent[1])):
                    raise ValueError
        s.idem = j["idem"]
        if not is_day(j["highest"]):
            raise ValueError
        s.highest = j["highest"]
        tl = j.get("timeline")
        if tl is not None:
            s.nreq = tl["nreq"]
            for did, v in tl["scans"].items():
                if did not in s.deployments:
                    raise ValueError
                s.scans[did] = [(a, b, c) for a, b, c in v]
                for _, _, pk in s.scans[did]:
                    for p in pk:
                        s.scans_by_pkg.setdefault(p, set()).add(did)
            for aid, v in tl["adv_ev"].items():
                s.adv_ev[aid] = [tuple(e) for e in v]
            for x in tl["accepts"]:
                s.add_accept(*x)
            s.base_open = {(d, a): o for d, a, o in tl["base_open"]}
            s.floor = j.get("floor", 0)
        else:
            # a document of stage 1-3: its own history is not kept, so the timeline starts at the
            # export: every deployment ran its packages from the start, advisories from publication
            for did, d in s.deployments.items():
                if d["packages"]:
                    s.scans[did] = [(0, 0, dict(d["packages"]))]
                    for p in d["packages"]:
                        s.scans_by_pkg.setdefault(p, set()).add(did)
            for aid, a in s.advisories.items():
                s.adv_ev[aid] = [(a["published_day"], 0, "pub", a["ranges"])]
            s.floor = j["highest"]
        if rebuild:
            return s
        if "hist" in j:
            s.base, s.hist, s.min_as_of = j["base"], j["hist"], j["min_as_of"]
        else:
            # a document of an earlier stage: its history is not known, so it reads as of its end
            s.base = copy.deepcopy(s.to_json(False))
            s.min_as_of = s.highest
        return s

    # ---- helpers
    def add_release(self, pk, ver, day, requires=()):
        eco = pk.split("/", 1)[0]
        self.releases.setdefault(pk, {})[ver] = day
        key = vk(eco, ver)
        if requires:
            self.has_req = True
            self.req_text.setdefault(pk, {})[ver] = [list(r) for r in requires]
            self.reqs.setdefault(pk, {})[key] = [
                (eco + "/" + r[0], None if r[1] is None else vk(eco, r[1]),
                 None if r[2] is None else vk(eco, r[2])) for r in requires]
        keys = self.rel_keys.setdefault(pk, [])
        i = bisect_left(keys, key)
        keys.insert(i, key)
        self.rel_texts.setdefault(pk, []).insert(i, ver)

    def find_release(self, pk, ver):
        """The released text that is the same version as `ver`, or None."""
        eco = pk.split("/", 1)[0]
        key = vk(eco, ver)
        keys = self.rel_keys.get(pk)
        if not keys:
            return None
        i = bisect_left(keys, key)
        if i < len(keys) and keys[i] == key:
            return self.rel_texts[pk][i]
        return None

    def add_yank(self, pk, ver, day):
        self.yanks.setdefault(pk, {})[ver] = day
        self.yanked.setdefault(pk, set()).add(vk(pk.split("/", 1)[0], ver))

    def frozen(self, did, day):
        for a, b in self.freezes.get(did, ()):
            if a <= day <= b:
                return True
        return False

    def add_accept(self, did, aid, frm, until):
        self.accept_list.append((did, aid, frm, until))
        self.accepts.setdefault((did, aid), []).append((frm, until))

    def accepted_until(self, key, day):
        best = None
        for frm, until in self.accepts.get(key, ()):
            if frm <= day <= until and (best is None or until > best):
                best = until
        return best

    def ensure(self):
        """Recompute the open exposures (those that hold now) from the timeline."""
        if self._exp_ok:
            return
        exps = {}
        for aid, evs in self.adv_ev.items():
            adv = self.advisories.get(aid)
            if adv is None:
                continue
            pk = adv_pkey(adv)
            eco = adv["ecosystem"]
            evs = sorted(evs, key=lambda e: (e[0], e[1]))
            sev = fix_days(adv["severity"])
            for did in self.scans_by_pkg.get(pk, ()):
                scans = self.scans[did]
                i = j = 0
                ver = None
                ranges = None
                active = False
                holding = False
                start = None
                ne, ns = len(evs), len(scans)
                while i < ne or j < ns:
                    if j >= ns or (i < ne and (evs[i][0], evs[i][1]) <= (scans[j][0], scans[j][1])):
                        e = evs[i]
                        i += 1
                        key = (e[0], e[1])
                        if e[2] == "wd":
                            active = False
                        else:
                            active = active or e[2] == "pub"
                            if e[3] is not None:
                                ranges = e[3]
                    else:
                        sc = scans[j]
                        j += 1
                        key = (sc[0], sc[1])
                        ver = sc[2].get(pk)
                    h = active and ver is not None and in_ranges(eco, ranges, ver)
                    if h and not holding:
                        start = key
                    holding = h
                if holding:
                    opened = start[0]
                    if start[1] == 0 and (did, aid) in self.base_open:
                        opened = self.base_open[(did, aid)]
                    exps[(did, aid)] = [opened, opened + sev]
        self.exposures = exps
        self.exp_keys = sorted(exps)
        self._exp_ok = True

    def holds(self, adv, ver):
        eco = adv["ecosystem"]
        v = vk(eco, ver)
        for r in adv["ranges"]:
            if (r["introduced"] is None or v >= vk(eco, r["introduced"])) and \
               (r["fixed"] is None or v < vk(eco, r["fixed"])):
                return True
        return False

    # ---- ops (deterministic; used live and for replay)
    def apply(self, op):
        kind = op[0]
        self._exp_ok = False
        seq = self.nreq + 1
        if kind == "day":
            self.nreq += 1
            if op[1] > self.highest:
                self.highest = op[1]
        elif kind == "release":
            self.add_release(op[1], op[2], op[3], op[4] if len(op) > 4 else ())
        elif kind == "yank":
            self.add_yank(op[1], op[2], op[3])
        elif kind == "freeze":
            self.freezes.setdefault(op[1], []).append([op[2], op[3]])
        elif kind == "advisory":
            a = dict(op[1])  # a copy: the op lives on in the history, the advisory gets mutated
            pk = adv_pkey(a)
            a.setdefault("amended_day", None)
            a.setdefault("withdrawn_day", None)
            self.advisories[a["advisory_id"]] = a
            self.adv_by_pkg.setdefault(pk, []).append(a["advisory_id"])
            self.adv_ev[a["advisory_id"]] = [(a["published_day"], seq, "pub", a["ranges"])]
        elif kind == "exploited":
            self.advisories[op[1]]["exploited_day"] = op[2]
        elif kind == "amend":
            a = self.advisories[op[1]]
            if op[2] is not None:
                a["ranges"] = op[2]
            if op[3] is not None:
                a["severity"] = op[3]
            a["amended_day"] = op[4]
            self.adv_ev[op[1]].append((op[4], seq, "amend", op[2]))
        elif kind == "withdraw":
            self.advisories[op[1]]["withdrawn_day"] = op[2]
            self.adv_ev[op[1]].append((op[2], seq, "wd", None))
        elif kind == "accept":
            self.add_accept(op[1], op[2], op[3], op[4])
        elif kind == "scan":
            did, pkgs, day = op[1], op[2], op[3]
            dep = self.deployments[did]
            insort(self.scans.setdefault(did, []), (day, seq, dict(pkgs)))
            for p in pkgs:
                self.scans_by_pkg.setdefault(p, set()).add(did)
            dep["packages"] = dict(self.scans[did][-1][2])
            if dep["last_scan_day"] is None or day > dep["last_scan_day"]:
                dep["last_scan_day"] = day
        elif kind == "change":
            dep = self.deployments[op[1]]
            if op[2] is not None:
                dep["criticality"] = op[2]
            if op[3] is not None:
                dep["windows"] = list(op[3])
        elif kind == "token":
            role, ident, tok = op[1], op[2], op[3]
            if role == "feed":
                self.feed_token = tok
            elif role == "scanner":
                self.scanner_token = tok
            else:
                self.team_tokens[ident] = tok
            self.held.add(tok)
            self.reindex_tokens()
        elif kind == "plan":
            self.plans[op[1]["day"]] = op[1]
        else:
            raise ValueError("bad op " + str(kind))

    def record(self, ops):
        if ops and ops[-1][0] == "day":
            self.hist.append([ops[-1][1], ops])
            self.asof_cache.clear()

    def at(self, as_of, known=None):
        """The state as it stood at the end of day `as_of` (live state when nothing is later),
        optionally as known at the end of day `known`: only the requests accepted before the first
        accepted request with a day greater than `known`."""
        cut = len(self.hist)
        if known is not None:
            for i, (d, _) in enumerate(self.hist):
                if d > known:
                    cut = i
                    break
        if (as_of is None or as_of >= self.highest) and cut == len(self.hist):
            return self
        ck = (as_of, cut)
        got = self.asof_cache.get(ck)
        if got is None:
            got = State.from_json(copy.deepcopy(self.base), rebuild=True)
            for i, (d, ops) in enumerate(self.hist):
                if i >= cut:
                    break
                if as_of is None or d <= as_of:
                    for op in ops:
                        got.apply(op)
                else:
                    # a flag accepted later can say "exploited since" an earlier day: that is
                    # known now about the earlier day
                    for op in ops:
                        if op[0] == "exploited" and op[1] in got.advisories:
                            got.apply(op)
            self.asof_cache[ck] = got
        return got

    def via(self, did, pk):
        pkgs = self.deployments[did]["packages"]
        rev = {}
        for q, ver in pkgs.items():
            for r in reqs_of(self, q, ver):
                if r[0] in pkgs and r[0] != q:
                    rev.setdefault(r[0], set()).add(q)
        seen = {pk}
        stack = [pk]
        tops = []
        while stack:
            x = stack.pop()
            ins = rev.get(x)
            if not ins:
                tops.append(x)
                continue
            for q in ins:
                if q not in seen:
                    seen.add(q)
                    stack.append(q)
        names = []
        for t in sorted(tops):
            n = t.split("/", 1)[1]
            if n not in names:
                names.append(n)
        return names

    # ---- views
    def dep_view(self, did):
        d = self.deployments[did]
        out = []
        for pk in sorted(d["packages"]):
            eco, name = pk.split("/", 1)
            out.append({"ecosystem": eco, "package": name, "version": d["packages"][pk]})
        return {"deployment_id": did, "team_id": d["team_id"], "criticality": d["criticality"],
                "windows": list(d["windows"]), "packages": out,
                "last_scan_day": d["last_scan_day"]}

    def exp_view(self, key, day=None):
        if day is None:
            day = self.highest
        did, aid = key
        opened, fix_by = self.exposures[key]
        adv = self.advisories[aid]
        au = self.accepted_until(key, day)
        return {"deployment_id": did, "advisory_id": aid, "ecosystem": adv["ecosystem"],
                "package": adv["package"],
                "version": self.deployments[did]["packages"][adv_pkey(adv)],
                "opened_day": opened, "fix_by": fix_by,
                "exploited": adv["exploited_day"] is not None and adv["exploited_day"] <= day,
                "overdue": day > fix_by and au is None, "accepted_until": au,
                "via": self.via(did, adv_pkey(adv))}

    def weight(self, key, day):
        did, aid = key
        adv = self.advisories[aid]
        fix_by = self.exposures[key][1]
        if self.accepted_until(key, day) is not None:
            return 0
        w = self.deployments[did]["criticality"] * adv["severity"]
        if adv["exploited_day"] is not None and adv["exploited_day"] <= day:
            w *= 10
        if day > fix_by:
            w *= 5
        return w


def validate_adv(body, day):
    """Shared advisory field validation (body for POST has advisory_id.. + day)."""
    if not isinstance(body["advisory_id"], str) or not ID_RE.fullmatch(body["advisory_id"]):
        raise bad("advisory_id")
    eco = get_eco(body)
    if not isinstance(body["package"], str) or not PKG_RE.fullmatch(body["package"]):
        raise bad("package")
    r = body["ranges"]
    if not isinstance(r, list) or not 1 <= len(r) <= 10:
        raise bad("ranges")
    for x in r:
        check_keys(x, ["introduced", "fixed"])
        for k in ("introduced", "fixed"):
            if x[k] is not None and not valid_version(eco, x[k]):
                raise bad("range " + k)
        if x["introduced"] is not None and x["fixed"] is not None and \
                not vk(eco, x["introduced"]) < vk(eco, x["fixed"]):
            raise bad("introduced must be older than fixed")
    if not is_int(body["severity"]) or not 0 <= body["severity"] <= 100:
        raise bad("severity")
    if not is_int(body["likelihood"]) or not 0 <= body["likelihood"] <= 1000:
        raise bad("likelihood")


# ---------------------------------------------------------------- journal

class Journal:
    def __init__(self):
        self.f = None

    def open_append(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.f = open(JOURNAL, "ab", buffering=0)

    def append(self, rec):
        line = json.dumps(rec, separators=(",", ":")).encode() + b"\n"
        self.f.write(line)
        os.fsync(self.f.fileno())

    def rewrite(self, rec):
        """Atomically replace the journal by a single snapshot line."""
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = JOURNAL + ".tmp"
        with open(tmp, "wb") as t:
            t.write(json.dumps(rec, separators=(",", ":")).encode() + b"\n")
            t.flush()
            os.fsync(t.fileno())
        if self.f:
            self.f.close()
        os.replace(tmp, JOURNAL)
        fd = os.open(DATA_DIR, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        self.f = open(JOURNAL, "ab", buffering=0)


LOCK = threading.RLock()
STATE = None
J = Journal()


def empty_config():
    return {"teams": [], "deployments": [], "feed_token": "feed-token-unset",
            "scanner_token": "scanner-token-unset", "ops_token": "ops-token-unset"}


def replay():
    global STATE
    STATE = None
    if os.path.exists(JOURNAL):
        with open(JOURNAL, "rb") as f:
            data = f.read()
        pos = 0
        good = 0
        while True:
            nl = data.find(b"\n", pos)
            if nl < 0:
                break  # a torn tail was never acknowledged: drop it
            line = data[pos:nl]
            pos = nl + 1
            try:
                rec = json.loads(line)
            except ValueError:
                break
            if "snapshot" in rec:
                STATE = State.from_json(rec["snapshot"])
            else:
                for op in rec["ops"]:
                    STATE.apply(op)
                STATE.record(rec["ops"])
                if rec.get("idem"):
                    scope, key, ent = rec["idem"]
                    STATE.idem.setdefault(scope, {})[key] = ent
            good = pos
        if good != len(data):
            with open(JOURNAL, "r+b") as f:
                f.truncate(good)
                os.fsync(f.fileno())
    if STATE is None:
        STATE = State(empty_config())
        STATE.base = copy.deepcopy(STATE.to_json(False))
        J.rewrite({"snapshot": STATE.to_json()})
    else:
        J.open_append()


def commit(ops, idem):
    """Apply ops, journal them durably, return. Called with LOCK held."""
    rec = {"ops": ops}
    if idem:
        rec["idem"] = idem
    J.append(rec)
    for op in ops:
        STATE.apply(op)
    STATE.record(ops)
    if idem:
        STATE.idem.setdefault(idem[0], {})[idem[1]] = idem[2]


# ---------------------------------------------------------------- routing

class Ctx:
    pass


def route(method, path):
    """Return (name, allowed_roles, params) or None."""
    p = path.split("/")
    if p[0] != "" or len(p) < 2:
        return None
    seg = p[1:]
    n = len(seg)
    if n == 1:
        if seg[0] == "releases" and method == "POST":
            return ("release", {"feed"}, {})
        if seg[0] == "advisories" and method == "POST":
            return ("advisory", {"feed"}, {})
        if seg[0] == "tokens" and method == "POST":
            return ("token", {"ops"}, {})
        if seg[0] == "yanks" and method == "POST":
            return ("yank", {"feed"}, {})
        if seg[0] == "freezes" and method == "POST":
            return ("freeze", {"team", "ops"}, {})
        if seg[0] == "acceptances" and method == "POST":
            return ("acceptance", {"team", "ops"}, {})
        if seg[0] == "plans" and method == "POST":
            return ("plan", {"ops"}, {})
        if seg[0] == "summary" and method == "GET":
            return ("summary", {"ops"}, {})
        if seg[0] == "exposures" and method == "GET":
            return ("exposures", {"team", "ops"}, {})
    elif n == 2:
        if seg[0] == "advisories" and method == "GET":
            return ("get_adv", {"ops"}, {"advisory_id": seg[1]})
        if seg[0] == "deployments" and method == "GET":
            return ("get_dep", {"team", "ops"}, {"deployment_id": seg[1]})
    elif n == 3:
        if seg[0] == "advisories" and seg[2] == "exploited" and method == "POST":
            return ("exploited", {"feed"}, {"advisory_id": seg[1]})
        if seg[0] == "advisories" and seg[2] == "amendments" and method == "POST":
            return ("amend", {"feed"}, {"advisory_id": seg[1]})
        if seg[0] == "advisories" and seg[2] == "withdrawal" and method == "POST":
            return ("withdraw", {"feed"}, {"advisory_id": seg[1]})
        if seg[0] == "deployments" and seg[2] == "scans" and method == "POST":
            return ("scan", {"scanner"}, {"deployment_id": seg[1]})
        if seg[0] == "deployments" and seg[2] == "changes" and method == "POST":
            return ("change", {"ops"}, {"deployment_id": seg[1]})
    return None


class RawBody:
    def __init__(self, ctype, data):
        self.ctype, self.data = ctype, data


def err_body(code, message):
    return {"error": {"code": code, "message": message}}


def handle(method, rawpath, headers, raw):
    url = urlsplit(rawpath)
    path = url.path
    if path == "/health" and method == "GET":
        return 200, {"status": "ok"}
    if path == "/dashboard" and method == "GET":
        return 200, RawBody("text/html; charset=utf-8", DASHBOARD_HTML.encode())
    if path.startswith("/_test/"):
        return handle_test(method, path, raw)
    r = route(method, path)
    if r is None:
        return 404, err_body("not_found", "no such route")
    name, roles, params = r
    # 1. token
    auth = headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise ApiError(401, "unauthenticated", "missing or unknown token")
    caller = STATE.token_index.get(auth[7:])
    if caller is None:
        raise ApiError(401, "unauthenticated", "missing or unknown token")
    role, ident = caller
    # 2. role
    if role not in roles:
        raise ApiError(403, "forbidden", "not allowed")
    # 3. path ids
    if "deployment_id" in params:
        did = params["deployment_id"]
        dep = STATE.deployments.get(did)
        if dep is None or (role == "team" and dep["team_id"] != ident):
            raise ApiError(404, "not_found", "unknown deployment")
    if "advisory_id" in params and params["advisory_id"] not in STATE.advisories:
        raise ApiError(404, "not_found", "unknown advisory")
    if method == "GET":
        return READERS[name](STATE, role, ident, params, parse_qs(url.query, keep_blank_values=True))
    # 4. body
    try:
        body = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        raise bad("malformed JSON")
    if not isinstance(body, dict):
        raise bad("JSON object expected")
    parse, run = WRITERS[name]
    parsed = parse(body)
    day = body["day"]
    key = headers.get("Idempotency-Key")
    if key is None or not 1 <= len(key) <= 200 or not key.isprintable():
        raise bad("Idempotency-Key header required (1..200 characters)")
    # 5. repeated key
    scope = "team:" + ident if role == "team" else role
    fp = json.dumps([path, body], sort_keys=True, separators=(",", ":"))
    prev = STATE.idem.get(scope, {}).get(key)
    if prev is not None:
        if prev[0] == fp:
            return prev[1], prev[2]
        raise ApiError(409, "idempotency_key_reuse", "key used with a different request")
    # 6+7. stale_time, then state; any outcome from here on is recorded for replays
    try:
        if name == "scan":
            if day < max(STATE.highest - 14, STATE.floor):
                raise ApiError(409, "stale_time", "day is too old")
        elif day < STATE.highest:
            raise ApiError(409, "stale_time", "day is older than the highest accepted day")
        if name in ("freeze", "acceptance"):
            status, resp, ops = run(STATE, parsed, params, day, role, ident)
        elif name == "release":
            status, resp, ops = r_release3(STATE, parsed, params, day, body)
        else:
            status, resp, ops = run(STATE, parsed, params, day)
    except ApiError as e:
        if e.status in (404, 409):
            status, resp, ops = e.status, err_body(e.code, e.message), []
        else:
            raise
    if status in (200, 201):
        ops = ops + [("day", day)]
    commit([list(o) for o in ops], [scope, key, [fp, status, resp]])
    return status, resp


# ---- writers: parse(body) validates, run(state, parsed, params, day) -> (status, resp, ops)

def need_day(body):
    if not is_day(body["day"]):
        raise bad("day")


def p_release(body):
    check_keys(body, ["package", "version", "day"], ["ecosystem", "requires"])
    need_day(body)
    eco = get_eco(body)
    if not isinstance(body["package"], str) or not PKG_RE.fullmatch(body["package"]):
        raise bad("package")
    if not valid_version(eco, body["version"]):
        raise bad("version")
    reqs = body.get("requires", [])
    if not isinstance(reqs, list) or len(reqs) > 10:
        raise bad("requires")
    seen = set()
    out = []
    for r in reqs:
        check_keys(r, ["package", "range"])
        p = r["package"]
        if not isinstance(p, str) or not PKG_RE.fullmatch(p) or p == body["package"] or p in seen:
            raise bad("requires package")
        seen.add(p)
        rg = r["range"]
        check_keys(rg, [], ["introduced", "fixed"])
        lo, hi = rg.get("introduced"), rg.get("fixed")
        for x in (lo, hi):
            if x is not None and not valid_version(eco, x):
                raise bad("requires range")
        if lo is not None and hi is not None and not vk(eco, lo) < vk(eco, hi):
            raise bad("introduced must be older than fixed")
        out.append([p, lo, hi])
    return out


def req_json(lst):
    return [{"package": p, "range": {"introduced": lo, "fixed": hi}} for p, lo, hi in lst]


def r_release(st, b, params, day):
    raise AssertionError  # replaced below (needs the parsed requires)


def r_release3(st, parsed, params, day, body):
    eco = body.get("ecosystem", "plain")
    pk = pkey(eco, body["package"])
    if st.find_release(pk, body["version"]) is not None:
        raise ApiError(409, "already_released", "already released")
    return 201, {"release": {"ecosystem": eco, "package": body["package"],
                             "version": body["version"], "day": day,
                             "requires": req_json(parsed)}}, \
        [("release", pk, body["version"], day, parsed)]


def p_yank(body):
    check_keys(body, ["package", "version", "day"], ["ecosystem"])
    need_day(body)
    eco = get_eco(body)
    if not isinstance(body["package"], str) or not PKG_RE.fullmatch(body["package"]):
        raise bad("package")
    if not valid_version(eco, body["version"]):
        raise bad("version")
    return body


def r_yank(st, b, params, day):
    eco = b.get("ecosystem", "plain")
    pk = pkey(eco, b["package"])
    rel = st.find_release(pk, b["version"])
    if rel is None:
        raise ApiError(409, "unknown_release", "version not released")
    if vk(eco, rel) in st.yanked.get(pk, ()):
        raise ApiError(409, "already_yanked", "release already yanked")
    return 200, {"yank": {"ecosystem": eco, "package": b["package"], "version": rel, "day": day}}, \
        [("yank", pk, rel, day)]


def p_freeze(body):
    check_keys(body, ["deployment_id", "from", "until", "day"])
    need_day(body)
    if not isinstance(body["deployment_id"], str) or not ID_RE.fullmatch(body["deployment_id"]):
        raise bad("deployment_id")
    if not is_day(body["from"]) or not is_day(body["until"]):
        raise bad("from/until")
    if body["from"] < body["day"] or body["until"] < body["from"]:
        raise bad("from must be at least day, until at least from")
    return body


def r_freeze(st, b, params, day, role=None, ident=None):
    dep = st.deployments.get(b["deployment_id"])
    if dep is None or (role == "team" and dep["team_id"] != ident):
        raise ApiError(404, "not_found", "unknown deployment")
    return 201, {"freeze": {"deployment_id": b["deployment_id"], "from": b["from"],
                            "until": b["until"], "day": day}}, \
        [("freeze", b["deployment_id"], b["from"], b["until"])]


def p_advisory(body):
    check_keys(body, ["advisory_id", "package", "ranges", "severity", "likelihood", "day"],
               ["ecosystem"])
    need_day(body)
    validate_adv(body, body["day"])
    return body


def r_advisory(st, b, params, day):
    if b["advisory_id"] in st.advisories:
        raise ApiError(409, "already_exists", "advisory exists")
    adv = {"advisory_id": b["advisory_id"], "ecosystem": b.get("ecosystem", "plain"),
           "package": b["package"],
           "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in b["ranges"]],
           "severity": b["severity"], "likelihood": b["likelihood"],
           "published_day": day, "exploited_day": None, "amended_day": None, "withdrawn_day": None}
    return 201, {"advisory": json.loads(json.dumps(adv))}, [("advisory", adv)]


def p_exploited(body):
    check_keys(body, ["day"], ["since"])
    need_day(body)
    if "since" in body and (not is_int(body["since"]) or not 0 <= body["since"] <= body["day"]):
        raise bad("since")
    return body


def r_exploited(st, b, params, day):
    aid = params["advisory_id"]
    cur = st.advisories[aid]
    if cur["withdrawn_day"] is not None:
        raise ApiError(409, "withdrawn", "advisory is withdrawn")
    since = b.get("since", day)
    if since < cur["published_day"]:
        raise ApiError(409, "before_publication", "since is before publication")
    if cur["exploited_day"] is not None:
        raise ApiError(409, "already_exploited", "already exploited")
    adv = dict(cur)
    adv["exploited_day"] = since
    return 200, {"advisory": adv}, [("exploited", aid, since)]


def p_amend(body):
    check_keys(body, ["day"], ["ranges", "severity"])
    need_day(body)
    if "ranges" not in body and "severity" not in body:
        raise bad("ranges or severity required")
    if "ranges" in body:
        r = body["ranges"]
        if not isinstance(r, list) or not 1 <= len(r) <= 10:
            raise bad("ranges")
        for x in r:
            check_keys(x, ["introduced", "fixed"])
    if "severity" in body and (not is_int(body["severity"]) or not 0 <= body["severity"] <= 100):
        raise bad("severity")
    return body


def r_amend(st, b, params, day):
    aid = params["advisory_id"]
    cur = st.advisories[aid]
    eco = cur["ecosystem"]
    ranges = None
    if "ranges" in b:
        ranges = [{"introduced": x["introduced"], "fixed": x["fixed"]} for x in b["ranges"]]
        for x in ranges:
            for k in ("introduced", "fixed"):
                if x[k] is not None and not valid_version(eco, x[k]):
                    raise bad("range " + k)
            if x["introduced"] is not None and x["fixed"] is not None and \
                    not vk(eco, x["introduced"]) < vk(eco, x["fixed"]):
                raise bad("introduced must be older than fixed")
    if cur["withdrawn_day"] is not None:
        raise ApiError(409, "withdrawn", "advisory is withdrawn")
    sev = b.get("severity")
    adv = json.loads(json.dumps(cur))
    if ranges is not None:
        adv["ranges"] = ranges
    if sev is not None:
        adv["severity"] = sev
    adv["amended_day"] = day
    return 200, {"advisory": adv}, [("amend", aid, ranges, sev, day)]


def p_withdraw(body):
    check_keys(body, ["day"])
    need_day(body)
    return body


def r_withdraw(st, b, params, day):
    aid = params["advisory_id"]
    cur = st.advisories[aid]
    if cur["withdrawn_day"] is not None:
        raise ApiError(409, "withdrawn", "advisory is withdrawn")
    adv = json.loads(json.dumps(cur))
    adv["withdrawn_day"] = day
    return 200, {"advisory": adv}, [("withdraw", aid, day)]


def p_acceptance(body):
    check_keys(body, ["deployment_id", "advisory_id", "until", "day"])
    need_day(body)
    for k in ("deployment_id", "advisory_id"):
        if not isinstance(body[k], str) or not ID_RE.fullmatch(body[k]):
            raise bad(k)
    if not is_day(body["until"]) or body["until"] < body["day"]:
        raise bad("until")
    return body


def r_acceptance(st, b, params, day, role=None, ident=None):
    dep = st.deployments.get(b["deployment_id"])
    if dep is None or (role == "team" and dep["team_id"] != ident):
        raise ApiError(404, "not_found", "unknown deployment")
    st.ensure()
    if (b["deployment_id"], b["advisory_id"]) not in st.exposures:
        raise ApiError(409, "not_exposed", "no open exposure")
    return 201, {"acceptance": {"deployment_id": b["deployment_id"], "advisory_id": b["advisory_id"],
                                "from": day, "until": b["until"]}}, \
        [("accept", b["deployment_id"], b["advisory_id"], day, b["until"])]


def p_scan(body):
    check_keys(body, ["day", "packages"])
    need_day(body)
    pk = body["packages"]
    if not isinstance(pk, list):
        raise bad("packages")
    seen = {}
    for x in pk:
        check_keys(x, ["package", "version"], ["ecosystem"])
        eco = get_eco(x)
        if not isinstance(x["package"], str) or not PKG_RE.fullmatch(x["package"]):
            raise bad("package")
        if not valid_version(eco, x["version"]):
            raise bad("version")
        k = pkey(eco, x["package"])
        if k in seen:
            raise bad("duplicate package")
        seen[k] = x["version"]
    return seen


def r_scan(st, pkgs, params, day):
    for p, v in pkgs.items():
        if st.find_release(p, v) is None:
            raise ApiError(409, "unknown_release", "package version not released")
    did = params["deployment_id"]
    ops = [("scan", did, pkgs, day)]
    # response is built from the post-scan view, computed without mutating state
    d = st.deployments[did]
    # a late scan (lower day than an earlier-accepted scan) leaves what the deployment runs alone
    shown = pkgs if (not st.scans.get(did) or day >= st.scans[did][-1][0]) else d["packages"]
    last = day if d["last_scan_day"] is None else max(day, d["last_scan_day"])
    view = {"deployment_id": did, "team_id": d["team_id"], "criticality": d["criticality"],
            "windows": list(d["windows"]),
            "packages": [{"ecosystem": p.split("/", 1)[0], "package": p.split("/", 1)[1],
                          "version": shown[p]} for p in sorted(shown)],
            "last_scan_day": last}
    return 200, {"deployment": view}, ops


def p_change(body):
    check_keys(body, ["day"], ["criticality", "windows"])
    need_day(body)
    if "criticality" not in body and "windows" not in body:
        raise bad("criticality or windows required")
    if "criticality" in body:
        validate_crit(body["criticality"])
    if "windows" in body:
        validate_windows(body["windows"])
    return body


def r_change(st, b, params, day):
    did = params["deployment_id"]
    d = st.deployments[did]
    crit = b.get("criticality")
    win = b.get("windows")
    view = st.dep_view(did)
    if crit is not None:
        view["criticality"] = crit
    if win is not None:
        view["windows"] = list(win)
    return 200, {"deployment": view}, [("change", did, crit, win)]


def p_token(body):
    check_keys(body, ["token", "day"], ["team_id", "role", "feed", "scanner"])
    need_day(body)
    if not isinstance(body["token"], str) or not body["token"]:
        raise bad("token")
    sel = [k for k in ("team_id", "role", "feed", "scanner") if k in body]
    target = None
    if "team_id" in body:
        if not isinstance(body["team_id"], str) or not ID_RE.fullmatch(body["team_id"]):
            raise bad("team_id")
        target = ("team", body["team_id"])
    if "feed" in body or "scanner" in body:
        k = "feed" if "feed" in body else "scanner"
        if body[k] is not True or ("feed" in body and "scanner" in body):
            raise bad(k)
        if "team_id" in body:
            raise bad("exactly one caller")
        target = (k, None)
        sel = [k]
    if "role" in body:
        r = body["role"]
        if r not in ("feed", "scanner", "team"):
            raise bad("role")
        if r == "team":
            if "team_id" not in body:
                raise bad("team_id required for role team")
            # role + team_id naming the same team is still one caller
            sel = ["team_id"]
        else:
            if "team_id" in body or "feed" in body or "scanner" in body:
                raise bad("exactly one caller")
            target = (r, None)
            sel = ["role"]
    if len(sel) != 1 or target is None:
        raise bad("name exactly one caller")
    return {"target": target, "token": body["token"]}


def r_token(st, parsed, params, day):
    role, ident = parsed["target"]
    if role == "team" and ident not in st.team_tokens:
        raise ApiError(404, "not_found", "unknown team")
    if parsed["token"] in st.held:
        raise ApiError(409, "token_taken", "token is or was held")
    return 200, {"token": {"team_id": ident, "day": day}}, [("token", role, ident, parsed["token"])]


def p_plan(body):
    check_keys(body, ["day", "slots"])
    need_day(body)
    if not is_int(body["slots"]) or not 0 <= body["slots"] <= 1000:
        raise bad("slots")
    return body


def r_plan(st, b, params, day):
    if day in st.plans:
        raise ApiError(409, "already_planned", "a plan exists for this day")
    plan = {"day": day, "slots": b["slots"], "upgrades": make_plan(st, day, b["slots"])}
    return 201, {"plan": plan}, [("plan", plan)]


def make_plan(st, day, slots):
    """The starting policy of section 14 with the stage-3 change.
    Walk the open exposures of deployments that have a window today and are not frozen, heaviest
    first (ties: deployment_id, advisory_id). For an exposure whose (deployment, package) has no
    upgrade yet, add an upgrade to the OLDEST released, non-yanked, newer version that closes it,
    that fits the slots (a wren/heron/crane upgrade to a version another upgrade already goes to
    shares that slot) and that rule 3 allows together with the deployment's upgrades so far.
    When a walk added something, walk again. When it added nothing, take the first exposure that
    a SET of upgrades of its deployment would close (rule 3 holding for the whole set), add a
    smallest such set and walk again. Packages with no requirements never need the set step."""
    if slots == 0:
        return []
    st.ensure()
    dow = day % 7
    order = []
    for key in st.exp_keys:
        did = key[0]
        dep = st.deployments[did]
        if dow not in dep["windows"] or st.frozen(did, day) or st.accepted_until(key, day) is not None:
            continue
        order.append((-st.weight(key, day), did, key[1]))
    order.sort()
    order = [(did, aid, st.advisories[aid], adv_pkey(st.advisories[aid])) for _, did, aid in order]
    planned = {}      # did -> {pk: version text}
    shared = {}       # pk -> {version key} already taking a slot (non-plain only)
    used = [0]
    ups = []
    adds = {}         # did -> number of upgrades added (stamp)
    sadds = {}        # pk -> number of shared versions added (stamp)
    has_req = st.has_req

    def cost(chosen):
        c = 0
        for pk, text in chosen.items():
            eco = pk.split("/", 1)[0]
            if eco == "plain" or vk(eco, text) not in shared.get(pk, ()):
                c += 1
        return c

    def commit_up(did, pk, text):
        eco, name = pk.split("/", 1)
        planned.setdefault(did, {})[pk] = text
        ups.append({"deployment_id": did, "ecosystem": eco, "package": name, "version": text})
        k = vk(eco, text)
        if eco == "plain" or k not in shared.get(pk, ()):
            used[0] += 1
            if eco != "plain":
                shared.setdefault(pk, set()).add(k)
                sadds[pk] = sadds.get(pk, 0) + 1
        adds[did] = adds.get(did, 0) + 1

    def candidates(pk, did):
        keys = st.rel_keys.get(pk)
        if not keys:
            return
        eco = pk.split("/", 1)[0]
        cur = vk(eco, st.deployments[did]["packages"][pk])
        texts = st.rel_texts[pk]
        yk = st.yanked.get(pk, ())
        for i in range(bisect_right(keys, cur), len(keys)):
            if keys[i] not in yk:
                yield texts[i]

    def single(did, adv, pk):
        eco = adv["ecosystem"]
        left = slots - used[0]
        sh = shared.get(pk, ())
        if left <= 0 and (eco == "plain" or not sh):
            return None  # no slot left and nothing to share
        base = st.deployments[did]["packages"]
        cur = planned.get(did, {})
        for text in candidates(pk, did):
            if st.holds(adv, text):
                continue
            if left <= 0 and not (eco != "plain" and vk(eco, text) in sh):
                continue
            if has_req:
                post = dict(base)
                post.update(cur)
                post[pk] = text
                if violations(st, post, set(cur) | {pk}):
                    continue
            return text
        return None

    deadline = [0.0]

    def dfs(did, chosen, extra, left):
        if time.perf_counter() > deadline[0]:
            return None
        if cost(chosen) > left:
            return None
        base = st.deployments[did]["packages"]
        cur = planned.get(did, {})
        post = dict(base)
        post.update(cur)
        post.update(chosen)
        viol = violations(st, post, set(cur) | set(chosen))
        if not viol:
            return dict(chosen)
        if extra == 0:
            return None
        a, b = viol[0]
        eco = a.split("/", 1)[0]
        opts = []
        # fix by moving the required package b into the range a asks for
        if b in post and b not in cur and b not in chosen:
            rng = [r for r in reqs_of(st, a, post[a]) if r[0] == b]
            for text in candidates(b, did):
                if all(req_holds(eco, lo, hi, text) for _, lo, hi in rng):
                    opts.append((b, text))
        # or by moving a to a release whose requirement on b holds (or has none)
        if a not in cur and a not in chosen:
            for text in candidates(a, did):
                rs = [r for r in reqs_of(st, a, text) if r[0] == b]
                if all(req_holds(eco, lo, hi, post.get(b)) for _, lo, hi in rs):
                    opts.append((a, text))
        for pk, text in opts:
            chosen[pk] = text
            res = dfs(did, chosen, extra - 1, left)
            del chosen[pk]
            if res is not None:
                return res
        return None

    def find_set(did, adv, pk):
        left = slots - used[0]
        if left <= 0:
            return None
        for extra in range(1, 4):
            for text in candidates(pk, did):
                if st.holds(adv, text):
                    continue
                res = dfs(did, {pk: text}, extra, left)
                if res is not None:
                    return res
        return None

    stamps = {}
    while True:
        added = True
        while added:
            added = False
            for did, aid, adv, pk in order:
                if pk in planned.get(did, ()):
                    continue
                st_ = (adds.get(did, 0) if has_req else 0, sadds.get(pk, 0))
                if stamps.get((did, aid)) == st_:
                    continue
                text = single(did, adv, pk)
                if text is None:
                    stamps[(did, aid)] = st_
                else:
                    commit_up(did, pk, text)
                    added = True
        if not has_req or used[0] >= slots:
            break
        deadline[0] = time.perf_counter() + 0.1
        found = None
        for did, aid, adv, pk in order:
            if pk in planned.get(did, ()):
                continue
            found = find_set(did, adv, pk)
            if found is not None:
                for p2, t2 in found.items():
                    commit_up(did, p2, t2)
                break
            if time.perf_counter() > deadline[0]:
                break
        if found is None:
            break
    return ups


WRITERS = {
    "release": (p_release, r_release), "advisory": (p_advisory, r_advisory),
    "exploited": (p_exploited, r_exploited), "scan": (p_scan, r_scan),
    "change": (p_change, r_change), "token": (p_token, r_token), "plan": (p_plan, r_plan),
    "yank": (p_yank, r_yank), "freeze": (p_freeze, r_freeze),
    "amend": (p_amend, r_amend), "withdraw": (p_withdraw, r_withdraw),
    "acceptance": (p_acceptance, r_acceptance),
}


# ---- readers

def g_adv(st, role, ident, params, q):
    return 200, {"advisory": st.advisories[params["advisory_id"]]}


def parse_as_of(st, q):
    """as_of: None when absent; else a day from min_as_of to the highest accepted day."""
    v = q.get("as_of")
    if v is None:
        return None
    if len(v) != 1 or not INT_RE.fullmatch(v[0]):
        raise bad("as_of")
    d = int(v[0])
    if d > st.highest or d < st.min_as_of:
        raise bad("as_of")
    return d


def parse_known(st, q, as_of):
    v = q.get("known")
    if v is None:
        return None
    if as_of is None or len(v) != 1 or not INT_RE.fullmatch(v[0]):
        raise bad("known")
    k = int(v[0])
    if k < as_of or k < st.floor or k > st.highest:
        raise bad("known")
    return k


def g_dep(st, role, ident, params, q):
    as_of = parse_as_of(st, q)
    return 200, {"deployment": st.at(as_of).dep_view(params["deployment_id"])}


def g_summary(st, role, ident, params, q):
    as_of = parse_as_of(st, q)
    known = parse_known(st, q, as_of)
    h = st.at(as_of, known)
    h.ensure()
    day = st.highest if as_of is None else as_of
    n = over = expl = risk = 0
    for key in h.exp_keys:
        n += 1
        if day > h.exposures[key][1] and h.accepted_until(key, day) is None:
            over += 1
        ed = h.advisories[key[1]]["exploited_day"]
        if ed is not None and ed <= day:
            expl += 1
        risk += h.weight(key, day)
    return 200, {"day": day, "open_exposures": n, "overdue": over, "exploited_open": expl, "risk": risk}


def g_exposures(st, role, ident, params, q):
    def one(name):
        v = q.get(name)
        if v is None:
            return None
        if len(v) != 1:
            raise bad(name)
        return v[0]
    dep_id = one("deployment_id")
    if dep_id is not None:
        dep = st.deployments.get(dep_id)
        if dep is None or (role == "team" and dep["team_id"] != ident):
            raise ApiError(404, "not_found", "unknown deployment")
    lim = one("limit")
    limit = 100
    if lim is not None:
        if not INT_RE.fullmatch(lim) or not 1 <= int(lim) <= 500:
            raise bad("limit")
        limit = int(lim)
    eco = one("ecosystem")
    if eco is not None and eco not in ECOSYSTEMS:
        raise bad("ecosystem")
    after = one("after")
    start = 0
    parts = None
    if after is not None:
        parts = after.split("/")
        if len(parts) != 2 or not all(ID_RE.fullmatch(x) for x in parts):
            raise bad("after")
    as_of = parse_as_of(st, q)
    known = parse_known(st, q, as_of)
    day = st.highest if as_of is None else as_of
    st = st.at(as_of, known)
    st.ensure()
    if parts is not None:
        start = bisect_right(st.exp_keys, (parts[0], parts[1]))
    if dep_id is not None:
        start = max(start, bisect_left(st.exp_keys, (dep_id, "")))
    out = []
    more = False
    keys = st.exp_keys
    i = start
    while i < len(keys):
        did = keys[i][0]
        if dep_id is not None and did != dep_id:
            break
        if role == "team" and st.deployments[did]["team_id"] != ident:
            i += 1
            continue
        if eco is not None and st.advisories[keys[i][1]]["ecosystem"] != eco:
            i += 1
            continue
        if len(out) == limit:
            more = True
            break
        out.append(st.exp_view(keys[i], day))
        i += 1
    return 200, {"exposures": out, "has_more": more}


READERS = {"get_adv": g_adv, "get_dep": g_dep, "summary": g_summary, "exposures": g_exposures}


# ---- /_test

def handle_test(method, path, raw):
    global STATE
    if path == "/_test/reset" and method == "POST":
        try:
            body = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            raise bad("malformed JSON")
        validate_config(body)
        new = State(body)
        new.base = copy.deepcopy(new.to_json(False))
        J.rewrite({"snapshot": new.to_json()})
        STATE = new
        return 204, None
    if path == "/_test/export" and method == "GET":
        return 200, {"format": "exposure-state", "version": 4, "state": STATE.to_json()}
    if path == "/_test/import" and method == "POST":
        try:
            doc = json.loads(raw.decode("utf-8")) if raw else None
            if not isinstance(doc, dict) or doc.get("format") != "exposure-state" \
                    or doc.get("version") not in (1, 2, 3, 4) \
                    or set(doc) != {"format", "version", "state"}:
                raise ValueError
            # version 1 is the stage-1 service's export: every package in plain
            new = State.from_json(convert_v1(doc["state"]) if doc["version"] == 1
                                  else doc["state"])
        except ApiError:
            raise bad("not an exported document")
        except Exception:
            raise bad("not an exported document")
        J.rewrite({"snapshot": new.to_json()})
        STATE = new
        return 204, None
    return 404, err_body("not_found", "no such route")


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Exposure dashboard</title>
<style>
body{font-family:sans-serif;margin:1.5rem;color:#222}
.row{margin:.5rem 0}.err{color:#b00020;font-weight:bold}
.sum span{display:inline-block;margin-right:1.5rem}
#exposures>div{padding:.2rem 0;border-bottom:1px solid #ddd}
#exposures span{display:inline-block;min-width:8rem}
</style></head><body>
<h1>Exposure dashboard</h1>
<div class="row">
<input data-testid="dashboard-token" id="tok" type="password" placeholder="ops token" autocomplete="off">
<button data-testid="dashboard-open" id="open" type="button">Open</button>
<button data-testid="dashboard-refresh" id="refresh" type="button">Refresh</button>
</div>
<div class="row err" data-testid="dashboard-error" id="err" hidden></div>
<div class="row"><label>Ecosystem
<select data-testid="exposures-ecosystem" id="eco">
<option value="">all</option><option value="plain">plain</option><option value="wren">wren</option>
<option value="heron">heron</option><option value="crane">crane</option></select></label></div>
<div id="fleet" hidden>
<div class="row sum">
<span>Day <b data-testid="summary-day" id="s-day"></b></span>
<span>Open <b data-testid="summary-open-exposures" id="s-open"></b></span>
<span>Overdue <b data-testid="summary-overdue" id="s-over"></b></span>
<span>Exploited open <b data-testid="summary-exploited-open" id="s-expl"></b></span>
<span>Risk <b data-testid="summary-risk" id="s-risk"></b></span>
</div>
<div data-testid="exposures" id="exposures"></div>
</div>
<script>
(function(){
var $=function(i){return document.getElementById(i)};
var seq=0, opened=false;
function hideFleet(){$("fleet").hidden=true;$("exposures").textContent="";}
function fail(msg){opened=false;hideFleet();var e=$("err");e.textContent=msg;e.hidden=false;}
function get(path,tok){
  return fetch(path,{headers:{"Authorization":"Bearer "+tok},cache:"no-store"}).then(function(r){
    return r.json().catch(function(){return {}}).then(function(b){return {ok:r.ok,status:r.status,body:b};});
  });
}
function cell(tid,text){var s=document.createElement("span");s.setAttribute("data-testid",tid);s.textContent=text;return s;}
function render(sum,exps){
  $("s-day").textContent=String(sum.day);
  $("s-open").textContent=String(sum.open_exposures);
  $("s-over").textContent=String(sum.overdue);
  $("s-expl").textContent=String(sum.exploited_open);
  $("s-risk").textContent=String(sum.risk);
  var box=$("exposures");box.textContent="";
  exps.slice(0,50).forEach(function(x){
    var id=x.deployment_id+"/"+x.advisory_id;
    var row=document.createElement("div");row.setAttribute("data-testid","exposure-"+id);
    row.appendChild(cell("exposure-"+id+"-package",x.ecosystem+" "+x.package));
    row.appendChild(cell("exposure-"+id+"-version",x.version));
    row.appendChild(cell("exposure-"+id+"-due",String(x.fix_by)));
    row.appendChild(cell("exposure-"+id+"-state",x.exploited?"exploited":(x.overdue?"overdue":"open")));
    box.appendChild(row);
  });
  $("err").hidden=true;$("err").textContent="";
  $("fleet").hidden=false;opened=true;
}
function load(){
  var my=++seq, tok=$("tok").value, eco=$("eco").value;
  var q="/exposures?limit=50"+(eco?"&ecosystem="+encodeURIComponent(eco):"");
  Promise.all([get("/summary",tok),get(q,tok)]).then(function(rs){
    if(my!==seq)return;
    var s=rs[0],e=rs[1];
    if(!s.ok||!e.ok){
      var b=(!s.ok?s:e);
      fail((b.body&&b.body.error&&b.body.error.message)||("request failed ("+b.status+")"));
      return;
    }
    render(s.body,e.body.exposures);
  },function(){if(my===seq)fail("could not reach the service");});
}
$("open").addEventListener("click",load);
$("refresh").addEventListener("click",load);
$("eco").addEventListener("change",function(){if(opened)load();});
$("tok").addEventListener("keydown",function(ev){if(ev.key==="Enter")load();});
})();
</script></body></html>
"""

# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "exposure"

    def log_message(self, *a):
        pass

    def _serve(self, method):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n > 0 else b""
        try:
            with LOCK:
                status, body = handle(method, self.path, self.headers, raw)
        except ApiError as e:
            status, body = e.status, err_body(e.code, e.message)
        except Exception as e:  # never leak a crash as a hung connection
            sys.stderr.write("internal error: %r\n" % (e,))
            status, body = 500, err_body("internal_error", "internal error")
        ctype = "application/json"
        if isinstance(body, RawBody):
            ctype, data = body.ctype, body.data
        else:
            data = b"" if body is None else json.dumps(body, separators=(",", ":")).encode()
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self):
        self._serve("GET")

    def do_POST(self):
        self._serve("POST")

    def do_PUT(self):
        self._serve("PUT")

    def do_DELETE(self):
        self._serve("DELETE")

    def do_PATCH(self):
        self._serve("PATCH")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256
    allow_reuse_address = True


def main():
    with LOCK:
        replay()
    port = int(os.environ.get("PORT", "8080"))
    srv = Server(("0.0.0.0", port), Handler)
    srv.serve_forever()


if __name__ == "__main__":
    main()
