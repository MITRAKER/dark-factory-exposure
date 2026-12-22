"""Reviewer's own, independent version parsing/comparison for the four ecosystems (stage 2 spec)."""
import re, functools

NUM = r"(?:0|[1-9][0-9]{0,8})"
IDENT = r"[0-9A-Za-z-]+"

def _cmp(a, b): return (a > b) - (a < b)

def parse_plain(s):
    m = re.fullmatch(r"(%s)\.(%s)\.(%s)" % (NUM, NUM, NUM), s)
    return None if not m else tuple(int(x) for x in m.groups())

def parse_wren(s):
    m = re.fullmatch(r"(%s)\.(%s)\.(%s)(?:-(%s(?:\.%s)*))?(?:\+(%s(?:\.%s)*))?" % (NUM, NUM, NUM, IDENT, IDENT, IDENT, IDENT), s)
    if not m: return None
    pre = None
    if m.group(4) is not None:
        pre = []
        for i in m.group(4).split("."):
            if i.isdigit():
                if not re.fullmatch(NUM, i): return None
                pre.append((0, int(i)))      # numeric
            else:
                pre.append((1, i))           # alnum
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pre)

def cmp_wren(a, b):
    c = _cmp(a[:3], b[:3])
    if c: return c
    pa, pb = a[3], b[3]
    if pa is None and pb is None: return 0
    if pa is None: return 1
    if pb is None: return -1
    for x, y in zip(pa, pb):
        if x == y: continue
        if x[0] != y[0]:
            return 1 if x[0] == 0 else -1    # numeric newer than alnum
        return _cmp(x[1], y[1])
    return _cmp(len(pa), len(pb))

SUF = {"dev": 0, "a": 1, "b": 2, "rc": 3, "": 4, "post": 5}
def parse_heron(s):
    m = re.fullmatch(r"(?:(%s)!)?(%s(?:\.%s){0,4})(?:(a|b|rc)(%s)|\.(post|dev)(%s))?" % (NUM, NUM, NUM, NUM, NUM), s)
    if not m: return None
    ep = int(m.group(1) or 0)
    rel = [int(x) for x in m.group(2).split(".")]
    while rel and rel[-1] == 0 and False: rel.pop()
    if m.group(3): suf = (SUF[m.group(3)], int(m.group(4)))
    elif m.group(5): suf = (SUF[m.group(5)], int(m.group(6)))
    else: suf = (4, 0)
    return (ep, rel, suf)

def cmp_heron(a, b):
    c = _cmp(a[0], b[0])
    if c: return c
    ra, rb = list(a[1]), list(b[1]); n = max(len(ra), len(rb))
    ra += [0] * (n - len(ra)); rb += [0] * (n - len(rb))
    c = _cmp(ra, rb)
    if c: return c
    return _cmp(a[2], b[2])

CH = "0-9A-Za-z.+~"
def parse_crane(s):
    m = re.fullmatch(r"(?:(%s):)?([0-9][%s]*)(?:-([%s]+))?" % (NUM, CH, CH), s)
    if not m: return None
    up, rev = m.group(2), m.group(3) if m.group(3) is not None else "0"
    for part in (up, rev):
        for run in re.findall(r"[0-9]+", part):
            if len(run) > 9: return None
    return (int(m.group(1) or 0), up, rev)

def _w(ch):
    if ch is None: return (0,)           # end of run
    if ch == "~": return (-1,)
    if ch.isalpha(): return (1, ord(ch))
    if ch == ".": return (2,)
    if ch == "+": return (3,)
    raise ValueError(ch)

def _part(p):
    runs = re.findall(r"([^0-9]*)([0-9]*)", p)
    out = []
    for nd, d in runs:
        out.append((nd, int(d) if d else 0))
    # trailing ('' , 0) from the regex's final empty match -- harmless
    return out

def cmp_part(x, y):
    rx, ry = _part(x), _part(y); n = max(len(rx), len(ry))
    rx += [("", 0)] * (n - len(rx)); ry += [("", 0)] * (n - len(ry))
    for (na, da), (nb, db) in zip(rx, ry):
        k = max(len(na), len(nb))
        for i in range(k + 1):
            wa = _w(na[i] if i < len(na) else None); wb = _w(nb[i] if i < len(nb) else None)
            if wa != wb: return _cmp(wa, wb)
        if da != db: return _cmp(da, db)
    return 0

def cmp_crane(a, b):
    c = _cmp(a[0], b[0])
    if c: return c
    c = cmp_part(a[1], b[1])
    if c: return c
    return cmp_part(a[2], b[2])

def parse_ver(eco, s):
    """Return parsed version or None when invalid."""
    if not isinstance(s, str) or len(s) > 64: return None
    return {"plain": parse_plain, "wren": parse_wren, "heron": parse_heron, "crane": parse_crane}[eco](s)

def cmp_ver(eco, a, b):
    """-1/0/1 comparing version strings a,b in ecosystem eco (both must be valid)."""
    pa, pb = parse_ver(eco, a), parse_ver(eco, b)
    assert pa is not None and pb is not None, (eco, a, b)
    if eco == "plain": return _cmp(pa, pb)
    if eco == "wren": return cmp_wren(pa, pb)
    if eco == "heron": return cmp_heron(pa, pb)
    return cmp_crane(pa, pb)

def key(eco):
    return functools.cmp_to_key(lambda a, b: cmp_ver(eco, a, b))

if __name__ == "__main__":
    # hand-derived expectations: (eco, a, op, b)
    T = [
     ("plain", "1.9.0", "<", "1.10.0"), ("plain", "0.0.0", "<", "0.0.1"),
     ("wren", "1.0.0-rc.1", "<", "1.0.0"), ("wren", "1.0.0+a", "=", "1.0.0+b"), ("wren", "1.0.0-alpha", "<", "1.0.0-alpha.1"),
     ("wren", "1.0.0-alpha.1", ">", "1.0.0-alpha.beta"), ("wren", "1.0.0-alpha.beta", "<", "1.0.0-beta"),
     ("wren", "1.0.0-beta.2", "<", "1.0.0-beta.11"), ("wren", "1.0.0-beta.11", "<", "1.0.0-rc.1"),
     ("wren", "1.0.0-1", ">", "1.0.0-a"), ("wren", "1.0.0-a", "<", "1.0.0-b"), ("wren", "1.0.0-B", "<", "1.0.0-a"),
     ("wren", "1.0.0-rc.1+x", "=", "1.0.0-rc.1"), ("wren", "1.0.0-a-b", ">", "1.0.0-a"), ("wren", "1.9.9", "<", "1.10.0"),
     ("heron", "2.0", "=", "2.0.0"), ("heron", "2.0", "=", "2.0.0.0.0"), ("heron", "1!0.1", ">", "9.0"), ("heron", "0!1", "=", "1"),
     ("heron", "2.0.dev0", "<", "2.0a1"), ("heron", "2.0a1", "<", "2.0b0"), ("heron", "2.0b9", "<", "2.0rc1"),
     ("heron", "2.0rc1", "<", "2.0"), ("heron", "2.0", "<", "2.0.post0"), ("heron", "2.0.post0", "<", "2.0.1.dev0"),
     ("heron", "2.0.dev5", "<", "2.0.dev6"), ("heron", "2.0.post3", ">", "2.0.post2"), ("heron", "2.0.0.dev1", "=", "2.0.dev1"),
     ("heron", "2.0", "<", "2.0.0.0.1"),
     ("crane", "1.0-1", ">", "1.0~rc1-1"), ("crane", "1.0~rc1", "<", "1.0"), ("crane", "1.0", "=", "1.0-0"), ("crane", "1.0", "=", "1.00"),
     ("crane", "1.02", "=", "1.2"), ("crane", "1.0-1", "<", "1.0-2"), ("crane", "1.0-01", "=", "1.0-1"), ("crane", "1:0.1", ">", "9.9"),
     ("crane", "0:1.0", "=", "1.0"), ("crane", "1.0a", ">", "1.0"), ("crane", "1.0a", "<", "1.0."), ("crane", "1.0.", "<", "1.0+"),
     ("crane", "1.0~", "<", "1.0"), ("crane", "1.0~~", "<", "1.0~"), ("crane", "1.0+dfsg", ">", "1.0"), ("crane", "1.10", ">", "1.9"),
     ("crane", "1.0a", "<", "1.0b"), ("crane", "1.0Z", "<", "1.0a"), ("crane", "1.0-1~bpo", "<", "1.0-1"), ("crane", "1.0.1", "<", "1.0+x"),
    ]
    bad = 0
    for e, a, op, b in T:
        c = cmp_ver(e, a, b); want = {"<": -1, "=": 0, ">": 1}[op]
        if c != want: bad += 1; print("MISMATCH", e, a, op, b, "got", c)
        c2 = cmp_ver(e, b, a)
        if c2 != -want: bad += 1; print("ANTISYM", e, a, b)
    print("selftest", "OK" if not bad else "FAIL %d" % bad)
