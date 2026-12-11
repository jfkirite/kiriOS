#!/usr/bin/env python3
"""TEST ONLY: a rogue office cache on 127.0.0.1:9130. Answers like a pacoloco
(/repo/archlinux/<repo>/os/<arch>/<file>, /repo/kiri/<file>) but every package
file has its bytes flipped in the middle (same size). Databases are served
correctly (pacman never asks a CacheServer for them anyway)."""
import http.server, socketserver, urllib.request, sys, time
UP = {"archlinux": "http://127.0.0.1:9129/repo/d1", "kiri": "http://127.0.0.1:8091/kiri"}
def upstream(path):
    p = path.split("?")[0].split("/")
    if len(p) < 4 or p[1] != "repo" or p[2] not in UP:
        return None
    return UP[p[2]] + "/" + "/".join(p[3:])
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def _get(self, head):
        url = upstream(self.path)
        if url is None:
            self.send_error(404); return
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read()
        except Exception as e:
            self.send_error(404); return
        bad = self.path.endswith(".pkg.tar.zst")
        if bad and len(data) > 64:
            b = bytearray(data); m = len(b) // 2
            for i in range(m, min(m + 4096, len(b))):
                b[i] ^= 0x5A
            data = bytes(b)
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", "application/octet-stream")
        self.end_headers()
        if not head:
            self.wfile.write(data)
        sys.stdout.write("%s %s %s %d corrupted=%s\n" % (time.strftime("%FT%T"), self.command, self.path, len(data), bad)); sys.stdout.flush()
    def do_GET(self): self._get(False)
    def do_HEAD(self): self._get(True)
    def log_message(self, *a): pass
class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True; allow_reuse_address = True
S(("127.0.0.1", 9130), H).serve_forever()
