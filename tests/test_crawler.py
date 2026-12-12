import threading, time, yaml
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest
from ctfl.crawler import Crawler

HITS = []
GOOD = "<html><head><title>Kitchen remodel ideas</title><meta name='description' content='Renovation tips'></head><body><h1>Kitchen remodel</h1>" + "<p>We cover kitchen renovation, cabinets and countertops for homeowners. </p>" * 12 + "</body></html>"
ROBOTS = "User-agent: *\nDisallow: /private\n"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        HITS.append((self.path, time.monotonic()))
        if self.path == "/robots.txt":
            return self._send(200, ROBOTS, "text/plain")
        if self.path.startswith("/private"): return self._send(200, GOOD)
        if self.path == "/ok": return self._send(200, GOOD)
        if self.path == "/ok2": return self._send(200, GOOD)
        if self.path == "/gone": return self._send(404, "nope")
        if self.path == "/pay": return self._send(402, "pay")
        if self.path == "/js": return self._send(200, "<html><head><title>x</title></head><body><div id=app></div></body></html>")
        if self.path == "/pdf": return self._send(200, "%PDF", "application/pdf")
        if self.path == "/redir":
            self.send_response(302); self.send_header("Location", "/ok"); self.end_headers(); return
        self._send(500, "err")
    def _send(self, code, body, ctype="text/html"):
        b = body.encode(); self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


@pytest.fixture(scope="module")
def server():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture
def crawler(tmp_path):
    cfg = yaml.safe_load(open("config.yaml"))
    cfg["crawl"]["scheme"] = "http://"
    cfg["crawl"]["rps_per_domain"] = 5.0
    cfg["crawl"]["timeout_s"] = 5
    HITS.clear()
    return Crawler(cfg, str(tmp_path / "c.sqlite"))


def test_ok_and_extraction(server, crawler):
    r = crawler.fetch_one(f"{server}/ok")
    assert r.outcome == "ok" and "Kitchen remodel" in r.title and "countertops" in r.text and r.desc


@pytest.mark.parametrize("path,outcome", [("gone", "dead"), ("pay", "paywall"), ("js", "js_or_empty"),
                                          ("pdf", "non_html"), ("private/x", "robots_disallowed"), ("boom", "http_error")])
def test_failures_are_classified_not_dropped(server, crawler, path, outcome):
    assert crawler.fetch_one(f"{server}/{path}").outcome == outcome


def test_robots_disallowed_page_never_requested(server, crawler):
    crawler.fetch_one(f"{server}/private/page")
    assert not any(p.startswith("/private") for p, _ in HITS)


def test_cache_prevents_refetch(server, crawler):
    crawler.fetch_one(f"{server}/ok2"); n = len(HITS)
    crawler.fetch_one(f"{server}/ok2")
    assert len(HITS) == n


def test_redirect_followed(server, crawler):
    assert crawler.fetch_one(f"{server}/redir").outcome == "ok"


def test_rate_limit_per_domain(server, tmp_path):
    cfg = yaml.safe_load(open("config.yaml")); cfg["crawl"]["scheme"] = "http://"; cfg["crawl"]["rps_per_domain"] = 4.0
    c = Crawler(cfg, str(tmp_path / "r.sqlite")); HITS.clear()
    c.fetch_many([f"{server}/ok", f"{server}/ok2", f"{server}/gone", f"{server}/pay"])
    ts = sorted(t for p, t in HITS)
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    assert min(gaps) >= 0.24  # 1/4 s minus scheduling jitter
