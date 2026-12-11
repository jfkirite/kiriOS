#!/usr/bin/env python3
"""TEST ONLY: package bytes served by mirror2 (pacoloco) and www2 (darkhttpd)
in a log slice. served.py M2SLICE W2SLICE [WANTFILE]"""
import os, re, sys, urllib.parse
X = os.path.expanduser("~/kirios-vm/p6x")
served = {}
def add(name, src):
    name = urllib.parse.unquote(name)
    if name.endswith(".pkg.tar.zst"):
        served.setdefault(name, []).append(src)
for ln in open(sys.argv[1], errors="replace"):
    m = re.search(r"serving cached file for \S+?/([^/\s]+)->", ln) or re.search(r"downloading (\S+)$", ln.strip())
    if m: add(m.group(1).rsplit("/", 1)[-1], "m2")
for ln in open(sys.argv[2], errors="replace"):
    m = re.search(r'"GET /([^/ ]+)/([^ "?]+) HTTP/[0-9.]+" (200|206) ', ln)
    if m: add(m.group(2), "w2:" + m.group(1))
def size(name, srcs):
    for s in srcs:
        p = os.path.join(X, "mirror2-cache", "pkgs", "d1", name) if s == "m2" else os.path.join(X, "www", s[3:], name)
        if os.path.exists(p): return os.path.getsize(p)
    return -1
tot = sum(size(n, s) for n, s in served.items())
twice = [n for n, s in served.items() if len(s) > 1]
print("K: served-files=%d served-bytes=%d twice=%s unknown-size=%s" % (len(served), tot, twice[:5], [n for n, s in served.items() if size(n, s) < 0][:5]))
if len(sys.argv) > 3:
    want = {}
    for ln in open(sys.argv[3]):
        sz, n = ln.split(None, 1); want[n.strip()] = int(sz)
    print("K: wanted-files=%d wanted-bytes=%d not-served=%s not-wanted=%s" % (len(want), sum(want.values()),
          sorted(set(want) - set(served))[:5], sorted(set(served) - set(want))[:5]))
