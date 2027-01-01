"""v1.2 features on the synthetic history (tests/test_playbooks.py) and small hand-built inputs, all on SQLite.
Hand-computed answers are in the comments."""
import datetime as dt
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from test_playbooks import make_history  # noqa: E402
from test_toolkit import CFG  # noqa: E402
from toolkit import events, fetch as F  # noqa: E402
from toolkit import monitor  # noqa: E402
from toolkit.playbooks import ctr_move  # noqa: E402
from toolkit.reports import derive_ctr_drivers, derive_brand_helper  # noqa: E402


class V12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db")); cls.cfg = dict(CFG, sqlite_db=str(t / "h.db"))
        cls.cfg_path = str(t / "config.json"); pathlib.Path(cls.cfg_path).write_text(json.dumps(cls.cfg)); cls.out = str(t / "runs")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def cli(self, *args, cfg=None, ok=True):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", *args, "--config", cfg or self.cfg_path, "--out", self.out],
                           cwd=ROOT, capture_output=True, text=True)
        if ok: self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return r

    def rows(self, report, start, end, **opts):
        res = F.run_report(report, self.cfg, "sqlite", start, end, "previous", "WEB", [], opts)
        return res["rows"], res["notes"]

    # ---------- ctr_drivers ----------
    def test_ctr_change_with_no_position_change_is_all_same_position(self):
        # 10-23 Nov vs 27 Oct-9 Nov: every query at position 4; site CTR 15/150 -> 9/150 = -0.04, none from position mix
        rows, notes = self.rows("ctr_drivers", "2026-11-10", "2026-11-23")
        self.assertIn("+0.0000 from position mix", notes[0]); self.assertIn("-0.0400 from click rate at the same position", notes[0])
        self.assertIn("+0.0000 from the anonymised group", notes[0])
        self.assertEqual({r["bucket"] for r in rows}, {"4-5", "anonymised"})

    def test_ctr_drop_from_falling_position_is_all_position_mix(self):
        # before: 100 impressions at position 2, CTR 0.20; now: 100 at position 8, CTR 0.05. A pure ranking fall:
        # the whole -0.15 is position mix; no bucket has data in both periods, so nothing is same-position.
        raw = [{"bucket": "2", "period": "prev", "clicks": 20, "impressions": 100},
               {"bucket": "6-10", "period": "now", "clicks": 5, "impressions": 100}]
        rows, notes = derive_ctr_drivers(raw, {}, None, None, [], {})
        self.assertIn("-0.1500 from position mix", notes[0]); self.assertIn("+0.0000 from click rate at the same position", notes[0])

    def test_ctr_split_adds_up_and_separates_anonymised(self):
        # bucket 3: 100 imp CTR .10 -> 100 imp CTR .05 (same position, -); anonymised share 0 -> 50 of 150 impressions
        raw = [{"bucket": "3", "period": "prev", "clicks": 10, "impressions": 100}, {"bucket": "3", "period": "now", "clicks": 5, "impressions": 100},
               {"bucket": "anonymised", "period": "now", "clicks": 0, "impressions": 50}]
        rows, notes = derive_ctr_drivers(raw, {}, None, None, [], {})
        by = {r["bucket"]: r for r in rows}
        total = 5 / 150 - 10 / 100
        parts = sum(r["from_position_mix"] + r["from_same_position_ctr"] for r in rows) + by["anonymised"]["from_anonymised"]
        self.assertAlmostEqual(parts, total, places=4)
        self.assertEqual((by["anonymised"]["from_position_mix"], by["anonymised"]["from_same_position_ctr"]), (0.0, 0.0))

    def test_ctr_split_leaves_out_a_bucket_with_no_impressions(self):
        raw = [{"bucket": "3", "period": period, "clicks": clicks, "impressions": 100} for period, clicks in (("prev", 10), ("now", 5))]
        empty = [{"bucket": "21+", "period": period, "clicks": 0, "impressions": 0} for period in ("prev", "now")]
        self.assertEqual(derive_ctr_drivers(raw + empty, {}, None, None, [], {}), derive_ctr_drivers(raw, {}, None, None, [], {}))

    def test_a_position_group_shown_in_one_period_only_has_no_click_rate_in_the_other(self):
        self.assertEqual(ctr_move({"bucket": "2", "ctr_prev": None, "ctr_now": 0.05, "impression_share_prev": 0.0, "impression_share_now": 1.0}),
                         "2 CTR not shown -> 0.05 (share of impressions 0.0 -> 1.0)")

    # ---------- update_drivers ----------
    def test_update_drivers_show_the_mover_did_not_move_before(self):
        rows, _ = self.rows("update_drivers", "2026-10-01", "2026-11-30")
        inside = [r for r in rows if r["window"].startswith("core update 2026-11-10") and r["window"].endswith("inside")]
        control = [r for r in rows if r["window"].startswith("core update 2026-11-10") and r["window"].endswith("control")]
        a_in = next(r for r in inside if r["key"] == "https://example.com/a"); a_ct = next(r for r in control if r["key"] == "https://example.com/a")
        self.assertEqual((a_in["clicks_change_per_day"], a_ct["clicks_change_per_day"]), (-6.0, 0.0))   # 10 -> 4 inside, 10 -> 10 before

    def test_update_impact_reports_inside_and_before(self):
        r = self.cli("ask", "update_impact", "--start", "2026-10-01", "--end", "2026-11-30", "--json")
        t = "\n".join(x for x, _s in json.loads(r.stdout.strip().splitlines()[-1])["findings"])
        self.assertIn("page https://example.com/a -6 inside (+0 before)", t)

    # ---------- page_lifecycle ----------
    def test_page_lifecycle_finds_the_lost_page(self):
        # 3-30 Nov vs 6 Oct-2 Nov: /spike had impressions only on 20 Oct -> lost, -300 clicks / 28 days = -10.71 per day
        rows, _ = self.rows("page_lifecycle", "2026-11-03", "2026-11-30")
        lost = next(r for r in rows if r["state"] == "lost")
        self.assertEqual((lost["segment"], lost["pages"], lost["clicks_change_per_day"]), ("depth1", 1, -10.71))

    # ---------- brand_helper ----------
    def test_brand_helper_flags_a_close_misspelling_only(self):
        raw = [{"query": "acme shoes", "impressions": 50, "clicks": 9}, {"query": "acmee boots", "impressions": 20, "clicks": 1},
               {"query": "acmeshoes", "impressions": 15, "clicks": 3}, {"query": "red shoes", "impressions": 90, "clicks": 4}]
        rows, notes = derive_brand_helper(raw, {"query_classes": {"brand_regex": r"\bacme\b"}}, None, None, [], {})
        self.assertEqual([(r["query"], r["close_to"], r["why"]) for r in rows],
                         [("acmee boots", "acme", "contains"), ("acmeshoes", "acme", "contains")])

    # ---------- portfolio ----------
    def test_portfolio_puts_two_sites_in_one_table(self):
        t = pathlib.Path(self.tmp.name); shutil.copy(self.cfg["sqlite_db"], t / "b.db")
        db = sqlite3.connect(t / "b.db")
        for tab in ("searchdata_site_impression", "searchdata_url_impression"):
            db.execute(f"UPDATE {tab} SET site_url='sc-domain:other.com'")
        db.commit(); db.close()
        (t / "b.json").write_text(json.dumps(dict(self.cfg, site_url="sc-domain:other.com", sqlite_db=str(t / "b.db"))))
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "portfolio", "overview", "--configs", f"{self.cfg_path},{t / 'b.json'}",
                            "--start", "2026-11-03", "--end", "2026-11-30", "--out", self.out, "--json"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        sites = {x["site"] for x in json.loads(r.stdout.strip().splitlines()[-1])["rows"]}
        self.assertEqual(sites, {"sc-domain:example.com", "sc-domain:other.com"})

    # ---------- event add / events sync ----------
    def test_event_add_writes_a_sorted_timeline(self):
        p = pathlib.Path(self.tmp.name) / "ev.json"; p.write_text(json.dumps(self.cfg))
        self.cli("event", "add", "--date", "2026-11-05", "--what", "template change", cfg=str(p))
        self.cli("event", "add", "--date", "2026-10-01", "--what", "migration", cfg=str(p))
        self.assertEqual([e["date"] for e in json.loads(p.read_text())["site_events"]], ["2026-10-01", "2026-11-05"])
        self.assertNotEqual(self.cli("event", "add", "--date", "2026-1-5", "--what", "x", cfg=str(p), ok=False).returncode, 0)

    def test_events_sync_reports_differences_and_writes(self):
        fake = [{"service_name": "Ranking", "external_desc": "December 2026 core update", "begin": "2026-11-24T18:00:00+00:00", "end": "2026-12-18T10:10:00+00:00"},
                {"service_name": "Ranking", "external_desc": "November 2026 core update", "begin": "2026-11-10T00:00:00+00:00", "end": "2026-11-24T00:00:00+00:00"},
                {"service_name": "Serving", "external_desc": "Serving issue", "begin": "2026-02-25T00:00:00+00:00", "end": None}]
        p = pathlib.Path(self.tmp.name) / "sync.json"; cfg = json.loads(json.dumps(self.cfg)); p.write_text(json.dumps(cfg))
        cfg2 = json.loads(json.dumps(cfg)); cfg2["events"]["google"] = [{"type": "core", "start": "2026-12-02", "end": None}]
        import io as _io, contextlib as _cl
        b2 = _io.StringIO()
        with _cl.redirect_stdout(b2):
            events.events_sync(cfg2, str(p), False, fetch=lambda: fake)
        self.assertIn("dates differ: December 2026 core update: config 2026-12-02..ongoing, dashboard 2026-11-24..2026-12-18", b2.getvalue())
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            events.events_sync(cfg, str(p), True, fetch=lambda: fake)
        out = buf.getvalue()
        self.assertIn("config matches" if False else "in config, not on the dashboard", out)   # example config already has dashboard dates
        self.assertNotIn("dates differ: December 2026 core update", out)
        g = json.loads(p.read_text())["events"]["google"]
        dec = [e for e in g if e["type"] == "core" and e["start"].startswith("2026-11-24")]
        self.assertEqual(len(dec), 1); self.assertEqual(dec[0]["source"], "Search Status Dashboard")
        self.assertEqual(len([e for e in g if e["type"] == "core" and e["start"] == "2026-11-10"]), 1)   # replaced, not duplicated

    # ---------- alerts and estimate ----------
    def alert_rows(self, clicks, **options):
        """alerts on made-up days: clicks is {segment: a function of the day that gives its clicks, or None for no data}."""
        def fetch(start, end):
            first, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
            days = [first + dt.timedelta(days=n) for n in range((last - first).days + 1)]
            return [{"day": str(day), "segment": name, "clicks": of(day)} for name, of in clicks.items() for day in days if of(day) is not None]
        return monitor.alerts(fetch, {}, "2026-11-29", drop_pct=20, **options)

    def test_a_segment_with_no_clicks_last_year_does_not_stop_the_alerts(self):
        recent, last_year = dt.date(2026, 11, 23), dt.date(2025, 11, 24)
        rows, _notes = self.alert_rows({"steady": lambda day: 100, "quiet": lambda day: 0 if last_year <= day <= last_year + dt.timedelta(days=6) else 2 if day >= recent else 10})
        by = {row["segment"]: row for row in rows}
        self.assertEqual((by["steady"]["alert"], by["quiet"]["alert"], by["quiet"]["expected_clicks"]), (False, True, 70.0))
        self.assertIn("no clicks in the same days last year", by["quiet"]["seasonal_adjustment"])

    def test_a_segment_that_closes_in_the_same_days_every_year_is_not_an_alert(self):
        weeks = [(first, first + dt.timedelta(days=6)) for first in (dt.date(2026, 11, 23), dt.date(2025, 11, 24))]
        rows, _notes = self.alert_rows({"steady": lambda day: 100, "term": lambda day: 0 if any(first <= day <= last for first, last in weeks) else 21})
        term = next(row for row in rows if row["segment"] == "term")
        self.assertEqual((term["alert"], term["expected_clicks"]), (False, 0.0)); self.assertIn("either", term["seasonal_adjustment"])

    def test_an_outage_is_an_alert_when_last_year_had_almost_no_clicks(self):
        # one click in the same weeks last year isn't a yearly closure
        new = lambda day: 0 if day >= dt.date(2026, 11, 23) else 215 if day.year == 2026 else int(day == dt.date(2025, 10, 21))
        rows, _notes = self.alert_rows({"steady": lambda day: 100, "new": new})
        row = next(row for row in rows if row["segment"] == "new")
        self.assertEqual((row["alert"], row["expected_clicks"], row["seasonal_adjustment"]), (True, 1505.0, "none (too few clicks last year)"))

    def test_alerts_compare_only_weekdays_that_have_an_earlier_day(self):
        # 100 a day for 17 days and then 50; with 3 baseline days it can't tell, with 10 it can
        young = lambda first: {"all": lambda day: None if day < first else 50 if day >= dt.date(2026, 11, 23) else 100}
        rows, notes = self.alert_rows(young(dt.date(2026, 11, 9)))
        self.assertEqual((rows[0]["deviation_pct"], rows[0]["alert"]), (-50.0, True)); self.assertFalse(any("left out" in note for note in notes))
        rows, notes = monitor.alerts(lambda start, end: [{"day": str(day), "segment": "all", "clicks": 50 if day >= dt.date(2026, 11, 23) else 100} for day in (dt.date(2026, 11, 20) + dt.timedelta(days=n) for n in range(10))]
                                     if end == "2026-11-29" else [], {}, "2026-11-29")
        self.assertEqual((rows[0]["recent_clicks"], rows[0]["expected_clicks"], rows[0]["deviation_pct"]), (150, 300.0, -50.0))
        self.assertTrue(any("same weekday: 4" in note for note in notes)); self.assertTrue(any("too few" in note for note in notes))

    def test_alerts_say_when_no_fall_could_be_told_from_chance(self):
        fall = {"all": lambda day: 0 if day == dt.date(2026, 11, 29) else 100}
        with self.assertRaisesRegex(ValueError, "nothing was checked: 1 recent and 56 earlier days are too few"):
            self.alert_rows(fall, recent_days=1)

    def test_refresh_alert_uses_your_threshold_and_exit_code(self):
        # last 14 days (17-30 Nov): depth1 4/day; previous 14 (3-16 Nov): 7 days at 10 and 7 at 4 = 7/day -> -42.9%
        # A FRESH drop: 10-16 Nov depth1 4/day against the same weekdays over the 8 weeks before (10/day, one 310 spike
        # day): expected = 7 x weekday median 10 = 70; 28/70 = -60%; every recent day ranks lowest in its weekday.
        r = self.cli("alerts", "--end", "2026-11-16", "--alert-drop", "40", ok=False)
        self.assertEqual(r.returncode, 3, r.stderr[-800:]); self.assertIn("depth1\t28\t70.0\t-60.0\t0.0002\tx1.000 from last year", r.stdout)   # 7 x weekday median 10 = 70
        self.assertRegex(r.stdout, r"depth1\t28\t70\.0\t-60\.0\t[^\n]*\tTrue")
        self.assertEqual(self.cli("alerts", "--end", "2026-11-16", "--alert-drop", "80", ok=False).returncode, 0)
        # A drop that persists (24-30 Nov still 4/day against a weekday median of 10) keeps alerting; a second refresh
        # marks it ONGOING instead of NEW.
        r = self.cli("refresh", "--days", "14", "--alert-drop", "40", ok=False)
        self.assertEqual(r.returncode, 3, r.stderr[-800:]); self.assertIn("ALERT NEW depth1:", r.stdout)

    def test_estimate_on_the_local_copy_costs_nothing(self):
        self.assertIn("no query cost", self.cli("ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30", "--estimate").stdout)


class PasteIntoSqliteShell(unittest.TestCase):
    """The SQL from `toolkit.run sql` must run when pasted into the plain sqlite3 shell (no Python, no agent)."""
    def test_brand_and_segment_sql_run_in_the_sqlite3_shell(self):
        if not shutil.which("sqlite3"): self.skipTest("no sqlite3 shell")
        tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(tmp.name); make_history(str(t / "h.db"))
        import copy
        cfg = copy.deepcopy(dict(CFG, sqlite_db=str(t / "h.db"))); cfg["query_classes"]["brand_regex"] = "ACME|Acmé"
        for report in ("query_classes", "contribution"):
            sql = F.strip_comments(F.windows(report, cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [], shell=True)[0][1])
            r = subprocess.run(["sqlite3", str(t / "h.db")], input=sql + ";", capture_output=True, text=True)
            self.assertEqual(r.stderr, "", (report, r.stderr)); self.assertTrue(r.stdout.strip())
        self.assertIn("brand|now", subprocess.run(["sqlite3", str(t / "h.db")], capture_output=True, text=True,
                      input=F.strip_comments(F.windows("query_classes", cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [], shell=True)[0][1]) + ";").stdout)
        tmp.cleanup()

    def test_lower_literals_keeps_escape_codes(self):
        from toolkit.dialect import lower_literals
        self.assertEqual(lower_literals(r"ACME\D+\Sx"), r"acme\D+\Sx")
        self.assertEqual(lower_literals(r"(?P<B>ACME)(?P=B)"), r"(?P<B>acme)(?P=B)")


class Groupings(unittest.TestCase):
    """Named URL groupings, query groups and the segment helper, on the synthetic history (pages /a, /a/b, /spike)."""
    @classmethod
    def setUpClass(cls):
        import copy
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name); make_history(str(t / "h.db"))
        cls.cfg = copy.deepcopy(dict(CFG, sqlite_db=str(t / "h.db")))
        cls.cfg["groupings"]["section"] = {"order": ["main", "sub"], "patterns": {"sub": "/a/b$", "main": "/a$"}, "other": "rest"}
        cls.cfg["query_groups"]["shopping"] = {"order": ["shoes"], "patterns": {"shoes": r"\bshoes\b"}, "other": "other"}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_named_grouping_replaces_the_segments_for_one_run(self):
        res = F.run_report("contribution", self.cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [], {"grouping": "section"})
        by = {r["segment"]: r["clicks_change_per_day"] for r in res["rows"]}
        # order main then sub: /a/b matches "/a$"? no; "/a/b$" is "sub". /a -> main (-4.5/day), /a/b -> sub (0), /spike -> rest
        self.assertEqual(by["main"], -4.5); self.assertEqual(by["sub"], 0.0); self.assertIn("rest", by)

    def test_unknown_grouping_is_refused(self):
        with self.assertRaises(SystemExit):
            F.run_report("contribution", self.cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [], {"grouping": "_note"})

    def test_query_groups_by_topic(self):
        res = F.run_report("query_groups", self.cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [], {"query_grouping": "shopping"})
        by = {r["query_group"]: r["clicks_change_per_day"] for r in res["rows"]}
        # "acme shoes" 4/day and "red shoes" 11 -> 5 (Nov 3-9 at 11, 10-30 at 5 = 6.5/day) both "shoes"; spike only in Oct
        self.assertIn("shoes", by); self.assertIn("anonymised", by)

    def test_segment_helper_shows_structure_and_other_share(self):
        rows, notes = F.run_report("segment_helper", self.cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [])["rows"], \
            F.run_report("segment_helper", self.cfg, "sqlite", "2026-11-03", "2026-11-30", "previous", "WEB", [])["notes"]
        top = [r["path_prefix"] for r in rows if r["depth"] == 1]
        self.assertEqual(top[0], "/a")                         # /a (100/day) and /a/b (50/day) share one first-level prefix
        first = next(r for r in rows if r["depth"] == 1 and r["path_prefix"] == "/a")
        self.assertEqual(first["pages"], 2)
        self.assertIn("0.0% of impressions fall into 'other'", notes[0])   # default depth patterns cover every page


if __name__ == "__main__":
    unittest.main()


class Dimensions(unittest.TestCase):
    """Device, country and search appearance. Device: each device keeps its click rate (desktop 0.10, mobile 0.04) while
    impressions move from desktop to mobile, so site CTR falls 14/200 = 0.07 -> 11/200 = 0.055 with no change on any device."""
    def setUp(self):
        from test_stack import schema
        self.tmp = tempfile.TemporaryDirectory(); p = str(pathlib.Path(self.tmp.name) / "d.db")
        db = sqlite3.connect(p); db.executescript(schema())
        import datetime as dt
        for i in range(14):
            day = (dt.date(2026, 11, 1) + dt.timedelta(days=i)).isoformat(); now = i >= 7
            for country, device, imp, clk in (("gbr", "DESKTOP", 50 if now else 100, 5 if now else 10),
                                              ("usa", "MOBILE", 150 if now else 100, 6 if now else 4)):
                db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (day, CFG["site_url"], "red shoes", 0, country, "WEB", device, imp, clk, 3.0 * imp))
        db.commit(); db.close(); self.cfg = dict(CFG, sqlite_db=p)

    def tearDown(self):
        self.tmp.cleanup()

    def test_device_shift_shows_as_mix_with_each_device_rate_unchanged(self):
        rows = {r["device"]: r for r in F.run_report("devices", self.cfg, "sqlite", "2026-11-08", "2026-11-14")["rows"]}
        self.assertEqual((rows["DESKTOP"]["ctr_prev"], rows["DESKTOP"]["ctr_now"]), (0.1, 0.1))
        self.assertEqual((rows["MOBILE"]["ctr_prev"], rows["MOBILE"]["ctr_now"]), (0.04, 0.04))
        self.assertEqual((rows["DESKTOP"]["clicks_change_per_day"], rows["MOBILE"]["clicks_change_per_day"]), (-5.0, 2.0))
        res = F.run_report("devices", self.cfg, "sqlite", "2026-11-08", "2026-11-14")
        self.assertEqual(res["rows"][0]["device"], "DESKTOP")       # largest change first: |-5| > |+2|

    def test_countries_report_by_country(self):
        rows = {r["country"]: r for r in F.run_report("countries", self.cfg, "sqlite", "2026-11-08", "2026-11-14")["rows"]}
        self.assertEqual(set(rows), {"gbr", "usa"}); self.assertEqual(rows["usa"]["impressions_per_day_now"], 150.0)

    def test_appearance_is_refused_on_the_local_copy(self):
        with self.assertRaises(SystemExit) as e:
            F.run_report("appearance", self.cfg, "sqlite", "2026-11-08", "2026-11-14")
        self.assertIn("BigQuery export only", str(e.exception))

    def test_appearance_sql_reads_the_flags_from_the_row_and_skips_url_and_query(self):
        sql = F.build("appearance", CFG, "bigquery", "2026-11-08", "2026-11-14", "previous", "WEB", [])[0]
        self.assertIn("TO_JSON_STRING((SELECT AS STRUCT t.* EXCEPT (data_date, site_url, url, query, is_anonymized_query", sql)
        self.assertIn("""REGEXP_EXTRACT_ALL(j, r'"(is_[a-z0-9_]+)":true')""", sql)
        self.assertIn("SELECT '(all)' AS appearance", sql)
        self.assertNotIn("is_video", sql)                              # no hand-written list to drift

    def test_appearance_rows_overlap_so_no_share_of_change(self):
        from toolkit.reports import derive_appearance, URL
        raw = [{"appearance": "(all)", "period": "prev", "clicks": 70, "impressions": 700, "position_sum": 0},
               {"appearance": "(all)", "period": "now", "clicks": 35, "impressions": 700, "position_sum": 0},
               {"appearance": "is_review_snippet", "period": "prev", "clicks": 42, "impressions": 350, "position_sum": 0},
               {"appearance": "is_video", "period": "prev", "clicks": 7, "impressions": 70, "position_sum": 0},
               {"appearance": "is_video", "period": "now", "clicks": 7, "impressions": 70, "position_sum": 0}]
        import datetime as dt
        a, b = (dt.date(2026, 11, 8), dt.date(2026, 11, 14)), (dt.date(2026, 11, 1), dt.date(2026, 11, 7))
        rows, notes = derive_appearance(raw, {}, a, b, [], {URL: {"now": 7, "prev": 7}})
        self.assertEqual([r["appearance"] for r in rows], ["(all)", "is_review_snippet", "is_video"])
        rs = rows[1]                                                   # review snippets gone: 50/day -> 0, -6 clicks/day
        self.assertEqual((rs["impression_share_prev"], rs["impression_share_now"], rs["clicks_change_per_day"]), (0.5, 0.0, -6.0))
        self.assertTrue(all("share_of_total_change_pct" not in r for r in rows))
        self.assertIn("do not add up", notes[0])


class UpdateWindowShare(unittest.TestCase):
    def test_no_net_change_says_so_instead_of_none_percent(self):
        # BUG-1212: a window with no change printed "top 15 page movers explain None% of the change"
        import datetime as dt
        from toolkit.reports import derive_update_window, URL
        raw = [{"segment": "depth1", "url": "https://example.com/a", "period": p, "clicks": 70, "impressions": 700, "position_sum": 2100.0}
               for p in ("now", "prev")]
        a, b = (dt.date(2026, 11, 10), dt.date(2026, 11, 16)), (dt.date(2026, 11, 3), dt.date(2026, 11, 9))
        _rows, notes = derive_update_window(raw, {}, a, b, [], {URL: {"now": 7, "prev": 7}})
        self.assertFalse(any("None%" in n for n in notes), notes)
        self.assertTrue(any("no net change in clicks per day" in n for n in notes), notes)


class CommandHints(unittest.TestCase):
    """A local model often swaps `ask` and `run`; the error must name the right command so an agent can retry."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        subprocess.run([sys.executable, "-m", "toolkit.demo", cls.tmp.name], cwd=ROOT, check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def go(self, *a):
        return subprocess.run([sys.executable, "-m", "toolkit.run", *a, "--start", "2026-11-03", "--end", "2026-11-30",
                               "--config", str(pathlib.Path(self.tmp.name) / "config.json")], cwd=ROOT, capture_output=True, text=True)

    def test_ask_with_a_report_name_says_use_run(self):
        r = self.go("ask", "ctr_drivers"); self.assertNotEqual(r.returncode, 0)
        self.assertIn("use `run ctr_drivers`", r.stderr)

    def says(self, message, *command, dates=("2026-11-03", "2026-11-30")):
        """The command stops with this message, not with a traceback, and saves nothing."""
        with tempfile.TemporaryDirectory() as out:
            r = subprocess.run([sys.executable, "-m", "toolkit.run", *command, *(() if command[0] == "alerts" else ("--start", dates[0])), "--end", dates[1], "--out", out,
                                "--config", str(pathlib.Path(self.tmp.name) / "config.json")], cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0); self.assertIn(message, r.stderr); self.assertNotIn("Traceback", r.stderr)
            self.assertEqual(list(pathlib.Path(out).iterdir()), [])

    def test_a_wrong_argument_gets_a_plain_message(self):
        self.says("ask needs a playbook", "ask")
        self.says("--start 'yesterday' is not a YYYY-MM-DD date", "impact", dates=("yesterday", "2026-11-30"))
        self.says("--end 'today' is not a YYYY-MM-DD date", "alerts", dates=("2026-11-03", "today"))
        self.says("end is before start", "impact", dates=("2026-11-30", "2026-11-03"))
        self.says("(groupings: section)", "run", "contribution", "--grouping", "nope")
        for command, option in (("refresh", "--days"), ("impact", "--impact-days"), ("alerts", "--recent-days"), ("alerts", "--baseline-weeks"), ("run", "--years")):
            self.says(f"{option} needs to be 1 or more", command, *["seasonality"] * (command == "run"), option, "0")

    def test_more_than_a_year_against_last_year_gets_a_plain_message(self):
        for command in (["yoy_health"], ["diagnose", "--compare", "yoy"], ["traffic_change", "--compare", "yoy"]):
            self.says("at most 364 days", "ask", *command, dates=("2025-11-30", "2026-11-30"))
        # this one sets its own periods, so --compare makes no difference to it
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "visibility", "--compare", "yoy", "--start", "2025-11-01", "--end", "2026-11-30", "--out", f"{self.tmp.name}/runs",
                            "--config", f"{self.tmp.name}/config.json"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])

    def test_alerts_that_checked_nothing_dont_look_like_all_clear(self):
        self.says("nothing was checked: no data from 2030-01-22 to 2030-01-28", "alerts", "--alert-drop", "10", dates=("2030-01-01", "2030-01-28"))
        # the demo data starts on 2024-11-01, so these weeks before it have no clicks
        self.says("nothing was checked: no clicks from 2024-09-06 to 2024-10-31", "alerts", "--alert-drop", "10", dates=("2024-11-01", "2024-11-07"))

    def test_refresh_says_when_its_alerts_checked_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "-m", "toolkit.demo", folder], cwd=ROOT, check=True, capture_output=True)
            db = sqlite3.connect(f"{folder}/demo.db")
            for table in ("searchdata_url_impression", "searchdata_site_impression"):
                db.execute(f"DELETE FROM {table} WHERE data_date < '2026-11-24'")
            db.commit(); db.close()
            r = subprocess.run([sys.executable, "-m", "toolkit.run", "refresh", "--days", "3", "--alert-drop", "10", "--out", f"{folder}/runs",
                                "--config", f"{folder}/config.json"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1); self.assertIn("nothing was checked", r.stderr); self.assertNotIn("Traceback", r.stderr)
            summary = next(pathlib.Path(folder, "runs").glob("*/SUMMARY.md")).read_text()
            self.assertIn("- nothing was checked: no clicks from", summary); self.assertIn("- overview: ", summary)

    def test_run_with_a_playbook_name_says_use_ask(self):
        r = self.go("run", "diagnose"); self.assertNotEqual(r.returncode, 0)
        self.assertIn("use `ask diagnose`", r.stderr)


class MonitorMissingDays(unittest.TestCase):
    """BUG-1213: days with no data are not zero clicks. BUG-1218: an overlapping update of the same type is flagged."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t)], cwd=ROOT, check=True, capture_output=True)
        cls.cfg_path, cls.out = str(t / "config.json"), str(t / "runs")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, *a):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", *a, "--config", self.cfg_path, "--out", self.out, "--json"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertIn(r.returncode, (0, 3), r.stderr[-1000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_days_after_the_data_ends_are_not_zero(self):
        # the demo ends 2026-11-30; the 2026-11-24 update's 14 days after run to 2026-12-07. Data is flat at 9/day.
        res = self.rows("impact", "--start", "2026-11-01", "--end", "2026-11-30")
        r = next(x for x in res["rows"] if x["event"] == "google core update (2026-11-24)" and x["segment"] == "(all)")
        self.assertEqual((r["clicks_per_day_before"], r["clicks_per_day_after"]), (9.0, 9.0))
        self.assertFalse(r["beyond_normal_variation"])
        self.assertEqual(r["days_after"], 7)

    def test_too_few_days_are_not_tested(self):
        # BUG-1259: 3 days before and after an update share no weekday, which crashed
        for length in ("3", "5"):
            res = self.rows("impact", "--start", "2026-11-01", "--end", "2026-11-30", "--impact-days", length)
            self.assertEqual(res["rows"], [])
            self.assertTrue(any("too few to tell a change from chance" in note for note in res["notes"]), res["notes"])

    def test_an_overlapping_update_of_the_same_type_is_flagged(self):
        res = self.rows("impact", "--start", "2026-11-01", "--end", "2026-11-30")
        r = next(x for x in res["rows"] if x["event"] == "google core update (2026-11-24)" and x["segment"] == "(all)")
        self.assertIn("google core update (2026-11-10..2026-11-24)", r["overlapping_events"])

    def test_excluded_days_do_not_raise_a_false_alert(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text()); cfg["exclude_days"] = ["2026-11-28", "2026-11-29"]
        p = pathlib.Path(self.tmp.name) / "excl.json"; p.write_text(json.dumps(cfg))
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "alerts", "--end", "2026-11-30", "--alert-drop", "20",
                            "--config", str(p), "--out", self.out, "--json"], cwd=ROOT, capture_output=True, text=True)
        rows = json.loads(r.stdout.strip().splitlines()[-1])["rows"]
        self.assertFalse(next(x for x in rows if x["segment"] == "depth2")["alert"])   # depth2 is flat at 5/day


class DiagnoseReviewFixes(unittest.TestCase):
    """BUG-1215 (Level 3 compares the comparison window, counts a dark segment's days as 0), BUG-1216 (no change point
    across the yoy gap). Demo history; one segment goes dark in the second copy."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t)], cwd=ROOT, check=True, capture_output=True)
        cls.cfg = str(t / "config.json")
        dark = t / "dark"; subprocess.run([sys.executable, "-m", "toolkit.demo", str(dark)], cwd=ROOT, check=True, capture_output=True)
        db = sqlite3.connect(dark / "demo.db")                           # /a/b (depth2, 5 clicks/day) gone from 2026-11-10
        db.execute("DELETE FROM searchdata_url_impression WHERE url = 'https://example.com/a/b' AND data_date >= '2026-11-10'")
        db.commit(); db.close(); cls.dark_cfg = str(dark / "config.json")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, cfg, *a):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "diagnose", *a, "--config", cfg,
                            "--out", str(pathlib.Path(self.tmp.name) / "runs"), "--json"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1000:])
        res = json.loads(r.stdout.strip().splitlines()[-1]); return "\n".join(t for t, _s in res["findings"]), res

    def test_a_segment_that_goes_dark_is_tested(self):
        t, _ = self.ask(self.dark_cfg, "--start", "2026-11-10", "--end", "2026-11-30")
        self.assertRegex(t, r"depth2 -5/day \([^)]*adj\. p(=0\.0|<0\.001)")             # not nan: its missing days count as 0

    def test_yoy_level_3_tests_against_last_year_only(self):
        _t, res = self.ask(self.cfg, "--start", "2026-11-10", "--end", "2026-11-30", "--compare", "yoy")
        labels = [json.loads((ROOT / f / "manifest.json").read_text())["label"]
                  for f in json.loads((pathlib.Path(res["saved"]) / "findings.json").read_text())["runs"] if f.endswith("daily_segments")]
        self.assertTrue(labels and all("2025-11-11..2025-12-01" in l or "2026-11-10..2026-11-30" in l for l in labels), labels)

    def test_yoy_change_point_stays_inside_the_current_period(self):
        t, _ = self.ask(self.cfg, "--start", "2026-11-10", "--end", "2026-11-30", "--compare", "yoy")
        self.assertNotIn("The strongest step is on 2026-11-10", t)          # the join of the two years is not a step


class LifecycleEmptyPage(unittest.TestCase):
    def test_a_page_with_no_impressions_in_either_period_is_not_new(self):
        # BUG-1219: zero impressions both periods was labelled "new"
        from toolkit.reports import derive_page_lifecycle, URL
        import datetime as dt
        raw = [{"url": "u1", "segment": "s", "period": "now", "clicks": 0, "impressions": 0},
               {"url": "u1", "segment": "s", "period": "prev", "clicks": 0, "impressions": 0},
               {"url": "u2", "segment": "s", "period": "now", "clicks": 7, "impressions": 70}]
        a, b = (dt.date(2026, 11, 8), dt.date(2026, 11, 14)), (dt.date(2026, 11, 1), dt.date(2026, 11, 7))
        rows, _ = derive_page_lifecycle(raw, {}, a, b, [], {URL: {"now": 7, "prev": 7}})
        self.assertEqual([(r["state"], r["pages"]) for r in rows], [("new", 1)])


class KnownBreakRule(unittest.TestCase):
    """BUG-1227: which known breaks a diagnosis lists. A break with an end counts when it overlaps a compared window;
    a step change (no end) counts when it falls between the earliest compared start and the latest compared end, so
    a yoy comparison across it is flagged; a month-only date is that whole month."""
    def setUp(self):
        from toolkit.events import breaks_in
        self.breaks_in = breaks_in
        self.cfg = {"known_breaks": [
            {"date": "2025-05-13", "end": "2026-04-27", "what": "impressions"},
            {"date": "2026-02-28", "end": "2026-03-01", "what": "missing days"},
            {"date": "2026-05-07", "what": "FAQ step"},
            {"date": "2025-09", "what": "position step"}]}

    def listed(self, windows):
        return [b["what"] for b in self.breaks_in(self.cfg, windows)]

    def test_yoy_lists_a_step_change_between_the_two_windows(self):
        got = self.listed([("2026-11-10", "2026-11-30"), ("2025-11-11", "2025-12-01")])
        self.assertIn("FAQ step", got); self.assertIn("impressions", got)
        self.assertNotIn("missing days", got)                              # between the windows, but has an end
        self.assertNotIn("position step", got)                             # before both windows: both are after it

    def test_a_month_only_date_matches_a_window_in_that_month(self):
        self.assertIn("position step", self.listed([("2025-09-11", "2025-10-01"), ("2025-08-21", "2025-09-10")]))

    def test_previous_period_far_from_any_break_lists_none_of_the_steps(self):
        got = self.listed([("2026-11-10", "2026-11-30"), ("2026-10-20", "2026-11-09")])
        self.assertEqual(got, [])


class ImpactMeansAgree(unittest.TestCase):
    def test_before_and_after_are_the_adjusted_means_the_change_is_computed_from(self):
        # BUG-1228: 14 days before an event and 10 after (data ends), weekdays 10 clicks, weekends 2, no change.
        # Raw means differ (7.71 vs 8.40) only because of the weekday mix; the row must not contradict its own 0%.
        import datetime as dt
        from toolkit import monitor
        start = dt.date(2026, 11, 2)
        days = [(start + dt.timedelta(days=i)).isoformat() for i in range(24)]
        rows = [{"day": d, "segment": "s", "clicks": 10 if dt.date.fromisoformat(d).weekday() < 5 else 2, "impressions": 100}
                for d in days]
        fetch = lambda s, e: [r for r in rows if s <= r["day"] <= e]
        cfg = {"site_events": [{"date": "2026-11-16", "what": "release", "kind": "release"}]}
        out, _notes = monitor.event_impact(fetch, cfg, "2026-11-01", "2026-11-30", days=14)
        r = next(x for x in out if x["segment"] == "(all)")
        self.assertEqual(r["change_pct"], 0.0)
        self.assertEqual(r["clicks_per_day_before"], r["clicks_per_day_after"])


class UniqueRunFolders(unittest.TestCase):
    def test_two_runs_in_one_second_get_their_own_folders(self):
        # BUG-1231: ask built its folder from the second it started; two asks in one second shared it
        from toolkit.saved import new_folder
        with tempfile.TemporaryDirectory() as t:
            a = new_folder(t, "20261217-120000_ask-diagnose"); b = new_folder(t, "20261217-120000_ask-diagnose")
            self.assertNotEqual(a, b); self.assertTrue(os.path.isdir(a) and os.path.isdir(b))
            self.assertTrue(b.endswith("_ask-diagnose-2"))


class DiagnoseOutliersAndLimits(unittest.TestCase):
    """ROADMAP Next / BUG-1225: diagnose gives the change with and without outlier days and the pages without them.
    BUG-1229: no 'update coincides' for a step that is not significant; known breaks listed when it stops at level 0;
    an unreadable break date is skipped with a note instead of crashing."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t)], cwd=ROOT, check=True, capture_output=True)
        cfg = json.loads((t / "config.json").read_text())
        cfg["known_breaks"] = cfg.get("known_breaks", []) + [{"date": "<YYYY-MM-DD>", "what": "placeholder"}]
        (t / "config.json").write_text(json.dumps(cfg)); cls.cfg = str(t / "config.json")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, *a):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "diagnose", *a, "--config", self.cfg,
                            "--out", str(pathlib.Path(self.tmp.name) / "runs"), "--json"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        res = json.loads(r.stdout.strip().splitlines()[-1]); return "\n".join(t for t, _s in res["findings"]), res["limits"]

    def test_outlier_days_are_named_with_the_change_without_them(self):
        text, _ = self.ask("--start", "2026-11-10", "--end", "2026-11-30")
        self.assertIn("outlier days: 2026-10-20 (315 clicks", text)
        self.assertIn("Without them: 15.0 -> 9.0 clicks/day (-40.0%", text)
        self.assertRegex(text, r"without the outlier days[^\n]*pages https://example.com/a -6")

    def test_a_placeholder_break_date_is_skipped_with_a_note(self):
        _t, limits = self.ask("--start", "2026-11-10", "--end", "2026-11-30")
        self.assertTrue(any("placeholder" in x and "unreadable date" in x for x in limits), limits)

    def test_no_update_coincides_for_a_step_that_is_not_significant(self):
        text, _ = self.ask("--start", "2026-11-10", "--end", "2026-11-30", "--compare", "yoy")
        self.assertNotIn("an update coincides", text)

    def test_known_breaks_are_listed_when_it_stops_at_level_0(self):
        text, limits = self.ask("--start", "2025-11-11", "--end", "2025-12-01")
        self.assertIn("Stopped at level 0", text)
        self.assertTrue(any(x.startswith("known break 2025-05-13") for x in limits), limits)
