"""Playbooks end to end on a synthetic two-year history with known answers.

History (site sc-domain:example.com, host example.com), every day 2024-11-01..2026-11-30, search type WEB:
  /a (depth1): 10 clicks / 100 impressions a day; from 2026-11-10 (inside the Nov 2026 core update) 4 / 100.
  /a/b (depth2): 5 / 50 a day throughout.
  Site table: "acme shoes" 4/20 (brand); "red shoes" = depth1 clicks + 1 (non-brand); anonymised 0/10.
  Spike: 2026-10-20 has +300 clicks on /spike and "spike" (an outlier in October).
So in Nov 2026 vs Oct 2026 the fall is all depth1 and all non-brand, all from click rate (impressions unchanged).
"""
import contextlib
import datetime as dt
import json
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from toolkit.demo import demo_config, make_history  # noqa: E402,F401  (one history for the tests and the tutorial)
from test_toolkit import CFG  # noqa: E402

SITE = "sc-domain:example.com"


class Playbooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db"))
        cfg = dict(CFG, sqlite_db=str(t / "h.db")); (t / "config.json").write_text(json.dumps(cfg))
        cls.cfg_path, cls.out = str(t / "config.json"), str(t / "runs")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, playbook, start, end, *extra):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", playbook, "--start", start, "--end", end,
                            "--config", self.cfg_path, "--out", self.out, "--json", *extra], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def text(self, res):
        return "\n".join(t for t, _s in res["findings"])

    def test_traffic_change_finds_the_cause_and_the_spike(self):
        res = self.ask("traffic_change", "2026-11-03", "2026-11-30")      # previous period 2026-10-06..2026-11-02
        t = self.text(res)
        self.assertIn("non-brand", t); self.assertIn("depth1", t)
        self.assertIn("Clicks per day 25.71 -> 10.5 (-59.2%)", t)       # with the spike: (15*28 + 300)/28 = 25.71
        self.assertIn("2026-10-20", t)                                   # the October spike is found
        self.assertIn("without those outlier days the change is -30.0%", t)   # 15/day -> 10.5/day
        self.assertIn("core 2026-11-10", t)                              # the update overlapping the window
        self.assertIn("The same two periods last year changed by 0.0%", t)
        self.assertTrue(any("search type WEB" in x for x in res["limits"]))
        self.assertTrue((pathlib.Path(res["saved"]) / "FINDINGS.md").exists())
        runs = json.loads((pathlib.Path(res["saved"]) / "findings.json").read_text())["runs"]
        self.assertEqual(len(runs), len(set(runs)), "every run must have its own folder")

    def test_update_impact_puts_the_fall_inside_the_window(self):
        t = self.text(self.ask("update_impact", "2026-10-01", "2026-11-30"))
        self.assertRegex(t, r"core update 2026-11-10\.\.2026-11-24[^\n]*?\]: clicks per day -6\.00")
        self.assertIn("overlaps core 2026-11-24: the two cannot be separated", t)   # dashboard: Nov ends the day Dec starts
        self.assertIn("https://example.com/a -6", t)

    def test_yoy_health_says_seasonality_cannot_be_settled_with_two_years(self):
        t = self.text(self.ask("yoy_health", "2026-10-06", "2026-11-30"))
        self.assertIn("2026-11", t)
        self.assertIn("seasonality cannot be settled", t)

    def test_visibility_runs_both_comparisons(self):
        t = self.text(self.ask("visibility", "2026-11-03", "2026-11-30"))
        self.assertIn("previous period", t); self.assertIn("same weekdays last year", t)

    def test_diagnose_drills_a_real_drop_to_the_page_and_the_day(self):
        res = self.ask("diagnose", "2026-11-10", "2026-11-30")         # previous period 2026-10-20..2026-11-09 holds the spike
        t = self.text(res)
        self.assertIn("29.3 -> 9.0 clicks/day", t)                      # (15*21 + 300)/21 = 29.29; 4 + 5 = 9
        self.assertIn("Level 0 - did clicks change?", t); self.assertIn("beyond normal day-to-day variation", t)
        self.assertIn("mostly click rate", t)                           # impressions barely move: 179 -> 150
        self.assertIn("Level 2b", t); self.assertNotIn("Level 2a", t)
        self.assertRegex(t, r"depth1 -20\.29/day \(100\.0% of the change, adj\. p(=0\.0|<0\.001)")
        self.assertIn("inside depth1", t); self.assertIn("https://example.com/a -6", t)
        self.assertIn("The strongest step is on 2026-11-10 (15.0 -> 9.0 clicks/day", t)   # BUG-1210: not the spike
        self.assertIn("Level 2b - by device", t); self.assertIn("DESKTOP impressions 178.6 -> 150.0/day, CTR 0.1640 -> 0.0600", t)
        self.assertTrue(any("search appearance (rich results) not tested" in x for x in res["limits"]))
        both = [p.name for p in pathlib.Path(res["saved"]).iterdir() if p.is_dir() and "_daily_both" in p.name]
        self.assertEqual(len(both), 1, both)                               # BUG-1211: not run a second time
        self.assertIn("The same two periods last year changed by 0.0%", t)
        self.assertTrue(any("timing, not cause" in x for x in res["limits"]))

    def test_diagnose_stops_at_level_0_when_nothing_changed(self):
        t = self.text(self.ask("diagnose", "2025-03-03", "2025-03-30"))
        self.assertIn("Stopped at level 0", t); self.assertNotIn("Level 1", t)

    def test_diagnose_works_when_the_earlier_period_has_no_clicks_or_no_impressions(self):
        # BUG-1258: the percentage is None and formatting it crashed
        with tempfile.TemporaryDirectory() as folder:
            db = str(pathlib.Path(folder) / "zero.db")
            make_history(db)
            cfg = pathlib.Path(folder) / "zero.json"
            cfg.write_text(json.dumps(demo_config(db)))
            for change, words in (("clicks = 0", "no percentage"), ("impressions = 0", "a period has no impressions")):
                con = sqlite3.connect(db)
                for table in ("searchdata_site_impression", "searchdata_url_impression"):
                    con.execute(f"UPDATE {table} SET {change} WHERE data_date BETWEEN '2026-10-20' AND '2026-11-09'")
                con.commit(); con.close()
                done = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "diagnose", "--start", "2026-11-10", "--end", "2026-11-30",
                                       "--config", str(cfg), "--out", folder + "/runs"], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr); self.assertIn(words, done.stdout)

    def test_diagnose_refuses_to_test_under_7_days(self):
        t = self.text(self.ask("diagnose", "2026-11-25", "2026-11-28"))
        self.assertIn("fewer than 7 days with data in a period: no test possible", t)

    def test_unknown_playbook_is_refused(self):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "nope", "--start", "2026-11-01", "--end", "2026-11-02",
                            "--config", self.cfg_path, "--out", self.out], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


class RunnerActions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        make_history(str(t / "h.db")); self.db = str(t / "h.db")
        self.cfg = dict(CFG, sqlite_db=self.db); self.cfg_path = str(t / "config.json")
        pathlib.Path(self.cfg_path).write_text(json.dumps(self.cfg)); self.out = str(t / "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", *args, "--config", self.cfg_path, "--out", self.out],
                           cwd=ROOT, capture_output=True, text=True)
        if ok: self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return r

    def test_every_standard_report_translates_for_bigquery(self):
        from toolkit import fetch as F
        bq = dict(self.cfg, engine="bigquery", project="proj", dataset="searchconsole")
        for path in sorted(p for p in (ROOT / "queries").rglob("*.sql") if p.parent.name != "bing"):   # Bing: local only
            with self.subTest(report=path.name):
                sql = F.translate(path.read_text(), bq, "bigquery")
                for bad in ("strftime", "'weekday 1'", "-- "):
                    self.assertNotIn(bad, sql)
                self.assertIn("`proj.searchconsole.searchdata_", sql)
                if path.name != "url_appearance_breakdown.sql":   # BigQuery-only columns
                    F.run_sqlite(F.translate(path.read_text(), self.cfg, "sqlite"), self.cfg)   # still valid on SQLite

    def test_sqlfile_replaces_dates_with_set(self):
        r = self.cli("sqlfile", "queries/site/site_overview.sql", "--set", "2026-09-01=2026-11-01", "--set", "2026-09-30=2026-11-30", "--json")
        rows = json.loads(r.stdout.strip().splitlines()[-1])["rows"]
        self.assertEqual(rows[0]["clicks"], 15 * 9 + 9 * 21)                 # 1-9 Nov: 15/day, 10-30 Nov: 9/day

    def test_check_passes_then_catches_a_change(self):
        self.cli("record", "--start", "2026-11-01", "--end", "2026-11-07", "--label", "first week")
        self.assertIn("ok", self.cli("check").stdout)
        db = sqlite3.connect(self.db); db.execute("DELETE FROM searchdata_site_impression WHERE data_date='2026-11-03'"); db.commit(); db.close()
        r = self.cli("check", ok=False)
        self.assertNotEqual(r.returncode, 0); self.assertIn("CHANGED", r.stdout)

    def test_refresh_runs_the_standard_set_and_lists_changes(self):
        self.cli("refresh", "--days", "14")
        db = sqlite3.connect(self.db)
        db.execute("INSERT INTO searchdata_site_impression VALUES ('2026-12-01',?,'red shoes',0,'gbr','WEB','DESKTOP',120,5,360.0)", (SITE,))
        db.execute("INSERT INTO searchdata_url_impression VALUES ('2026-12-01',?,'https://example.com/a','q',0,0,'gbr','WEB','DESKTOP',100,4,300.0)", (SITE,))
        db.commit(); db.close()
        r = self.cli("refresh", "--days", "14")
        self.assertIn("Changes since refresh-2026-11-30-WEB-14d", r.stdout)
        root = next(pathlib.Path(self.out).glob("refresh-2026-12-01-WEB-14d-example.com-*"))
        self.assertEqual(len([d for d in root.iterdir() if d.is_dir()]), 6)
        summary = (root / "SUMMARY.md").read_text()                       # BUG-1222: one line per report, with and without alerts
        for name in ("overview", "contribution", "query_classes", "reach", "outlier_days", "weekly"):
            self.assertRegex(summary, rf"(?m)^- {name}: \d+ rows")


class ReviewFixes(unittest.TestCase):
    """One test per finding of the independent review of the playbooks and runner."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db")); cls.cfg = dict(CFG, sqlite_db=str(t / "h.db"))
        cls.cfg_path = str(t / "config.json"); pathlib.Path(cls.cfg_path).write_text(json.dumps(cls.cfg)); cls.out = str(t / "runs")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, *args):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", *args, "--config", self.cfg_path, "--out", self.out, "--json"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return "\n".join(t for t, _s in json.loads(r.stdout.strip().splitlines()[-1])["findings"])

    def test_an_update_window_without_data_is_not_measured_not_zero(self):
        t = self.ask("update_impact", "--start", "2026-10-01", "--end", "2026-12-20")   # data ends 30 Nov; core 16 Dec ongoing
        self.assertIn("core update 2026-12-16..ongoing", t)
        self.assertRegex(t, r"core update 2026-12-16\.\.ongoing[^\n]*not measured")
        self.assertNotRegex(t, r"core update 2026-12-16\.\.ongoing[^\n]*\+0\.00")

    def test_update_window_is_not_clipped_and_flags_overlapping_before_days(self):
        from toolkit.reports import plan_update_windows
        plan = {l: (a, b) for l, a, b in plan_update_windows(self.cfg, "2026-11-20", "2026-11-30", "previous", {})}
        a, b = next(v for l, v in plan.items() if l.startswith("core update 2026-11-10..2026-11-24"))
        self.assertEqual((str(a[0]), str(b[1])), ("2026-11-10", "2026-11-09"))   # whole rollout; before = days before it
        lab = [l for l, *_ in plan_update_windows(self.cfg, "2026-12-01", "2026-12-10", "previous", {}) if l.startswith("spam")][0]
        self.assertIn("overlap core 2026-11-24", lab)

    def test_qualified_table_names_are_not_qualified_twice(self):
        from toolkit import fetch as F
        bq = dict(self.cfg, project="p", dataset="d")
        sql = F.translate((ROOT / "queries/url/url_appearance_breakdown.sql").read_text(), bq, "bigquery")
        self.assertIn("`p.d.searchdata_url_impression`", sql)
        self.assertEqual(sql.count("searchdata_url_impression"), sql.count("`p.d.searchdata_url_impression`"))

    def test_named_excluded_day_does_not_make_a_year_incomplete(self):
        self.cfg_x = dict(self.cfg, exclude_days=["2026-10-20"])
        p = pathlib.Path(self.tmp.name) / "cx.json"; p.write_text(json.dumps(self.cfg_x))
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "yoy_health", "--start", "2026-10-06", "--end", "2026-11-30",
                            "--config", str(p), "--out", self.out, "--json"], cwd=ROOT, capture_output=True, text=True)
        res = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertFalse(any("this year" in x and "missing days" in x for x in res["limits"]), res["limits"])

    def test_bq_text_columns_and_nan_stay_text(self):
        from toolkit.fetch import coerce
        rows = coerce([{"key": "007", "query": "nan", "clicks": "12", "position_sum": "3.5", "x": "inf"}])
        self.assertEqual(rows[0], {"key": "007", "query": "nan", "clicks": 12, "position_sum": 3.5, "x": "inf"})

    def test_an_empty_cell_from_bq_is_no_value(self):
        # bq prints NULL as an empty cell, and a Discover row has no position
        from toolkit.fetch import coerce
        from toolkit.reports import change_rows, derive_ctr_drivers
        rows = coerce([{"key": "", "period": period, "clicks": "4", "impressions": "100", "position_sum": ""} for period in ("now", "prev")])
        self.assertEqual((rows[0]["key"], rows[0]["position_sum"]), ("", None))
        self.assertIsNone(change_rows(rows, "key", {"now": 28, "prev": 28})[0]["position_now"])
        # the position groups are names, so they stay text and in their own order
        raw = coerce([{"bucket": bucket, "period": period, "clicks": "1", "impressions": "9"} for bucket in ("4-5", "2", "1", "anonymised") for period in ("now", "prev")])
        self.assertEqual([row["bucket"] for row in derive_ctr_drivers(raw, {}, None, None, [], {})[0]], ["1", "2", "4-5", "anonymised"])

    def test_discover_never_gets_a_position(self):
        # Discover rows have no position. A missing one must not turn into position 1.00
        from toolkit import dashboard, measures
        from toolkit.findings import Findings, add_headline, ctr_parts
        from toolkit.reports import derive_ctr_drivers, derive_update_window, derive_weekly
        counts = {"clicks": 4, "impressions": 100, "position_sum": None}
        self.assertIsNone(derive_weekly([dict(counts, week_start="2026-11-02", days=7)], {}, None, None, [], {})[0][0]["position"])
        periods = [dict(counts, period=period, segment="s", url="u") for period in ("now", "prev")]
        a, b = ((dt.date(2026, 11, 8), dt.date(2026, 11, 14)), (dt.date(2026, 11, 1), dt.date(2026, 11, 7)))
        rows = derive_update_window(periods, {}, a, b, [], {"searchdata_url_impression": {"now": 7, "prev": 7}})[0]
        self.assertEqual([(row["level"], row["position_now"]) for row in rows], [("segment", None), ("page", None)])
        rows, notes = derive_ctr_drivers([dict(counts, bucket="no position", period=period) for period in ("now", "prev")], {}, None, None, [], {})
        self.assertEqual((rows, ctr_parts(rows)), ([], {})); self.assertIn("can't be split by position", notes[0])
        series = measures.series_of({period: [dict(counts, day="2026-11-02")] for period in ("now", "prev")})
        self.assertIsNone(measures.headline(series, "now", "position"))
        chart, _calendar = measures.aligned(series, {"now": ["2026-11-02"], "prev": ["2026-11-01"]}, {})
        self.assertEqual(chart["now"]["average"]["position"], [None])
        self.assertEqual(dashboard.tile("position", "Average position", "{:.1f}", "{:+.1f}", True, series, "", False, chart), "")
        site = dict.fromkeys(("clicks_per_day_prev", "clicks_per_day_now", "clicks_change_pct", "impressions_per_day_prev", "impressions_per_day_now", "ctr_prev", "ctr_now"), 1)
        findings = Findings("t"); add_headline(findings, {"rows": [dict(site, source_table="searchdata_site_impression", position_prev=None, position_now=None)], "notes": []}, "overview")
        self.assertNotIn("position", findings.items[0][0])

    def test_every_playbook_and_the_dashboard_run_on_discover_without_positions(self):
        folder = pathlib.Path(self.tmp.name) / "discover"; folder.mkdir()
        shutil.copy(self.cfg["sqlite_db"], folder / "d.db")
        with contextlib.closing(sqlite3.connect(folder / "d.db")) as db:
            db.execute("UPDATE searchdata_site_impression SET search_type = 'DISCOVER', sum_top_position = NULL")
            db.execute("UPDATE searchdata_url_impression SET search_type = 'DISCOVER', sum_position = NULL"); db.commit()
        (folder / "c.json").write_text(json.dumps(dict(self.cfg, sqlite_db=str(folder / "d.db"))))
        for command in (["ask", "diagnose"], ["ask", "traffic_change"], ["dashboard"], ["run", "weekly"]):
            with self.subTest(command=command):
                done = subprocess.run([sys.executable, "-m", "toolkit.run", *command, "--start", "2026-11-03", "--end", "2026-11-30", "--search-type", "DISCOVER", "--config", str(folder / "c.json"),
                                       "--out", str(folder)], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr[-500:]); self.assertNotRegex(done.stdout, r"average position (1\.00|None)")
                self.assertEqual("can't be split by position" in done.stdout, command[0] == "ask")
        page = next(folder.glob("*_dashboard/dashboard.html")).read_text()
        self.assertNotIn("Average position", page); self.assertIn("Impressions per day", page)

    def test_the_order_the_database_returns_makes_no_difference(self):
        from toolkit import fetch
        pages = [{"level": "page", "key": f"p{n:02d}", "period": period, "clicks": clicks, "impressions": 100, "position_sum": 0} for n in range(40) for period, clicks in (("now", 1), ("prev", 5))]
        days = [{"source_table": "searchdata_url_impression", "period": period, "days": 28} for period in ("now", "prev")]
        answers = []
        for rows in (pages, pages[::-1], pages[20:] + pages[:20]):
            with mock.patch.object(fetch, "run_sqlite", lambda sql, cfg, rows=rows: (days if "COUNT(DISTINCT data_date)" in sql else rows, None)):
                answers.append(fetch.run_report("movers", self.cfg, "sqlite", "2026-11-03", "2026-11-30")["rows"])
        self.assertEqual([row["key"] for row in answers[0] if row["level"] == "page"], [f"p{n:02d}" for n in range(25)])      # 40 fell as much, 25 are kept
        self.assertEqual(answers[0], answers[1]); self.assertEqual(answers[0], answers[2])
        ranked = [{"query": "b", "impressions": 9}, {"query": "a", "impressions": 5}]
        self.assertEqual(fetch.in_order(ranked, "SELECT query FROM t GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 500"), ranked)

    def test_record_refuses_a_loose_date(self):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "record", "--start", "2026-1-1", "--end", "2026-01-07",
                            "--config", self.cfg_path, "--out", self.out], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


class FindingsAsData(unittest.TestCase):
    """A program reads a finding's figures, so each number in them has to be the one in the sentence."""

    def test_every_figure_of_the_headline_is_in_its_sentence(self):
        from toolkit.findings import Findings, add_headline
        row = {"source_table": "searchdata_site_impression", "clicks_per_day_prev": 1236.14, "clicks_per_day_now": 1030.36, "clicks_change_pct": -16.6,
               "impressions_per_day_prev": 18715.8, "impressions_per_day_now": 18385.6, "ctr_prev": 0.066, "ctr_now": 0.056, "position_prev": 6.48, "position_now": 6.89}
        findings = Findings("t"); add_headline(findings, {"rows": [row], "notes": []}, "overview")
        self.assertEqual(findings.figures("headline"), {name: value for name, value in row.items() if name != "source_table"})
        for value in findings.figures("headline").values():
            self.assertIn(str(value), findings.items[0][0])

    def test_every_playbook_saves_a_name_and_figures_for_each_finding(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(folder / "demo")], cwd=ROOT, check=True, capture_output=True)
            from toolkit.playbooks import PLAYBOOKS
            for playbook in PLAYBOOKS:
                with self.subTest(playbook=playbook):
                    (folder / "moves.csv").write_text("old,new\nhttps://example.com/a,https://example.com/new\n")
                    done = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", playbook, "--start", "2026-11-03", "--end", "2026-11-30", "--json", *(["--file", str(folder / "moves.csv")] if playbook == "migration" else []),
                                           "--config", str(folder / "demo" / "config.json"), "--out", str(folder / playbook)], cwd=ROOT, check=True, capture_output=True, text=True)
                    said = json.loads(done.stdout.strip().splitlines()[-1])
                    no_nan = lambda text: self.fail(f"{text} is not JSON")
                    saved = json.loads((pathlib.Path(said["saved"]) / "findings.json").read_text(), parse_constant=no_nan)["findings"]
                    self.assertEqual([[f["text"], f["source"]] for f in saved], said["findings"])
                    self.assertEqual([{"name": f["name"], "figures": f["figures"]} for f in saved], said["data"])
                    names = {f["name"]: f["figures"] for f in saved}
                    for name, column in (("clicks_test", "clicks_per_day_now"), ("headline", "clicks_per_day_now"), ("weekly", "weeks"), ("reach_previous", "pages_now")):
                        if name in names:
                            self.assertTrue(names[name][column])


if __name__ == "__main__":
    unittest.main()
