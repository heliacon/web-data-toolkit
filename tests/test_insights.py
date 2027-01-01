"""The reports in toolkit/insights.py. The example site has known answers built in (site/showcase.py), and the small cases
are worked out by hand."""
import datetime as dt
import json
import math
import pathlib
import random
import re
import shutil
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "site"))
import showcase  # noqa: E402
from toolkit import filters, insights as I, reports, fetch as F, saved, watching  # noqa: E402
from toolkit.charts import chart_for  # noqa: E402

HOME = "https://www.example.com"
GUIDES = ("ctr-by-position", "content-decay", "keyword-cannibalisation", "new-content", "traffic-forecast", "index-status", "anonymised-queries", "query-topics-and-types")
CFG = {"query_classes": {"brand_regex": "acme"}}
day = dt.date.fromisoformat


def row(query, clicks, impressions, position, url="https://a.com/x"):
    return {"url": url, "query": query, "clicks": clicks, "impressions": impressions, "position_sum": (position - 1) * impressions}


class KnownAnswers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = pathlib.Path(cls.tmp.name)
        showcase.make_growth(cls.folder)
        cls.cfg = json.loads((cls.folder / "growth.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def report(self, name, start="2026-11-02", end="2026-11-29", compare="previous", cfg=None, **opts):
        return F.run_report(name, cfg or self.cfg, "sqlite", start, end, compare, "WEB", [], opts)

    def test_every_average_position_is_for_the_impressions_that_have_one(self):
        """BUG-1366: every position is 8 here. When half of the rows lost theirs, every average came out between 1 and 8."""
        # the ones about a click rate by position only read rows with a position
        skip = {name for name, spec in reports.REPORTS.items() if spec.local or spec.needs == "file"} | {"ai_clicks"}
        more = {"outlier_drivers": {"day": "2026-11-20"}, "segment_drill": {"segment": "shop"}, "page_competing": {"page": f"{HOME}/shop/tent-peg/"}, "page_searches": {"page": f"{HOME}/shop/tent-peg/"}}
        said, seen = {}, set()
        for state, condition in (("all", None), ("half", "(rowid * 2654435761) % 4294967296 < 2147483648 OR query LIKE '%tent%'")):
            path = self.folder / f"places-{state}.db"
            shutil.copy(self.cfg["sqlite_db"], path)
            with closing(sqlite3.connect(path)) as db, db:
                for table, column in (("site", "sum_top_position"), ("url", "sum_position")):
                    db.execute(f"UPDATE searchdata_{table}_impression SET {column} = 7.0 * impressions")
                    if condition:
                        db.execute(f"UPDATE searchdata_{table}_impression SET {column} = NULL WHERE {condition}")
            cfg = dict(self.cfg, sqlite_db=str(path), watchlist=["camping chair", "tent peg"])
            for name in sorted(reports.REPORTS.keys() - skip):
                start = {"fading_pages": "2025-08-11", "page_switching": "2026-06-08"}.get(name, "2026-11-02")
                try:
                    got = self.report(name, start, cfg=cfg, **more.get(name, {"query": "camping chair"} if reports.REPORTS[name].needs == "query" else {}))
                except SystemExit as error:
                    said[name, state] = str(error)
                    continue
                said[name, state] = " ".join(got["notes"])
                for one in got["rows"]:
                    for column, value in one.items():
                        if re.fullmatch(r"(same_|wanted_|shown_|other_|page_|best_)?position(_now|_prev|_peak|_first_4_weeks|_last_4_weeks|_4_weeks_before)?", column) and value is not None:
                            self.assertEqual(value, 8, (name, state, column, one)); seen.add(name)
        self.assertGreaterEqual(len(seen), 20, seen)
        for name in ("overview", "movers", "weekly", "topics", "query_cohorts", "where_it_changed", "query_ranking", "daily_both"):
            self.assertRegex(said[name, "half"], r"CHECK: .*have a position in your data", name); self.assertNotIn("have a position in your data", said[name, "all"], name)
        self.assertIn("so it's in no band that week", said["ranking_bands", "half"]); self.assertNotIn("in no band", said["ranking_bands", "all"])
        self.assertIn("because some searches have no known position in your data", said["ctr_drivers", "half"])

    def test_only_the_page_with_the_bad_click_rate_is_listed(self):
        rows = self.report("ctr_gap")["rows"]
        self.assertEqual([r["key"] for r in rows if r["level"] == "page"], [f"{HOME}/guides/camp-coffee/"])
        self.assertAlmostEqual(rows[0]["clicks"] / rows[0]["expected_clicks"], .2, delta=.03)      # built with a fifth
        self.assertNotIn("how to make coffee when camping", [r["key"] for r in rows if r["level"] == "move up"])

    def test_the_curve_is_close_to_the_one_that_made_the_data(self):
        for r in self.report("ctr_curve")["rows"]:
            if 3 <= r["position"] <= 9:
                self.assertAlmostEqual(r["ctr"], showcase.CTR[r["position"] - 1], delta=.012)

    def test_fading_one_drop_and_seasonal_are_told_apart(self):
        res = self.report("fading_pages", "2025-08-04")
        found = {r["page"][len(HOME):]: r for r in res["rows"]}
        self.assertEqual(set(found), {"/guides/best-tents-2025/", "/guides/knots/", "/shop/trail-shoes-old/", "/shop/camping-chairs/", "/guides/keeping-cool/"})
        look = lambda page: [found[page][k] for k in ("kind", "shape", "mostly")]
        self.assertEqual(look("/guides/best-tents-2025/"), ["fading", "gradual", "fewer impressions"])
        self.assertEqual(look("/guides/knots/"), ["fading", "one drop", "lower position"])
        self.assertEqual(look("/guides/keeping-cool/")[0], "seasonal")
        shown = {page: found[page]["shown_last_4_weeks_pct"] for page in found}
        self.assertEqual(shown["/shop/trail-shoes-old/"], 0.0)
        self.assertTrue(80 < shown["/guides/knots/"] < 100, shown)
        # the season ends within these 12 weeks, so only the last four show how little is left
        self.assertLess(shown["/guides/keeping-cool/"], 5)
        first = day(found["/guides/knots/"]["biggest_drop"])
        self.assertTrue(first <= day("2026-07-06") + dt.timedelta(days=28) and first + dt.timedelta(days=27) >= day("2026-07-06"))
        self.assertNotIn("CHECK", " ".join(res["notes"]))

    def test_a_short_history_says_it_cannot_see_seasons(self):
        res = self.report("fading_pages", "2026-05-04")
        self.assertIn("CHECK: there is no data for the same weeks last year", " ".join(res["notes"]))
        self.assertTrue(all(r["last_year_pct"] is None and r["last_year_clicks_per_day"] is None for r in res["rows"]))
        with self.assertRaisesRegex(SystemExit, "at least 168 days"):
            self.report("fading_pages", "2026-09-01")

    def test_swapping_and_replaced(self):
        rows = {r["query"]: r for r in self.report("page_switching", "2026-05-04")["rows"]}
        self.assertEqual({q: (r["kind"], r["switches"]) for q, r in rows.items()}, {"camping chair": ("swapping", 9), "trail running shoes": ("replaced", 1)})
        self.assertEqual(rows["trail running shoes"]["latest_page"], f"{HOME}/shop/trail-shoes/")

    def test_new_pages_are_the_ones_that_were_added(self):
        rows = [r for r in self.report("new_pages", "2026-05-04")["rows"] if r["segment"] == "(all new pages)"]
        self.assertEqual(rows[0]["pages"], 42)             # 40 guides, the new shoes page and the chairs guide
        self.assertTrue(all(one["pages"] >= two["pages"] for one, two in zip(rows, rows[1:])))
        self.assertGreater(rows[11]["impressions_per_page"], 4 * rows[0]["impressions_per_page"])

    def test_pages_from_the_start_of_the_data_are_not_new(self):
        with self.assertRaisesRegex(SystemExit, "0 new pages"):
            self.report("new_pages", "2025-08-04", "2025-10-01")

    def changed(self, *statements):
        """A copy of the example data with some rows changed."""
        name = f"copy{len(list(self.folder.glob('copy*')))}.db"
        shutil.copy(self.folder / "growth.db", self.folder / name)
        with closing(sqlite3.connect(self.folder / name)) as db, db:
            for statement in statements:
                db.execute(statement)
        return dict(self.cfg, sqlite_db=str(self.folder / name))

    def test_the_forecast_reads_the_full_totals(self):
        res = self.report("forecast", "2025-08-04")
        self.assertIn("Google's full totals", " ".join(res["notes"]))
        self.assertEqual((len(res["rows"]), res["rows"][0]["from"], res["rows"][-1]["to"]), (5, "2026-11-30", "2026-12-27 (total)"))
        clicks = res["rows"][-1]["clicks"]
        # Totals that start a little later, or miss a day, are still the full ones.
        for where in ("data_date < '2025-08-07'", "data_date = '2025-08-10'", "data_date > '2026-11-27'"):
            other = self.report("forecast", "2025-08-01", cfg=self.changed(f"DELETE FROM search_totals_daily WHERE {where}"))
            self.assertIn("Google's full totals", " ".join(other["notes"]), where)
            self.assertAlmostEqual(other["rows"][-1]["clicks"] / clicks, 1, delta=.06)
        for where in ("data_date < '2026-10-01'", "data_date > '2026-10-01'", "data_date > '2026-11-15'", "CAST(substr(data_date, 9) AS INTEGER) % 2 = 0"):
            other = self.report("forecast", "2025-08-01", cfg=self.changed(f"DELETE FROM search_totals_daily WHERE {where}"))
            self.assertIn("only the queries Google names", " ".join(other["notes"]), where)

    def test_one_excluded_day_does_not_switch_last_year_off(self):
        usual = self.report("forecast", "2025-08-04")
        res = F.run_report("forecast", self.cfg, "sqlite", "2025-08-04", "2026-11-29", "previous", "WEB", ["2025-12-05"], {})
        self.assertIn("last year", res["notes"][0])
        self.assertIn("2025-12-05", " ".join(res["notes"]))
        self.assertAlmostEqual(res["rows"][-1]["clicks"] / usual["rows"][-1]["clicks"], 1, delta=.02)

    def test_no_clicks_lately_is_said(self):
        with self.assertRaisesRegex(SystemExit, "no clicks in the 28 days"):
            self.report("forecast", "2025-08-04", cfg=self.changed("UPDATE search_totals_daily SET clicks = 0 WHERE data_date > '2026-11-01'"))

    def test_days_with_no_data_are_not_a_fall_of_new_pages(self):
        usual = {r["week"]: r for r in self.report("new_pages", "2026-06-01")["rows"] if r["segment"] == "(all new pages)"}
        late = {r["week"]: r for r in self.report("new_pages", "2026-06-01", "2026-12-27")["rows"] if r["segment"] == "(all new pages)"}
        self.assertEqual(usual, late)
        res = self.report("new_pages", "2026-06-01", cfg=self.changed("DELETE FROM searchdata_url_impression WHERE data_date BETWEEN '2026-09-07' AND '2026-09-27'"))
        self.assertGreater(min(r["still_shown_pct"] for r in res["rows"] if r["segment"] == "(all new pages)"), 85)
        self.assertIn("21 of the 182 days", " ".join(res["notes"]))
        left_out = F.run_report("new_pages", self.cfg, "sqlite", "2026-06-01", "2026-11-29", "previous", "WEB", ["2026-09-07"], {})
        self.assertNotEqual(left_out["rows"], self.report("new_pages", "2026-06-01")["rows"])

    def test_a_long_period_does_not_fill_the_ctr_list(self):
        for start in ("2026-08-31", "2026-06-01", "2025-10-01"):
            pages = [r["key"] for r in self.report("ctr_gap", start)["rows"] if r["level"] == "page"]
            self.assertEqual(pages[0], f"{HOME}/guides/camp-coffee/")
            self.assertLessEqual(len(pages), 2, start)          # few queries set the curve near position 11, so one more can slip in

    def test_downloaded_days_with_no_named_query_count_as_none(self):
        log = "CREATE TABLE import_log (table_name TEXT, data_date TEXT, site_url TEXT, search_type TEXT, source TEXT, epoch_version INTEGER, row_count INTEGER, imported_at TEXT)"
        gone = "DELETE FROM searchdata_site_impression WHERE data_date BETWEEN '2026-11-23' AND '2026-11-28'"
        pulled = f"INSERT INTO import_log SELECT 'searchdata_site_impression', data_date, site_url, 'WEB', 'api', NULL, 0, '' FROM search_totals_daily WHERE data_date >= '2026-11-23'"
        rows = self.report("coverage", "2026-11-23", cfg=self.changed(gone, log, pulled))["rows"]
        self.assertEqual(rows[0]["days"], 7)
        self.assertLess(rows[0]["named_click_pct"], 12)
        res = self.report("coverage", "2026-11-23", cfg=self.changed(gone))
        self.assertEqual(res["rows"][0]["days"], 1)
        self.assertIn("6 days have full totals", " ".join(res["notes"]))

    def test_no_positions_are_not_position_one(self):
        cfg = self.changed("UPDATE searchdata_url_impression SET sum_position = NULL", "UPDATE searchdata_site_impression SET sum_top_position = NULL")
        self.assertEqual({(r["position_peak"], r["position_now"]) for r in self.report("fading_pages", "2025-08-04", cfg=cfg)["rows"]}, {(None, None)})
        self.assertEqual({r["position_now"] for r in self.report("query_types", cfg=cfg)["rows"]}, {None})

    def test_query_types_without_an_order_says_what_is_missing(self):
        with self.assertRaisesRegex(ValueError, '"order"'):
            I.query_types({"query_types": {"patterns": {"a": "b"}}})

    def command(self, *args, cfg=None):
        """Run the command line and return (exit code, everything it printed)."""
        path = self.folder / "command.json"
        path.write_text(cfg if isinstance(cfg, str) else json.dumps(cfg or self.cfg))
        done = subprocess.run([sys.executable, "-m", "toolkit.run", *args, "--config", str(path), "--out", str(self.folder / "runs")], cwd=ROOT, capture_output=True, text=True)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def test_a_known_break_in_the_dates_is_said(self):
        now, year = ("--start", "2026-11-02", "--end", "2026-11-29"), ("--compare", "yoy")
        for name in ("topics", "query_types", "overview"):
            self.assertNotIn("known break 2025-05-13", self.command("run", name, *now)[1], name)
            self.assertIn("CHECK: known break 2025-05-13..2026-04-27", self.command("run", name, *now, *year)[1], name)
        for name in ("fading_pages", "yoy_monthly"):
            self.assertIn("CHECK: known break 2025-05-13..2026-04-27", self.command("run", name, "--start", "2025-08-04", "--end", "2026-11-29")[1], name)
        self.assertNotIn("known break", self.command("run", "forecast", "--start", "2025-08-04", "--end", "2026-11-29")[1])          # clicks only

    def test_dates_with_no_data_are_refused_with_the_dates_there_are(self):
        for args in (("run", "page_switching"), ("run", "overview"), ("run", "index_status"), ("ask", "traffic_change")):
            code, text = self.command(*args, "--start", "2027-03-01", "--end", "2027-03-28")
            self.assertNotEqual(code, 0, args)
            self.assertRegex(text, r"no WEB data from 2027-03-01 to 2027-03-28: the local copy has 202\d-\d\d-\d\d to 2026-11-\d\d")

    def test_a_typo_in_the_config_or_a_name_says_what_to_do(self):
        code, text = self.command("run", "topics", "--start", "2026-11-02", "--end", "2026-11-29", cfg='{"site_url": "x",\n "tests": [,]}')
        self.assertNotEqual(code, 0)
        self.assertRegex(text, "command.json is not valid JSON: .* at line 2")
        self.assertIn("did you mean fading_pages?", self.command("run", "fading_page", "--start", "2026-11-02", "--end", "2026-11-29")[1])

    def test_overview_says_when_queries_are_missing(self):
        self.assertIn("only queries that Google names", " ".join(self.report("overview")["notes"]))
        hidden = self.changed("INSERT INTO searchdata_site_impression SELECT data_date, site_url, '', 1, country, search_type, device, impressions, clicks, sum_top_position FROM searchdata_site_impression WHERE data_date = '2026-11-20' LIMIT 1")
        self.assertNotIn("only queries that Google names", " ".join(self.report("overview", cfg=hidden)["notes"]))

    def test_a_redacted_pack_holds_no_query_from_any_report(self):
        """BUG-1252: a new report can put queries in a column that pack does not know."""
        from toolkit import pack, reports
        with closing(sqlite3.connect(self.folder / "growth.db")) as db, db:
            queries = {row[0] for row in db.execute("SELECT DISTINCT query FROM searchdata_url_impression WHERE query <> ''")}
        ran = set()
        for name in reports.REPORTS:
            for start in ("2026-11-02", "2025-08-04"):
                try:
                    result = self.report(name, start, "2026-11-29")
                except (SystemExit, sqlite3.OperationalError):
                    continue                # a report that needs more data than the example has
                folder = saved.save(result, str(self.folder / "packs"), name, {})
                text = pathlib.Path(pack.pack(folder, redact=True)).read_text()
                text = re.sub(r"https?://\S+", "", text[text.index("## Reports"):text.index("## Rules for reporting")])
                shown = [query for query in queries if " " in query and re.search(r"(?<![\w-])" + re.escape(query) + r"(?![\w-])", text)]
                self.assertEqual(shown, [], name)
                ran.add(name)
        self.assertLessEqual({"ctr_gap", "topics", "page_switching", "query_types", "movers", "coverage"}, ran)

    def test_forecast_days_below_one_are_refused(self):
        for days in (0, -5):
            with self.assertRaisesRegex(SystemExit, "1 or more"):
                self.report("forecast", "2025-08-04", days=days)

    def test_fading_pages_leaves_out_rows_with_no_page(self):
        cfg = self.changed("INSERT INTO searchdata_url_impression (data_date, site_url, url, query, search_type, impressions, clicks) SELECT DISTINCT data_date, site_url, NULL, '', 'WEB', 100, 50 FROM searchdata_url_impression")
        pages = [row["page"] for row in self.report("fading_pages", "2025-08-04", cfg=cfg)["rows"]]
        self.assertTrue(pages)
        self.assertTrue(all(pages))
        from toolkit import pages as P
        found = P.fetch(cfg, "sqlite", {"now": ("2026-11-02", "2026-11-29")}, "WEB", [])[0]
        self.assertTrue(found and all(found))

    def test_days_ahead(self):
        self.assertEqual(self.report("forecast", "2025-08-04", days=14)["rows"][-1]["to"], "2026-12-13 (total)")

    PAGE_ROWS = "DELETE FROM searchdata_url_impression WHERE data_date BETWEEN '2026-11-02' AND '2026-11-29'"

    def file_for(self, name):
        """The file that a report needs, or None."""
        text = {"wrong_page": "query,page\ntent pegs,/shop/tent-peg/\n", "analytics_compare": "Landing page,Sessions\n/guides/knots/,10\n", "page_value": "url,cost\n/guides/knots/,10\n"}.get(name)
        path = self.folder / f"{name}.csv"
        return str(path) if text and path.write_text(text) else None

    def test_page_data_that_is_missing_is_not_zero_clicks(self):
        """The searches of these four weeks were pulled and the pages weren't."""
        gone, usual = self.changed(self.PAGE_ROWS), self.cfg
        for name in ("page_list", "index_status", "index_changes"):
            rows, notes = (self.report(name, "2026-11-02", cfg=gone)[part] for part in ("rows", "notes"))
            self.assertTrue(rows); self.assertEqual({(row.get("clicks"), row.get("impressions")) for row in rows}, {(None, None)}, name)
            self.assertTrue(notes[0].startswith("CHECK: page data is missing for all 28 days in 2026-11-02..2026-11-29"), notes[0]); self.assertIn("nothing is sorted or grouped by them", notes[0])
        self.assertEqual({row["what"] for row in self.report("index_changes", "2026-11-02", cfg=gone)["rows"]}, {"dropped out", "came in"})
        known = lambda cfg: {row["key"]: row["problem"] for row in self.report("index_status", "2026-11-02", cfg=cfg)["rows"] if row["level"] == "page"}
        self.assertEqual(known(gone), known(usual))                                       # the index check doesn't need the clicks
        order = [row["clicks_all"] for row in self.report("page_list", "2026-11-02", cfg=gone)["rows"]]
        self.assertEqual(order, sorted(order, reverse=True))
        for name in ("ctr_curve", "ctr_gap", "near_page_one", "orphan_pages", "sitemap_gaps", "wrong_page", "analytics_compare", "page_value"):
            with self.subTest(report=name), self.assertRaisesRegex(SystemExit, "(?i)page data is missing for all 28 days"):
                self.report(name, "2026-11-02", cfg=gone, file=self.file_for(name))
        for name in ("page_queries", "segment_helper", "daily_segments", "query_related"):
            got = self.report(name, "2026-11-02", cfg=gone, **({"query": "tent peg"} if name == "query_related" else {}))
            self.assertTrue(got["notes"][0].startswith("CHECK: page data is missing for all 28 days"), name); self.assertNotIn("nothing in the data matches", " ".join(got["notes"]))
        with self.assertRaisesRegex(SystemExit, "no days with page data"):
            self.report("reach", "2026-11-02", cfg=gone)

    def test_a_filter_that_matches_nothing_says_so_when_a_page_day_is_missing(self):
        """BUG-1360: overview has its own note about the missing day, and the hint about the filter was lost with it."""
        for day in ("2026-11-10", "2026-10-14"):                                          # one in each period
            some = self.changed(f"DELETE FROM searchdata_url_impression WHERE data_date = '{day}'")
            for name in ("overview", "movers"):
                with self.subTest(report=name, day=day):
                    res = self.report(name, "2026-11-02", cfg=some, query="camping chiar")
                    self.assertEqual(res["rows"], []); self.assertEqual(sum("nothing in the data matches" in note for note in res["notes"]), 1, res["notes"])
        self.assertNotIn("nothing in the data matches", " ".join(self.report("overview", "2026-11-02", cfg=some)["notes"]))

    def test_a_group_without_page_data_did_not_fall_after_an_update(self):
        usual = {row["segment"]: row for row in self.report("update_recovery", "2026-11-02")["rows"]}
        some = self.report("update_recovery", "2026-11-02", cfg=self.changed("DELETE FROM searchdata_url_impression WHERE data_date BETWEEN '2026-11-09' AND '2026-11-22'"))
        for row in some["rows"]:
            self.assertGreater(row["lowest_clicks_per_day"], usual[row["segment"]]["lowest_clicks_per_day"] * .8, row["segment"])
        self.assertEqual({row["segment"]: row["state"] for row in some["rows"]}["guides"], usual["guides"]["state"])
        gone = self.report("update_recovery", "2026-11-02", cfg=self.changed(self.PAGE_ROWS))
        self.assertEqual([row["segment"] for row in gone["rows"]], ["(all)"]); self.assertEqual(gone["rows"][0], usual["(all)"])
        self.assertRegex(" ".join(gone["notes"]), "guides.* are left out, because too few of the days have page data")

    def test_a_filter_on_pages_counts_the_days_of_the_page_table(self):
        """The site table has every day. The rows of a page group come from the page table, which misses two weeks."""
        some = self.changed("DELETE FROM searchdata_url_impression WHERE data_date BETWEEN '2026-11-09' AND '2026-11-22'")
        page = "https://www.example.com/guides/keeping-cool/"
        for asked in ({"group": "guides"}, {"page": page}):
            usual, found = (next(row for row in self.report("update_recovery", "2026-11-02", cfg=cfg, **asked)["rows"] if row["segment"] == "(all)") for cfg in (self.cfg, some))
            self.assertGreater(found["lowest_clicks_per_day"], usual["lowest_clicks_per_day"] * .5 - .01, asked)
        with self.assertRaisesRegex(SystemExit, "(?s)week up to 2026-11-29|not measured"):
            res = self.report("update_recovery", "2026-11-02", cfg=self.changed(self.PAGE_ROWS), group="guides")
            self.assertEqual(res["rows"], []); raise SystemExit(" ".join(res["notes"]))
        with self.assertRaisesRegex(SystemExit, "no data in these dates"):
            raise SystemExit(" ".join(self.report("update_recovery", "2026-11-02", page="https://www.example.com/nothing/")["notes"]))
        # Every report that counts days itself: under a filter on pages they're from the page table, and otherwise from its own.
        whole = F.Dialect("sqlite")
        for wanted, table in (({"group": "guides"}, reports.URL), ({"page": page}, reports.URL), ({"device": "MOBILE"}, reports.SITE)):
            self.assertEqual(filters.Part(whole, self.cfg, wanted).counted.table(reports.SITE), table)
        source = "".join(path.read_text() for path in (pathlib.Path(F.__file__).parent).glob("*.py"))
        self.assertIsNone(re.search(r"getattr\(d, .whole.", source))

    def test_a_watchlist_without_page_data_has_no_clicks_figure(self):
        gone = dict(self.changed(self.PAGE_ROWS), watchlist=["camping chair"])
        res = self.report("query_ranking", "2026-11-02", cfg=gone, group="shop")
        self.assertEqual([(row["clicks"], row["impressions"], row["weeks_seen"]) for row in res["rows"]], [(None, None, None)])
        self.assertIn("no data at all in these weeks", res["notes"][0]); self.assertNotIn("nothing in the data matches", " ".join(res["notes"]))
        self.assertGreater(self.report("query_ranking", "2026-11-02", cfg=dict(self.cfg, watchlist=["camping chair"]), group="shop")["rows"][0]["clicks"], 0)

    def test_complete_page_data_is_never_called_missing(self):
        notes = [note for note in self.report("seasonality", "2026-11-02", group="guides")["notes"] if "page data is missing" in note]
        self.assertTrue(all(note.startswith("year -2: ") for note in notes), notes)                # the example starts in August 2025

    def test_the_index_state_of_a_page_needs_no_page_data(self):
        page = "https://www.example.com/guides/knots/"
        alone = self.changed("DROP TABLE searchdata_url_impression")
        self.assertEqual(self.report("page_index", "2026-11-02", cfg=alone, page=page)["rows"], self.report("page_index", "2026-11-02", page=page)["rows"])

    def test_what_cannot_be_said_about_a_page_with_missing_data(self):
        rows = self.report("page_list", "2026-11-02", cfg=self.changed(self.PAGE_ROWS))["rows"]
        self.assertNotIn("before these dates", {row["seen"] for row in rows}); self.assertIn("not known", {row["seen"] for row in rows})
        few = self.changed("DELETE FROM searchdata_url_impression WHERE data_date BETWEEN '2026-11-02' AND '2026-11-27'")
        told = lambda cfg: [detail for _check, _page, detail in watching.dropped(lambda name, start, end: self.report(name, start, cfg=cfg), "2026-11-29")]
        self.assertTrue(told(few)); self.assertTrue(all("page data is missing for some of them" in one for one in told(few)))
        self.assertFalse([one for one in told(self.cfg) if "missing" in one])

    def test_one_missing_day_an_excluded_day_and_a_real_zero(self):
        page = "https://www.example.com/guides/knots/"
        cfg = self.changed("DELETE FROM searchdata_url_impression WHERE data_date = '2026-11-10'", f"UPDATE searchdata_url_impression SET clicks = 0 WHERE url = '{page}' AND data_date >= '2026-11-02'")
        reports = ("page_list", "index_status", "index_changes", "sitemap_gaps", "ctr_curve", "ctr_gap", "near_page_one", "page_queries", "orphan_pages", "segment_helper", "content_gaps", "daily_segments", "query_type_searches",
                   "analytics_compare", "wrong_page", "page_value")
        for name in reports:
            notes = self.report(name, "2026-11-02", cfg=cfg, file=self.file_for(name))["notes"]
            self.assertTrue(notes[0].startswith("CHECK: page data is missing for 1 of the 28 days in 2026-11-02..2026-11-29"), (name, notes[0]))
            left_out = F.run_report(name, cfg, "sqlite", "2026-11-02", "2026-11-29", "previous", "WEB", ["2026-11-10"], {"file": self.file_for(name)})
            self.assertNotIn("page data is missing", " ".join(left_out["notes"]), name)            # nobody needs telling about a day they left out
        for name in ("where_it_changed", "reach", "movers", "traffic_scenarios"):           # these have figures per day and say it their own way
            self.assertIn("2026-11-02..2026-11-29 has data on 27 of 28 days", self.report(name, "2026-11-02", cfg=cfg)["notes"][0], name)
        zero = next(row for row in self.report("page_list", "2026-11-02", cfg=cfg)["rows"] if row["page"] == page)
        self.assertEqual(zero["clicks"], 0); self.assertGreater(zero["impressions"], 0)
        self.assertIn(page, [row["page"] for row in self.report("index_changes", "2026-11-02", cfg=cfg)["rows"] if row["what"] == "indexed, no clicks"])
        self.assertNotIn("page data", " ".join(self.report("page_list", "2026-11-02")["notes"]))

    def test_the_playbooks_do_not_advise_on_clicks_they_do_not_have(self):
        code, text = self.command("ask", "content_audit", "--start", "2026-11-02", "--end", "2026-11-29", cfg=self.changed(self.PAGE_ROWS))
        limits = text.split("## Limits")[1].strip().splitlines()
        self.assertIn("page data is missing for all 28 days", limits[0]); self.assertIn("Recommendations based on traffic aren't available", limits[0])
        for group in ("Review (", "Consolidate (", "Protect (", "Leave (", "Improve (", "Refresh (", "No traffic ("):
            self.assertNotIn(group, text.replace("Review (pages where something happened that only you can judge): 1 page. https://www.example.com/shop/trail-shoes-old/: it redirects", ""))
        self.assertRegex(text, r"Not known \(.*?\): \d+ pages\. "); self.assertIn("Check indexing (", text)
        code, text = self.command("ask", "opportunities", "--start", "2026-11-02", "--end", "2026-11-29", cfg=self.changed(self.PAGE_ROWS))
        self.assertIn("page data is missing", text.split("## Limits")[1].strip().splitlines()[0])
        code, text = self.command("ask", "visibility", "--start", "2026-11-02", "--end", "2026-11-29", cfg=self.changed(self.PAGE_ROWS))
        self.assertNotIn("-100", text); self.assertIn("no days with page data", text)

    def test_a_forecast_says_which_days_it_is_for(self):
        """Asked for data up to 13 December with data up to 29 November: the forecast starts on 30 November, which has passed by then."""
        late = F.run_report("forecast", self.cfg, "sqlite", "2025-08-04", "2026-12-13", "previous", "WEB", [], {"days": 7})
        self.assertEqual((late["rows"][0]["from"], late["rows"][-1]["to"]), ("2026-11-30", "2026-12-06 (total)"))
        self.assertIn("; forecast for 2026-11-30..2026-12-06 from data up to 2026-11-29", late["label"])
        self.assertTrue(late["notes"][0].startswith("CHECK: the last day with data is 2026-11-29, 14 days before the end you asked for (2026-12-13)")); self.assertIn("2026-11-30 to 2026-12-06", late["notes"][0])
        usual = self.report("forecast", "2025-08-04", days=7)
        self.assertIn("; forecast for 2026-11-30..2026-12-06 from data up to 2026-11-29", usual["label"]); self.assertNotIn("CHECK", usual["notes"][0])

    def test_topics_and_types_add_up_to_the_named_queries(self):
        total = self.report("query_classes")["rows"]
        now = sum(r["clicks_per_day_now"] for r in total)
        for name, key in (("topics", "topic"), ("query_types", "query_type")):
            rows = self.report(name)["rows"]
            self.assertAlmostEqual(sum(r["clicks_per_day_now"] for r in rows), now, delta=.2)
            self.assertIn("brand" if name == "query_types" else "(brand)", [r[key] for r in rows])

    def test_your_own_query_types(self):
        cfg = dict(self.cfg, query_types={"_note": "x", "order": ["chairs"], "patterns": {"chairs": "chair"}, "other": "rest"})
        self.assertEqual({r["query_type"] for r in self.report("query_types", cfg=cfg)["rows"]}, {"brand", "chairs", "rest"})

    def test_coverage(self):
        rows = self.report("coverage")["rows"]
        self.assertEqual(len(rows), 4)
        for r in rows:
            self.assertAlmostEqual(r["named_click_pct"], 62, delta=1.5)

    def test_index_problems(self):
        rows = {r["key"][len(HOME):]: r for r in self.report("index_status")["rows"] if r["level"] == "page"}
        self.assertEqual({key: r["problem"] for key, r in rows.items()},
                         {"/guides/pack-midge-net/": "Google chose another page", "/shop/trail-shoes-old/": "Google chose another page", "/guides/pitching-in-wind/": "not indexed",
                          "/guides/solo-camping/": "not indexed", "/shop/roof-boxes/": "not indexed"})

    def test_local_reports_name_the_script_to_run(self):
        cfg = dict(self.cfg, sqlite_db=str(self.folder / "empty.db"))
        import sqlite3
        from toolkit import demo
        with closing(sqlite3.connect(self.folder / "empty.db")) as db, db:
            db.executescript(demo.schema())
        for name, script in (("coverage", "basic_totals.py"), ("index_status", "basic_index_check.py")):
            with self.assertRaisesRegex(SystemExit, script):
                self.report(name, cfg=cfg)

    def test_the_guides_quote_real_output(self):
        """Each table whose headings are column names must be what the command above it prints."""
        checked = 0
        for guide in GUIDES:
            text, rows = (ROOT / "docs" / f"{guide}.md").read_text(), None
            for block in re.findall(r"```\n(?:python3 -m toolkit\.run run [^`]*)```|(?:^\|.*\n?)+", text, re.M):
                if block.startswith("```"):
                    args = block.strip("`\n").replace("\\\n", "").split()[3:]
                    start, end = args[args.index("--start") + 1], args[args.index("--end") + 1]
                    rows = self.report(args[1], start, end, "yoy" if "yoy" in args else "previous")["rows"]
                    continue
                lines = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in block.strip().split("\n")]
                columns = [cell.strip("`") for cell in lines[0]]
                if len(columns) < 3 or not all(cell.startswith("`") for cell in lines[0]):
                    continue
                real = [["" if r.get(c) is None else str(r.get(c)) for c in columns] for r in rows]
                for line in lines[2:]:
                    checked += 1
                    self.assertIn(line, real, guide)
        self.assertGreater(checked, 40)

    def test_charts(self):
        for name, start in (("ctr_curve", "2026-11-02"), ("new_pages", "2026-05-04"), ("fading_pages", "2025-08-04"), ("coverage", "2026-09-07"), ("topics", "2026-11-02"), ("query_types", "2026-11-02")):
            rows = [{k: "" if v is None else str(v) for k, v in r.items()} for r in self.report(name, start)["rows"]]      # as they come from the CSV file
            self.assertIn("<svg", chart_for(name, rows)[0], name)
            self.assertEqual(chart_for(name, [])[0], "", name)


class ByHand(unittest.TestCase):
    def test_a_curve_never_rises(self):
        # positions 2 and 3 rise from .10 to .20, so they are pooled: 30 clicks of 200
        self.assertEqual(I.never_rising({1: (30, 100), 2: (10, 100), 3: (20, 100), 4: (5, 100), 5: (0, 0)}), {1: .3, 2: .15, 3: .15, 4: .05})

    def test_the_rate_between_two_positions(self):
        cells = {2: [0, 100, 100.0], 4: [0, 100, 300.0]}
        self.assertAlmostEqual(I.expected_rate(cells, {2: .2, 4: .1}, 3), .15)
        self.assertEqual([I.expected_rate(cells, {2: .2, 4: .1}, at) for at in (1, 9)], [.2, .1])

    def test_a_query_is_not_compared_with_itself(self):
        raw = [row("big", 0, 10000, 2), row("small", 20, 100, 2), row("other", 5, 100, 6, "https://a.com/y")]
        found = next(r for r in I.derive_ctr_gap(raw, CFG, None, None, [], {"searchdata_url_impression": {"now": 28}})[0] if r["level"] == "query")
        self.assertEqual((found["key"], found["expected_ctr"], found["missing_clicks"]), ("big", .2, 2000.0))      # with itself in it: 20 of 10,100

    def test_a_gap_that_chance_explains_is_left_out(self):
        others = [row(f"q{n}", 10, 100, 2, f"https://a.com/{n}") for n in range(20)]
        listed = lambda clicks: [r["key"] for r in I.derive_ctr_gap(others + [row("x", clicks, 100, 2)], CFG, None, None, [], {})[0] if r["level"] == "query"]
        self.assertEqual((listed(2), listed(1)), ([], ["x"]))               # 10 expected; with 21 queries the bar is 2.82 square roots, which is 8.9

    def test_a_small_gap_is_not_listed_however_sure(self):
        others = [row(f"q{n}", 1000, 10000, 2, f"https://a.com/{n}") for n in range(20)]
        listed = lambda clicks: [r["key"] for r in I.derive_ctr_gap(others + [row("x", clicks, 100000, 2)], CFG, None, None, [], {})[0] if r["level"] == "query"]
        self.assertEqual((listed(8000), listed(7000)), ([], ["x"]))

    def test_a_missing_day_is_filled_from_the_weeks_before(self):
        start = day("2026-01-05")
        values = {start + dt.timedelta(days=n): n for n in range(60) if n not in (3, 20, *range(30, 50))}
        full, filled = I.fill(values)
        at = lambda n: full.get(start + dt.timedelta(days=n))
        self.assertEqual((at(20), at(30), at(37), at(3), at(44)), (13, 23, 23, None, None))        # nothing a week before day 3, and day 44 is too far from any
        self.assertEqual(len(filled), 15)

    def test_many_identical_pages_are_not_listed_by_chance(self):
        dice = random.Random(3)
        raw = [row(f"q{n}", sum(dice.random() < .1 for _ in range(200)), 200, 4, f"https://a.com/{n}") for n in range(1500)]
        self.assertLessEqual(len([r for r in I.derive_ctr_gap(raw, CFG, None, None, [], {}, top=9999)[0] if r["level"] != "move up"]), 1)

    def test_moving_up_is_only_for_queries_that_get_their_clicks_now(self):
        others = [row(f"top{n}", 20, 100, 2, f"https://a.com/{n}") for n in range(5)] + [row(f"low{n}", 50, 1000, 6, f"https://a.com/l{n}") for n in range(5)]
        rows = I.derive_ctr_gap(others + [row("no clicks", 0, 1000, 6)], CFG, None, None, [], {})[0]
        self.assertEqual({r["key"] for r in rows if r["level"] == "move up"}, {f"low{n}" for n in range(5)})
        self.assertIn("no clicks", [r["key"] for r in rows if r["level"] == "query"])

    def test_the_last_four_weeks_are_the_last_four_weeks(self):
        a = (day("2025-08-11"), day("2025-08-11") + dt.timedelta(days=16 * 28 - 1))
        raw = [{"url": page, "period": f"b{n:03d}", "clicks": clicks, "impressions": 10 * clicks, "position_sum": 0.0, "placed": 10 * clicks}
               for page, late in (("https://a.com/x", [40, 30, 2]), ("https://a.com/steady", [400] * 3)) for n, clicks in enumerate([400] * 13 + late)]
        rows = I.derive_fading(raw, CFG, a, a, [], {"searchdata_url_impression": {f"b{n:03d}": 28 for n in range(16)}})[0]
        self.assertEqual([(r["page"], r["shown_last_4_weeks_pct"]) for r in rows], [("https://a.com/x", .5)])

    def test_twelve_weeks_are_three_blocks_in_a_row(self):
        """BUG-1369: with a block missing, the best or the latest 12 weeks were three blocks that aren't next to each other."""
        a = (day("2025-09-08"), day("2026-11-29"))

        def run(clicks, **had):
            days = {f"b{n:03d}": had.get(f"b{n}", 28) for n in range(len(clicks))}
            raw = [{"url": "https://a.com/x", "period": f"b{n:03d}", "clicks": round(count * days[f"b{n:03d}"] / 28), "impressions": 9000, "position_sum": 0, "placed": 0} for n, count in enumerate(clicks)]
            return I.derive_fading(raw, CFG, a, a, [], {"searchdata_url_impression": days})
        fell = [300] * 10 + [100] * 6
        row, notes = run(fell)[0][0], " ".join(run(fell)[1])
        self.assertEqual((row["change_pct"], row["days_peak"], row["days_now"]), (-66.7, 84, 84)); self.assertNotIn("four-week blocks", notes); self.assertNotIn("days_peak", notes)
        for block, when in (("b13", "2026-09-07 to 2026-10-04"), ("b14", "2026-10-05 to 2026-11-01"), ("b15", "2026-11-02 to 2026-11-29")):
            for had in (0, 1, 13):
                with self.assertRaisesRegex(ValueError, f"no page gets a verdict, because the latest 12 weeks aren't complete: {when} has data on {had} of its 28 days"):
                    run(fell, **{block: had})
        self.assertEqual(run(fell, b14=14)[0][0]["days_now"], 70); self.assertIn("the days with data, out of 84", " ".join(run(fell, b14=14)[1]))
        # Three good blocks with a gap between them aren't a best 12 weeks: 900 clicks in 20 weeks, and never more than 400 in 12.
        apart = [300, 50, 300, 50, 300] + [40] * 11
        self.assertEqual((run(apart)[0][0]["peak"], run(apart)[0][0]["clicks_per_day_peak"]), ("2025-09-08..2025-11-30", 7.74))
        gaps, notes = run(apart, b1=0, b3=0)
        self.assertEqual(gaps, []); self.assertIn("CHECK: 2 of the 16 four-week blocks have data on less than half of their days", " ".join(notes)); self.assertIn("2025-10-06 to 2025-11-02 and", " ".join(notes))
        # The fall can have been in the weeks without data.
        self.assertEqual([run(fell, **had)[0][0]["biggest_drop"] for had in ({}, {"b10": 0}, {"b9": 0, "b10": 0})], ["2026-06-15", "2026-06-15", "2026-05-18"])
        with self.assertRaisesRegex(ValueError, "no 12 weeks in a row before the latest ones to compare with"):
            run(fell, b2=0, **{f"b{n}": 3 for n in range(5, 13)})
        with self.assertRaisesRegex(ValueError, "no 12 weeks in a row before the latest ones to compare with: 2025-10-06 to 2025-11-02"):
            run(fell, **{f"b{n}": 0 for n in range(1, 11)})                                           # the only three in a row end in the latest 12 weeks
        self.assertNotIn("four-week blocks", " ".join(run(fell, b0=0, b1=0)[1]))                       # the data starts later, and that isn't a gap

    def test_a_page_that_came_back_is_not_fading(self):
        a, clicks = (day("2025-09-08"), day("2026-11-29")), [300] * 10 + [60, 60, 60, 90, 90, 280]          # the last 12 weeks are half of the best, but it is back
        raw = [{"url": "https://a.com/x", "period": f"b{n:03d}", "clicks": count, "impressions": 9000, "position_sum": 0, "placed": 0} for n, count in enumerate(clicks)]
        run = lambda rows: I.derive_fading(rows, CFG, a, a, [], {"searchdata_url_impression": {f"b{n:03d}": 28 for n in range(16)}})[0]
        self.assertEqual(len(run(raw)), 1)                                                                    # 280 is still under every one of its best months
        self.assertEqual(run(raw[:-1] + [dict(raw[-1], clicks=310)]), [])

    def test_a_week_with_no_clear_leader_is_not_a_switch(self):
        raw = [{"query": "q", "url": f"https://a.com/{page}", "week_start": f"2026-06-{1 + 7 * (week % 4):02d}" if week < 4 else f"2026-07-{6 + 7 * (week - 4):02d}", "clicks": 1,
                "impressions": 52 if (week % 2 == 0) == (page == "x") else 48, "position_sum": 0} for week in range(8) for page in "xy"]
        self.assertEqual(I.derive_switching(raw, CFG, None, None, [], {})[0], [])

    def test_two_moves_in_a_row_are_not_a_swap(self):
        kind = lambda pages, finished=True: [r["kind"] for r in I.derive_switching([{"query": "q", "url": f"https://a.com/{page}", "week_start": str(day("2026-06-01") + dt.timedelta(days=7 * n)), "clicks": 1, "impressions": 50,
                                                                       "position_sum": 0} for n, page in enumerate(pages)], CFG, (day("2026-06-01"), day("2026-06-01") + dt.timedelta(days=7 * len(pages) - (1 if finished else 4))), None, [], {})[0]]
        self.assertEqual([kind("aabbcc"), kind("aabbaa"), kind("aaabbb"), kind("aaaaaa")], [["replaced"], ["swapping"], ["replaced"], []])
        # a change in a last week that isn't finished doesn't count yet, whichever page it is
        self.assertEqual([kind(pages, False) for pages in ("aaaab", "aaabbc", "aaabba", "aaabbaa")], [[], ["replaced"], ["replaced"], ["swapping"]])
        self.assertEqual([kind("aaaab"), kind("aaaaabbbba")], [["replaced"], ["swapping"]])

    def test_every_page_with_a_problem_is_listed(self):
        page = dict(verdict="NEUTRAL", coverage_state="Excluded by 'noindex' tag", clicks=0, impressions=0, checked_at="2026-11-29", **dict.fromkeys(
            ("last_crawl", "page_fetch_state", "robots_txt_state", "user_canonical", "google_canonical", "in_sitemap")))
        rows, _notes = I.derive_index([dict(page, url=f"https://a.com/{n}") for n in range(250)], {}, None, None, [], {})
        self.assertEqual(sum(row["level"] == "page" for row in rows), 250)

    def test_an_indexed_page_can_still_have_a_problem(self):
        page = dict(url="https://a.com/x", verdict="PASS", user_canonical="https://a.com/x", google_canonical="https://a.com/x/")
        self.assertEqual([I.problem(page), I.problem(dict(page, google_canonical="https://a.com/y")), I.problem(dict(page, verdict="NEUTRAL", user_canonical="https://a.com/y"))],
                         ["", "Google chose another page", "its canonical is another page"])

    def test_links_to_a_part_of_a_page_are_one_page(self):
        raw = [{"query": "q", "url": "https://a.com/x" + ("#part" if week % 2 else ""), "week_start": f"2026-0{1 + week // 4}-{1 + 7 * (week % 4):02d}", "clicks": 1, "impressions": 50, "position_sum": 0} for week in range(12)]
        self.assertEqual(I.derive_switching(raw, CFG, None, None, [], {})[0], [])

    def test_steady_pages_are_rarely_called_fading(self):
        """400 pages with no change and small, noisy counts. Picking each page's best 12 weeks must not make them look like they fell."""
        rng, raw, a = random.Random(3), [], (day("2025-09-08"), day("2026-11-29"))
        for page in range(400):
            level = rng.choice((12, 30, 100, 400))
            raw += [{"url": f"https://a.com/{page}", "period": f"b{n:03d}", "clicks": max(0, round(rng.gauss(level, level ** .5 * 1.3))), "impressions": level * 30, "position_sum": level * 60, "placed": level * 30} for n in range(16)]
        rows, _notes = I.derive_fading(raw, CFG, a, a, [], {"searchdata_url_impression": {f"b{n:03d}": 28 for n in range(16)}}, top=400)
        self.assertLessEqual(len(rows), 4)

    def test_a_forecast_only_uses_the_days_before_it(self):
        start = day("2025-01-06")
        values = {start + dt.timedelta(days=n): 100 for n in range(500)}
        last = start + dt.timedelta(days=430)
        changed = {when: value if when <= last else 9999 for when, value in values.items()}
        self.assertEqual(I.guesses(values, last, 28), I.guesses(changed, last, 28))
        self.assertEqual(set(I.guesses(values, last, 28)), {"recent weeks", "last year", "both"})

    def test_a_yearly_season_is_found(self):
        """Clicks with a strong yearly wave and nothing else: last year is the best method and lands on the truth."""
        value = lambda when: 1000 + 600 * math.sin(when.toordinal() / 364 * 2 * math.pi)
        first, last = day("2025-01-06"), day("2026-11-01")
        raw = [{"day": str(first + dt.timedelta(days=n)), "source": "x", "clicks": value(first + dt.timedelta(days=n))} for n in range((last - first).days + 1)]
        rows, notes = I.derive_forecast(raw, {}, None, None, [], {})
        truth = sum(value(last + dt.timedelta(days=n)) for n in range(1, 29))
        self.assertIn("method: last year", notes[0])
        self.assertAlmostEqual(rows[-1]["clicks"] / truth, 1, delta=.01)

    def test_a_short_history_gets_no_forecast(self):
        raw = [{"day": str(day("2026-09-01") + dt.timedelta(days=n)), "source": "x", "clicks": 5} for n in range(80)]
        with self.assertRaisesRegex(ValueError, "not enough history"):
            I.derive_forecast(raw, {}, None, None, [], {})

    def test_topics_leave_generic_words_out(self):
        weights = {f"tent {word}": 100 for word in ("poles", "pegs", "carpet", "fan")} | {f"red boot {word}": 50 for word in ("laces", "polish", "size")} | {"boots": 10}
        chosen = [written for _phrase, written in I.find_topics(weights)]
        self.assertNotIn("tent", chosen)                   # in more than a quarter of everything
        self.assertEqual(chosen[0], "red boot")

    def test_plurals(self):
        self.assertEqual([I.fold(word) for word in ("boots", "batteries", "press", "gas", "tent")], ["boot", "battery", "press", "gas", "tent"])

    def test_query_types_by_word(self):
        order, patterns = I.QUERY_TYPES["order"], I.QUERY_TYPES["patterns"]
        kind = lambda query: next((name for name in order if re.search("(?i)" + patterns[name], query)), "other")
        self.assertEqual([kind(q) for q in ("yes please", "cheap tents near me", "cheap tents", "msr vs vango", "how to wash a tent", "40l rucksack", "tent for border collies")],
                         ["follow_up", "local", "buying", "comparison", "question", "other", "other"])

    def test_insights_can_be_imported_first(self):
        subprocess.run([sys.executable, "-c", "import toolkit.insights; from toolkit.reports import REPORTS; assert 'forecast' in REPORTS"], cwd=ROOT, check=True)
        self.assertTrue(set(I.CURRENT_ONLY) <= set(reports.REPORTS))


if __name__ == "__main__":
    unittest.main()
