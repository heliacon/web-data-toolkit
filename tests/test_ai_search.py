"""AI search: the pull script on a fake client, and the reports on small data with answers worked out by hand."""
import copy
import datetime as dt
import pathlib
import re
import sqlite3
from contextlib import closing
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_pull_scripts import fake_google_modules, load  # noqa: E402
from toolkit import demo, fetch as F  # noqa: E402
from toolkit.charts import chart_for  # noqa: E402
from toolkit.reports import AI_ERRORS, CONVERSATIONAL, derive_conversational_queries  # noqa: E402

SITE = "sc-domain:example.com"
A, B = "https://example.com/a", "https://example.com/b"


class FakeClient:
    """40 overall and 10 AI impressions a day on page A, and 60 overall with no AI row on page B. It keeps each request."""
    def __init__(self, ai_aggregation=None, fail_on=None):
        self.requests, self.ai_aggregation, self.fail_on = [], ai_aggregation, fail_on

    def searchanalytics(self):
        return self

    def query(self, siteUrl, body):
        self.requests.append(body)
        return types.SimpleNamespace(execute=lambda: self.answer(body))

    def answer(self, body):
        if self.fail_on and body["startDate"] <= self.fail_on <= body["endDate"]:
            raise RuntimeError("quota")
        first, last = dt.date.fromisoformat(body["startDate"]), dt.date.fromisoformat(body["endDate"])
        if body["type"] == "discover" and "device" in body["dimensions"]:
            raise RuntimeError("Requests for Discover cannot be grouped by device")          # what Google answers (BUG-1249)
        ai, dimension = body["scope"] == "generativeAi", (body["dimensions"] + [None])[1]
        values = {None: [((), 3, 10) if ai else ((), 20, 100)],
                  "page": [((A,), 3, 10)] if ai else [((A,), 12, 40), ((B,), 8, 60)],
                  "country": [(("gbr",), 3, 10) if ai else (("gbr",), 20, 100)],
                  "device": [(("MOBILE",), 3, 10) if ai else (("MOBILE",), 20, 100)]}[dimension]
        rows = [{"keys": [(first + dt.timedelta(days=n)).isoformat(), *keys], "clicks": clicks, "impressions": shown}
                for n in range((last - first).days + 1) for keys, clicks, shown in values]
        kind = "byPage" if dimension == "page" else "byProperty"
        page = rows[body["startRow"]:body["startRow"] + body["rowLimit"]]
        return {"rows": page, "responseAggregationType": (self.ai_aggregation or kind) if ai else kind}


class AiPull(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = str(pathlib.Path(self.tmp.name) / "gsc.db")

    def tearDown(self):
        self.tmp.cleanup()

    def pull(self, client, start="2026-05-01", end="2026-06-01"):
        ai = load("basic_ai_pull", fake_google_modules({}, []))
        ai.settings.SITE_URL, ai.settings.DB_FILE, ai.settings.connect_google = SITE, self.db_file, lambda: client
        ai.START_DATE, ai.END_DATE = start, end
        with mock.patch("builtins.print"):
            ai.main()
        return client

    def rows(self, sql):
        with closing(sqlite3.connect(self.db_file)) as db, db:
            return db.execute(sql).fetchall()

    def test_one_row_holds_both_scopes_and_no_ai_row_means_zero(self):
        self.pull(FakeClient())
        self.assertEqual(self.rows("SELECT MIN(data_date), MAX(data_date), COUNT(*) FROM ai_search_daily WHERE dimension='total'"),
                         [("2026-05-18", "2026-06-01", 15)])                 # never before Google's first day
        self.assertEqual(self.rows("SELECT dimension, value, ai_clicks, ai_impressions, all_clicks, all_impressions FROM ai_search_daily "
                                   "WHERE data_date='2026-05-20' ORDER BY dimension, value"),
                         [("country", "gbr", 3, 10, 20, 100), ("device", "MOBILE", 3, 10, 20, 100), ("page", A, 3, 10, 12, 40),
                          ("page", B, 0, 0, 8, 60), ("total", "", 3, 10, 20, 100)])

    def test_requests_use_the_scope_and_never_ask_for_queries(self):
        requests = self.pull(FakeClient()).requests
        self.assertEqual({r["scope"] for r in requests}, {"generativeAi", "overall"})
        self.assertFalse([r for r in requests if "query" in r["dimensions"]])
        self.assertTrue(all(r["startDate"] == r["endDate"] for r in requests if "page" in r["dimensions"]))

    def test_a_second_run_gets_only_the_latest_days_again(self):
        self.pull(FakeClient())
        requests = self.pull(FakeClient(), end="2026-06-02").requests
        self.assertEqual(min(r["startDate"] for r in requests), "2026-05-26")     # 1 June and the 6 days before it, then 2 June
        self.assertEqual(self.rows("SELECT COUNT(*), SUM(ai_impressions) FROM ai_search_daily WHERE dimension='total'"), [(16, 160)])

    def test_scopes_added_up_in_different_ways_are_refused(self):
        with self.assertRaisesRegex(SystemExit, "not correct"):
            self.pull(FakeClient(ai_aggregation="byPage"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM ai_search_daily"), [(0,)])

    def test_a_failed_request_keeps_the_stored_days(self):
        self.pull(FakeClient())
        with self.assertRaises(RuntimeError):
            self.pull(FakeClient(fail_on="2026-05-30"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM ai_search_daily WHERE dimension='total'"), [(15,)])

    def test_a_missing_overall_figure_is_not_stored_as_zero(self):
        class NoOverall(FakeClient):
            def answer(self, body):
                out = super().answer(body)
                return out if body["scope"] == "generativeAi" or "page" not in body["dimensions"] else {"rows": []}
        self.pull(NoOverall(), end="2026-05-18")
        self.assertEqual(self.rows("SELECT ai_impressions, all_impressions FROM ai_search_daily WHERE dimension='page'"), [(10, None)])

    def test_another_property_and_search_type_keep_their_own_days(self):
        self.pull(FakeClient(), end="2026-06-10")
        with closing(sqlite3.connect(self.db_file)) as db, db:          # the same days again as another property and as Discover
            for column, value in (("site_url", "sc-domain:example.org"), ("search_type", "DISCOVER")):
                for table in ("ai_search_daily", "import_log"):
                    db.execute(f"CREATE TEMP TABLE copy AS SELECT * FROM {table} WHERE site_url='{SITE}' AND search_type='WEB'")
                    db.execute(f"UPDATE copy SET {column}=?", (value,))
                    db.execute(f"INSERT INTO {table} SELECT * FROM copy")
                    db.execute("DROP TABLE copy")
            db.execute(f"DELETE FROM import_log WHERE site_url='{SITE}' AND search_type='WEB'")
        requests = self.pull(FakeClient(), end="2026-06-10").requests
        # 24 days, more than the 7 that are always fetched again. The others' log entries do not count.
        self.assertEqual(len({r["startDate"] for r in requests if "page" in r["dimensions"]}), 24)
        self.assertEqual(self.rows("SELECT site_url, search_type, COUNT(*) FROM ai_search_daily WHERE dimension='total' GROUP BY 1, 2 ORDER BY 1, 2"),
                         [(SITE, "DISCOVER", 24), (SITE, "WEB", 24), ("sc-domain:example.org", "WEB", 24)])

    def test_discover_is_not_asked_for_devices(self):
        ai = load("basic_ai_pull", fake_google_modules({}, []))
        ai.settings.SITE_URL, ai.settings.DB_FILE, ai.settings.connect_google = SITE, self.db_file, FakeClient
        ai.START_DATE, ai.END_DATE, ai.SEARCH_TYPES = "2026-05-18", "2026-05-20", ("web", "discover")
        with mock.patch("builtins.print"):
            ai.main()
        self.assertEqual(self.rows("SELECT search_type, dimension, COUNT(DISTINCT data_date) FROM ai_search_daily GROUP BY 1, 2 ORDER BY 1, 2"),
                         [("DISCOVER", "country", 3), ("DISCOVER", "page", 3), ("DISCOVER", "total", 3), ("WEB", "country", 3), ("WEB", "device", 3), ("WEB", "page", 3), ("WEB", "total", 3)])

    def test_days_are_grouped_with_no_gaps(self):
        ai = load("basic_ai_pull", fake_google_modules({}, []))
        day = lambda n: dt.date(2026, 6, n)
        self.assertEqual([[d.day for d in group] for group in ai.chunks([day(n) for n in (1, 2, 5, *range(7, 19))])],
                         [[1, 2], [5], list(range(7, 17)), [17, 18]])

    def test_no_ai_rows_at_all_gives_a_warning(self):
        class OptedOut(FakeClient):
            def answer(self, body):
                return {"rows": []} if body["scope"] == "generativeAi" else super().answer(body)
        for client, warned in ((OptedOut(), True), (FakeClient(), False)):
            ai = load("basic_ai_pull", fake_google_modules({}, []))
            ai.settings.SITE_URL, ai.settings.DB_FILE, ai.settings.connect_google = SITE, self.db_file, lambda: client
            ai.START_DATE, ai.END_DATE = "2026-05-18", "2026-05-20"
            with mock.patch("builtins.print") as printed:
                ai.main()
            self.assertEqual("no AI impressions at all" in str(printed.call_args_list), warned)

    def test_the_check_shows_each_property_by_itself(self):
        self.pull(FakeClient(), end="2026-05-20")
        with closing(sqlite3.connect(self.db_file)) as db, db:
            db.execute("INSERT INTO ai_search_daily VALUES ('2026-05-18','sc-domain:example.org','WEB','total','',0,0,1,7)")
            db.row_factory = sqlite3.Row
            with mock.patch("builtins.print") as printed:
                load("basic_check", {}).ai_summary(db)
        text = str(printed.call_args_list)
        self.assertIn("AI impressions 30 of 300", text)
        self.assertIn("AI impressions 0 of 7", text)
        self.assertEqual(text.count("not a 0% share"), 1)

    def test_more_than_one_page_of_rows_is_read(self):
        class Many(FakeClient):
            def answer(self, body):
                rows = [{"keys": ["2026-05-18", f"https://example.com/{n}"], "clicks": 0, "impressions": 1} for n in range(25001)]
                if "page" not in body["dimensions"]:
                    return super().answer(body)
                return {"rows": rows[body["startRow"]:body["startRow"] + 25000], "responseAggregationType": "byPage"}
        self.pull(Many(), end="2026-05-18")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM ai_search_daily WHERE dimension='page'"), [(25001,)])


class AiReports(unittest.TestCase):
    """Ten full weeks from Monday 1 June 2026. Each day has 100 impressions and 10 clicks. AI has 10 impressions and 1
    click a day for 5 weeks, then 20 and 2. Page A has all the AI impressions."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = pathlib.Path(cls.tmp.name) / "ai.db"
        db = sqlite3.connect(path)
        db.executescript(demo.schema() + demo.schema("basic_ai_pull.py"))
        for n in range(70):
            day, ai = (dt.date(2026, 6, 1) + dt.timedelta(days=n)).isoformat(), 10 if n < 35 else 20
            for dimension, value, seen, clicks, shown in (("total", "", ai, 10, 100), ("page", A, ai, 6, 40), ("page", B, 0, 4, 60),
                                                          ("page", A + "/small", 1, 0, 1), ("country", "gbr", ai, 10, 100), ("device", "MOBILE", ai, 10, 100)):
                db.execute("INSERT INTO ai_search_daily VALUES (?,?,?,?,?,?,?,?,?)", (day, SITE, "WEB", dimension, value, seen // 10, seen, clicks, shown))
            for query, hidden, shown, clicks in (("how do i wash a jacket", 0, 20, 4), ("where to camp", 0, 10, 1), ("down jacket", 0, 50, 5), ("", 1, 20, 0)):
                db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day, SITE, query, hidden, "gbr", "WEB", "MOBILE", shown, clicks, 0))
        db.commit(); db.close()
        cls.cfg = demo.demo_config(path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_report(self, name, start="2026-06-01", end="2026-08-09", cfg=None, excluded=(), engine="sqlite"):
        return F.run_report(name, cfg or self.cfg, engine, start, end, "previous", "WEB", list(excluded))

    def test_ai_share_by_week_and_the_change_over_the_range(self):
        result = self.run_report("ai_share")
        self.assertEqual(len(result["rows"]), 10)
        first, last = result["rows"][0], result["rows"][-1]
        self.assertEqual([first[k] for k in ("week_start", "days", "ai_impressions", "impressions", "ai_impression_share_pct", "ai_click_share_pct", "ai_ctr", "ctr")],
                         ["2026-06-01", 7, 70, 700, 10.0, 10.0, .1, .1])
        self.assertEqual(last["ai_impression_share_pct"], 20.0)
        self.assertIn("AI share of impressions: 10.0% in the first 4 full weeks (from 2026-06-01), 20.0% in the last 4 (from 2026-07-13), "
                      "a change of +10.00 percentage points; 20.0% in the week of 2026-08-03", result["notes"])

    def test_ai_share_reads_the_local_copy_when_the_engine_is_bigquery(self):
        with mock.patch.object(F, "run_bigquery", side_effect=AssertionError("BigQuery has no AI table")):
            self.assertEqual(len(self.run_report("ai_share", engine="bigquery")["rows"]), 10)

    def test_movers_give_points_and_leave_out_small_pages(self):
        result = self.run_report("ai_share_movers", "2026-07-06", "2026-08-09")
        rows = {(r["level"], r["key"]): r for r in result["rows"]}
        self.assertEqual(rows["page", A]["ai_impression_share_change_points"], 25.0)      # 10 of 40, then 20 of 40
        self.assertEqual(rows["country", "gbr"]["ai_impression_share_change_points"], 10.0)
        self.assertNotIn(("page", B), rows)                                                # no change
        self.assertIn("page: 2 compared, 1 of them with no change; 1 left out because a period has fewer than 100 impressions", result["notes"])

    def test_movers_refuse_a_period_before_the_data(self):
        with self.assertRaisesRegex(SystemExit, "starts on 2026-05-18"):
            self.run_report("ai_share_movers", "2026-06-01", "2026-06-28")

    def test_logging_error_days_are_flagged_and_can_be_left_out(self):
        with closing(sqlite3.connect(self.cfg["sqlite_db"])) as db, db:
            for n in range(7):
                db.execute("INSERT INTO ai_search_daily VALUES (?,?,?,?,?,?,?,?,?)", (f"2026-11-{9 + n:02d}", SITE, "WEB", "total", "", 1, 5, 10, 100))
        try:
            result = self.run_report("ai_share", "2026-11-09", "2026-11-15")
            self.assertEqual(result["rows"][0]["data_error_days"], 3)
            self.assertIn("AI impressions are too low on 2026-11-09, 2026-11-10, 2026-11-11", "\n".join(result["notes"]))
            result = self.run_report("ai_share", "2026-11-09", "2026-11-15", excluded=["2026-11-09", "2026-11-10", "2026-11-11"])
            self.assertEqual((result["rows"][0]["days"], result["rows"][0]["data_error_days"]), (4, 0))
            self.assertNotIn("too low", "\n".join(result["notes"]))
        finally:
            with closing(sqlite3.connect(self.cfg["sqlite_db"])) as db, db:
                db.execute("DELETE FROM ai_search_daily WHERE data_date >= '2026-11-01'")

    def test_the_change_over_the_range_leaves_out_weeks_with_a_logging_error(self):
        from toolkit.reports import ends_note
        week = lambda n, ai, errors=0: {"week_start": f"week {n}", "days": 7, "ai": ai, "all": 100, "data_error_days": errors}
        rows = [week(n, 10) for n in range(4)] + [week(n, 20) for n in range(4, 8)] + [week(8, 0, 3)]
        self.assertEqual(ends_note(rows, [("share", "ai", "all")]),
                         ["share: 10.0% in the first 4 full weeks (from week 0), 20.0% in the last 4 (from week 4), a change of +10.00 percentage points; 20.0% in the week of week 7; "
                          "weeks with a Google logging error left out: 1"])

    def test_the_error_days_are_the_ones_in_the_anomalies_guide(self):
        guide = (ROOT / "skills/search-console-data/reference/anomalies.md").read_text()
        self.assertIn("| 9 - 11 Nov 2026 | Generative AI in Search |", guide)
        self.assertIn(("WEB", "2026-11-09", "2026-11-11"), AI_ERRORS)

    def test_no_table_says_which_script_to_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "old.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript(demo.schema())
            with self.assertRaisesRegex(SystemExit, "basic_ai_pull.py"):
                self.run_report("ai_share", cfg=dict(self.cfg, sqlite_db=str(path)))

    def test_conversational_share_uses_named_queries_only(self):
        result = self.run_report("conversational_share")
        row = result["rows"][0]
        # 30 of the 80 named impressions and 5 of the 10 named clicks a day; 20 of 100 impressions have no name
        self.assertEqual([row[k] for k in ("named_impressions", "any_impression_share_pct", "any_click_share_pct", "question_impression_share_pct",
                                           "first_person_impression_share_pct", "long_impression_share_pct", "not_named_impression_share_pct")],
                         [560, 37.5, 50.0, 37.5, 25.0, 0.0, 20.0])
        self.assertIn("20.0% of impressions have no query name and are left out", result["notes"])

    def test_your_own_signals_replace_the_default(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["query_classes"]["conversational"] = {"_note": "x", "camping": "CAMP"}
        row = self.run_report("conversational_share", cfg=cfg)["rows"][0]
        self.assertEqual((row["camping_impression_share_pct"], row["any_impression_share_pct"]), (12.5, 12.5))
        self.assertNotIn("question_impression_share_pct", row)
        for bad in ({"camp ing": "x"}, {"camping": "("}, {"any": "x"}, {"all": "x"}, {"named": "x"}, {"not_named": "x"},
                    {"camping": ""}, {"camping": None}, {"camping": ["x"]}, "camping"):
            cfg["query_classes"]["conversational"] = bad
            with self.assertRaisesRegex(SystemExit, "query_classes.conversational"):
                self.run_report("conversational_share", cfg=cfg)

    def test_the_matching_queries_are_listed_with_their_signals(self):
        rows = self.run_report("conversational_queries")["rows"]
        self.assertEqual({row["brand"] for row in rows}, {""})
        # BUG-1324: a brand that is also a word of the follow_up pattern is marked and stays in the list
        made, notes = derive_conversational_queries([{"query": query, "impressions": 9, "clicks": 1, "matches_follow_up": 1, "matches_question": 0, "matches_first_person": 0, "matches_long": 0} for query in ("next", "yes please")],
                                                      {"query_classes": {"brand_regex": "next"}}, None, None, [], {})
        self.assertEqual([(row["query"], row["brand"]) for row in made], [("next", "yes"), ("yes please", "")])
        self.assertIn("1 of these match your brand too, such as 'next'", notes[0])
        self.assertEqual([(r["query"], r["impressions"], r["signals"]) for r in rows],
                         [("how do i wash a jacket", 1400, "question; first_person"), ("where to camp", 700, "question")])

    def database(self, folder, ai=(), urls=(), url_table=True):
        """A database with these page rows: ai is (day, url, ai impressions, impressions), urls is (day, url, query, impressions)."""
        path = pathlib.Path(folder) / "small.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript((demo.schema() if url_table else "") + demo.schema("basic_ai_pull.py"))
            db.executemany(f"INSERT INTO ai_search_daily VALUES (?,'{SITE}','WEB','page',?,0,?,0,?)", ai)
            if url_table:
                db.executemany(f"INSERT INTO searchdata_url_impression VALUES (?,'{SITE}',?,?,0,0,'gbr','WEB','MOBILE',?,0,0)", urls)
        return dict(self.cfg, sqlite_db=str(path))

    def test_the_signal_check_by_hand(self):
        """Page A is all AI on day 1 and has none on day 2. Page B is part AI, so it says nothing. Page C has none."""
        c = "https://example.com/c"
        with tempfile.TemporaryDirectory() as folder:
            cfg = self.database(folder, ai=[("2026-06-01", A, 9, 9), ("2026-06-02", A, 0, 9), ("2026-06-01", B, 5, 9), ("2026-06-01", c, 0, 9), ("2026-06-02", c, 0, 0)],
                                urls=[("2026-06-01", A, "yes please", 5), ("2026-06-01", A, "tent", 4), ("2026-06-02", A, "tent", 6), ("2026-06-02", A, "how to camp", 3),
                                      ("2026-06-01", B, "show me pictures", 5), ("2026-06-01", c, "how to camp", 9), ("2026-06-03", c, "yes", 1)])
            result = self.run_report("ai_signal_check", "2026-06-01", "2026-06-03", cfg=cfg)
            rows = {r["signal"]: r for r in result["rows"]}
            self.assertEqual([rows["(every query)"][k] for k in ("query_days", "were_ai_pct")], [5, 40.0])
            columns = ("query_days", "were_ai_pct", "share_of_ai_found_pct", "same_pages_ai_pct", "same_pages_other_queries_ai_pct")
            self.assertEqual([rows["follow_up"][k] for k in columns], [1, 100.0, 50.0, 100.0, 33.33])
            self.assertEqual([rows["question"][k] for k in columns], [2, 0.0, 0.0, 0.0, 66.67])      # page C has no other query to compare with
            notes = "\n".join(result["notes"])
            self.assertIn("too few query-days to judge (under 30): follow_up", notes)
            self.assertIn("only the 2 days that both tables have are used, of 3: ai_search_daily has 2 and searchdata_url_impression has 3", notes)
            with self.assertRaisesRegex(SystemExit, "nothing to check: 2 query-days can be labelled and 0 of them are AI"):
                self.run_report("ai_signal_check", "2026-06-02", "2026-06-02", cfg=cfg)
            with self.assertRaisesRegex(SystemExit, "has pages in both tables"):
                self.run_report("ai_signal_check", "2026-06-03", "2026-06-03", cfg=cfg)

    def test_the_signal_check_without_the_normal_pull_names_the_script(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(SystemExit, "basic_gsc_pull.py"):
                self.run_report("ai_signal_check", cfg=self.database(folder, url_table=False))

    def test_notes_on_missing_days(self):
        self.assertNotIn("period", "\n".join(self.run_report("conversational_share")["notes"]))         # every day is there
        self.assertIn("current period 2026-06-01..2026-08-11 has data on 70 of 72 days", "\n".join(self.run_report("conversational_share", end="2026-08-11")["notes"]))
        self.assertIn("has data on 70 of 72 days", "\n".join(self.run_report("ai_share", end="2026-08-11")["notes"]))

    def test_a_part_week_does_not_count_as_a_full_one(self):
        self.assertIn("fewer than 8 full weeks", "\n".join(self.run_report("ai_share", "2026-06-02", "2026-07-26")["notes"]))

    def test_no_ai_impressions_is_not_reported_as_a_zero_share(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = self.database(folder)
            with closing(sqlite3.connect(cfg["sqlite_db"])) as db, db:
                db.executemany(f"INSERT INTO ai_search_daily VALUES (?,'{SITE}','WEB','total','',0,0,5,100)", [("2026-06-01",), ("2026-06-02",)])
            self.assertIn("do not report this as a 0% share", "\n".join(self.run_report("ai_share", "2026-06-01", "2026-06-02", cfg=cfg)["notes"]))
        self.assertNotIn("0% share:", "\n".join(self.run_report("ai_share")["notes"]))

    def test_rows_with_no_overall_figure_are_left_out_of_the_share(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = self.database(folder)
            with closing(sqlite3.connect(cfg["sqlite_db"])) as db, db:
                db.executemany(f"INSERT INTO ai_search_daily VALUES (?,'{SITE}','WEB','total','',1,10,?,?)", [("2026-06-01", 5, 100), ("2026-06-02", None, None)])
            row = self.run_report("ai_share", "2026-06-01", "2026-06-02", cfg=cfg)["rows"][0]
            self.assertEqual((row["days"], row["ai_impressions"], row["ai_impression_share_pct"]), (1, 10, 10.0))

    def test_movers_list_the_falls_too(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = self.database(folder, ai=[("2026-06-01", A, 100, 200), ("2026-06-02", A, 50, 200)])
            with closing(sqlite3.connect(cfg["sqlite_db"])) as db, db:         # the days are counted on the total rows
                db.executemany(f"INSERT INTO ai_search_daily VALUES (?,'{SITE}','WEB','total','',0,1,0,200)", [("2026-06-01",), ("2026-06-02",)])
            rows = self.run_report("ai_share_movers", "2026-06-02", "2026-06-02", cfg=cfg)["rows"]
            self.assertEqual([(r["key"], r["ai_impression_share_change_points"]) for r in rows], [(A, -25.0)])

    def test_the_list_leaves_out_queries_google_does_not_name(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["query_classes"]["conversational"] = {"everything": "^"}
        self.assertEqual([r["query"] for r in self.run_report("conversational_queries", cfg=cfg)["rows"]],
                         ["down jacket", "how do i wash a jacket", "where to camp"])

    def test_the_chart_draws_the_largest_signals_and_names_the_rest(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["query_classes"]["conversational"] = {"aa": "zz", "bb": "yy", "cc": "xx", "camping": "camp"}
        drawn, _ = chart_for("conversational_share", self.run_report("conversational_share", cfg=cfg)["rows"])
        self.assertIn("camping 12.5%", drawn)
        self.assertIn("not drawn, smaller: cc", drawn)

    def test_a_week_with_a_logging_error_is_shaded(self):
        rows = [{"week_start": f"2026-11-{day:02d}", "days": 7, "ai_impression_share_pct": 5, "ai_click_share_pct": 2, "data_error_days": errors}
                for day, errors in ((2, 0), (9, 3), (16, 0))]
        self.assertEqual(chart_for("ai_share", rows)[0].count("<rect"), 1)

    def test_charts(self):
        drawn, _ = chart_for("ai_share", [{k: "" if v is None else str(v) for k, v in r.items()} for r in self.run_report("ai_share")["rows"]])
        self.assertIn("impressions 20%", drawn)
        self.assertNotIn("logging error", drawn)
        drawn, _ = chart_for("conversational_share", self.run_report("conversational_share")["rows"])
        for label in ("any signal 37.5%", "first person 25%", "follow up 0%"):
            self.assertIn(label, drawn)
        gap = [dict(r) for r in self.run_report("ai_share")["rows"]]
        whole = chart_for("ai_share", gap)[0]
        del gap[4]
        self.assertGreater(chart_for("ai_share", gap)[0].count("M"), whole.count("M"))     # a missing week breaks the line


class ConversationalPatterns(unittest.TestCase):
    """Real wordings that a plain pattern gets wrong, from checking the patterns against a public query log."""
    def signals(self, query):
        return [name for name, pattern in CONVERSATIONAL.items() if re.search("(?i)" + pattern, query)]

    def test_what_matches(self):
        for query, expected in (("how to wash a down jacket", ["question"]), ("What's the best tent", ["question"]), ("do i need a permit", ["question", "first_person"]),
                                ("i'm cold in my tent", ["first_person"]), ("help me choose a tent", ["first_person"]),
                                ("best tent for a family of four in summer", ["long"]),
                                ("yes please", ["follow_up"]), ("Show me pictures!", ["follow_up", "first_person"]), ("more", ["follow_up"]), ("yes", ["follow_up"])):
            with self.subTest(query=query):
                self.assertEqual(self.signals(query), expected)

    def test_what_does_not(self):
        for query in ("pictures of tents", "yes album", "no money drill", "show jumping", "can-am spyder", "charles i of england", "dna polymerase i", "uscis i-134", "who", "tent", "tents near me", "seven words is not enough for this"):
            with self.subTest(query=query):
                self.assertEqual(self.signals(query), [])


if __name__ == "__main__":
    unittest.main()
