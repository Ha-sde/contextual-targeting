"""Polite, cached, failure-aware crawler.

* robots.txt honoured per RFC 9309 (4xx -> allowed, 5xx/unreachable -> treated as disallowed)
* <= 1 request / second / domain (a per-domain lock + next-allowed timestamp; also applies to robots.txt
  and to every redirect hop), descriptive User-Agent
* every response - including failures - is cached in SQLite, so a page is never fetched twice
* outcomes are classified, never dropped: ok | dead | blocked | paywall | robots_disallowed |
  robots_unreachable | js_or_empty | non_html | timeout | connection_error | ssl_error | http_error
* content extraction: trafilatura (boilerplate removal) + title / h1 / meta description
"""
from __future__ import annotations
import logging
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

import requests

log = logging.getLogger(__name__)
OK = "ok"
FAIL_TRANSIENT = {"timeout", "connection_error", "ssl_error"}


@dataclass
class CrawlResult:
    url: str
    outcome: str
    status: int = 0
    title: str = ""
    h1: str = ""
    desc: str = ""
    text: str = ""
    error: str = ""
    final_url: str = ""

    @property
    def ok(self) -> bool:
        return self.outcome == OK


class Cache:
    def __init__(self, path: str):
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.conn.execute("""CREATE TABLE IF NOT EXISTS pages(
                url TEXT PRIMARY KEY, outcome TEXT, status INT, title TEXT, h1 TEXT, desc TEXT,
                text TEXT, error TEXT, final_url TEXT, fetched_at REAL)""")
            self.conn.execute("""CREATE TABLE IF NOT EXISTS robots(
                domain TEXT PRIMARY KEY, status INT, body TEXT, fetched_at REAL)""")
            self.conn.commit()

    def get(self, url: str) -> CrawlResult | None:
        with self.lock:
            r = self.conn.execute("SELECT url,outcome,status,title,h1,desc,text,error,final_url FROM pages WHERE url=?",
                                  (url,)).fetchone()
        return CrawlResult(*r) if r else None

    def get_many(self, urls: list[str]) -> dict[str, CrawlResult]:
        out = {}
        with self.lock:
            for i in range(0, len(urls), 500):
                chunk = urls[i:i + 500]
                q = ",".join("?" * len(chunk))
                for r in self.conn.execute(
                        f"SELECT url,outcome,status,title,h1,desc,text,error,final_url FROM pages WHERE url IN ({q})", chunk):
                    out[r[0]] = CrawlResult(*r)
        return out

    def put(self, r: CrawlResult):
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO pages VALUES(?,?,?,?,?,?,?,?,?,?)",
                              (r.url, r.outcome, r.status, r.title, r.h1, r.desc, r.text, r.error, r.final_url, time.time()))
            self.conn.commit()

    def get_robots(self, domain: str):
        with self.lock:
            return self.conn.execute("SELECT status, body FROM robots WHERE domain=?", (domain,)).fetchone()

    def put_robots(self, domain: str, status: int, body: str):
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO robots VALUES(?,?,?,?)", (domain, status, body, time.time()))
            self.conn.commit()

    def stats(self) -> dict:
        with self.lock:
            return dict(self.conn.execute("SELECT outcome, COUNT(*) FROM pages GROUP BY outcome").fetchall())


# ------------------------------------------------------------------------------------------------
def extract_page(html: str) -> tuple[str, str, str, str]:
    """-> (title, h1, meta description, main text)"""
    title = h1 = desc = text = ""
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        if soup.title and soup.title.string:
            title = soup.title.string.strip()
        og = soup.find("meta", attrs={"property": "og:title"})
        if og and og.get("content") and not title:
            title = og["content"].strip()
        h = soup.find("h1")
        if h:
            h1 = h.get_text(" ", strip=True)
        md = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
        if md and md.get("content"):
            desc = md["content"].strip()
    except Exception as e:  # pragma: no cover
        log.debug("bs4 failed: %s", e)
    try:
        import trafilatura
        text = trafilatura.extract(html, include_comments=False, include_tables=False, favor_precision=True) or ""
    except Exception as e:  # pragma: no cover
        log.debug("trafilatura failed: %s", e)
    if not text:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")
            text = " ".join(p.get_text(" ", strip=True) for p in soup.find_all("p"))
        except Exception:
            text = ""
    return title[:300], h1[:300], desc[:600], text[:6000]


PAYWALL_PAT = re.compile(r"subscribe to (continue|read)|isAccessibleForFree\"?\s*:\s*\"?false|"
                         r"create a free account to (continue|read)|sign in to (continue|read)", re.I)


class Crawler:
    def __init__(self, cfg: dict, cache_path: str):
        self.cc = cfg["crawl"]
        self.cache = Cache(cache_path)
        self.ua = self.cc["user_agent"]
        self.token = self.ua.split("/")[0]
        self.min_interval = 1.0 / float(self.cc["rps_per_domain"])
        self.scheme = self.cc.get("scheme", "https://")
        self._dom_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._guard = threading.Lock()
        self._next_ok: dict[str, float] = {}
        self._robots: dict[str, tuple[robotparser.RobotFileParser | None, str]] = {}
        self.n_network = 0   # real HTTP requests made this run (for tests / reporting)

    # -- politeness ------------------------------------------------------------------------
    def _lock_for(self, domain: str) -> threading.Lock:
        with self._guard:
            return self._dom_locks[domain]

    def _throttled_get(self, domain: str, url: str, **kw):
        """Serialise per domain and enforce the minimum interval *between request starts*."""
        with self._lock_for(domain):
            wait = self._next_ok.get(domain, 0) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._next_ok[domain] = time.monotonic() + self.min_interval
            self.n_network += 1
            return requests.get(url, headers={"User-Agent": self.ua, "Accept": "text/html,application/xhtml+xml"},
                                timeout=self.cc["timeout_s"], **kw)

    # -- robots ----------------------------------------------------------------------------
    def _robots_for(self, domain: str):
        if domain in self._robots:
            return self._robots[domain]
        row = self.cache.get_robots(domain)
        if row is None:
            status, body = 0, ""
            try:
                r = self._throttled_get(domain, f"{self.scheme}{domain}/robots.txt", allow_redirects=True)
                status, body = r.status_code, (r.text[:500000] if r.status_code == 200 else "")
            except requests.RequestException:
                status = -1
            self.cache.put_robots(domain, status, body)
        else:
            status, body = row
        if status == 200:
            rp = robotparser.RobotFileParser()
            rp.parse(body.splitlines())
            res = (rp, "ok")
        elif 400 <= status < 500:
            res = (None, "no_robots")           # RFC 9309: unavailable -> no restrictions
        else:
            res = (None, "unreachable")         # 5xx / network error -> assume disallowed
        self._robots[domain] = res
        return res

    def _allowed(self, domain: str, url: str) -> tuple[bool, str]:
        rp, why = self._robots_for(domain)
        if why == "unreachable":
            return False, "robots_unreachable"
        if rp is None:
            return True, ""
        if not rp.can_fetch(self.token, url) and not rp.can_fetch(self.ua, url):
            return False, "robots_disallowed"
        d = rp.crawl_delay(self.token)
        if d:
            self._next_ok[domain] = max(self._next_ok.get(domain, 0), time.monotonic() + min(float(d), 10.0))
        return True, ""

    # -- one page --------------------------------------------------------------------------
    def fetch_one(self, url: str) -> CrawlResult:
        cached = self.cache.get(url)
        if cached is not None and not (self.cc.get("retry_transient") and cached.outcome in FAIL_TRANSIENT):
            return cached
        res = self._fetch(url)
        self.cache.put(res)
        return res

    def _fetch(self, url: str) -> CrawlResult:
        cur = f"{self.scheme}{url}"
        domain = url.split("/")[0]
        try:
            for _hop in range(4):
                host = urlsplit(cur).netloc.lower()
                ok, why = self._allowed(host, cur)
                if not ok:
                    return CrawlResult(url, why, 0, final_url=cur)
                r = self._throttled_get(host, cur, allow_redirects=False, stream=True)
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    cur = urljoin(cur, r.headers["Location"])
                    r.close()
                    continue
                break
            else:
                return CrawlResult(url, "http_error", 310, error="too many redirects", final_url=cur)
            code = r.status_code
            if code in (404, 410):
                return CrawlResult(url, "dead", code, final_url=cur)
            if code in (401, 402):
                return CrawlResult(url, "paywall", code, final_url=cur)
            if code in (403, 429, 451, 503):
                return CrawlResult(url, "blocked", code, final_url=cur)
            if code >= 400:
                return CrawlResult(url, "http_error", code, final_url=cur)
            ctype = r.headers.get("Content-Type", "").lower()
            if ctype and "html" not in ctype and "xml" not in ctype and "text" not in ctype:
                return CrawlResult(url, "non_html", code, error=ctype, final_url=cur)
            raw = b""
            for chunk in r.iter_content(65536):
                raw += chunk
                if len(raw) >= self.cc["max_bytes"]:
                    break
            r.close()
            html = raw.decode(r.encoding or "utf-8", errors="replace")
            title, h1, desc, text = extract_page(html)
            total = len((title + " " + desc + " " + text).strip())
            if PAYWALL_PAT.search(html) and len(text) < 600:
                return CrawlResult(url, "paywall", code, title, h1, desc, text, "paywall markers", cur)
            if total < self.cc["min_text_chars"]:
                return CrawlResult(url, "js_or_empty", code, title, h1, desc, text, "too little text", cur)
            return CrawlResult(url, OK, code, title, h1, desc, text, "", cur)
        except requests.Timeout:
            return CrawlResult(url, "timeout", 0, error="timeout")
        except requests.exceptions.SSLError as e:
            return CrawlResult(url, "ssl_error", 0, error=str(e)[:200])
        except requests.RequestException as e:
            return CrawlResult(url, "connection_error", 0, error=str(e)[:200])

    # -- many pages ------------------------------------------------------------------------
    def fetch_many(self, urls: list[str]) -> list[CrawlResult]:
        # round-robin across domains so worker threads are not all blocked on one domain's lock
        by_dom: dict[str, list[str]] = defaultdict(list)
        for u in urls:
            by_dom[u.split("/")[0]].append(u)
        order, queues = [], list(by_dom.values())
        while any(queues):
            for q in queues:
                if q:
                    order.append(q.pop(0))
        done = 0
        results: dict[str, CrawlResult] = {}
        with ThreadPoolExecutor(max_workers=int(self.cc["workers"])) as ex:
            for u, res in zip(order, ex.map(self.fetch_one, order)):
                results[u] = res
                done += 1
                if done % 50 == 0:
                    log.info("crawled %d/%d", done, len(order))
        return [results[u] for u in urls]
