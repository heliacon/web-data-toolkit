"""Check your sitemaps and ask Google if your pages are indexed.

It uses the property, the credentials and the database file from basic_gsc_pull.py. Set those first.

1. Sitemaps: it lists the ones you submitted in Search Console, with their errors and when Google last read them. Then it
   reads them from your site to get the page addresses.
2. Pages: it asks the URL Inspection API about each page. Google allows 2,000 pages a day for each property. So half
   of each run is the pages with the most impressions and half is pages in the sitemap that nobody sees. A page checked in
   the last RECHECK_DAYS days is skipped, so run the script each day to work through a bigger site.

It writes sitemap_status, sitemap_pages, index_status and index_history (every check), and index_failures for the pages that Google gave an error for. This is what Google's index holds. It does not test the live page.
"""
import datetime as dt
import gzip
import io
import ipaddress
import os
import re
import socket
import sqlite3
from contextlib import closing
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree
import xml.parsers.expat
from concurrent.futures import ThreadPoolExecutor

import basic_gsc_pull as settings

# --- Change these settings ---
# The most pages to check in this run. Google's limit is 2,000 a day.
MAX_PAGES = 200
# Do not ask about a page again for this many days.
RECHECK_DAYS = 28
# Sitemaps to read when you have not submitted any, for example ("https://www.example.com/sitemap.xml",).
EXTRA_SITEMAPS = ()

# A file with more pages to check, such as the old and new addresses of a move. Google stops showing an old address after
# a move, so it is in none of the other lists. Every address in the file that starts with http is checked first.
EXTRA_PAGES_FILE = ""

# Requests at one time. Google allows 600 a minute.
WORKERS = 8
MAX_SITEMAPS, MAX_BYTES = 500, 60_000_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS sitemap_status (
    checked_at TEXT, site_url TEXT, sitemap TEXT,
    last_submitted TEXT, last_downloaded TEXT, is_pending INTEGER,
    errors INTEGER, warnings INTEGER, submitted_urls INTEGER,
    -- What this script found when it read the sitemap itself.
    read_urls INTEGER, read_error TEXT,
    PRIMARY KEY (site_url, sitemap)
);
CREATE TABLE IF NOT EXISTS index_status (
    checked_at TEXT, site_url TEXT, url TEXT,
    verdict TEXT, coverage_state TEXT, robots_txt_state TEXT, indexing_state TEXT, page_fetch_state TEXT,
    last_crawl TEXT, google_canonical TEXT, user_canonical TEXT,
    -- NULL when a sitemap could not be read, because the page might be in that one.
    in_sitemap INTEGER,
    PRIMARY KEY (site_url, url)
);
-- Every check, so that a page that drops out can be found later.
CREATE TABLE IF NOT EXISTS index_history (
    checked_at TEXT, site_url TEXT, url TEXT,
    verdict TEXT, coverage_state TEXT, robots_txt_state TEXT, indexing_state TEXT, page_fetch_state TEXT,
    last_crawl TEXT, google_canonical TEXT, user_canonical TEXT, in_sitemap INTEGER,
    PRIMARY KEY (site_url, url, checked_at)
);
-- The pages in your sitemaps, with the first and the last time this script found them there.
CREATE TABLE IF NOT EXISTS sitemap_pages (
    site_url TEXT, url TEXT, first_seen TEXT, last_seen TEXT,
    PRIMARY KEY (site_url, url)
);
CREATE TABLE IF NOT EXISTS index_failures (
    failed_at TEXT, site_url TEXT, url TEXT, error TEXT,
    PRIMARY KEY (site_url, url)
);
"""


NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _public(address):
    """An IPv6 address can hold an IPv4 one, and then the IPv4 one counts."""
    if address.version == 6 and (address.ipv4_mapped or address in NAT64):
        address = address.ipv4_mapped or ipaddress.ip_address(int(address) & 0xFFFFFFFF)
    return address.is_global


def allowed(address):
    """Only web addresses, and nothing inside this computer or its network."""
    parts = urllib.parse.urlsplit(address)
    if parts.scheme not in ("http", "https"):
        raise ValueError("not an http address")
    host = (parts.hostname or "").rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("a private network address")
    # The lookup also reads the other ways to write an address, such as 127.1. A host that has none fails in the fetch.
    try:
        found = {entry[4][0].split("%")[0] for entry in socket.getaddrinfo(host, None)}
    except (OSError, UnicodeError):
        found = set()
    private = sorted(address for address in found if not _public(ipaddress.ip_address(address)))
    if private:
        raise ValueError(f"{host} is at {private[0]}, a private network address (a VPN or an office network can cause this)")


class SafeRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_address):
        allowed(new_address)
        return super().redirect_request(request, file, code, message, headers, new_address)


OPENER = urllib.request.build_opener(SafeRedirects)


def fetch(address):
    allowed(address)
    request = urllib.request.Request(address, headers={"User-Agent": "web-data-toolkit sitemap check"})
    with OPENER.open(request, timeout=30) as response:
        content = response.read(MAX_BYTES + 1)
    if content[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(content)) as file:
            content = file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError("bigger than the 50MB that a sitemap can be")
    return content


def read_sitemap(content):
    """Return (kind, addresses). The kind is 'index' for a list of sitemaps and 'pages' for a list of pages."""
    if b"<!DOCTYPE" in content[:2000].upper():
        raise ValueError("not a sitemap (it has a DOCTYPE, like an HTML page)")
    # A DOCTYPE can define text that grows without end. The XML parser finds one in any encoding and after any comment.
    class RootReached(Exception):
        pass

    def refuse(*_):
        raise ValueError("not a sitemap (it has a DOCTYPE, like an HTML page)")

    def reached(*_):
        raise RootReached
    parser = xml.parsers.expat.ParserCreate()
    parser.StartDoctypeDeclHandler, parser.StartElementHandler = refuse, reached
    try:
        parser.Parse(content, True)
    except RootReached:
        pass
    root = ElementTree.fromstring(content)
    kind = {"sitemapindex": "index", "urlset": "pages"}.get(root.tag.rpartition("}")[2])
    if not kind:
        raise ValueError("not a sitemap or a sitemap index")
    # Only the <loc> of each entry: an image or a video has a <loc> of its own further in.
    return kind, [loc.text.strip() for entry in root for loc in entry if loc.tag.rpartition("}")[2] == "loc" and "image" not in loc.tag and loc.text]


def all_pages(sitemaps, get=fetch):
    """Return ({page: True} in the order found, {sitemap: (pages, error)}). A sitemap index has the pages of its sitemaps."""
    pages, read, waiting = {}, {}, list(sitemaps)
    while waiting and len(read) < MAX_SITEMAPS:
        address = waiting.pop(0)
        if address in read:
            continue
        try:
            kind, found = read_sitemap(get(address))
        except Exception as error:         # a sitemap that cannot be read is a finding, not a reason to stop
            read[address] = ([], 0, f"{address}: {error}")
            continue
        read[address] = (found, 0, "") if kind == "index" else ([], len(found), "")
        if kind == "index":
            waiting += found
        else:
            pages.update(dict.fromkeys(found, True))

    def total(top):
        count, error, seen, todo = 0, "", set(), [top]
        while todo:
            address = todo.pop()
            if address in seen:
                continue
            seen.add(address)
            children, own, fault = read.get(address, ([], 0, f"stopped after {MAX_SITEMAPS} sitemaps, so some were not read"))
            count, error, todo = count + own, error or fault, todo + children
        return count, error
    return pages, {address: total(address) for address in sitemaps}


def submitted(client):
    """The sitemaps in Search Console, as rows without the last two columns."""
    now, rows = stamp(), []
    for item in client.sitemaps().list(siteUrl=settings.SITE_URL).execute().get("sitemap", []):
        rows.append((now, settings.SITE_URL, item["path"], item.get("lastSubmitted"), item.get("lastDownloaded"), int(bool(item.get("isPending"))),
                     int(item.get("errors", 0)), int(item.get("warnings", 0)), sum(int(part.get("submitted", 0)) for part in item.get("contents", []) if part.get("type") == "web")))
    return rows


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def in_property(url):
    if settings.SITE_URL.startswith("sc-domain:"):
        domain, host = settings.SITE_URL[len("sc-domain:"):], urllib.parse.urlsplit(url).hostname or ""
        return host == domain or host.endswith("." + domain)
    return url.startswith(settings.SITE_URL)


def extra_pages():
    """The addresses in EXTRA_PAGES_FILE, in order and once each."""
    if not EXTRA_PAGES_FILE:
        return []
    with open(os.path.expanduser(EXTRA_PAGES_FILE), encoding="utf-8-sig") as file:
        return [url for url in dict.fromkeys(re.findall(r"https?://[^\s,;\"'<>]+", file.read())) if in_property(url)]


def to_check(db, sitemap_pages):
    """The pages people see in Google first, then the rest of the sitemap. Pages checked lately are left out."""
    try:
        shown = [row[0] for row in db.execute(
            "SELECT url FROM searchdata_url_impression WHERE site_url=? AND search_type='WEB' AND data_date >= "
            "(SELECT DATE(MAX(data_date), '-27 days') FROM searchdata_url_impression WHERE site_url=?) AND url NOT LIKE '%#%' GROUP BY url ORDER BY SUM(impressions) DESC, url",
            (settings.SITE_URL, settings.SITE_URL))]
    except sqlite3.OperationalError:       # no search data yet
        shown = []
    shown = list(dict.fromkeys(extra_pages() + shown))
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=RECHECK_DAYS)).isoformat(timespec="seconds")
    done = {row[0] for row in db.execute("SELECT url FROM index_status WHERE site_url=? AND checked_at >= ?", (settings.SITE_URL, since))}
    # A page that failed waits until there is room, or it would take a place in every run.
    failed = {row[0] for row in db.execute("SELECT url FROM index_failures WHERE site_url=?", (settings.SITE_URL,))} - done
    # Half of the run goes to pages in the sitemap that nobody sees, because those are the ones most likely to be missing.
    seen = set(shown)
    skip = done | failed
    first = [url for url in shown if url not in skip]
    unseen = [url for url in sitemap_pages if url not in seen and url not in skip and in_property(url)]
    half = min(len(unseen), max(MAX_PAGES // 2, MAX_PAGES - len(first)))
    chosen = first[:MAX_PAGES - half] + unseen[:half]
    again = [url for url in [*shown, *(url for url in sitemap_pages if url not in seen)] if url in failed and in_property(url)]
    return chosen + again[:MAX_PAGES - len(chosen)], len(first) + len(unseen) + len(again)


def inspect(client, url):
    result = client.urlInspection().index().inspect(body={"inspectionUrl": url, "siteUrl": settings.SITE_URL}).execute(num_retries=2)
    status = result["inspectionResult"].get("indexStatusResult", {})
    return tuple(status.get(name) for name in ("verdict", "coverageState", "robotsTxtState", "indexingState", "pageFetchState", "lastCrawlTime", "googleCanonical", "userCanonical"))


def main():
    client = settings.connect_google()
    with closing(sqlite3.connect(settings.DB_FILE)) as db, db:      # the second db saves the changes
        os.chmod(settings.DB_FILE, 0o600)
        db.executescript(SCHEMA)
        rows = submitted(client)
        pages, read = all_pages([row[2] for row in rows] + [address for address in EXTRA_SITEMAPS if address not in {row[2] for row in rows}])
        listed = {row[2] for row in rows}
        rows += [(stamp(), settings.SITE_URL, address, None, None, 0, 0, 0, 0) for address in EXTRA_SITEMAPS if address not in listed]
        with db:
            db.execute("DELETE FROM sitemap_status WHERE site_url=?", (settings.SITE_URL,))
            db.executemany("INSERT INTO sitemap_status VALUES (?,?,?,?,?,?,?,?,?,?,?)", [(*row, *read[row[2]]) for row in rows])
            # Checks from before the history was kept.
            db.execute("INSERT OR IGNORE INTO index_history SELECT * FROM index_status")
            now = stamp()
            db.executemany("INSERT INTO sitemap_pages VALUES (?,?,?,?) ON CONFLICT (site_url, url) DO UPDATE SET last_seen=excluded.last_seen", [(settings.SITE_URL, url, now, now) for url in pages])
        for row in rows:
            count, error = read[row[2]]
            print(f"{row[2]}: Google last read it {(row[4] or 'never')[:10]}, {row[6]} errors, {row[7]} warnings; {count:,} pages found now" + (f"; COULD NOT READ {error}" if error else ""))
        if not rows:
            print("No sitemaps in Search Console. Put yours in EXTRA_SITEMAPS to check its pages too.")

        unread = any(error for _count, error in read.values())
        urls, waiting = to_check(db, pages)
        print(f"Checking {len(urls)} of the {waiting:,} pages that have no recent check")
        local = threading.local()

        def one(url):
            # The Google client is not safe to share between threads, so each thread gets its own.
            if not hasattr(local, "client"):
                local.client = settings.connect_google()
            return inspect(local.client, url)
        failed = 0
        with ThreadPoolExecutor(WORKERS) as pool:
            for start in range(0, len(urls), 50):
                group = urls[start:start + 50]
                jobs = [(url, pool.submit(one, url)) for url in group]
                results, faults, stop = [], [], None
                for url, job in jobs:
                    try:
                        results.append((stamp(), settings.SITE_URL, url, *job.result(), 1 if url in pages else None if unread else 0))
                    except Exception as error:
                        failed += 1
                        if getattr(getattr(error, "resp", None), "status", None) in (403, 429, "403", "429"):
                            stop = error
                        else:
                            faults.append((stamp(), settings.SITE_URL, url, str(error)[:200]))
                        print(f"  {url}: {error}")
                with db:
                    for table in ("index_status", "index_history"):
                        db.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * 12)})", results)
                    db.executemany("DELETE FROM index_failures WHERE site_url=? AND url=?", [row[1:3] for row in results])
                    db.executemany("INSERT OR REPLACE INTO index_failures VALUES (?,?,?,?)", faults)
                if stop:
                    print("Stopped: Google refused the request, so the daily limit is used up or the login can't inspect this property.")
                    break
        for state, count in db.execute("SELECT coverage_state, COUNT(*) FROM index_status WHERE site_url=? GROUP BY 1 ORDER BY 2 DESC", (settings.SITE_URL,)):
            print(f"  {count:6,}  {state}")
        if failed:
            print(f"{failed} pages could not be checked. They are tried again when there is room.")
    print("Done:", settings.DB_FILE)


if __name__ == "__main__":
    main()
