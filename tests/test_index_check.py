"""basic_totals.py and basic_index_check.py with a fake Google client and fake sitemaps (no network)."""
import datetime as dt
import gzip
import pathlib
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_pull_scripts import SITE, fake_google_modules, load  # noqa: E402

NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
IMAGE = '<image:image xmlns:image="i"><image:loc>https://example.com/p.png</image:loc></image:image>'


def PAGES(*urls):
    return (f"<urlset {NS}>" + "".join(f"<url><loc> {url} </loc>{IMAGE}</url>" for url in urls) + "</urlset>").encode()


FILES = {"https://example.com/index.xml": f"<sitemapindex {NS}><sitemap><loc>https://example.com/one.xml.gz</loc></sitemap><sitemap><loc>https://example.com/index.xml</loc></sitemap><sitemap><loc>https://example.com/gone.xml</loc></sitemap></sitemapindex>".encode(),
         "https://example.com/one.xml.gz": PAGES("https://example.com/a", "https://example.com/new", "https://other.com/x")}


class Refused(Exception):
    resp = types.SimpleNamespace(status=429)


class FakeClient:
    def __init__(self, broken=(), refused=()):
        self.asked, self.broken, self.refused, self.bodies = [], broken, refused, []

    def __getattr__(self, name):              # client.urlInspection().index() and client.sitemaps()
        return lambda *args, **kwargs: self

    def list(self, siteUrl):
        return types.SimpleNamespace(execute=lambda: {"sitemap": [{"path": "https://example.com/index.xml", "errors": "1", "warnings": "0", "lastDownloaded": "2026-12-01T00:00:00Z", "contents": [{"type": "web", "submitted": "3"}]}]})

    def inspect(self, body):
        url = body["inspectionUrl"]

        def execute(num_retries=0):
            self.asked.append(url)
            if url in self.refused:
                raise Refused("quota")
            if url in self.broken:
                raise RuntimeError("500")
            return {"inspectionResult": {"indexStatusResult": {"verdict": "PASS", "coverageState": "Submitted and indexed", "googleCanonical": url}}}
        return types.SimpleNamespace(execute=execute)

    def query(self, siteUrl, body):
        self.bodies.append(body)
        first, last = dt.date.fromisoformat(body["startDate"]), dt.date.fromisoformat(body["endDate"])
        rows = [{"keys": [str(first + dt.timedelta(days=n))], "clicks": 5, "impressions": 50, "position": 3.2} for n in range((last - first).days + 1)]
        return types.SimpleNamespace(execute=lambda: {"rows": rows})


class Scripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = str(pathlib.Path(self.tmp.name) / "gsc.db")

    def tearDown(self):
        self.tmp.cleanup()

    def script(self, name, client):
        module = load(name, fake_google_modules({}, []))
        module.settings.SITE_URL, module.settings.DB_FILE, module.settings.connect_google = SITE, self.db_file, lambda: client
        return module

    def rows(self, sql):
        with sqlite3.connect(self.db_file) as db:
            return db.execute(sql).fetchall()

    def check(self, client, **changes):
        module = self.script("basic_index_check", client)
        for name, value in changes.items():
            setattr(module, name, value)
        read = module.all_pages
        with mock.patch("builtins.print"), mock.patch.object(module, "all_pages", lambda sitemaps: read(sitemaps, FILES.__getitem__)):
            module.main()
        return module

    def shown(self, *urls):
        module = self.script("basic_index_check", None)
        with sqlite3.connect(self.db_file) as db:
            db.executescript(module.settings.SCHEMA)
            db.executemany("INSERT INTO searchdata_url_impression VALUES ('2026-12-01',?,?,'q',0,0,'gbr','WEB','MOBILE',?,0,0)", [(SITE, url, 100 - n) for n, url in enumerate(urls)])

    def test_sitemaps_are_read_through_an_index(self):
        module = self.script("basic_index_check", None)
        pages, totals = module.all_pages(["https://example.com/index.xml"], FILES.__getitem__)
        self.assertEqual(list(pages), ["https://example.com/a", "https://example.com/new", "https://other.com/x"])      # no image addresses
        count, error = totals["https://example.com/index.xml"]
        self.assertEqual(count, 3)
        self.assertIn("gone.xml", error)

    def test_what_is_not_a_sitemap_is_refused(self):
        module = self.script("basic_index_check", None)
        for content, message in ((b"<!doctype html><html></html>", "DOCTYPE"), (b"<rss></rss>", "not a sitemap")):
            with self.assertRaisesRegex(ValueError, message):
                module.read_sitemap(content)
        with self.assertRaisesRegex(ValueError, "not an http address"):
            module.fetch("file:///etc/passwd")

    def test_a_gzip_file_is_opened_and_a_huge_one_is_refused(self):
        module = self.script("basic_index_check", None)
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.side_effect = lambda size: gzip.compress(b"x" * 50)
        with mock.patch.object(module.urllib.request, "urlopen", return_value=reply):
            self.assertEqual(module.fetch("https://example.com/s.xml.gz"), b"x" * 50)
            module.MAX_BYTES = 49
            with self.assertRaisesRegex(ValueError, "bigger"):
                module.fetch("https://example.com/s.xml.gz")

    def test_pages_with_impressions_and_unseen_sitemap_pages_are_checked_once(self):
        self.shown("https://example.com/a", "https://example.com/b", "https://example.com/a#part")
        client = FakeClient()
        self.check(client)
        self.assertEqual(sorted(client.asked), ["https://example.com/a", "https://example.com/b", "https://example.com/new"])      # not other.com and not the #part
        self.assertEqual(self.rows("SELECT url, in_sitemap, verdict FROM index_status ORDER BY url"), [("https://example.com/a", 1, "PASS"), ("https://example.com/b", 0, "PASS"), ("https://example.com/new", 1, "PASS")])
        self.assertEqual([row[:4] for row in self.rows("SELECT errors, submitted_urls, read_urls, read_error LIKE '%gone.xml%' FROM sitemap_status")], [(1, 3, 3, 1)])
        self.check(client)
        self.assertEqual(len(client.asked), 3)

    def test_the_limit_leaves_room_for_unseen_pages(self):
        self.shown(*(f"https://example.com/{n}" for n in range(10)))
        client = FakeClient()
        self.check(client, MAX_PAGES=4)
        self.assertEqual(sorted(client.asked), ["https://example.com/0", "https://example.com/1", "https://example.com/a", "https://example.com/new"])

    def test_a_failed_page_is_tried_again(self):
        self.shown("https://example.com/a", "https://example.com/b")
        self.check(FakeClient(broken=("https://example.com/b",)))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM index_status"), [(2,)])
        again = FakeClient()
        self.check(again)
        self.assertEqual(again.asked, ["https://example.com/b"])

    def test_a_refusal_stops_after_the_group_and_keeps_what_it_has(self):
        self.shown(*(f"https://example.com/{n:03d}" for n in range(120)))
        client = FakeClient(refused=("https://example.com/010",))
        self.check(client, MAX_PAGES=120)
        self.assertEqual((len(client.asked), self.rows("SELECT COUNT(*) FROM index_status")), (50, [(49,)]))

    def test_only_pages_in_the_property(self):
        module = self.script("basic_index_check", None)
        self.assertEqual([module.in_property(u) for u in ("https://example.com/a", "https://shop.example.com/a", "https://notexample.com/a")], [True, True, False])
        module.settings.SITE_URL = "https://example.com/blog/"
        self.assertEqual([module.in_property(u) for u in ("https://example.com/blog/a", "https://example.com/a")], [True, False])

    def test_totals_ask_for_no_query(self):
        client = FakeClient()
        module = self.script("basic_totals", client)
        module.settings.START_DATE, module.settings.END_DATE = "2026-12-01", "2026-12-10"
        with mock.patch("builtins.print"):
            module.main()
            module.main()
        self.assertEqual({tuple(body["dimensions"]) for body in client.bodies}, {("date",)})
        self.assertEqual(self.rows("SELECT COUNT(*), SUM(clicks), MIN(data_date), MAX(data_date) FROM search_totals_daily"), [(10, 50, "2026-12-01", "2026-12-10")])


if __name__ == "__main__":
    unittest.main()
