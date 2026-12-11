# TEST ONLY: a local https news feed for the news gate (the gate only accepts https feeds).
mkdir -p /run/xt/news && cd /run/xt/news
openssl req -x509 -newkey rsa:2048 -nodes -days 3 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost" \
    -addext "basicConstraints=critical,CA:TRUE" -keyout key.pem -out cert.pem 2>/dev/null
trust anchor --store cert.pem && echo "K: test CA added to the system trust store (test only)"
cat > feed-item.xml <<'X'
<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Arch Linux: Recent news updates (TEST FIXTURE)</title><link>https://archlinux.org/news/</link>
<item><title>kiri test: manual intervention required for kiri-test</title><link>https://archlinux.org/news/kiri-test-item/</link>
<description>fixture</description><pubDate>Thu, 10 Dec 2026 08:00:00 +0000</pubDate><guid isPermaLink="false">tag:archlinux.org,2026-12-10:/news/kiri-test-item/</guid></item>
</channel></rss>
X
cat > feed-empty.xml <<'X'
<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Arch Linux: Recent news updates (TEST FIXTURE, no items)</title><link>https://archlinux.org/news/</link></channel></rss>
X
cp feed-item.xml feed.xml
cat > srv.py <<'X'
import http.server, ssl, os
os.chdir("/run/xt/news")
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, f, *a): print("FEED-REQ", f % a, flush=True)
s = http.server.ThreadingHTTPServer(("127.0.0.1", 8443), H)
c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain("cert.pem", "key.pem")
s.socket = c.wrap_socket(s.socket, server_side=True)
s.serve_forever()
X
systemd-run -q --unit=xt-feed python3 /run/xt/news/srv.py
sleep 2
python3 -c 'import urllib.request; print("K: feed-fetch-test", len(urllib.request.urlopen("https://localhost:8443/feed.xml").read()))'
sed -i 's#^feed = .*#feed = https://localhost:8443/feed.xml#' /etc/kiri/update.conf; grep '^feed' /etc/kiri/update.conf
