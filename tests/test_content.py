"""Content audit, gaps, links, migrations, index history and seasons. Each test has an answer that's known from how its data was made."""
import contextlib
import datetime as dt
import gzip
import json
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "site"))

from toolkit import insights, audit, demo, diagnose, fetch, headlines, lists, measures, migration, opportunities, panels  # noqa: E402
from toolkit.config import load_config  # noqa: E402
import showcase  # noqa: E402

HOME = "https://www.example.com"
SITE = "sc-domain:example.com"


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)

    def file(self, content, name="f.csv"):
        path = pathlib.Path(self.tmp.name, name)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return str(path)

    def test_a_sitemap_a_cms_list_and_a_plain_list(self):
        xml = b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://a.example/x/</loc><lastmod>2026-11-01</lastmod></url></urlset>'
        for content in (xml, gzip.compress(xml), "url\nhttps://a.example/x/\n", "https://a.example/x/\n", "ID;Page URL\n1;https://A.example/x\n", "\ufeffAddress,Status\nhttp://a.example/x/#top,200\n", "url\n/x/\n".encode("utf-16")):
            with self.subTest(content=content[:30]):
                self.assertEqual(list(lists.pages_in(self.file(content), "a.example")), ["a.example/x"])
        self.assertEqual(lists.pages_in(self.file(xml))["a.example/x"]["published"], "")                 # a sitemap says when a page changed
        self.assertEqual(lists.pages_in(self.file("url,Publish_Date\nhttps://a.example/x/,2026-11-01T10:00\n"))["a.example/x"]["published"], "2026-11-01")

    def test_what_is_refused(self):
        bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><urlset><url><loc>&a;</loc></url></urlset>'
        index = '<sitemapindex><sitemap><loc>https://a.example/s.xml</loc></sitemap></sitemapindex>'
        for content, words, read in ((bomb, "isn't a sitemap this can read", lists.pages_in), (bomb.encode("utf-16"), "", lists.pages_in), (index, "is a list of sitemaps", lists.pages_in), ("name,price\nx,1\n", "has no column for the address", lists.pages_in),
                                     ("url\n", "has no addresses", lists.pages_in), ("", "is empty", lists.pages_in), ("old,new\n/a,/b\n/a,/c\n", "goes to two addresses", lists.moves_in),
                                     ("old,new\n/a,/b\n/b,/a\n", "goes round in a circle", lists.moves_in), ("old,new\n/a,/a/\n", "are the same apart from http", lists.moves_in), ("old,new\nhttp://a.example/x,https://a.example/x/\n", "are the same apart from http", lists.moves_in), ("old,new\n/a,\n", "has no moves in it", lists.moves_in), ("source,destination\n/a,/a#x\n", "has no links between pages", lists.links_in)):
            with self.subTest(content=content[:40]), self.assertRaises(ValueError) as said:
                read(self.file(content), "a.example")
            self.assertIn(words, str(said.exception))
        with self.assertRaises(ValueError):
            lists.pages_in("nothing-here.csv")

    def test_a_page_that_moved_twice_gets_its_last_address(self):
        got = lists.moves_in(self.file("old,new\n/a,/b\n/b,/c\n/x,/c\n"), "a.example")
        self.assertEqual({old: new for old, (_first, new, _written) in got.items()}, {"a.example/a": "a.example/c", "a.example/b": "a.example/c", "a.example/x": "a.example/c"})

    def test_what_is_left_out_of_a_list_is_counted(self):
        left = {}
        text = "Address,Content Type,Status Code,Published\nwww.a.example/x/,text/html,200,2026-11-01\nhttps://a.example/logo.png,image/png,200,\nhttps://a.example/gone,text/html,404,\nhttps://a.example/y,text/html,200,15/11/2026\nnothing,text/html,200,\n"
        self.assertEqual(set(lists.pages_in(self.file(text), "a.example", left)), {"www.a.example/x", "a.example/y"})
        self.assertEqual(left, {"files": 2, "addresses": 1, "dates": 1})
        self.assertEqual(list(lists.pages_in(self.file("sep=;\nurl;name\nhttps://a.example/x;1\n"), "a.example")), ["a.example/x"])

    def test_the_from_and_to_of_a_crawler(self):
        for heads in ("From,To,Target", "Target,From,To", "Source,Destination,Target", "Referring URL,Target URL,x"):
            row = "_blank,/a,/b" if heads.startswith("Target,") else "/a,/b,_blank"
            self.assertEqual(lists.links_in(self.file(f"{heads}\n{row}\n"), "a.example"), {("a.example/a", "a.example/b")}, heads)

    def test_only_links_between_pages_count(self):
        text = "Type,Source,Destination\nHyperlink,/a,/b\nImage,/a,/pic\nHyperlink,/a,/a#part\nHyperlink,/a,mailto:x@example.com\n"
        self.assertEqual(lists.links_in(self.file(text), "a.example"), {("a.example/a", "a.example/b")})


class Site(unittest.TestCase):
    """A small site made for one test."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name)
        self.db = sqlite3.connect(self.folder / "s.db"); self.addCleanup(self.db.close)
        self.db.executescript(demo.schema()); self.db.executescript(demo.schema("basic_index_check.py"))
        self.cfg = dict(demo.demo_config(self.folder / "s.db"), site_url=SITE, host="www.example.com", known_breaks=[])
        self.cfg["query_classes"] = {"brand_regex": "acme"}

    def show(self, first, days, *rows):
        """rows are (path, query, impressions, clicks, position) for every one of the days."""
        for n in range(days):
            day = str(dt.date.fromisoformat(first) + dt.timedelta(days=n))
            for path, query, shown, clicks, position in rows:
                self.db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day, SITE, HOME + path, query, int(query is None), 0, "gbr", "WEB", "MOBILE", shown, clicks, (position - 1) * shown))
                self.db.execute("INSERT OR IGNORE INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day, SITE, query, int(query is None), "gbr", "WEB", "MOBILE", shown, clicks, (position - 1) * shown))
        self.db.commit()

    def file(self, text, name="f.csv"):
        (self.folder / name).write_text(text)
        return str(self.folder / name)

    def report(self, name, start, end, compare="previous", **opts):
        return fetch.run_report(name, self.cfg, "sqlite", start, end, compare, "WEB", [], opts)

    def checked(self, day, *pages):
        """pages are (path, verdict, state)."""
        for path, verdict, state in pages:
            row = (day + "T09:00:00+00:00", SITE, HOME + path, verdict, state, "ALLOWED", "INDEXING_ALLOWED", "SUCCESSFUL", None, HOME + path if verdict == "PASS" else None, None, 1)
            for table in ("index_status", "index_history"):
                self.db.execute(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * 12)})", row)
        self.db.commit()

    # ---- every page

    def test_never_shown_shown_before_and_shown_now(self):
        self.show("2026-09-01", 10, ("/old/", "old thing", 10, 1, 3))
        self.show("2026-11-01", 28, ("/now/", "now thing", 10, 2, 3), ("/now/#part", "now thing part", 5, 0, 4))
        listed = self.file("url\n/now\n/old/\n/never/\n")
        rows = {row["page"].replace(HOME, ""): row for row in self.report("page_list", "2026-11-01", "2026-11-28", file=listed)["rows"]}
        self.assertEqual({page: (row["seen"], row["clicks"], row["clicks_all"], row["in_list"]) for page, row in rows.items()},
                         {"/now/": ("in these dates", 56, 56, "yes"), "/old/": ("before these dates", 0, 10, "yes"), "/never/": ("never", 0, 0, "yes")})
        self.assertEqual(rows["/now/"]["impressions"], 28 * 15)
        self.assertEqual((rows["/now/"]["first_seen"], rows["/now/"]["last_seen"], rows["/now/"]["data_start"]), ("2026-11-01", "2026-11-28", "2026-09-01"))
        self.assertIn("CHECK: none of the pages in your list are in the data", " ".join(self.report("page_list", "2026-11-01", "2026-11-28", file=self.file("url\nhttps://other.example/a\n"))["notes"]))

    def test_two_spellings_of_a_page_are_one_page(self):
        name, respell = audit.one_name([{"page": f"{HOME}/a/"}], "www.example.com")
        self.assertEqual((name("http://www.example.com/a"), name(f"{HOME}/b/")), (f"{HOME}/a/", f"{HOME}/b/"))
        self.assertEqual(respell([{"page": "http://www.example.com/a", "other_page": f"{HOME}/a/"}, {"page": "http://www.example.com/a", "other_page": f"{HOME}/b/"}]), [{"page": f"{HOME}/a/", "other_page": f"{HOME}/b/"}])
        row = lambda key, state, chosen: {"level": "page", "key": key, "state": state, "google_canonical": chosen}
        self.assertEqual(audit.index_problems([row("http://www.example.com/a/", "Page with redirect", None), row("http://www.example.com/a", "Duplicate", f"{HOME}/a/")], name), {})
        self.assertEqual(list(audit.index_problems([row("http://www.example.com/a/", "Not found (404)", None)], name)), [f"{HOME}/a/"])
        self.assertEqual(audit.index_problems([row(f"{HOME}/a", "Alternate page with proper canonical tag", f"{HOME}/a/")], name), {})

    def test_a_page_that_moved_to_https_or_got_a_slash_is_still_the_same_page(self):
        self.show("2025-10-01", 304, ("/steady/", "steady thing", 100, 20, 3), ("/moved/", "moved thing", 100, 20, 3)); self.show("2026-08-01", 120, ("/steady/", "steady thing", 100, 20, 3), ("/moved/", "moved thing", 100, 20, 3))
        for before in ("http://www.example.com/moved/", f"{HOME}/moved"):
            self.db.execute("UPDATE searchdata_url_impression SET url = ? WHERE url IN (?, 'http://www.example.com/moved/', ?) AND data_date < '2026-08-01'", (before, f"{HOME}/moved/", f"{HOME}/moved")); self.db.commit()
            with self.subTest(before):
                self.assertEqual(self.report("fading_pages", "2025-10-01", "2026-11-28")["rows"], [])
        self.db.execute("DELETE FROM searchdata_url_impression WHERE url = ? AND data_date > '2026-09-01'", (f"{HOME}/moved/",)); self.db.commit()
        self.assertEqual([row["page"] for row in self.report("fading_pages", "2025-10-01", "2026-11-28")["rows"]], [f"{HOME}/moved/"])            # a real fall is still found, under its latest name

    def test_an_address_google_has_under_another_spelling_is_fine(self):
        self.show("2026-11-01", 28, ("/a/", "a thing", 10, 2, 3)); self.checked("2026-11-20", ("/a/", "PASS", "Submitted and indexed"), ("/a", "NEUTRAL", "Crawled - currently not indexed"), ("/b", "NEUTRAL", "Crawled - currently not indexed"))
        rows = {row["key"].replace(HOME, ""): row for row in self.report("index_status", "2026-11-01", "2026-11-28")["rows"] if row["level"] == "page"}
        self.assertEqual({key: row["another_spelling_is_fine"] for key, row in rows.items()}, {"/a": "yes", "/b": "no"})
        name, _respell = audit.one_name([{"page": f"{HOME}/a/"}, {"page": f"{HOME}/b/"}], "www.example.com")
        self.assertEqual(list(audit.index_problems(list(rows.values()), name)), [f"{HOME}/b/"])

    def test_a_real_index_problem_is_not_hidden_by_another_spelling(self):
        self.show("2026-11-01", 28, ("/a/", "a thing", 10, 2, 3), ("/c/", "c thing", 10, 2, 3))
        self.checked("2025-06-01", ("/a", "PASS", "Submitted and indexed")); self.checked("2026-11-20", ("/a/", "FAIL", "Server error (5xx)"), ("/c", "PASS", "Submitted and indexed"), ("/c/", "FAIL", "Blocked by robots.txt"))
        rows = {row["key"].replace(HOME, ""): row["another_spelling_is_fine"] for row in self.report("index_status", "2026-11-01", "2026-11-28")["rows"] if row["level"] == "page"}
        page = lambda chosen, state: {"url": f"{HOME}/a/", "coverage_state": state, "google_canonical": chosen, "user_canonical": None, "verdict": "FAIL", "checked_at": "2026-11-20", "clicks": 9, "impressions": 90, "last_crawl": None,
                                      "page_fetch_state": None, "robots_txt_state": None, "in_sitemap": 1}
        good = dict(page("http://www.example.com/a/", "Submitted and indexed"), url="http://www.example.com/a/", verdict="PASS", clicks=0, impressions=0)
        for chosen, state, want in ((f"{HOME}/a/", "Server error (5xx)", "no"), (f"{HOME}/other/", "Page with redirect", "no"), (None, "Page with redirect", "yes"), ("http://www.example.com/a/", "Duplicate", "yes")):
            got = insights.derive_index([page(chosen, state), good], self.cfg, (dt.date(2026, 11, 1), dt.date(2026, 11, 28)), None, [], {})[0]
            self.assertEqual([row["another_spelling_is_fine"] for row in got if row["level"] == "page"], [want], state)
        self.assertEqual(rows, {"/a/": "no", "/c/": "no"})                    # an old check, and an address that Google shows more than the one that is fine

    def test_spellings_do_not_swap_and_the_latest_one_names_the_page(self):
        self.show("2026-09-07", 83, ("/a/", "a thing", 100, 10, 3))
        self.db.execute("UPDATE searchdata_url_impression SET url = ? WHERE data_date < '2026-10-26' OR CAST(strftime('%W', data_date) AS INT) % 2", ("http://www.example.com/a",)); self.db.commit()
        self.assertEqual(self.report("page_switching", "2026-09-07", "2026-11-28")["rows"], [])
        self.db.execute("UPDATE searchdata_url_impression SET url = ? WHERE data_date >= '2026-11-01'", (f"{HOME}/a/",)); self.db.commit()
        self.assertEqual([row["page"] for row in self.report("page_list", "2026-11-01", "2026-11-28")["rows"]], [f"{HOME}/a/"])

    def test_a_redirect_to_another_spelling_of_the_old_page_is_no_move(self):
        self.show("2026-10-01", 59, ("/old/", "old thing", 10, 1, 3))
        insert = lambda url, day, verdict, state, chosen: self.db.execute(f"INSERT OR REPLACE INTO index_status VALUES ({','.join('?' * 12)})", (day + "T09:00:00+00:00", SITE, url, verdict, state, "ALLOWED", "INDEXING_ALLOWED", "SUCCESSFUL", None, chosen, None, 1))
        insert("http://www.example.com/old/", "2026-11-21", "NEUTRAL", "Page with redirect", f"{HOME}/old/"); self.db.commit()
        for address in ("http://www.example.com/old/", "/old/", f"{HOME}/old/"):
            moves = self.file(f"old,new\n{address},{HOME}/new/\n")
            got = self.report("moved_index", "2026-11-01", "2026-11-28", file=moves)
            self.assertEqual(got["rows"][0]["what"], "not checked"); self.assertIn(f"such as {HOME}/old/. Check that one", " ".join(got["notes"])); self.assertNotIn("compared with", got["label"])
        insert(f"{HOME}/old/", "2026-11-20", "PASS", "Submitted and indexed", f"{HOME}/old/"); self.db.commit()
        for address in ("http://www.example.com/old/", "/old/", f"{HOME}/old/"):
            got = self.report("moved_index", "2026-11-01", "2026-11-28", file=self.file(f"old,new\n{address},{HOME}/new/\n"))
            self.assertEqual((got["rows"][0]["what"], got["rows"][0]["state"]), ("no redirect", "Submitted and indexed"), address)
        insert("http://www.example.com/old/", "2026-11-10", "PASS", "Submitted and indexed", "http://www.example.com/old/"); insert(f"{HOME}/old/", "2026-11-25", "NEUTRAL", "Page with redirect", f"{HOME}/new/"); self.db.commit()
        got = self.report("moved_index", "2026-11-01", "2026-11-28", file=self.file(f"old,new\nhttp://www.example.com/old/,{HOME}/new/\n"))
        self.assertEqual(got["rows"][0]["what"], "Google chose the page you meant")                    # a check from before the move says nothing about it

    # ---- topics without a page

    def test_a_topic_on_two_spellings_of_one_page_is_not_a_gap(self):
        self.show("2026-10-04", 28, ("/one/", "red kayak", 10, 0, 15), ("/one", "blue kayak", 10, 0, 15), ("/one", "green kayak", 10, 0, 15), *((f"/{name}/", f"{word} {name}", 10, 0, 15) for name in ("canoe", "paddle", "helmet", "stove", "anchor", "rope") for word in ("red", "blue", "green")))
        self.show("2026-11-01", 28, ("/one/", "red kayak", 30, 0, 15), ("/one", "blue kayak", 30, 0, 15), ("/one", "green kayak", 30, 0, 15), *((f"/{name}/", f"{word} {name}", 10, 0, 15) for name in ("canoe", "paddle", "helmet", "stove", "anchor", "rope") for word in ("red", "blue", "green")))
        got = self.report("content_gaps", "2026-11-01", "2026-11-28")
        self.assertEqual(got["rows"], []); self.assertIn("1 growing topic has a weak position and a clear page", " ".join(got["notes"]))

    def test_only_growing_topics_past_page_one_without_a_clear_page(self):
        def topic(name, pages, shown, position):
            return [(page, f"{word} {name}", shown, 0, position) for page, word in zip(pages, ("red", "blue", "green"))]
        three = ("/a/", "/b/", "/c/")
        self.show("2026-10-04", 28, *topic("kayak", three, 10, 15), *topic("canoe", three, 20, 15), *topic("paddle", three, 10, 5), *topic("helmet", ("/a/",) * 3, 10, 15), *topic("acme", three, 10, 15))
        self.show("2026-11-01", 28, *topic("kayak", three, 20, 15), *topic("canoe", three, 23, 15), *topic("paddle", three, 20, 5), *topic("helmet", ("/a/",) * 3, 20, 15), *topic("acme", three, 90, 15))
        got = self.report("content_gaps", "2026-11-01", "2026-11-28")
        self.assertEqual([row["topic"] for row in got["rows"]], ["kayak"])                 # canoe grew 15%, paddle is on page one, helmet has a page and acme is the brand
        self.assertEqual({key: got["rows"][0][key] for key in ("queries", "impressions_per_day_now", "impressions_per_day_prev", "change_pct", "position", "pages", "main_page_share_pct")},
                         {"queries": 3, "impressions_per_day_now": 60.0, "impressions_per_day_prev": 30.0, "change_pct": 100.0, "position": 15.0, "pages": 3, "main_page_share_pct": 33.3})
        self.assertIn("1 growing topic has a weak position and a clear page", " ".join(got["notes"]))
        self.assertIn("a topic you have nothing about isn't here at all", " ".join(got["notes"]))
        with self.assertRaises(SystemExit) as said:
            self.report("content_gaps", "2026-10-04", "2026-10-31")
        self.assertIn("this needs data in both periods", str(said.exception))

    # ---- links

    def test_pages_that_could_link_and_the_ones_that_do(self):
        self.show("2026-11-01", 28, ("/tents/", "family tent", 10, 1, 5), ("/tents/", "blue family tents", 5, 0, 5), ("/a/", "family tent", 5, 0, 9), ("/b/", "cheap family tent", 9, 1, 9), ("/c/", "tent", 50, 5, 9), ("/d/", "family tent", 3, 0, 9))
        found = lambda **opts: [(row["page"].replace(HOME, ""), row["shared_searches"], row["similar_searches"]) for row in self.report("internal_links", "2026-11-01", "2026-11-28", page=HOME + "/tents/", **opts)["rows"]]
        self.assertEqual(found(), [("/a/", 1, 0), ("/d/", 1, 0), ("/b/", 0, 1)])          # one word in common isn't enough
        links = self.file("source,destination\n/a/,/tents/\n/tents/,/d/\n")
        self.assertEqual(found(file=links), [("/d/", 1, 0), ("/b/", 0, 1)])                # a link the other way doesn't count
        self.assertIn("1 page that already links to it is left out", " ".join(self.report("internal_links", "2026-11-01", "2026-11-28", page=HOME + "/tents/", file=links)["notes"]))
        self.assertIn("these are candidates", " ".join(self.report("internal_links", "2026-11-01", "2026-11-28", page=HOME + "/tents/")["notes"]))

    def test_orphans(self):
        self.show("2026-11-01", 28, ("/", "acme", 10, 5, 1), ("/a/", "a thing", 5, 1, 9), ("/b/", "b thing", 9, 2, 9), ("/c/", "c thing", 9, 3, 9))
        got = self.report("orphan_pages", "2026-11-01", "2026-11-28", file=self.file("source,destination\n/,/a/\n/b/,/a/\n"))
        self.assertEqual([(row["page"].replace(HOME, ""), row["clicks"], row["links_out"]) for row in got["rows"]], [("/c/", 84, "no"), ("/b/", 56, "yes")])        # not the home page
        self.assertIn("CHECK: the crawl only has 3 of those 4 pages", " ".join(got["notes"]))
        with self.assertRaises(SystemExit) as said:
            self.report("orphan_pages", "2026-11-01", "2026-11-28")
        self.assertIn("a crawler's list of links", str(said.exception))

    def test_a_link_on_another_website_does_not_count(self):
        self.show("2026-11-01", 28, ("/", "acme", 10, 5, 1), ("/a/", "a thing", 5, 1, 9))
        file = self.file("source,destination\nhttps://elsewhere.example/x,/a/\nhttps://notexample.com/x,/a/\n/,/b/\n")
        got = self.report("orphan_pages", "2026-11-01", "2026-11-28", file=file)
        self.assertEqual([row["page"] for row in got["rows"]], [HOME + "/a/"]); self.assertIn("2 links from other websites are left out", " ".join(got["notes"]))
        from toolkit import content
        for site, host, key, want in (("sc-domain:example.com", "www.example.com", "shop.example.com/x", True), ("sc-domain:example.com", "www.example.com", "notexample.com/x", False),
                                      ("https://www.example.com/", "www.example.com", "example.com/x?y=1", True), ("https://www.example.com/", "www.example.com", "shop.example.com/x", False), ("https://www.example.com/", "", "elsewhere.example/x", False), ("https://www.example.com/", "", "example.com/x", True),
                                      ("http://localhost:8080/", "https://localhost:8080/", "localhost:8080/x", True), ("sc-domain:münchen.de", "", "xn--mnchen-3ya.de/x", True)):
            self.assertEqual(content.own_page({"site_url": site, "host": host}, key), want, (site, key))

    # ---- the index

    def test_a_page_that_was_in_the_index_before_has_no_time_to_index(self):
        from toolkit import indexing, migration
        check = lambda day, verdict: dict(url=HOME + "/a/", checked_at=day, verdict=verdict, coverage_state=verdict, google_canonical=None, first_seen="2026-10-05", sitemap_start="2026-10-01", clicks=1, impressions=10)
        both = (dt.date(2026, 11, 1), dt.date(2026, 11, 28))
        rows = indexing.derive_changes([check("2026-08-01", "FAIL"), check("2026-09-01", "PASS"), check("2026-10-10", "FAIL"), check("2026-11-10", "PASS")], self.cfg, both, both, [], {})[0]
        self.assertEqual([row["what"] for row in rows], ["came in"]); self.assertIsNone(rows[0].get("days_most"))
        page = lambda path, first, last, kind="sitemap": dict(kind=kind, url=HOME + path, clicks=1, impressions=100, first_seen=first, last_seen=last)
        rows = [page("/a", "2026-10-01", "2026-10-01"), page("/a/", "2026-11-20", "2026-11-20"), page("/b", "2026-11-20", "2026-11-20"), page("/a", None, None, "shown")]
        both_ways = [indexing.derive_sitemap(some, self.cfg, both, both, [], {})[0] for some in (rows, rows[::-1])]
        self.assertEqual(both_ways[0], both_ways[1])
        week = lambda number, pct, days=7: {"group": "all", "week": number, "days": days, "pct_of_before": pct}
        self.assertIsNone(migration.back_in([week(1, 102), week(3, 102)], "all")); self.assertIsNone(migration.back_in([week(1, 102), week(2, 50, 3), week(3, 102)], "all"))
        self.assertEqual(migration.back_in([week(1, 102), week(3, 102), week(4, 101)], "all"), 3)

    def test_what_changed_between_checks(self):
        self.show("2026-11-01", 28, ("/gone/", "x y", 10, 2, 3), ("/in/", "z", 10, 1, 3))
        bad, good = ("NEUTRAL", "Crawled - currently not indexed"), ("PASS", "Submitted and indexed")
        self.checked("2026-10-20", ("/gone/", *good), ("/in/", *bad), ("/quiet/", *good), ("/back/", *good))
        self.checked("2026-11-10", ("/gone/", *bad), ("/in/", *bad), ("/back/", *bad))
        self.checked("2026-11-20", ("/in/", *good), ("/back/", *good), ("/once/", *bad))
        self.checked("2026-12-20", ("/in/", *bad))                                           # long after the dates
        self.db.executemany("INSERT INTO sitemap_pages VALUES (?,?,?,?)", [(SITE, HOME + "/quiet/", "2026-10-01T09", "2026-11-20T09"), (SITE, HOME + "/in/", "2026-10-15T09", "2026-11-20T09")]); self.db.commit()
        got = self.report("index_changes", "2026-11-01", "2026-11-28")
        self.assertEqual([(row["what"], row["page"].replace(HOME, ""), row["checked_before"], row["checked_now"], row["days_least"], row["days_most"]) for row in got["rows"]],
                         [("dropped out", "/gone/", "2026-10-20", "2026-11-10", None, None), ("came in", "/in/", "2026-10-20", "2026-11-20", 26, 36), ("indexed, no clicks", "/back/", "2026-10-20", "2026-11-20", None, None),
                          ("indexed, no clicks", "/quiet/", "2026-10-20", "2026-10-20", None, None)])
        self.assertIn("CHECK: 2 of them have one check only", " ".join(got["notes"]))

    def test_the_sitemap_against_the_search_data(self):
        self.show("2026-11-01", 28, ("/both/", "x y", 10, 2, 3), ("/data/", "z", 10, 1, 3), ("/left/", "w", 10, 0, 3))
        self.checked("2026-11-20", ("/map/", "NEUTRAL", "URL is unknown to Google"))
        self.db.executemany("INSERT INTO sitemap_pages VALUES (?,?,?,?)", [(SITE, HOME + path, "2026-10-01T09", seen) for path, seen in (("/both", "2026-11-20T09"), ("/map/", "2026-11-20T09"), ("/left/", "2026-10-20T09"))]); self.db.commit()
        rows = lambda: [(row["what"], row["page"].replace(HOME, ""), row["clicks"], row["state"]) for row in self.report("sitemap_gaps", "2026-11-01", "2026-11-28")["rows"]]
        out, missing = "shown, not in the sitemap", ("in the sitemap, not shown", "/map/", 0, "URL is unknown to Google")
        self.assertEqual(rows(), [(out, "/data/", 28, ""), (out, "/left/", 0, ""), missing])
        # a sitemap that couldn't be read may still hold the page that seems to have left
        self.db.execute("INSERT INTO sitemap_status VALUES ('t', ?, 's.xml', NULL, NULL, 0, 0, 0, 0, 0, 'timeout')", (SITE,)); self.db.commit()
        self.assertEqual(rows(), [(out, "/data/", 28, ""), missing])

    # ---- a move

    def move(self, **more):
        self.show("2026-10-04", 28, ("/old-a/", "a one", 100, 10, 3), ("/old-a/", "a two", 50, 5, 3), ("/old-b/", "b one", 40, 4, 3), ("/new/", "n one", 10, 1, 3), ("/rest/", "r", 100, 10, 3), ("/old-c/", "c one", 20, 2, 3))
        self.show("2026-11-01", 14, ("/old-a/", "a one", 100, 5, 3), ("/new/", "b one", 40, 4, 3), ("/new/", "n one", 10, 1, 3), ("/rest/", "r", 100, 10, 3), ("/rest/", "c one", 20, 2, 9))
        self.show("2026-11-15", 14, ("/new/", "a one", 100, 15, 3), ("/new/", "b one", 40, 4, 3), ("/new/", "n one", 10, 1, 3), ("/rest/", "r", 100, 10, 3), ("/rest/", "c one", 20, 2, 9))
        return self.file("old,new\n/old-a/,/new/\n/old-b/,/new/\n/old-c/,/new-c/\n")

    def test_what_a_move_kept(self):
        got = self.report("moved_pages", "2026-11-01", "2026-11-28", file=self.move())
        rows = {row["key"].replace(HOME, ""): row for row in got["rows"]}
        # /new/ had 15 + 4 + 1 clicks a day with its two old pages. It has 10 for two weeks and then 20.
        want = {"clicks_per_day_before": 20.0, "clicks_per_day_now": 15.0, "kept_pct": 75.0, "moved_to_new_pct": 62.5, "searches_before": 4, "searches_kept": 3, "old_pages": 2, "searches_elsewhere": 0, "old_address_pct": 33.3}
        self.assertEqual({key: rows["/new/"][key] for key in want}, want)
        self.assertEqual((rows["/new-c/"]["kept_pct"], rows["/new-c/"]["searches_elsewhere"], rows["/new-c/"]["shown_instead"]), (0.0, 1, HOME + "/rest/"))
        self.assertEqual((rows["all moved pages"]["clicks_per_day_before"], rows["all moved pages"]["clicks_per_day_now"], rows["all moved pages"]["old_pages"]), (22.0, 15.0, 3))
        self.assertIsNone(rows["pages that didn't move"]["moved_to_new_pct"])
        self.assertEqual((rows["pages that didn't move"]["clicks_per_day_before"], rows["pages that didn't move"]["clicks_per_day_now"]), (10.0, 12.0))

    def test_clicks_that_stay_on_the_old_address_have_not_moved(self):
        self.show("2026-10-04", 28, ("/a/", "a", 100, 10, 3)); self.show("2026-11-01", 28, ("/a/", "a", 100, 7, 3), ("/b/", "a", 100, 2, 3))
        got = self.report("moved_pages", "2026-11-01", "2026-11-28", file=self.file("old,new\n/a/,/b/\n"))
        self.assertEqual((got["rows"][0]["kept_pct"], got["rows"][0]["moved_to_new_pct"]), (90.0, 20.0))
        said = " ".join(got["notes"]); self.assertIn("moved to the new address", said); self.assertIn("kept at both addresses", said)

    def test_week_by_week_after_a_move(self):
        rows = [row for row in self.report("moved_weeks", "2026-11-01", "2026-11-28", file=self.move())["rows"] if row["group"] == "all moved pages"]
        self.assertEqual([(row["week"], row["days"], row["clicks_per_day"], row["pct_of_before"], row["from_new_address_pct"]) for row in rows], [(1, 7, 10.0, 45.5, 50.0), (2, 7, 10.0, 45.5, 50.0), (3, 7, 20.0, 90.9, 100.0), (4, 7, 20.0, 90.9, 100.0)])

    def test_back_means_two_full_weeks_in_a_row(self):
        weeks = lambda *shares: [{"group": "g", "week": n + 1, "days": days, "pct_of_before": share} for n, (share, days) in enumerate(shares)]
        for shares, want in ((((80, 7), (101, 7), (90, 7), (100, 7), (100, 7)), 4), (((100, 7), (120, 3)), None), (((None, 7), (None, 7)), None), (((100, 7), (100, 7)), 1)):
            self.assertEqual(migration.back_in(weeks(*shares), "g"), want, shares)

    def test_a_move_needs_its_file_and_both_sides(self):
        path = self.move()
        with self.assertRaises(SystemExit) as said:
            self.report("moved_pages", "2026-11-01", "2026-11-28")
        self.assertIn("a file with the old and new addresses", str(said.exception))
        for start, opts, words in (("2026-10-04", {}, "before and after the move"), ("2026-11-01", {"file": self.file("old,new\n/x,/y\n", "o.csv")}, "none of the pages in the file are in the data")):
            with self.assertRaises(SystemExit) as said:
                self.report("moved_pages", start, "2026-11-28" if start > "2026-10-30" else "2026-10-31", **{"file": path, **opts})
            self.assertIn(words, str(said.exception))

    # ---- seasons

    def test_a_season_needs_two_years(self):
        self.show("2025-08-01", 480, ("/a/", "red kite", 10, 1, 3))
        with self.assertRaises(SystemExit) as said:
            self.report("seasonal_calendar", "2026-11-01", "2026-11-23")
        self.assertIn("the data has about 16 months", str(said.exception))


class Examples(unittest.TestCase):
    """The example sites were made with these answers."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.folder = pathlib.Path(cls.tmp.name)
        for make in (showcase.make_years, showcase.make_moved, showcase.make_growth, showcase.make_mixed):
            make(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ctx(self, example, start, end, **more):
        self.saved = {}
        cfg = load_config(str(self.folder / f"{example}.json"))
        run = lambda report, start, end, compare="previous", **opts: dict(fetch.run_report(report, cfg, "sqlite", start, end, compare, "WEB", [], opts), folder=report)
        return {"run": run, "table": lambda name, rows, notes, start, end: self.saved.update({name: rows}) or name, "start": start, "end": end, "compare": "previous", "search_type": "WEB", "cfg": cfg}

    def test_the_seasons_are_found_where_they_were_put(self):
        ctx = self.ctx("years", *showcase.LAST_28)
        rows = {row["topic"]: row for row in ctx["run"]("seasonal_calendar", *showcase.LAST_28)["rows"]}
        self.assertEqual(set(rows), set(showcase.SEASONS))                                    # and not the two that sell all year
        begin = showcase.YEARS_LAST + dt.timedelta(days=1)
        for topic, peak in showcase.SEASONS.items():
            self.assertEqual(rows[topic]["years"], 3)
            self.assertLessEqual(abs((dt.date.fromisoformat(rows[topic]["peak_week"]) - begin).days - 7 * peak), 7, topic)
            rise, prepare = (dt.date.fromisoformat(rows[topic][name]) for name in ("starts_to_rise", "prepare_from"))
            self.assertEqual((rise - prepare).days, 56); self.assertLess(rise, dt.date.fromisoformat(rows[topic]["peak_week"]))

    def test_a_few_missing_days_do_not_stop_the_calendar(self):
        gone = [f"2026-01-0{n}" for n in (5, 6, 7)]
        cfg = load_config(str(self.folder / "years.json"))
        run = lambda gone: fetch.run_report("seasonal_calendar", cfg, "sqlite", *showcase.LAST_28, "previous", "WEB", gone, {})
        real, whole = fetch.runner_for, run([])["rows"]
        as_text = lambda sql, cfg: (fetch.coerce([{name: "" if value is None else str(value) for name, value in row.items()} for row in real("sqlite")(sql, cfg)[0]]), None)
        with mock.patch.object(fetch, "runner_for", lambda engine: as_text):                     # BUG-1293: BigQuery sends the number of the week as text
            self.assertEqual(run([])["rows"], whole)
        peaks = lambda got: {row["topic"]: dt.date.fromisoformat(row["peak_week"]) for row in got["rows"]}
        whole, holed = peaks(run([])), peaks(run(gone))
        self.assertEqual(set(whole), set(holed)); self.assertTrue(all(abs((whole[topic] - holed[topic]).days) <= 7 for topic in whole))
        many = [str(dt.date(2026, 1, 5) + dt.timedelta(days=n)) for n in range(70)]
        with self.assertRaisesRegex(SystemExit, "10 weeks in the last two have fewer than 5 days of data. The first one starts on 2026-01-05"):
            run(many)

    def test_the_migration(self):
        found = migration.migration(self.ctx("moved", str(showcase.MOVED_ON), str(showcase.MOVED_LAST)))
        self.assertEqual(found.figures("move_wrong_destination")["first"], [{"old": f"{HOME}/guides/hammock/", "google_chose": f"{HOME}/", "planned": f"{HOME}/learn/hammock/"}])
        self.assertEqual((found.figures("move_no_redirect")["pages"], found.figures("move_many_to_one")["pages"], found.figures("move_recovery")["week"]), (1, 1, None))
        self.assertAlmostEqual(found.figures("move_clicks")["rest_pct"], 100, delta=1)
        self.assertNotIn("delete", " ".join(text for text, _source in found.items))

    def without_positions(self, where, since="2026-11-02", example="growth"):
        """A copy of the shop with no position in some of its rows, and its context."""
        shutil.copy(self.folder / f"{example}.db", self.folder / "holes.db")
        with contextlib.closing(sqlite3.connect(self.folder / "holes.db")) as db, db:
            for table, column in (("searchdata_url_impression", "sum_position"), ("searchdata_site_impression", "sum_top_position")):
                db.execute(f"UPDATE {table} SET {column} = NULL WHERE data_date >= '{since}' AND {where}")
        cfg = json.loads((self.folder / f"{example}.json").read_text()); cfg["sqlite_db"] = str(self.folder / "holes.db"); (self.folder / "holes.json").write_text(json.dumps(cfg))
        return self.ctx("holes", *showcase.LAST_28)

    def test_days_without_a_position_do_not_make_an_estimate_smaller(self):
        """BUG-1366: with 27 of 28 days without a position, a page went from 2,441 extra clicks a month to 100 and nothing said so."""
        def first(ctx):
            found = opportunities.opportunities(ctx)
            return found, {page["page"]: page["extra_clicks_a_month"] for page in (entry["figures"] for entry in found.data if entry["name"] == "page_to_work_on")}
        whole, before = first(self.ctx("growth", *showcase.LAST_28)); page = next(iter(before))
        half, after = first(self.without_positions("data_date <= '2026-11-12'"))
        self.assertEqual(next(iter(after)), page); self.assertLess(abs(after[page] / before[page] - 1), .2, (before[page], after[page]))
        self.assertTrue(any("of the impressions in these dates have a position in your data, on 17 of the 28 days" in limit for limit in half.limits), half.limits)
        self.assertFalse(any("have a position" in limit for limit in whole.limits))
        ctx = self.without_positions("data_date <= '2026-11-28'")
        said = opportunities.opportunities(ctx).markdown()
        self.assertNotIn("Page data for", said); self.assertIn("best-tents-2025", said)                     # a page that fades doesn't need positions
        self.assertRegex(said, r"ctr_gap couldn't be worked out: only \d.*% of the impressions in these dates have a position in your data, and this needs 50%")
        for report in ("ctr_curve", "near_page_one", "traffic_scenarios"):
            with self.assertRaisesRegex(SystemExit, "have a position in your data, and this needs 50%"):
                ctx["run"](report, *showcase.LAST_28)
        self.assertTrue(any("The rest and their clicks are left out" in note for note in ctx["run"]("page_queries", *showcase.LAST_28)["notes"]))

    def test_one_page_says_what_its_positions_cover(self):
        page = next(row["page"] for row in self.ctx("growth", *showcase.LAST_28)["run"]("ctr_gap", *showcase.LAST_28)["rows"] if row["level"] == "query")
        asked = lambda ctx: ctx["run"]("page_expected", *showcase.LAST_28, page=page)
        whole = asked(self.ctx("growth", *showcase.LAST_28)); self.assertFalse([note for note in whole["notes"] if "have a position" in note])
        some = asked(self.without_positions("data_date <= '2026-11-12'"))
        self.assertTrue([note for note in some["notes"] if "have a position in your data" in note], some["notes"])
        with self.assertRaisesRegex(SystemExit, "of this page's impressions have a position in your data, and this needs 50%"):
            asked(self.without_positions(f"query IN (SELECT query FROM searchdata_url_impression WHERE url = '{page}')"))
        with self.assertRaisesRegex(SystemExit, "have a position in your data, and this needs 50%"):
            asked(self.without_positions("data_date <= '2026-11-28'"))

    def test_links_name_the_days_that_have_a_position(self):
        page = next(row["page"] for row in self.ctx("growth", *showcase.LAST_28)["run"]("ctr_gap", *showcase.LAST_28)["rows"] if row["level"] == "query")
        notes = self.without_positions("data_date BETWEEN '2026-11-02' AND '2026-11-20'")["run"]("internal_links", *showcase.LAST_28, page=page)["notes"]
        self.assertRegex(" ".join(notes), r"on 9 of the 28 days")

    def test_a_comparison_with_few_positions_is_not_an_old_position(self):
        rows = lambda ctx: ctx["run"]("traffic_scenarios", *showcase.LAST_28)
        whole, holes = rows(self.ctx("growth", *showcase.LAST_28)), rows(self.without_positions("data_date < '2026-11-01'", since="2026-10-01"))
        back = lambda result: [row for row in result["rows"] if "back" in row["scenario"]]
        self.assertTrue(back(whole)); self.assertEqual(back(holes), [])
        self.assertIn("a comparison needs 50%. So nothing is compared with it", " ".join(holes["notes"]))
        self.assertEqual([row for row in whole["rows"] if "position 8" in row["scenario"]], [row for row in holes["rows"] if "position 8" in row["scenario"]])

    def test_a_topic_with_few_positions_is_not_called_weak(self):
        found = self.without_positions("data_date BETWEEN '2026-11-02' AND '2026-11-27'", example="mixed")["run"]("content_gaps", *showcase.LAST_28)
        self.assertEqual(found["rows"], []); self.assertRegex(" ".join(found["notes"]), r"CHECK: \d+ growing topics? (is|are) left out, because fewer than half of (its|their) impressions have a position")

    def test_the_click_rate_is_not_split_by_a_few_positions(self):
        found = self.without_positions("data_date BETWEEN '2026-11-02' AND '2026-11-27'")["run"]("ctr_drivers", *showcase.LAST_28)
        self.assertEqual(found["rows"], []); self.assertRegex(found["notes"][0], r"It can't be split by position, because only \d[\d.]*% of the impressions now have a position")

    def test_growth_counts_the_impressions_without_a_position(self):
        rows = lambda ctx: {row["topic"]: (row["impressions_per_day_now"], row["change_pct"]) for row in ctx["run"]("content_gaps", *showcase.LAST_28)["rows"]}
        whole, holes = rows(self.ctx("mixed", *showcase.LAST_28)), rows(self.without_positions("data_date LIKE '%1'", example="mixed"))
        self.assertGreater(len(whole.keys() & holes.keys()), 4)
        for topic in whole.keys() & holes.keys():
            self.assertEqual(whole[topic], holes[topic])

    def test_an_average_from_a_few_positions_gets_no_verdict(self):
        """BUG-1366: the position got worse from 7.9 to 8.5 beyond normal variation, and with all positions it had improved."""
        ctx = self.without_positions("(query LIKE 'how%' OR query = 'fernway')"); ctx["compare"] = "previous"
        found = diagnose.diagnose(ctx)
        said = found.markdown()
        self.assertIn("the average position isn't compared, because fewer than half of the impressions in a period have one", said); self.assertNotRegex(said, r"average position \d")
        self.assertRegex(said, r"% of the impressions in the current period have a position in your data")
        rows = ctx["run"]("daily_both", *showcase.LAST_28)
        by_period = {period: [row for row in rows["rows"] if row["period"] == period] for period in ("now", "prev")}
        series = measures.series_of(by_period); days = {period: [row["day"] for row in by_period[period]] for period in by_period}
        verdicts = measures.verdicts_of(series, days, .05)
        self.assertEqual(verdicts["position"], "few positions"); self.assertNotEqual(verdicts["clicks"], "few positions")
        self.assertNotIn("position", " ".join(headlines.changes(series, verdicts, {}, ctx["cfg"], {})).lower())
        self.assertRegex(" ".join(headlines.warnings(series, {}, ctx["cfg"], {"current": list(showcase.LAST_28)})), r"This period has a position for \d\d(\.\d)?% of its impressions")
        chart, _calendar = measures.aligned(series, days, rows["windows"][0])
        tile = panels.tile("position", "Average position", "{:.1f}", "{:+.1f}", True, series, verdicts["position"], False, chart, None)
        self.assertIn("not compared", tile); self.assertIn("Fewer than half of the impressions", tile); self.assertNotIn("worsened", tile)

    def test_hardly_any_page_data_puts_no_page_in_the_group_improve(self):
        """BUG-1378: a click rate from one day says nothing about a page."""
        for there, has in ((28, True), (1, False)):
            ctx = self.ctx("growth", *showcase.LAST_28); go = ctx["run"]

            def thin(report, *words, **opts):
                result = go(report, *words, **opts)
                if report in ("ctr_gap", "near_page_one"):
                    result["windows"][0]["days_with_data"] = {"searchdata_url_impression": {"now": there}}
                return result
            found = audit.content_audit(dict(ctx, run=thin))
            self.assertEqual("improve" in {row["group"] for row in self.saved["audit_pages"]}, has)
            self.assertEqual(any("there's page data for 1 of 28 days" in limit for limit in found.limits), not has)

    def test_one_http_address_changes_nothing_in_the_audit(self):
        audit.content_audit(self.ctx("growth", *showcase.LAST_28)); before = {row["page"]: row["group"] for row in self.saved["audit_pages"]}
        db = sqlite3.connect(self.folder / "growth.db")
        try:
            columns = [row[1] for row in db.execute("PRAGMA table_info(searchdata_url_impression)")]
            asked = ", ".join({"url": "REPLACE(url, 'https:', 'http:')", "impressions": "1", "clicks": "0", "sum_position": "4"}.get(name, name) for name in columns)
            db.execute(f"INSERT INTO searchdata_url_impression ({', '.join(columns)}) SELECT {asked} FROM searchdata_url_impression WHERE data_date = '2026-11-10' GROUP BY url"); db.commit()
            audit.content_audit(self.ctx("growth", *showcase.LAST_28))
            self.assertEqual({row["page"]: row["group"] for row in self.saved["audit_pages"]}, before)
        finally:
            db.execute("DELETE FROM searchdata_url_impression WHERE url LIKE 'http:%'"); db.commit(); db.close()

    def test_old_addresses_that_still_work_or_that_google_swapped(self):
        db, tent = sqlite3.connect(self.folder / "moved.db"), f"{HOME}/guides/tent-peg/"
        kept = db.execute("SELECT * FROM index_status WHERE url = ?", (tent,)).fetchone()
        try:
            for state, chosen in (("Submitted and indexed", tent), ("Duplicate, Google chose different canonical than user", f"{HOME}/shop/")):
                db.execute("UPDATE index_status SET verdict = 'PASS', coverage_state = ?, google_canonical = ? WHERE url = ?", (state, chosen, tent)); db.commit()
                found = migration.migration(self.ctx("moved", str(showcase.MOVED_ON), str(showcase.MOVED_LAST)))
                self.assertEqual((found.figures("move_no_redirect")["pages"], found.figures("move_wrong_destination")["pages"]), (2, 1), state)          # only a redirect sends Google somewhere
        finally:
            db.execute("DELETE FROM index_status WHERE url = ?", (tent,)); db.execute(f"INSERT INTO index_status VALUES ({','.join('?' * len(kept))})", kept); db.commit(); db.close()

    def test_every_page_is_in_one_group(self):
        found = audit.content_audit(self.ctx("growth", *showcase.LAST_28))
        rows = self.saved["audit_pages"]; group = {row["page"].replace(HOME, ""): row["group"] for row in rows}
        self.assertEqual(len(group), len(rows)); self.assertEqual(sum(one["figures"]["pages"] for one in found.data), len(rows))
        for page, want in {"/guides/checklist/": "no data", "/guides/pack-midge-net/": "check indexing", "/guides/keeping-cool/": "seasonal", "/guides/best-tents-2025/": "refresh", "/guides/camp-coffee/": "improve",
                           "/shop/trail-shoes-old/": "review", "/": "protect"}.items():
            self.assertEqual(group[page], want, page)
        said = " ".join([text for text, _source in found.items] + found.limits + list(audit.NEXT.values()) + list(audit.GROUPS.values()))
        self.assertNotRegex(said, r"(?i)\bdelete")
        early = audit.content_audit(self.ctx("growth", "2026-08-31", "2026-09-27"))
        self.assertGreater(early.figures("audit_group")["pages"], 0); self.assertGreater(sum(row["group"] == "too early" for row in self.saved["audit_pages"]), 15)

    def test_the_age_of_a_page(self):
        row = lambda **more: dict({"published": "", "first_seen": "2026-10-01", "data_start": "2025-08-01"}, **more)
        for given, want in ((row(), True), (row(first_seen="2026-08-01"), False), (row(published="2020-01-01"), False), (row(published="2026-11-01", first_seen="2026-08-01"), True), (row(data_start="2026-09-10"), False)):
            self.assertEqual(audit.is_new(given, "2026-11-29"), want, given)

    def test_the_pages_to_protect_are_the_fewest_that_bring_most_clicks(self):
        pages = [{"page": name, "clicks": clicks} for name, clicks in (("a", 50), ("b", 30), ("c", 15), ("d", 5), ("e", 0))]
        self.assertEqual(audit.to_protect(pages), {"a", "b"}); self.assertEqual(audit.to_protect([{"page": "e", "clicks": 0}]), set())


if __name__ == "__main__":
    unittest.main()
