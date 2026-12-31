"""One part of the site (filters), the explorers and the dashboard that shows them."""
import contextlib
import datetime as dt
import http.client
import json
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from toolkit import dashboard, demo, fetch as F, filters, headlines, mcp_server, panels, run, serve   # noqa: E402
from toolkit.reports import REPORTS                                                                    # noqa: E402

PAGES = [f"https://www.example.com/{path}" for path in ("shop/tent/", "shop/stove/", "guides/tent/", "help/")]
QUERIES = ["acme", "best tent", "camp stove", "how to pitch a tent", ""]


def rows(days=160):
    """Every page, search, device and country has something every day, so taking a part out leaves every day in place."""
    import datetime as dt
    out = []
    for n in range(days):
        day = (dt.date(2026, 11, 30) - dt.timedelta(days=days - 1 - n)).isoformat()
        for p, page in enumerate(PAGES):
            for q, query in enumerate(QUERIES):
                if (p + q) % 5 == 4:
                    continue
                for v, device in enumerate(("MOBILE", "DESKTOP")):
                    for c, country in enumerate(("gbr", "usa")):
                        shown = 40 + 7 * p + 11 * q + 5 * v + 3 * c + (n * (p + 2 * q + 3 * v + 1)) % 13 + (n // 28) * (q - p)
                        place = 1 + (p * 3 + q * 2 + v + c + n // 40) % 14
                        out.append((day, demo.SITE, page, query, int(query == ""), country, "WEB", device, shown, max(1, shown * (3 + q) // (12 + 6 * place)), (place - 1) * shown))
    return out


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder, cls.rows = pathlib.Path(cls.tmp.name), rows()
        cls.cfg = cls.site("all", lambda row: True)

    @classmethod
    def site(cls, name, keep, by_page=False):
        path = cls.folder / f"{name}.db"
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.executescript(demo.schema())
            kept = [row for row in cls.rows if keep(dict(zip(("day", "site", "page", "query", "hidden", "country", "type", "device"), row)))]
            db.executemany("INSERT INTO searchdata_url_impression (data_date, site_url, url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_position) VALUES (?,?,?,?,?,?,?,?,?,?,?)", kept)
            db.execute("INSERT INTO searchdata_site_impression (data_date, site_url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_top_position) "
                       "SELECT data_date, site_url, query, is_anonymized_query, country, search_type, device, SUM(impressions), SUM(clicks), SUM(sum_position) FROM searchdata_url_impression GROUP BY 1,2,3,4,5,6,7")
            db.commit()
        cfg = json.loads((ROOT / "toolkit/config.example.json").read_text())
        cfg.update(sqlite_db=str(path), site_url=demo.SITE, host="www.example.com", watchlist=["best tent"], site_events=[{"date": "2026-11-12", "what": "new template", "kind": "release"}])
        cfg["segments"] = {"order": ["shop", "guides"], "patterns": {"shop": "/shop/", "guides": "/guides/"}, "other": "rest"}
        cfg["query_classes"]["brand_regex"] = "acme"
        (cls.folder / f"{name}.json").write_text(json.dumps(cfg))
        return cfg

    def report(self, name, cfg, start="2026-09-07", end="2026-11-29", **opts):
        return F.run_report(name, cfg, "sqlite", start, end, "previous", "WEB", [], {"day": "2026-11-20", "segment": "shop", "grouping": None, "query_grouping": "intent", "days": 28, "all_updates": False, **opts})


class Parts(Case):
    def test_a_filter_gives_what_a_site_with_only_that_part_would_give(self):
        """The answer is known from a second database that only holds the part, for every report there is."""
        brand = lambda row: "acme" in row["query"] and not row["hidden"]
        for number, (wanted, keep) in enumerate((
                ({"device": "mobile"}, lambda row: row["device"] == "MOBILE"), ({"country": "USA"}, lambda row: row["country"] == "usa"),
                ({"brand": "non-brand"}, lambda row: not brand(row) and not row["hidden"]), ({"brand": "brand"}, brand),
                ({"group": "shop"}, lambda row: "/shop/" in row["page"]), ({"group": "rest"}, lambda row: "/help/" in row["page"]),
                ({"page": PAGES[0]}, lambda row: row["page"] == PAGES[0]), ({"query": " Best  Tent "}, lambda row: row["query"] == "best tent"),
                ({"device": "DESKTOP", "country": "gbr", "group": "guides"}, lambda row: row["device"] == "DESKTOP" and row["country"] == "gbr" and "/guides/" in row["page"]))):
            only, same = self.site(f"part{number}", keep), 0
            for name, report in REPORTS.items():
                if report.local or report.needs or name in ("appearance", "analytics_compare", "page_value", "ai_visits"):         # those three need a file and take no filter
                    continue
                said = []
                # These leave brand searches out unless you ask for them, so the site with nothing else has to be asked without a brand.
                plain = wanted.get("brand") == "brand" and name in ("ctr_curve", "ctr_gap", "near_page_one", "page_queries", "traffic_scenarios", "content_gaps", "seasonal_calendar")
                for cfg, opts in ((self.cfg, wanted), (dict(only, query_classes=dict(only["query_classes"], brand_regex="")) if plain else only, {})):
                    try:
                        said.append(self.report(name, cfg, **opts)["rows"])
                    except SystemExit as error:
                        said.append(re.sub(r" for [\w, -]+$", "", str(error)))
                with self.subTest(wanted=wanted, report=name):
                    self.assertEqual(*said)
                same += isinstance(said[0], list) and bool(said[0])
            self.assertGreater(same, 18, wanted)                 # most of them have rows to compare

    def test_a_day_without_the_part_counts_as_nothing(self):
        cfg = self.site("gaps", lambda row: row["device"] == "DESKTOP" or row["day"] > "2026-11-15")
        found = self.report("daily_both", cfg, "2026-11-02", "2026-11-29", device="MOBILE")["rows"]
        self.assertEqual((len(found), sum(row["clicks"] == 0 for row in found)), (56, 42))
        desktop = self.report("overview", cfg, "2026-11-02", "2026-11-29", country="gbr", device="MOBILE")["rows"][0]
        week = self.report("weekly", cfg, "2026-11-02", "2026-11-29", device="MOBILE")["rows"]
        self.assertEqual([row["clicks"] > 0 for row in week], [False, False, True, True])
        self.assertEqual({row["days"] for row in week}, {7}); self.assertIsNone(week[0]["position"])
        day = self.report("daily_both", cfg, "2026-11-02", "2026-11-29", device="MOBILE", country="gbr")["rows"]
        self.assertAlmostEqual(desktop["clicks_per_day_now"], sum(row["clicks"] for row in day if row["period"] == "now") / 28, 1)

    def test_days_are_the_whole_sites_in_every_kind_of_report(self):
        """A part with half of the days: per day still means per day of the period, and the forecast doesn't take the whole site's totals."""
        cfg = self.site("half", lambda row: row["device"] == "DESKTOP" or int(row["day"][-2:]) % 2)
        clicks = sum(row[9] for row in self.rows if row[7] == "MOBILE" and "2026-11-02" <= row[0] <= "2026-11-29" and int(row[0][-2:]) % 2)
        found = self.report("query_cohorts", cfg, "2026-11-02", "2026-11-29", device="MOBILE")["rows"][0]
        self.assertAlmostEqual(found["clicks_per_day_now"], clicks / 28, 1)
        path = self.folder / "rate2.db"; path.unlink(missing_ok=True)
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.executescript(demo.schema())
            for n in range(56):
                day = (dt.date(2026, 10, 5) + dt.timedelta(days=n)).isoformat()
                for device, clicks in (("DESKTOP", 1), *([("MOBILE", 10 if n < 28 else 20)] if n < 28 or n % 2 else [])):
                    db.execute("INSERT INTO searchdata_site_impression (data_date, site_url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_top_position) VALUES (?,?,'tent',0,'gbr','WEB',?,100,?,200)", (day, demo.SITE, device, clicks))
            db.commit()
        # now: 280 clicks from 1,400 impressions in 28 days. Before: 280 from 2,800. 2 x (280 x 2800 - 280 x 1400) / (2800 x 28 + 1400 x 28) = 6.67
        both = self.report("query_cohorts", dict(self.cfg, sqlite_db=str(path)), "2026-11-02", "2026-11-29", device="MOBILE")["rows"][0]
        self.assertEqual((both["clicks_change_per_day"], both["from_click_rate"], both["from_impressions"]), (0, 6.67, -6.67))
        with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
            db.execute("CREATE TABLE search_totals_daily (data_date TEXT, site_url TEXT, search_type TEXT, clicks INTEGER, impressions INTEGER)")
            db.executemany("INSERT INTO search_totals_daily VALUES (?,?,'WEB',1000000,2000000)", [(day, demo.SITE) for day in sorted({row[0] for row in self.rows})]); db.commit()
        forecast = lambda **opts: str(self.report("forecast", cfg, "2026-07-01", "2026-11-29", **opts)["rows"])
        self.assertRegex(forecast(), r"\d{6}"); self.assertNotRegex(forecast(device="MOBILE"), r"\d{6}")

    def test_a_day_the_url_table_lacks_is_not_a_day_with_nothing(self):
        """BUG-1281: with a page filter the figures come from the URL table, so its days are the ones that count."""
        cfg = self.site("urlgap", lambda row: True)
        steady = lambda n: (dt.date(2026, 10, 5) + dt.timedelta(days=n)).isoformat()
        with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
            db.execute("DELETE FROM searchdata_url_impression")
            db.executemany("INSERT INTO searchdata_url_impression (data_date, site_url, url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_position) VALUES (?,?,?,'tent',0,'gbr','WEB','MOBILE',100,8,200)",
                           [(steady(n), demo.SITE, PAGES[0]) for n in range(56) if not 35 <= n < 42])
            db.executemany("INSERT INTO searchdata_url_impression (data_date, site_url, url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_position) VALUES (?,?,?,'',1,'gbr','DISCOVER','MOBILE',50,5,NULL)",
                           [(steady(n), demo.SITE, PAGES[0]) for n in range(56)])
            db.commit()
        for opts in ({"page": PAGES[0]}, {"group": "shop"}):
            daily = self.report("daily_both", cfg, "2026-11-02", "2026-11-29", **opts)["rows"]
            self.assertEqual((len(daily), {row["clicks"] for row in daily}), (49, {8}), opts)
            device = self.report("devices", cfg, "2026-11-02", "2026-11-29", **opts)
            self.assertEqual([(row["clicks_per_day_prev"], row["clicks_per_day_now"]) for row in device["rows"]], [(8, 8)]); self.assertIn("21 of 28", str(device["notes"]))
        discover = F.run_report("devices", cfg, "sqlite", "2026-11-02", "2026-11-29", "previous", "DISCOVER", [], {"page": PAGES[0]})["rows"]     # the API only gives Discover by page
        self.assertEqual(discover[0]["clicks_per_day_now"], 5)

    def test_brand_searches_are_there_when_asked_for(self):
        note = lambda **opts: str(self.report("ctr_curve", self.cfg, **opts)["notes"])
        self.assertIn("brand queries are left out", note()); self.assertIn("brand queries are left out", note(brand="non-brand"))
        self.assertIn("in here", note(brand="brand")); self.assertIn("in here", note(query="acme"))

    def test_a_new_section_has_new_pages(self):
        cfg = self.site("launch", lambda row: True)
        with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
            for n in range(40):
                day = (dt.date(2026, 10, 12) + dt.timedelta(days=n)).isoformat()
                db.executemany("INSERT INTO searchdata_url_impression (data_date, site_url, url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_position) VALUES (?,?,?,'tent',0,'fra','WEB','MOBILE',100,8,200)",
                               [(day, demo.SITE, f"https://www.example.com/blog/{page}/") for page in range(12)])
            db.commit()
        cfg["segments"] = {"order": ["blog"], "patterns": {"blog": "/blog/"}, "other": "rest"}
        found = self.report("new_pages", cfg, "2026-09-07", "2026-11-29", group="blog")["rows"]
        self.assertEqual({row["pages"] for row in found if row["segment"] == "blog"}, {12})
        with self.assertRaises(SystemExit):                                      # seen for the first time in France isn't new
            self.report("new_pages", dict(self.cfg), "2026-09-07", "2026-11-29", country="gbr")

    def test_the_weeks_of_a_part_are_whole(self):
        cfg = self.site("rare", lambda row: row["device"] == "DESKTOP" or row["day"][-1] == "1")
        self.assertEqual({row["days"] for row in self.report("conversational_share", cfg, "2026-09-07", "2026-11-29", device="MOBILE")["rows"]}, {7})

    def test_nothing_found_says_so(self):
        self.assertIn("nothing in the data matches", str(self.report("movers", self.cfg, country="zzz")["notes"]))
        self.assertEqual(filters.typed(" Best \t Tent "), "best tent"); self.assertEqual(filters.typed("東京　テント"), "東京　テント")
        with self.assertRaisesRegex(SystemExit, "--country is empty"):
            run.main(["run", "movers", "--country", ""])
        with self.assertRaisesRegex(SystemExit, "leave out the folder to use --device"):
            run.main(["dashboard", str(self.folder), "--device", "MOBILE"])

    def test_a_redacted_pack_hides_the_search_that_was_asked_for(self):
        """BUG-1282: it's in the label too, as somebody typed it."""
        from toolkit import pack, saved
        for name, opts in (("devices", {"query": "Best  Tent"}), ("query_related", {"query": "best tent"}), ("movers", {}), ("page_competing", {"page": PAGES[0]})):
            folder = saved.save(self.report(name, self.cfg, **opts), str(self.folder / "packs"), name, {"filters": opts})
            text = re.sub(r"https?://\S+", "", pathlib.Path(pack.pack(folder, redact=True)).read_text())
            for query in ("best tent", "Best  Tent", "camp stove", "how to pitch a tent"):
                self.assertNotIn(query, text, name)

    def test_what_cant_be_filtered_or_cant_match_is_refused(self):
        for name, opts, said in (("overview", {"brand": "x"}, "brand or non-brand"), ("overview", {"group": "blog"}, "it is one of shop, guides, rest"), ("overview", {"page": "/shop/tent/"}, "whole address"),
                                 ("coverage", {"query": "a"}, "coverage has no --query"), ("page_index", {"page": PAGES[0], "device": "MOBILE"}, "page_index has no --device"),
                                 ("index_status", {"device": "MOBILE"}, "index_status has no --device"), ("page_expected", {}, "page_expected needs --page"), ("query_related", {"page": PAGES[0]}, "query_related needs --query")):
            with self.subTest(name=name, opts=opts), self.assertRaisesRegex(SystemExit, said):
                self.report(name, self.cfg, **opts)
        plain = dict(self.cfg, query_classes={"brand_regex": ""})
        with self.assertRaisesRegex(SystemExit, "needs your brand name"):
            self.report("overview", plain, brand="brand")

    def test_quotes_in_a_filter_stay_text(self):
        for text in ("x' OR '1'='1", "a\\' OR 1=1 --"):
            self.assertEqual(self.report("daily_both", self.cfg, query=text)["rows"], [])
        self.assertIn("\\' OR", filters.conditions(self.cfg, F.Dialect("bigquery", "p", "d"), {"query": "x' OR 1"})[0][0].replace("or", "OR"))

    def test_the_mcp_server_knows_the_same_filters(self):
        self.assertEqual(mcp_server.FILTERS, filters.NAMES)
        tool = next(tool for tool in mcp_server.TOOLS if tool["name"] == "run_report")
        self.assertLessEqual(set(filters.NAMES), set(tool["inputSchema"]["properties"]))


class Explorers(Case):
    def test_other_pages_for_the_same_searches(self):
        found = {row["page"]: row for row in self.report("page_competing", self.cfg, "2026-11-02", "2026-11-29", page=PAGES[0])["rows"]}
        self.assertEqual(set(found), set(PAGES[1:]))
        inside = [row for row in self.rows if row[0] >= "2026-11-02" and row[0] <= "2026-11-29" and row[3]]
        mine = {row[3] for row in inside if row[2] == PAGES[0]}
        place = lambda page, query: (sum(row[10] for row in inside if row[2] == page and row[3] == query) / sum(row[8] for row in inside if row[2] == page and row[3] == query))
        for page, row in found.items():
            shared = mine & {one[3] for one in inside if one[2] == page}
            self.assertEqual((row["shared_searches"], row["impressions"]), (len(shared), sum(one[8] for one in inside if one[2] == page and one[3] in shared)))
            self.assertEqual(row["ahead_on"], sum(place(page, query) < place(PAGES[0], query) for query in shared))

    def test_related_searches_share_a_page(self):
        found = self.report("query_related", self.cfg, "2026-11-02", "2026-11-29", query="Acme")["rows"]
        self.assertEqual({row["query"] for row in found}, {"best tent", "camp stove", "how to pitch a tent"})
        self.assertEqual({row["query"]: row["shared_pages"] for row in found}["best tent"], len({row[2] for row in self.rows if row[3] == "acme"} & {row[2] for row in self.rows if row[3] == "best tent"}))

    def test_expected_clicks_come_from_the_other_searches(self):
        """40 searches at position 3 with a click rate of 10%, and one with 5%: that one is expected to get 10%, not a blend with its own."""
        path = self.folder / "rate.db"; path.unlink(missing_ok=True)
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.executescript(demo.schema())
            for n in range(41):
                db.execute("INSERT INTO searchdata_url_impression (data_date, site_url, url, query, is_anonymized_query, country, search_type, device, impressions, clicks, sum_position) VALUES ('2026-11-10',?,?,?,0,'gbr','WEB','MOBILE',1000,?,2000)",
                           (demo.SITE, PAGES[0] if n in (0, 1) else PAGES[1], f"tent {n}", 50 if n == 0 else 100))
            db.commit()
        cfg = dict(self.cfg, sqlite_db=str(path))
        total, *found = self.report("page_expected", cfg, "2026-11-10", "2026-11-10", page=PAGES[0] + "#part")["rows"]
        self.assertTrue(self.report("page_queries", cfg, "2026-11-10", "2026-11-10", page=PAGES[0] + "#part")["rows"])
        odd = next(row for row in found if row["query"] == "tent 0")
        self.assertEqual((odd["ctr"], odd["expected_ctr"], odd["expected_clicks"]), (.05, .1, 100.0))
        self.assertEqual((total["clicks"], total["impressions"]), (150, 2000)); self.assertAlmostEqual(total["expected_clicks"], 200, delta=2)

    def test_index_status_of_one_page(self):
        import importlib.util
        script = (ROOT / "GSC-setup/basic_index_check.py").read_text()
        with contextlib.closing(sqlite3.connect(self.cfg["sqlite_db"])) as db:
            db.execute(re.search(r"CREATE TABLE IF NOT EXISTS index_status \(.*?\);", script, re.S).group(0))
            for page, state, canonical in ((PAGES[0], "Submitted and indexed", PAGES[0]), (PAGES[1], "Duplicate", PAGES[0])):
                db.execute("INSERT OR REPLACE INTO index_status (checked_at, site_url, url, verdict, coverage_state, google_canonical, user_canonical, last_crawl) VALUES ('2026-11-20T10:00',?,?,?,?,?,?,'2026-11-18T01:00')",
                           (demo.SITE, page, "PASS" if page == PAGES[0] else "NEUTRAL", state, canonical, page))
            db.commit()
        self.assertEqual([self.report("page_index", self.cfg, page=page)["rows"][0]["problem"] for page in PAGES[:2]], ["", "Google chose another page"])
        with self.assertRaisesRegex(SystemExit, "hasn't been checked"):
            self.report("page_index", self.cfg, page=PAGES[2])


class Headlines(unittest.TestCase):
    WINDOW = {"current": ["2026-11-02", "2026-11-15"], "comparison": ["2026-10-19", "2026-11-01"]}

    def series(self, now=(100, 1000), prev=(200, 1000), days=(14, 14)):
        from toolkit.measures import series_of
        return series_of({name: [{"clicks": clicks, "impressions": shown, "position_sum": shown * 4}] * count for name, (clicks, shown), count in (("now", now, days[0]), ("prev", prev, days[1]))})

    def movers(self, level, *changes):
        return [{"level": level, "key": f"https://example.com/p{n}/" if level == "page" else f"search {n}", "clicks_change_per_day": str(change)} for n, change in enumerate(changes)]

    def test_the_change_then_the_pages_behind_it(self):
        lines = headlines.changes(self.series(), {"clicks": headlines.REAL}, {"contribution": [{"segment": "shop", "clicks_change_per_day": "-80"}, {"segment": "blog", "clicks_change_per_day": "-20"}],
                                                                              "movers": self.movers("page", -50, 9, -20, 4, -7, -3)}, {}, self.WINDOW)
        self.assertEqual(lines[0], "Clicks fell from 200.0 to 100.0 a day (-50.0%). That's more than normal day-to-day variation.")
        self.assertEqual(lines[1:], ["The biggest change is in shop (-80.0 a day).", "The pages that lost most: /p0/ (-50.0 a day), /p2/ (-20.0 a day), /p4/ (-7.0 a day).", "The page that gained most: /p1/ (+9.0 a day)."])

    def test_noise_is_called_noise(self):
        self.assertIn("may be nothing", headlines.changes(self.series(), {"clicks": headlines.NOT_REAL}, {}, {}, self.WINDOW)[0])
        self.assertEqual(len(headlines.changes(self.series((100, 900)), {"clicks": headlines.NOT_REAL, "impressions": headlines.NOT_REAL}, {}, {}, self.WINDOW)), 1)

    def test_weekdays_that_change_the_figure_are_named_with_the_matched_change(self):
        rows = {"contribution": [{"segment": "shop", "clicks_change_per_day": "-80"}, {"segment": "blog", "clicks_change_per_day": "-20"}], "movers": self.movers("page", -50, 9)}
        partly = headlines.changes(self.series(), {"clicks": headlines.PARTLY}, rows, {}, self.WINDOW, matched={"clicks": -21.5})
        self.assertIn("With the same weekdays compared, clicks fell by 21.5 a day", partly[0]); self.assertIn("the weekdays are still in them", partly[-1]); self.assertEqual(len(partly), 5)
        turned = headlines.changes(self.series(), {"clicks": headlines.TURNED}, rows, {}, self.WINDOW, matched={"clicks": 12})
        self.assertEqual(len(turned), 1); self.assertIn("clicks rose by 12.0 a day", turned[0])          # no pages that lost most under a rise

    def test_the_other_numbers_give_their_matched_change_too(self):
        say = lambda key, verdict, change, **more: headlines.changes(self.series(**more), {key: verdict}, {}, {}, self.WINDOW, matched={key: change})[-1]
        self.assertEqual(say("impressions", headlines.PARTLY, -1080.85, now=(100, 28706), prev=(100, 28815)), "Impressions fell from 28,815 to 28,706 a day. With the same weekdays compared, impressions fell by 1,080.8 a day.")
        self.assertIn("CTR fell from 20.0% to 10.0%. With the same weekdays compared, CTR rose by 0.30 points.", say("ctr", headlines.TURNED, .003))
        self.assertIn("Average position didn't change. With the same weekdays compared, average position improved by 0.04 places.", say("position", headlines.PARTLY, -.04))

    def test_a_tile_gives_the_change_with_the_same_weekdays(self):
        from toolkit import measures, panels
        series = self.series()
        chart = measures.aligned(series, {"now": [f"2026-11-{n:02d}" for n in range(2, 16)], "prev": [f"2026-10-{n}" for n in range(19, 32)] + ["2026-11-01"]}, self.WINDOW)[0]
        draw = lambda verdict: panels.tile("clicks", "x", "{:.1f}", "{:+.1f}", False, series, verdict, True, chart, -21.5)
        self.assertIn("With the same weekdays compared, clicks fell by 21.5 a day", draw(headlines.PARTLY)); self.assertNotIn("same weekdays compared", draw(headlines.NOT_REAL))

    def test_a_tile_shows_both_figures_when_they_point_different_ways(self):
        from toolkit import measures, panels
        series = self.series((100, 1000), (110, 1000)); series["now"]["_totals"] = (1400, 14000, 14000 * 4.5, 14)
        chart = measures.aligned(series, {"now": [f"2026-11-{n:02d}" for n in range(2, 16)], "prev": [f"2026-10-{n}" for n in range(19, 32)] + ["2026-11-01"]}, self.WINDOW)[0]
        for key, lower, matched, plain, other in (("clicks", False, 12.7, "▼ −10 (−9.1%)", "▲ +13 with the same weekdays"), ("ctr", False, .003, "▼ −1.00 (−9.1%)", "▲ +0.30 with the same weekdays"),
                                                  ("position", True, -.3, "▼ worsened by 0.5 places", "▲ improved by 0.3 places with the same weekdays")):
            for verdict in (headlines.TURNED, headlines.NOT_REAL):
                drawn = panels.tile(key, "x", "{:.1f}", "{:+.2f}" if key == "ctr" else "{:+.1f}", lower, series, verdict, True, chart, matched)
                shown = drawn.split("<details")[0]
                self.assertIn(plain, shown); self.assertIn(other, shown); self.assertNotIn("d bad", drawn); self.assertNotIn("d good", drawn); self.assertIn("<summary>Why the figures differ</summary>", drawn)
                self.assertEqual("which is more than normal" in drawn, verdict == headlines.TURNED)
        same = panels.tile("clicks", "x", "{:.1f}", "{:+.1f}", False, series, headlines.PARTLY, True, chart, -21.5)
        self.assertIn("d bad", same); self.assertNotIn("Why the figures differ", same); self.assertNotIn("with the same weekdays", same.split("<details")[0])

    def test_a_number_that_google_got_wrong_is_not_compared(self):
        cfg = {"known_breaks": [{"date": "2026-11-05", "end": "2026-11-07", "what": "Logging error.", "affects": ["impressions", "ctr"]}]}
        verdicts = dict.fromkeys(("clicks", "impressions", "ctr"), headlines.REAL)
        text = " ".join(headlines.changes(self.series((100, 2000)), verdicts, {}, cfg, self.WINDOW))
        cfg["known_breaks"][0]["affects"].append("clicks"); self.assertEqual(headlines.changes(self.series(), verdicts, {}, cfg, self.WINDOW), [])
        self.assertIn("Clicks fell", text); self.assertNotIn("Impressions", text); self.assertNotIn("CTR", text)
        self.assertIn("so don't compare impressions, ctr", " ".join(headlines.warnings(self.series(), {}, cfg, self.WINDOW)))

    def test_position_is_better_when_it_is_lower(self):
        now, prev = self.series(), self.series()
        now["now"]["_totals"] = (1400, 14000, 14000 * 7, 14)
        self.assertIn("Average position worsened from 5.0 to 8.0.", headlines.changes(now, {"position": headlines.REAL}, {}, {}, self.WINDOW))

    def test_the_data_warnings(self):
        import datetime as dt
        said = lambda **more: " ".join(headlines.warnings(**{**dict(series=self.series(), rows={}, cfg={}, window=self.WINDOW), **more}))
        self.assertEqual(said(), "")
        self.assertIn("This period has data for 11 of its 14 days", said(series=self.series(days=(11, 14))))
        self.assertNotIn("has data for", said(series=self.series(days=(13, 14)), excluded=["2026-11-04"]))
        self.assertIn("don't start on the same weekday", said(window={"current": ["2026-11-02", "2026-11-11"], "comparison": ["2026-10-23", "2026-11-01"]}, series=self.series(days=(10, 10))))
        self.assertIn("which is 20 days ago", said(today=dt.date(2026, 12, 5))); self.assertNotIn("ago", said(today=dt.date(2026, 11, 18)))
        self.assertIn("behind 60%", said(rows={"query_classes": [{"query_class": "anonymised", "clicks_per_day_now": "6"}, {"query_class": "non-brand", "clicks_per_day_now": "4"}]}))
        self.assertIn("neither brand nor non-brand", said(wanted={"brand": "brand"}))
        self.assertEqual(headlines.changes(self.series(days=(0, 14)), {}, {}, {}, self.WINDOW), ["There's no data for this in the period."])


class Panels(unittest.TestCase):
    def test_names_open_only_on_the_served_page_and_stay_out_of_addresses(self):
        nasty = "<b>\"it's\"</b>"
        self.assertNotIn("<button", panels.opens("query", nasty, False)); self.assertNotIn("<b>", panels.opens("query", nasty, True))
        self.assertIn("name=query value='&lt;b&gt;&quot;it&#x27;s", panels.opens("query", nasty, True)); self.assertNotIn("href", panels.opens("query", nasty, True))

    def test_decimals_only_where_they_say_something(self):
        self.assertEqual([panels.places(values) for values in ([3, 1200.4], [3.2, 12], [.4, 2], [])], [0, 1, 2, 2])
        self.assertEqual([panels.signed(value, 1) for value in (-.04, 2, -3.25)], ["0", "+2.0", "−3.2"])

    def test_a_tile_says_it_in_words(self):
        from toolkit.measures import aligned, series_of
        def tile(now, prev, key="position", lower=True):
            data = {name: [{"day": "2026-11-02", "clicks": place, "impressions": 100, "position_sum": (place - 1) * 100}] for name, place in (("now", now), ("prev", prev))}
            series = series_of(data)
            return panels.tile(key, "x", "{:.1f}", "{:+.1f}", lower, series, "no clear change", True, aligned(series, {"now": ["2026-11-02"], "prev": ["2026-11-01"]}, {})[0])
        self.assertIn("▲ improved by 2.0 places", tile(3, 5)); self.assertIn("▼ worsened by 1.0 places", tile(5, 4)); self.assertIn("class='d bad'", tile(5, 4)); self.assertNotIn("class='d bad'", tile(3, 5))
        import toolkit.measures as measures
        series = measures.series_of({name: [{"day": day, "clicks": clicks, "impressions": 100, "position_sum": 0}] for name, day, clicks in (("now", "2026-11-02", 9), ("prev", "2026-11-01", 5))})
        barred = panels.tile("clicks", "x", "{:.1f}", "{:+.1f}", False, series, "not compared", True, measures.aligned(series, {"now": ["2026-11-02"], "prev": ["2026-11-01"]}, {})[0])
        self.assertIn("not compared", barred); self.assertNotIn("against", barred); self.assertNotIn("+4", barred)
        self.assertIn(">1,240<", tile(1240.4, 1000, "clicks", False)); self.assertIn("Days differ by about this much anyway", tile(3, 5))

    def test_the_history_keeps_time_to_scale(self):
        from toolkit.charts import history
        weeks = ["2026-06-01", "2026-06-08", "2026-06-15", "2026-08-03", "2026-08-10"]
        drawn = history([{"week_start": week, "clicks_per_day": .14} for week in weeks], "clicks", "Clicks", notes=[("2026-06-09", "a note")])
        self.assertIn("week of 2026-08-03: 0.14", drawn); self.assertEqual(re.search(r"<path d='([^']+)'", drawn)[1].count("M"), 2)
        places = [float(x) for x in re.findall(r"<circle cx=([\d.]+) cy=[\d.]+ r=7", drawn)]
        self.assertAlmostEqual((places[3] - places[2]) / (places[1] - places[0]), 7, 1)
        run_ = lambda: {"weekly": [({}, [{"week_start": week, "clicks_per_day": 5, "position": 3, "days": 7} for week in weeks])]}
        out = dashboard.long_history(run_(), [], [("2026-01-01", "before"), ("2026-06-09", "inside"), ("2026-11-12", "after")])
        self.assertIn("1: 2026-06-09, inside.", out); self.assertNotIn("after", out); self.assertNotIn("before", out)

    def test_yellow_only_means_worse(self):
        css = (ROOT / "toolkit/web/dashboard.css").read_text()
        self.assertEqual([block.split("{")[0].strip().splitlines()[-1] for block in css.split("}") if "#ffd21f" in block], [".bad"])
        self.assertNotIn("#ffd21f", (ROOT / "toolkit/web/report.css").read_text())


class Served(Case):
    def start(self, build, **settings):
        started, held = threading.Event(), {}
        thread = threading.Thread(target=serve.serve, args=(build,), kwargs=dict(port=0, max_age_minutes=60, ready=lambda server: (held.update(server=server), started.set()), **settings), daemon=True)
        with contextlib.redirect_stdout(None):
            thread.start(); started.wait(10)
        self.addCleanup(held["server"].shutdown)
        self.port = held["server"].server_address[1]
        self.session = held["server"].session

    def ask(self, method, path, fields=None, **headers):
        if fields is not None and "session" not in fields:
            fields = {"session": self.session, **fields}
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        self.addCleanup(connection.close)
        connection.request(method, path, body=urllib.parse.urlencode(fields) if fields is not None else None, headers={"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/x-www-form-urlencoded", **headers} if method == "POST" else headers)
        answer = connection.getresponse()
        return answer.status, dict(answer.getheaders()), answer.read().decode()

    def test_a_view_has_a_number_and_keeps_its_filters(self):
        seen = []

        def build(view, token):
            seen.append((dict(view), token))
            path = self.folder / f"view{token}.html"; path.write_text(f"<div class=grid>view {token}</div></main>")
            return str(path)
        self.start(build, first={"period": "28", "compare": "previous"})
        go = lambda **fields: self.ask("POST", "/view", fields)[1]["Location"]
        first = go(**{"from": 0}, device="MOBILE", period="91", start="2026-01-01")
        one = int(first[len("/v/"):])                                                  # it starts anywhere, so that a number from an earlier session means nothing
        self.assertEqual(go(**{"from": one}, page=PAGES[0]), f"/v/{one + 1}")
        self.assertEqual(go(**{"from": one + 1}, query="a secret"), f"/v/{one + 2}")
        self.assertEqual(go(**{"from": one + 2}, open=PAGES[0]), f"/v/{one + 1}")      # the same view has the same number
        self.assertEqual(go(**{"from": one + 2}, whole="1"), first); self.assertEqual(go(**{"from": one}, device="", period="28"), "/")
        self.assertIn(f"view {one + 2}", self.ask("GET", f"/v/{one + 2}")[2])
        self.assertEqual(seen[-1], ({"period": "91", "compare": "previous", "device": "MOBILE", "query": "a secret"}, one + 2))
        self.assertEqual(self.ask("GET", f"/v/{one + 9}")[0], 410); self.assertEqual(self.ask("GET", "/v/1x")[0], 404)
        self.assertEqual(self.ask("GET", "/")[1]["Referrer-Policy"], "same-origin")          # with no-referrer a browser sends "Origin: null" and the buttons are refused

    def test_only_its_own_page_can_open_a_view_and_old_ones_go(self):
        built = []

        def build(view, token):
            built.append(token); path = self.folder / "one.html"; path.write_text("<div class=grid></div></main>"); return str(path)
        self.start(build)
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}, {"Host": "evil.example"}):
            self.assertEqual(self.ask("POST", "/view", {"query": "x"}, **headers)[0], 403, headers)
        self.assertEqual(self.ask("POST", "/view", {"query": "x" * 30000})[0], 413)
        self.assertEqual(built, [])                                                  # opening a view costs nothing until it's looked at
        first = self.ask("POST", "/view", {"from": "0", "query": "first"})[1]["Location"]
        for n in range(serve.KEEP + 5):
            last = self.ask("POST", "/view", {"from": "0", "query": f"q{n}"})[1]["Location"]
        self.assertEqual(self.ask("GET", last)[0], 200); self.assertEqual(self.ask("GET", first)[0], 410); self.assertEqual(self.ask("GET", "/")[0], 200)

    def test_a_note_goes_on_the_timeline_only_from_its_own_page(self):
        added = []

        def build(view, token):
            path = self.folder / "one.html"; path.write_text("<div class=grid></div></main>"); return str(path)

        def add(date, what):
            if date == "2026-02-31":
                raise SystemExit("the date 2026-02-31 doesn't exist <b>")
            added.append((date, what))
            return added.count((date, what)) == 1
        self.start(build, add=add)
        good = {"from": "0", "date": "2026-11-20", "what": "new  shop\ntemplates"}
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}, {"Host": "evil.example"}):
            self.assertEqual(self.ask("POST", "/event", good, **headers)[0], 403, headers)
        self.assertEqual(self.ask("POST", "/event", dict(good, session="another"))[0], 410)
        for wrong in ({"date": "20 Nov"}, {"date": ""}, {"what": " "}, {"what": "x" * 121}, {"date": "2026-02-31"}):
            status, _headers, text = self.ask("POST", "/event", dict(good, **wrong))
            self.assertEqual(status, 400, wrong); self.assertIn("Go back", text); self.assertNotIn("<b>", text)
        self.assertEqual(added, [])
        self.assertEqual(self.ask("POST", "/event", good)[0], 303); self.assertEqual(added, [("2026-11-20", "new shop templates")])
        self.assertIn("Added 2026-11-20: new shop templates", self.ask("GET", "/")[2]); self.assertNotIn("Added", self.ask("GET", "/")[2])            # said once
        self.assertEqual(self.ask("POST", "/event", dict(good, date="9999-12-31"))[0], 400); self.assertEqual(len(added), 1)
        self.ask("POST", "/event", good); self.assertIn("Already there: 2026-11-20", self.ask("GET", "/")[2])

    def test_without_a_way_to_save_there_is_no_event_address(self):
        self.start(lambda view, token: self.fail("nothing to build"))
        self.assertEqual(self.ask("POST", "/event", {"from": "0", "date": "2026-11-20", "what": "x"})[0], 403)

    def test_an_old_tab_is_told_so(self):
        """BUG-1284: it used to get the start page's filters, or those of another view after a restart."""
        self.start(lambda view, token: self.fail("nothing to build"))
        for fields in ({"from": "7", "page": PAGES[0]}, {"from": "0", "page": PAGES[0], "session": "another"}):
            status, _headers, text = self.ask("POST", "/view", fields)
            self.assertEqual(status, 410); self.assertIn("This tab is from an earlier dashboard", text)

    def test_a_wrong_filter_says_so_with_a_way_back(self):
        def build(view, token):
            raise SystemExit("no page group 'x'")
        self.start(build)
        page = self.ask("GET", self.ask("POST", "/view", {"group": "x"})[1]["Location"])[2]
        self.assertIn("This can't be shown: no page group &#x27;x&#x27;", page); self.assertIn("Go back to change it", page)


class Pages(Case):
    def build(self, *command):
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run.main(["dashboard", *command, "--start", "2026-11-02", "--end", "2026-11-29", "--config", str(self.folder / "all.json"), "--out", str(self.folder / "runs")])
        return pathlib.Path(out.getvalue().strip().splitlines()[-1]).read_text()

    def test_the_summary_is_before_the_numbers(self):
        page = self.build()
        self.assertLess(page.index("What changed"), page.index("Clicks per day")); self.assertIn("1: 2026-11-12, release: new template", page)
        self.assertIn("href='#chart'", page); self.assertNotIn("<form", page)

    def test_the_metrics_are_right_above_the_chart_and_the_chart_is_the_first_thing_to_use(self):
        """ENH-466: the only way to change the chart was a tile, and on a phone the CTR tile was 1,000 pixels down."""
        for page in (self.build(), self.build("--page", PAGES[0]), self.build("--query", "best tent")):
            chart = page[page.index("id=chart"):]
            pick = re.search(r"<div class=metrics role=group aria-label='[^']+'>(.*?)</div>", chart)
            self.assertEqual(re.findall(r"<button type=button data-metric=(\w+) aria-pressed=(true|false)>([^<]+)</button>", pick[1]), [("clicks", "true", "Clicks"), ("impressions", "false", "Impressions"), ("ctr", "false", "CTR"), ("position", "false", "Position")])
            self.assertNotRegex(chart[pick.end():chart.index("<svg")], "legend|class=sub")          # only the name of the chart is between them
            self.assertLess(page.index("id=chart"), page.index("class=pick")); self.assertLess(page.index("What changed"), page.index("id=chart"))
            self.assertEqual(page.count("class=pick"), 4); self.assertNotIn("Choose a tile", page)
        nothing = self.build("--query", "nobody searched this")
        self.assertEqual(re.findall(r"<button type=button data-metric=(\w+)", nothing), re.findall(r"class='hero[^']*' data-metric=(\w+)", nothing))      # no button for a chart that isn't there

    @unittest.skipUnless(shutil.which("node"), "Node isn't installed")
    def test_a_tile_and_the_metrics_above_the_chart_stay_the_same(self):
        stub = """class El { constructor(metric) { this.dataset = { metric }; this.on = {}; this.attr = {}; this.classes = new Set(); this.classList = { toggle: (name, yes) => (yes ? this.classes.add(name) : this.classes.delete(name)) }; }
              addEventListener(name, act) { this.on[name] = act; } setAttribute(name, value) { this.attr[name] = String(value); } closest() { return this.tile || this; } querySelector() { return this.pick; } }
            const names = ["clicks", "impressions", "ctr", "position"], tiles = names.map((one) => new El(one)), heroes = names.map((one) => new El(one)), buttons = names.map((one) => new El(one));
            for (const tile of tiles) { tile.pick = new El(); tile.pick.tile = tile; }
            globalThis.document = { querySelector: () => null, querySelectorAll: (what) => ({ ".tile": tiles, ".tile .pick": tiles.map((one) => one.pick), ".hero": heroes, ".metrics button": buttons })[what] || [] };
            """
        after = """const now = () => [tiles.filter((one) => one.classes.has("on")), tiles.filter((one) => one.pick.attr["aria-pressed"] === "true"), heroes.filter((one) => one.classes.has("on")), buttons.filter((one) => one.attr["aria-pressed"] === "true")].map((all) => all.map((one) => one.dataset.metric).join());
            buttons[2].on.click(); const first = now(); tiles[3].pick.on.click(); console.log(JSON.stringify([first, now()]));"""
        code = (pathlib.Path(__file__).resolve().parent.parent / "toolkit" / "web" / "dashboard.js").read_text(encoding="utf-8")
        out = json.loads(subprocess.run(["node", "-e", stub + code + after], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out, [["ctr"] * 4, ["position"] * 4])

    def test_no_database_is_an_error_and_not_an_empty_page(self):
        (self.folder / "none.json").write_text(json.dumps(dict(self.cfg, sqlite_db=str(self.folder / "none.db"))))
        with self.assertRaisesRegex(SystemExit, "no database"):
            run.main(["dashboard", "--page", PAGES[0], "--start", "2026-11-02", "--end", "2026-11-29", "--config", str(self.folder / "none.json"), "--out", str(self.folder / "runs")])

    def test_one_page_and_one_search(self):
        page = self.build("--page", PAGES[0], "--device", "MOBILE")
        for title in ("Searches gained and lost", "CTR against your own usual", "Your other pages for the same searches", "Index status", "History", "device: MOBILE", "Google updates in these dates", "Countries"):
            self.assertIn(title, page)
        self.assertIn("one page</title>", page)
        search = self.build("--query", "best tent")
        for title in ("Its pages", "Did Google switch pages?", "Related searches", "History", "one search</title>"):
            self.assertIn(title, search)
        self.assertIn("by week from 2026-06-", page)                             # the history is longer than the period
        self.assertIn("Clicks per day", self.build("--page", PAGES[3], "--group", "shop"))          # a page is in one group already
        self.assertIn("one search</title>", self.build("--query", "what are excluded days in a contract"))       # BUG-1283
        nothing = self.build("--query", "nobody searched this")
        self.assertIn("This period has nothing for these filters.", nothing); self.assertNotIn("Google kept to one page", nothing)
        self.assertIn("There&#x27;s no data for this in the period.", nothing)


if __name__ == "__main__":
    unittest.main()
