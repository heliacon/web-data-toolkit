"""Saved runs and the commands that read them again: whose history a refresh looks at, what a recorded period proves, which options a command
uses, and whether the SQL that's shown or saved is the SQL that gave the numbers."""
import contextlib
import datetime as dt
import io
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
from toolkit import demo, fetch, run  # noqa: E402

TABLES = {"searchdata_site_impression": "sum_top_position", "searchdata_url_impression": "sum_position"}
NOVEMBER = ("--start", "2026-11-03", "--end", "2026-11-30")


class Saved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = tempfile.TemporaryDirectory()
        demo.make_history(str(pathlib.Path(cls.made.name, "demo.db")))

    @classmethod
    def tearDownClass(cls):
        cls.made.cleanup()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.folder = pathlib.Path(tmp.name); self.out = self.folder / "runs"

    def site(self, name, site_url=demo.SITE, times=1, last="2026-11-30", **changes):
        """The path of a config with its own copy of the demo history."""
        db = self.folder / f"{name}.db"; shutil.copy(pathlib.Path(self.made.name, "demo.db"), db)
        for table, position in TABLES.items():
            self.sql(name, f"UPDATE {table} SET site_url = '{site_url}', clicks = clicks * {times}, impressions = impressions * {times}, {position} = {position} * {times}; DELETE FROM {table} WHERE data_date > '{last}'")
        path = self.folder / f"{name}.json"; path.write_text(json.dumps(dict(demo.demo_config(db), site_url=site_url, **changes)))
        return str(path)

    def sql(self, name, text):
        with contextlib.closing(sqlite3.connect(self.folder / f"{name}.db")) as db, db:
            db.executescript(text)

    def change(self, path, **changes):
        cfg = json.loads(pathlib.Path(path).read_text()); cfg.update(changes); pathlib.Path(path).write_text(json.dumps(cfg))

    def go(self, *words, config=None):
        """(exit code, what was printed, what the error said)."""
        printed, errors, code = io.StringIO(), io.StringIO(), 0
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(errors):
            try:
                run.main([*words, *(("--config", config) if config else ()), "--out", str(self.out)])
            except SystemExit as end:
                code = end.code if isinstance(end.code, int) else 1
                errors.write("" if isinstance(end.code, int) or end.code is None else str(end.code))
        return code, printed.getvalue(), errors.getvalue()


class AlertHistory(Saved):
    """BUG-1363: a refresh took the last one in the folder for its own, also when that was another property's."""
    def refresh(self, config, *more):
        code, said, error = self.go("refresh", "--days", "28", "--alert-drop", "10", *more, config=config)
        self.assertEqual((code, error), (3, ""))
        return said

    def day_later(self, name, site_url=demo.SITE):
        self.sql(name, "".join(f"CREATE TEMP TABLE t AS SELECT * FROM {table} WHERE data_date = '2026-11-29'; UPDATE t SET data_date = '2026-11-30'; INSERT INTO {table} SELECT * FROM t; DROP TABLE t;" for table in TABLES))

    def test_another_property_in_the_folder_is_not_its_history(self):
        for second in ("2026-11-30", "2026-11-29"):                       # the next day, and the same day
            with self.subTest(second=second):
                shutil.rmtree(self.out, ignore_errors=True)
                self.assertIn("ALERT NEW (all)", self.refresh(self.site("first", "sc-domain:first.example.com", last="2026-11-29")))
                said = self.refresh(self.site("second", "sc-domain:second.example.com", times=10, last=second))
                self.assertIn("ALERT NEW (all)", said); self.assertNotIn("ONGOING", said); self.assertNotIn("Changes since", said)

    def test_the_same_property_goes_on(self):
        mine, other = self.site("mine", last="2026-11-29"), self.site("other", "https://example.com/", times=10, last="2026-11-29")
        self.refresh(mine); self.refresh(other)
        same_day = self.refresh(mine)
        self.assertIn("ALERT ONGOING", same_day); self.assertNotIn("ALERT NEW", same_day); self.assertNotIn("Changes since", same_day)
        self.day_later("mine"); next_day = self.refresh(mine)
        self.assertIn("ALERT ONGOING", next_day); self.assertNotIn("ALERT NEW", next_day)
        self.assertRegex(next_day, r"Changes since refresh-2026-11-29-WEB-28d-example\.com-\w+.* \(same property, search type and length\)")
        self.assertRegex(next_day, r"searchdata_site_impression: clicks/day 10\.71 -> 10\.5;")          # its own figures and not ten times those
        self.assertIn("ALERT NEW (all)", self.go("refresh", "--days", "14", "--alert-drop", "10", config=mine)[1])          # another length

    def test_the_other_checks_have_a_history_for_each_property(self):
        mine, other = self.site("mine"), self.site("other", "https://example.com/")
        with mock.patch.object(run.watching, "LATE", -10000):
            said = [self.go("refresh", "--also", "pulls", config=config)[1] for config in (mine, other, mine)]
        self.assertEqual([("ALERT NEW pulls" in one, "ALERT ONGOING pulls" in one) for one in said], [(True, False), (True, False), (False, True)])

    def test_a_refresh_that_does_not_say_whose_it_is_is_left_out(self):
        mine = self.site("mine", last="2026-11-29"); self.refresh(mine)
        made = next(self.out.glob("refresh-*")); record = json.loads((made / "refresh.json").read_text())
        for broken in (None, "{", "[]", json.dumps({"site_url": demo.SITE}), json.dumps(dict(record, made=5))):
            with self.subTest(broken=broken):
                shutil.copytree(made, self.folder / "kept"); shutil.rmtree(self.out); self.out.mkdir()
                old = self.out / "refresh-2026-11-28-WEB-28d"; shutil.move(str(self.folder / "kept"), old); (old / "refresh.json").unlink()
                if broken is not None:
                    (old / "refresh.json").write_text(broken)
                said = self.refresh(mine)
                self.assertIn("1 earlier refresh in this folder doesn't say which property it is for, so nothing was compared with it", said)
                self.assertIn("ALERT NEW (all)", said); self.assertNotIn("ONGOING", said)
                again = self.refresh(mine)
                self.assertIn("ALERT ONGOING", again); self.assertNotIn("doesn't say which property", again)
                made = next(one for one in self.out.glob("refresh-*") if one != old)

    def test_figures_are_only_compared_when_the_same_days_are_left_out(self):
        mine = self.site("mine", last="2026-11-29"); self.refresh(mine); self.day_later("mine")
        said = self.refresh(mine, "--exclude", "2026-11-12")
        self.assertNotIn("Changes since", said); self.assertIn("nothing was compared with refresh-2026-11-29", said); self.assertIn("ALERT ONGOING", said)
        shutil.rmtree(self.out); self.sql("mine", "".join(f"DELETE FROM {table} WHERE data_date = '2026-11-30';" for table in TABLES))
        self.refresh(mine); self.day_later("mine")
        self.assertIn("Changes since", self.refresh(mine, "--exclude", "2026-11-30"))          # the earlier one didn't have that day

    def test_a_page_group_with_another_meaning_is_new(self):
        mine = self.site("mine"); self.refresh(mine)
        cfg = json.loads(pathlib.Path(mine).read_text()); self.change(mine, segments=dict(cfg["segments"], _note="x"))
        said = self.refresh(mine)
        self.assertIn("ALERT ONGOING (also alerted in", said); self.assertIn("(all)", said); self.assertIn("ALERT NEW depth1", said)

    def test_two_configs_with_other_groups_in_one_folder_keep_their_own_history(self):
        mine = self.site("mine"); other = self.site("other"); cfg = json.loads(pathlib.Path(other).read_text())
        cfg["segments"] = dict(cfg["segments"], order=[*cfg["segments"]["order"], "never"], patterns=dict(cfg["segments"]["patterns"], never="/never-there/")); self.change(other, segments=cfg["segments"])
        groups = [{line.split()[2] for line in self.refresh(one).splitlines() if "ALERT NEW" in line} - {"(all)"} for one in (mine, other, mine, other)]
        self.assertTrue(groups[0]); self.assertTrue(groups[1]); self.assertEqual(groups[2:], [set(), set()])

    def test_the_last_refresh_is_the_last_one_made_wherever_the_clock_stood(self):
        config = self.site("mine"); self.refresh(config)
        record = json.loads(next(self.out.glob("refresh-*/refresh.json")).read_text())
        self.assertEqual(dt.datetime.fromisoformat(record["made"]).utcoffset(), dt.timedelta(0))

    def test_a_refresh_that_stopped_early_does_not_hide_the_one_before(self):
        config = self.site("mine", last="2026-11-28"); self.refresh(config)
        whole = next(self.out.glob("refresh-*")); stopped = self.out / whole.name.replace("2026-11-28", "2026-11-29"); stopped.mkdir()
        record = json.loads((whole / "refresh.json").read_text()); (stopped / "refresh.json").write_text(json.dumps(dict(record, end="2026-11-29")))
        self.day_later("mine"); self.sql("mine", "".join(f"UPDATE {table} SET data_date = '2026-11-30' WHERE data_date = '2026-11-28';" for table in TABLES))
        self.assertIn(f"Changes since {whole.name}", self.refresh(config))

    def test_a_refresh_that_could_not_check_the_groups_does_not_end_the_history(self):
        mine = self.site("mine"); self.refresh(mine)
        with mock.patch.object(run.monitor, "alerts", side_effect=ValueError("too few days")):
            self.assertEqual(self.go("refresh", "--alert-drop", "10", config=mine)[0], 1)
        self.assertNotIn("ALERT NEW", self.refresh(mine))

    def test_names_are_safe_and_each_property_has_its_own(self):
        from toolkit.saved import property_name
        sites = ["sc-domain:example.com", "https://example.com/", "http://example.com/", "https://example.com/shop/", "https://example.com/shop", "https://example.com-shop/", "https://example.com/" + "a" * 300 + "/",
                 "https://example.com/" + "a" * 300 + "b/", "sc-domain:m\u00fcnchen.example", "https://example.com/../../x/", "https://example.com:8080/", "sc-domain:", "https://\u4f8b/"]
        names = [property_name(site) for site in sites]
        self.assertEqual(len(set(name.lower() for name in names)), len(sites))
        for name in names:
            self.assertRegex(name, r"^[a-z0-9][a-z0-9.-]{0,39}-[0-9a-f]{8}$"); self.assertNotIn("..", name)
        config = self.site("deep", "https://example.com/shop/")
        self.refresh(config); folder = next(self.out.iterdir())
        self.assertEqual(folder.parent, self.out); self.assertEqual(json.loads((folder / "refresh.json").read_text())["site_url"], "https://example.com/shop/")

    def test_a_saved_run_is_shown_with_its_own_config(self):
        mine, other = self.site("mine"), self.site("other", "https://example.com/")
        self.go("run", "overview", *NOVEMBER, config=mine); self.go("refresh", config=mine)
        for folder in self.out.iterdir():
            code, _said, error = self.go("render", str(folder), config=other)
            self.assertEqual(code, 1); self.assertIn(f"is about {demo.SITE}", error)
            self.assertEqual(self.go("render", str(folder), config=mine)[0], 0)
            self.assertEqual(self.go("pack", str(folder), config=other)[0], 0)                 # a pack uses no config
        self.go("dashboard", config=mine); made = next(self.out.glob("*_dashboard"))
        self.assertEqual([self.go("dashboard", str(made), config=config)[0] for config in (mine, other)], [0, 1])


class KnownBreaks(Saved):
    """BUG-1370: a portfolio left out a known break in Google's data that the report for one site mentions."""
    BREAK = [{"date": "2026-11-18", "what": "the reporting changed"}]

    def notes(self, *words, config=None):
        code, said, error = self.go(*words, "--json", config=config)
        self.assertIn(code, (0, 3), error); return json.loads(said)

    def test_each_site_keeps_its_own_break(self):
        broken, fine = self.site("broken", known_breaks=self.BREAK), self.site("fine", "https://example.com/", known_breaks=[])
        one = self.notes("run", "overview", *NOVEMBER, config=broken)["notes"]
        many = self.notes("portfolio", "overview", "--configs", f"{broken},{fine}", *NOVEMBER)
        line = "CHECK: known break 2026-11-18: the reporting changed"
        self.assertIn(line, one); self.assertEqual([note for note in many["notes"] if "known break" in note], [f"{demo.SITE}: {line}"])
        self.assertIn(f"{demo.SITE}: {line}", json.loads((pathlib.Path(many["saved"]) / "manifest.json").read_text())["notes"])
        before = self.notes("portfolio", "overview", "--configs", f"{broken},{fine}", "--start", "2026-10-01", "--end", "2026-10-28")
        self.assertNotIn("known break", str(before["notes"]))                       # the dates don't touch it

    def test_the_note_has_the_dates_and_the_numbers(self):
        said = lambda **more: self.notes("portfolio", "overview", "--configs", self.site("a", known_breaks=[dict(self.BREAK[0], **more)]), *NOVEMBER)["notes"]
        self.assertIn(f"{demo.SITE}: CHECK: known break 2026-11-18..2026-11-20: the reporting changed [affects impressions, CTR and position]", said(end="2026-11-20", affects=["impressions", "ctr", "position"]))
        self.assertIn(f"{demo.SITE}: CHECK: known break 2026-11-18: the reporting changed [affects clicks]", said(affects=["clicks"]))

    def test_the_other_commands_that_compare_periods_say_it_too(self):
        event = [{"date": "2026-11-17", "what": "Launch", "kind": "site"}]
        for affects, found in ((None, True), (["clicks"], True), (["impressions"], False)):           # these are only about clicks
            config = self.site("a", site_events=event, known_breaks=[dict(self.BREAK[0], **({"affects": affects} if affects else {}))])
            with self.subTest(affects=affects):
                for words in (("alerts", "--end", "2026-11-21"), ("impact", "--start", "2026-11-17", "--end", "2026-11-17")):
                    self.assertEqual("known break 2026-11-18" in str(self.notes(*words, config=config)["notes"]), found, words)
                site = self.notes("sites", "--configs", config, "--end", "2026-11-30")["rows"][0]
                self.assertEqual("known break 2026-11-18" in site["look_at"], found)
        self.assertNotIn("known break", str(self.notes("alerts", "--end", "2026-09-30", config=self.site("b", known_breaks=self.BREAK))["notes"]))

    def test_a_refresh_says_it_once_and_saves_it_with_each_report(self):
        said = self.go("refresh", config=self.site("a", known_breaks=self.BREAK))[1]
        self.assertEqual(said.count("CHECK: known break 2026-11-18"), 1)
        said = self.go("refresh", "--alert-drop", "90", config=str(self.folder / "a.json"))[1]; self.assertEqual(said.count("CHECK: known break 2026-11-18"), 1)
        shutil.rmtree(self.out); self.go("refresh", config=str(self.folder / "a.json"))
        folder = next(self.out.glob("refresh-*"))
        self.assertEqual({name.parent.name.split("_", 1)[1]: "CHECK: known break" in name.read_text() for name in folder.glob("*/manifest.json")},
                         {"overview": True, "contribution": True, "query_classes": True, "reach": True, "outlier_days": False, "weekly": False})
        shutil.rmtree(self.out); self.assertNotIn("CHECK: known break", self.go("refresh", config=self.site("b", known_breaks=[]))[1])


class KnownPeriods(Saved):
    """BUG-1377: two periods without data had the same totals, and check called that ok."""
    ZERO = {"clicks": 0, "impressions": 0}
    OCTOBER = ("--start", "2026-10-01", "--end", "2026-10-31")

    def recorded(self, config):
        return json.loads(pathlib.Path(config).read_text()).get("known_periods", [])

    def status(self, config):
        code, said, _error = self.go("check", "--json", config=config)
        said = json.loads(said); self.assertEqual(code, {"ok": 0, "changed": 3, "not measured": 1}[said["status"]])
        return [one["status"] for one in said["periods"]]

    def test_a_period_without_data_is_not_recorded(self):
        config = self.site("a")
        code, _said, error = self.go("record", "--start", "2020-01-01", "--end", "2020-01-31", config=config)
        self.assertEqual(code, 1); self.assertIn("the local copy has 2024-11-01 to 2026-11-30", error); self.assertEqual(self.recorded(config), [])
        self.sql("a", "".join(f"DELETE FROM {table} WHERE data_date LIKE '2026-10%';" for table in TABLES))          # a hole in the middle
        code, _said, error = self.go("record", *self.OCTOBER, config=config)
        self.assertEqual(code, 1); self.assertIn("nothing was recorded: there's no WEB data", error); self.assertEqual(self.recorded(config), [])
        self.sql("a", "".join(f"DELETE FROM {table};" for table in TABLES))                                           # an empty database
        code, _said, error = self.go("record", *self.OCTOBER, config=config)
        self.assertEqual(code, 1); self.assertIn("nothing was recorded", error); self.assertEqual(self.recorded(config), [])

    def test_a_period_with_data_is_ok_until_it_changes(self):
        config = self.site("a"); self.assertEqual(self.go("record", *self.OCTOBER, config=config)[0], 0)
        self.assertEqual(self.recorded(config)[0]["days"], {"searchdata_site_impression": 31, "searchdata_url_impression": 31}); self.assertEqual(self.recorded(config)[0]["site_url"], demo.SITE)
        self.assertEqual(self.status(config), ["ok"])
        self.sql("a", "DELETE FROM searchdata_url_impression WHERE data_date LIKE '2026-10%'; DELETE FROM searchdata_site_impression WHERE data_date LIKE '2026-10%'")
        self.assertEqual(self.status(config), ["changed"])
        code, said, error = self.go("check", config=config)
        self.assertEqual(code, 3); self.assertIn("CHANGED", said); self.assertIn("there's no data for these dates now", said); self.assertIn("1 known period(s) changed", error)

    def test_an_empty_record_from_before_proves_nothing(self):
        config = self.site("a"); self.go("record", *self.OCTOBER, config=config); good = self.recorded(config)[0]
        empty = {"label": "old", "start": "2020-01-01", "end": "2020-01-31", "search_type": "WEB", "engine": "sqlite", "totals": {table: self.ZERO for table in TABLES}}
        self.change(config, known_periods=[empty])
        code, said, error = self.go("check", config=config)
        self.assertEqual(code, 1); self.assertRegex(said, "^NOT MEASURED old"); self.assertNotIn("ok  ", said); self.assertIn("1 known period(s) not measured", error)
        older = {name: value for name, value in good.items() if name not in ("days", "site_url")}
        self.change(config, known_periods=[older]); self.assertEqual(self.status(config), ["ok"])                    # without day counts
        self.change(config, known_periods=[older, empty]); self.assertEqual(self.status(config), ["ok", "not measured"])
        older = json.loads(json.dumps(older)); older["totals"]["searchdata_site_impression"]["clicks"] += 1
        self.change(config, known_periods=[older, empty]); self.assertEqual(self.status(config), ["changed", "not measured"])

    def test_measured_zeros_are_a_baseline(self):
        config = self.site("a"); self.sql("a", "".join(f"UPDATE {table} SET clicks = 0, impressions = 0;" for table in TABLES))
        self.go("record", *self.OCTOBER, config=config); self.assertEqual(self.recorded(config)[0]["totals"]["searchdata_url_impression"], self.ZERO)
        self.assertEqual(self.status(config), ["ok"])
        without = [{name: value for name, value in self.recorded(config)[0].items() if name != "days"}]
        self.sql("a", "DELETE FROM searchdata_url_impression WHERE data_date = '2026-10-05'")
        self.assertEqual(self.status(config), ["changed"])                                                             # the sums are still 0
        self.change(config, known_periods=without); self.assertEqual(self.status(config), ["ok"])                     # an old record can't know

    def test_a_source_with_only_pages_is_measured(self):
        config = self.site("a"); self.sql("a", "DELETE FROM searchdata_site_impression")
        code, said, _error = self.go("record", *self.OCTOBER, config=config)
        self.assertEqual(code, 0); self.assertIn("CHECK: searchdata_site_impression has no rows for these dates", said)
        self.assertEqual(self.status(config), ["ok"])
        self.sql("a", "UPDATE searchdata_url_impression SET clicks = clicks + 1 WHERE data_date = '2026-10-05'"); self.assertEqual(self.status(config), ["changed"])

    def test_a_record_for_another_property_is_not_this_ones(self):
        config = self.site("a"); self.go("record", *self.OCTOBER, config=config); other = self.site("b", "https://example.com/", known_periods=self.recorded(config))
        self.assertEqual((self.status(config), self.status(other)), (["ok"], ["not measured"]))

    def test_mcp_passes_it_on(self):
        from toolkit import mcp_server
        config = self.site("a"); self.go("record", *self.OCTOBER, config=config)
        self.assertRegex(mcp_server.call(config, "check", {}), "^ok ")
        self.change(config, known_periods=self.recorded(config) + [{"label": "old", "start": "2020-01-01", "end": "2020-01-31", "search_type": "WEB", "totals": {table: self.ZERO for table in TABLES}}])
        answer = mcp_server.handle(config, {"id": 1, "method": "tools/call", "params": {"name": "check", "arguments": {}}})["result"]
        self.assertTrue(answer["isError"]); text = answer["content"][0]["text"]
        self.assertIn("ok      2026-10-01", text); self.assertIn("NOT MEASURED old", text); self.assertIn("1 known period(s) not measured", text)


class UsedOptions(Saved):
    """BUG-1379: sqlfile took --start, --exclude and --search-type and gave the same numbers as without them."""
    FILE = "queries/site/site_overview.sql"

    def stopped(self, *words, config=None):
        saved = lambda: sorted(self.out.iterdir()) if self.out.exists() else []
        before = saved(); code, said, error = self.go(*words, config=config)
        self.assertEqual((code, said, saved()), (1, "", before), words)
        return error

    def clicks(self, *words, config):
        code, said, error = self.go("sqlfile", self.FILE, *words, "--json", config=config)
        self.assertEqual(code, 0, error); return json.loads(said)["rows"][0]["clicks"]

    def test_a_sql_file_refuses_what_it_cannot_do_and_says_how(self):
        config = self.site("a")
        said = self.stopped("sqlfile", self.FILE, "--start", "2026-11-01", "--end", "2026-11-30", config=config)
        self.assertIn("sqlfile doesn't use --start or --end, because the file has its own dates and filters. Use --set 2026-09-01=2026-11-01 --set 2026-09-30=2026-11-30", said)
        self.assertEqual(self.clicks("--set", "2026-09-01=2026-11-01", "--set", "2026-09-30=2026-11-30", config=config), 15 * 9 + 9 * 21)         # what it says to use
        self.assertEqual(self.clicks(config=config), 450)
        self.assertIn("""Use --set "'WEB'='IMAGE'\"""", self.stopped("sqlfile", self.FILE, "--search-type", "image", config=config))
        self.assertIsNone(self.clicks("--set", "'WEB'='IMAGE'", config=config))
        self.assertIn("doesn't use --exclude, because the file has its own dates and filters. Change a copy of the file", self.stopped("sqlfile", self.FILE, "--exclude", "2026-09-01", config=config))
        self.assertIn("doesn't use --compare", self.stopped("sqlfile", self.FILE, "--compare", "previous", config=config))          # also the value it has anyway
        self.assertIn("'today' is not a YYYY-MM-DD date", self.stopped("sqlfile", self.FILE, "--end", "today", config=config))

    def test_a_file_with_two_periods_names_every_date(self):
        said = self.stopped("sqlfile", "queries/site/comparisons/site_compare_mom.sql", "--start", "2026-11-01", config=self.site("a"))
        self.assertIn("Use --set 2026-08-01=YYYY-MM-DD --set 2026-08-31=YYYY-MM-DD --set 2026-09-01=YYYY-MM-DD --set 2026-09-30=YYYY-MM-DD. Each YYYY-MM-DD is a date of yours", said)

    def test_dates_are_replaced_all_at_once(self):
        config = self.site("a")
        code, said, error = self.go("sqlfile", "queries/site/comparisons/site_compare_mom.sql", "--json", "--set", "2026-08-01=2026-09-01", "--set", "2026-08-31=2026-09-30",
                                    "--set", "2026-09-01=2026-10-01", "--set", "2026-09-30=2026-10-31", config=config)
        row = json.loads(said)["rows"][0]
        self.assertEqual((code, row["clicks_now"], row["clicks_prev"]), (0, 31 * 15 + 300, 450))          # one after the other made both of them October

    def test_a_replacement_that_finds_nothing_is_refused(self):
        self.assertIn("the file doesn't have '2026-09-31'", self.stopped("sqlfile", self.FILE, "--set", "2026-09-31=2026-11-30", config=self.site("a")))

    def test_the_result_says_which_search_type_it_is_about(self):
        config = self.site("a", default_search_type="IMAGE", exclude_days=["2026-09-02"])
        said = json.loads(self.go("sqlfile", self.FILE, "--json", config=config)[1])
        self.assertIn("; search type WEB;", said["label"]); self.assertIn("CHECK: your config is about IMAGE and the file isn't", said["notes"]); self.assertIn("exclude_days in your config are counted here", str(said["notes"]))
        fine = json.loads(self.go("sqlfile", self.FILE, "--json", config=self.site("b"))[1])
        self.assertNotIn("CHECK", str(fine["notes"]))
        self.assertEqual([fetch.search_types_in(text) for text in ("WHERE search_type NOT IN ('DISCOVER', 'GOOGLE_NEWS')", "WHERE search_type IN ('DISCOVER')", "-- search_type = 'WEB'")],
                         [(["DISCOVER", "GOOGLE_NEWS"], True), (["DISCOVER"], False), ([], False)])

    def test_every_sql_file_runs_with_what_it_is_told_to_use(self):
        config, tried = self.site("a"), 0
        cfg = json.loads(pathlib.Path(config).read_text())
        for path in sorted((ROOT / "queries").glob("[su]*/**/*.sql")):
            text = path.read_text(encoding="utf-8")
            days = [swap.replace("--set ", "").strip('"') for swap in fetch.instead(text, "2026-10-01", "2026-10-31", "image")]
            self.assertTrue(days, path); fetch.translate(text, cfg, "sqlite", [day for day in days if "YYYY" not in day]); tried += 1
        self.assertGreater(tried, 30)

    def test_the_other_commands_refuse_too(self):
        config = self.site("a")
        for words, option in ((("refresh", "--compare", "yoy"), "--compare"), (("refresh", "--grouping", "x"), "--grouping"), (("alerts", "--start", "2026-11-01"), "--start"), (("check", "--search-type", "IMAGE"), "--search-type"),
                              (("record", "--start", "2026-10-01", "--end", "2026-10-31", "--exclude", "2026-10-20"), "--exclude"), (("dashboard", "--days", "90"), "--days"), (("ask", "diagnose", *NOVEMBER, "--day", "2026-11-10"), "--day"),
                              (("pages", *NOVEMBER, "--grouping", "x"), "--grouping"), (("list", "--search-type", "IMAGE"), "--search-type")):
            with self.subTest(words=words):
                self.assertIn(f"{words[0]} doesn't use {option}", self.stopped(*words, config=config))
        self.assertEqual(self.go("refresh", "--compare", "previous", config=config)[0], 0)          # what it does anyway

    def test_options_that_change_nothing_are_refused(self):
        config = self.site("mine"); self.change(config, groupings={"section": json.loads(pathlib.Path(config).read_text())["segments"]})
        for words, says in ((("run", "overview", *NOVEMBER, "--grouping", "section"), "overview doesn't use --grouping"),
                            (("sql", "devices", *NOVEMBER, "--grouping", "section"), "devices doesn't use --grouping"),
                            (("run", "daily_segments", *NOVEMBER, "--compare", "yoy"), "daily_segments doesn't use --compare"),
                            (("dashboard", str(self.folder), "--grouping", "section"), "leave out the folder to use --grouping"),
                            (("dashboard", str(self.folder), "--search-type", "image"), "leave out the folder to use --search-type"),
                            (("sql", "overview", *NOVEMBER, "--search-type", "x'y"), "isn't a search type"),
                            (("run", "forecast", *NOVEMBER, "--days", "1000000000"), "too far away")):
            code, _said, error = self.go(*words, config=config)
            self.assertEqual(code, 1, words); self.assertIn(says, error)
        for words in (("run", "contribution", *NOVEMBER, "--grouping", "section"), ("sql", "overview", *NOVEMBER, "--grouping", "section", "--group", "other")):
            self.assertEqual(self.go(*words, config=config)[::2], (0, ""), words)
        code, _said, error = self.go("sites", "--configs", config, "--end", "2026-11-30", "--grouping", "section")
        self.assertEqual((code, error), (0, ""))

    def test_a_file_without_one_search_type_says_what_to_do(self):
        code, _said, error = self.go("sqlfile", str(ROOT / "queries/site/site_search_type_breakdown.sql"), "--search-type", "image", config=self.site("mine"))
        self.assertEqual(code, 1); self.assertIn("Change a copy of the file", error)

    def test_a_damaged_manifest_is_said_in_words(self):
        config = self.site("mine"); self.go("run", "overview", *NOVEMBER, config=config)
        folder = next(self.out.glob("*overview")); (folder / "manifest.json").write_text('{"label": ')
        code, _said, error = self.go("render", str(folder), config=config)
        self.assertEqual(code, 1); self.assertIn("isn't whole", error)

    def test_a_number_that_is_far_too_large_is_said_in_words(self):
        code, _said, error = self.go("refresh", "--days", "999999999999", config=self.site("mine"))
        self.assertEqual(code, 1); self.assertNotIn("Traceback", error); self.assertTrue(error.strip())

    def test_a_report_refuses_an_option_of_another_report(self):
        config = self.site("a")
        for action in ("run", "sql", "portfolio"):
            more = ("--configs", config) if action == "portfolio" else ()
            self.assertIn("overview doesn't use --day: it's for outlier_drivers", self.stopped(action, "overview", *NOVEMBER, "--day", "2026-11-10", *more, config=config))
            self.assertIn("weekly doesn't use --compare: it is about one period", self.stopped(action, "weekly", *NOVEMBER, "--compare", "yoy", *more, config=config))
        self.assertEqual(self.go("run", "outlier_drivers", *NOVEMBER, "--day", "2026-11-10", config=config)[0], 0)
        self.assertEqual(self.go("run", "overview", *NOVEMBER, "--compare", "yoy", config=config)[0], 0)

    def test_the_lists_of_options_are_what_the_reports_read(self):
        """Every report is built with and without each option. Only the ones in the list may differ."""
        cfg = json.loads(pathlib.Path(self.site("a")).read_text()); cfg["query_groups"] = {"one": {"order": ["a"], "patterns": {"a": "red"}}, "two": {"order": ["b"], "patterns": {"b": "shoes"}}}
        nowhere, base = str(self.folder / "nowhere.csv"), {"day": "2026-11-10", "segment": "depth1"}
        differs = {name: set() for name in (*fetch.ONLY_FOR, "compare")}

        def made(report, compare="previous", **more):
            needs = fetch.REPORTS[report].needs
            opts = {**base, **({needs: {"page": "https://example.com/a", "query": "red shoes"}[needs]} if needs else {}), **more}
            try:
                return [[str(part) for part in window] for window in fetch.windows(report, cfg, "bigquery" if report == "appearance" else "sqlite", "2026-06-01", "2026-11-30", compare, "WEB", [], opts)]
            except SystemExit as error:
                return str(error)
        for report in fetch.REPORTS:
            plain = made(report)
            for name, value in (("day", "2026-11-12"), ("segment", "home"), ("years", 1), ("query_grouping", "two")):
                if made(report, **{name: value}) != plain:
                    differs[name].add(report)
            if report not in fetch.ONE_PERIOD and not isinstance(plain, str) and made(report, "yoy") == plain:
                differs["compare"].add(report)
        for name in ("day", "segment", "years", "query_grouping"):
            self.assertEqual(differs[name], set(fetch.ONLY_FOR[name]), name)
        self.assertEqual(differs["compare"], set(fetch.OWN_COMPARISON))
        reads = set()
        for report in fetch.REPORTS:                                          # a report that reads a file fails when it isn't there
            needs = fetch.REPORTS[report].needs
            with contextlib.suppress(SystemExit, ValueError, sqlite3.Error):
                try:
                    fetch.run_report(report, dict(cfg, files={}), "sqlite", "2024-12-01", "2026-11-30", "previous", "WEB", [], {**base, **({needs: {"page": "https://example.com/a", "query": "red shoes"}[needs]} if needs else {}), "file": nowhere})
                except FileNotFoundError:
                    reads.add(report)
                except (SystemExit, ValueError) as error:
                    if "nowhere.csv" in str(error):
                        reads.add(report)
        self.assertLessEqual(reads, set(fetch.ONLY_FOR["file"])); self.assertGreaterEqual(len(reads), 8)
        self.assertEqual(set(fetch.ONLY_FOR["file"]) - reads, {"moved_index"} - reads)          # it needs an index check in the data


class SavedSql(Saved):
    """BUG-1380: the SQL file of a portfolio only said "see each site's run", and a site that failed was still counted."""
    def portfolio(self, *configs, report="overview"):
        code, said, error = self.go("portfolio", report, "--configs", ",".join(configs), *NOVEMBER, "--json")
        self.assertEqual(code, 0, error); said = json.loads(said)
        return said, pathlib.Path(said["saved"]), json.loads((pathlib.Path(said["saved"]) / "manifest.json").read_text())

    def test_the_sql_of_each_site_gives_its_rows(self):
        mine, other = self.site("mine"), self.site("other", "https://example.com/", times=3)
        said, folder, manifest = self.portfolio(mine, other)
        self.assertEqual([one["site_url"] for one in manifest["sites"]], [demo.SITE, "https://example.com/"]); self.assertEqual([one["config"] for one in manifest["sites"]], [mine, other])
        for one in manifest["sites"]:
            sql, cfg = (folder / one["sql"]).read_text(), json.loads(pathlib.Path(one["config"]).read_text())
            clicks = sum(row["clicks"] for row in fetch.run_sqlite(sql, cfg)[0] if row["period"] == "now" and row["source_table"].startswith("searchdata_site"))
            shown = next(row for row in said["rows"] if row["site"] == one["site_url"] and row["source_table"].startswith("searchdata_site"))
            days = one["windows"][0]["days_with_data"]["searchdata_site_impression"]["now"]
            self.assertEqual(round(clicks / days, 2), shown["clicks_per_day_now"]); self.assertIn(one["site_url"], sql); self.assertIn(sql.strip(), (folder / "query.sql").read_text())
        self.assertEqual({path.name for path in folder.glob("query-*")}, {one["sql"] for one in manifest["sites"]}); self.assertEqual([path.name for path in self.out.iterdir()], [folder.name])
        self.assertIn("; 2 of 2 sites measured;", said["label"]); self.assertEqual((said["unchecked"], manifest["not_measured"]), ([], []))

    def test_two_configs_for_one_property_have_a_file_each(self):
        config = self.site("mine"); again = str(self.folder / "again.json"); shutil.copy(config, again); self.change(again, default_search_type="IMAGE")
        self.sql("mine", "".join(f"CREATE TEMP TABLE t AS SELECT * FROM {table} WHERE data_date >= '2026-10-06'; UPDATE t SET search_type = 'IMAGE'; INSERT INTO {table} SELECT * FROM t; DROP TABLE t;" for table in TABLES))
        _said, folder, manifest = self.portfolio(config, again, config, report="daily_both")
        names = [one["sql"] for one in manifest["sites"]]
        self.assertEqual(len(set(names)), 3); self.assertEqual(["'IMAGE'" in (folder / name).read_text() for name in names], [False, True, False])

    def test_a_site_that_failed_is_not_counted(self):
        said, _folder, manifest = self.portfolio(self.site("mine"), str(self.folder / "gone.json"))
        self.assertIn("portfolio overview; 1 of 2 sites measured;", said["label"])
        self.assertRegex(said["notes"][0], r"^CHECK: .*gone\.json: not measured \(no config at"); self.assertRegex(said["unchecked"][0], r"gone\.json")
        self.assertEqual([one["config"] for one in manifest["not_measured"]], [str(self.folder / "gone.json")]); self.assertEqual(len(manifest["sites"]), 1)

    def test_a_site_without_data_is_not_measured(self):
        good, typo = self.site("good"), self.site("typo"); self.change(typo, site_url="sc-domain:exmaple.com")
        code, said, error = self.go("portfolio", "overview", "--configs", f"{good},{typo}", *NOVEMBER, "--json")
        self.assertIn("1 of 2 sites measured", said); self.assertIn("no data for sc-domain:exmaple.com", said)
        code, said, error = self.go("portfolio", "overview", "--configs", good, "--start", "2030-01-01", "--end", "2030-01-28")
        self.assertEqual(code, 1); self.assertIn("no site could be measured", error)

    def test_the_other_tables_over_sites_and_days_save_their_sql_too(self):
        config = self.site("mine", site_events=[{"date": "2026-11-10", "what": "Launch", "kind": "site"}]); cfg = json.loads(pathlib.Path(config).read_text())
        self.go("alerts", config=config); self.go("impact", *NOVEMBER, config=config); self.go("refresh", "--alert-drop", "90", config=config)
        found = [*self.out.glob("*_alerts/query.sql"), *self.out.glob("*_impact/query.sql"), *self.out.glob("refresh-*/*_alerts/query.sql")]
        code, said, error = self.go("sites", "--configs", f"{config},{self.folder / 'gone.json'}", "--json")
        self.assertEqual(code, 0, error); said = json.loads(said); folder = pathlib.Path(said["saved"])
        self.assertIn("1 of 2 sites measured", said["label"]); found += [folder / one["sql"] for one in json.loads((folder / "manifest.json").read_text())["sites"]]
        self.assertEqual(len(found), 4)
        for path in found:
            queries = path.read_text().split("\n;\n"); self.assertGreaterEqual(len(queries), 1 if "impact" in str(path) else 2, path)
            self.assertTrue(all(fetch.run_sqlite(sql, cfg)[0] for sql in queries[:1]), path)


class Preview(Saved):
    """BUG-1381: sql asked for the file that --file gave, and could show another query than the one that runs."""
    def setUp(self):
        super().setUp()
        self.near, self.far = self.folder / "links.csv", self.folder / "other.csv"
        self.near.write_text("source,target\nhttps://example.com/a,https://example.com/a/b\n"); self.far.write_text("source,target\nhttps://example.com/a/b,https://example.com/a\n")

    def preview(self, *words, config):
        code, said, error = self.go("sql", *words, "--json", config=config)
        self.assertEqual(code, 0, error); return json.loads(said)

    def test_the_file_on_the_command_line_counts_in_both(self):
        config = self.site("a"); words = ("orphan_pages", *NOVEMBER)
        for action in ("run", "sql"):
            self.assertIn("add --file", self.go(action, *words, config=config)[2])
            self.assertEqual(self.go(action, *words, "--file", str(self.near), config=config)[0], 0)
        self.change(config, files={"links": str(self.near)})
        pages = lambda *more: [row["page"] for row in json.loads(self.go("run", *words, *more, "--json", config=config)[1])["rows"]]
        self.assertEqual((pages(), pages("--file", str(self.far))), (["https://example.com/a"], ["https://example.com/a/b"]))          # --file wins over the config

    def test_moved_pages_shows_the_query_for_the_file_it_was_given(self):
        """The addresses are in this SQL, so the wrong file would show."""
        in_config, given = self.folder / "one.csv", self.folder / "two.csv"
        in_config.write_text("old,new\nhttps://example.com/configured,https://example.com/a\n"); given.write_text("old,new\nhttps://example.com/spike,https://example.com/a/b\n")
        config = self.site("a", files={"moves": str(in_config)})
        words = ("moved_pages", *NOVEMBER, "--file", str(given))
        ran = json.loads(self.go("run", *words, "--json", config=config)[1])
        self.assertEqual(self.preview(*words, config=config)["queries"][0]["sql"], (pathlib.Path(ran["saved"]) / "query.sql").read_text().strip())

    def test_every_report_shows_the_query_that_it_runs(self):
        config, ran = self.site("a", files={"links": str(self.near), "pages": str(self.near)}), 0
        cfg = json.loads(pathlib.Path(config).read_text())
        needs = {"page": ("--page", "https://example.com/a"), "query": ("--query", "red shoes")}
        only = {"outlier_drivers": ("--day", "2026-10-20"), "segment_drill": ("--segment", "depth1"), "forecast": ("--days", "9"), "seasonality": ("--years", "2")}
        for report, spec in fetch.REPORTS.items():
            dates = ("--start", "2025-10-01", "--end", "2026-11-30") if report in ("forecast", "fading_pages", "rising_topics") else ("--start", "2026-10-01", "--end", "2026-11-30")
            words = (report, *dates, *needs.get(spec.needs, ()), *only.get(report, ()))
            for more in ((), ("--device", "DESKTOP", "--brand", "non-brand", "--exclude", "2026-11-05")):
                asked, runner = [], fetch.run_sqlite
                with mock.patch.object(fetch, "run_sqlite", lambda sql, cfg: asked.append(sql) or runner(sql, cfg)):
                    if self.go("run", *words, *more, config=config)[0]:
                        continue
                with self.subTest(report=report, more=more):
                    shown = [query[name] for query in self.preview(*words, *more, config=config)["queries"] for name in ("sql", "every_day_sql", "days_sql") if name in query]
                    self.assertEqual(shown, asked); ran += 1
        self.assertGreater(ran, 60); self.assertEqual(cfg["site_url"], demo.SITE)

    def test_the_text_for_the_shell_gives_the_same_rows(self):
        config = self.site("a"); cfg = json.loads(pathlib.Path(config).read_text()); words = ("query_classes", *NOVEMBER)
        said = self.go("sql", *words, config=config)[1]; exact = self.preview(*words, config=config)["queries"][0]["sql"]
        self.assertIn("(?i)", exact); self.assertNotIn("(?i)", said)
        shell = said.split("each period\n")[1].split(";\n")[0]
        self.assertEqual(fetch.run_sqlite(shell, cfg), fetch.run_sqlite(exact, cfg))

    def test_the_engine_on_the_command_line_counts_in_both(self):
        config = self.site("a", project="p", dataset="d")
        self.assertEqual(fetch.with_options("overview", json.loads(pathlib.Path(config).read_text()), "bigquery", "web")["engine"], "bigquery")
        self.assertIn("`p.d.searchdata_site_impression`", self.preview("overview", *NOVEMBER, "--engine", "bigquery", config=config)["queries"][0]["sql"])


class McpScope(Saved):
    """BUG-1382: get_sql had no device, country or other filter, so it showed the SQL for the whole site next to rows for a part of it."""
    DATES = {"start": "2026-10-01", "end": "2026-11-30"}

    def setUp(self):
        super().setUp()
        from toolkit import mcp_server
        self.mcp, command = mcp_server, mcp_server.subprocess.run
        quick = mock.patch.object(mcp_server.subprocess, "run", lambda words, **more: command([*words, "--out", str(self.out)], **more))          # not in the checkout
        quick.start(); self.addCleanup(quick.stop)

    def both(self, config, **asked):
        """(the rows, the saved SQL, what get_sql says) for the same arguments."""
        given = {**self.DATES, **asked}
        found = json.loads(self.mcp.call(config, "run_report", given))
        return found, (pathlib.Path(found["saved"]) / "query.sql").read_text().strip(), self.mcp.call(config, "get_sql", given)

    def test_the_sql_is_for_the_same_part_as_the_rows(self):
        config = self.site("a", default_search_type="WEB"); self.sql("a", "UPDATE searchdata_site_impression SET device = 'MOBILE' WHERE query = 'acme shoes'")
        cases = [{"device": "MOBILE"}, {"country": "gbr"}, {"brand": "brand"}, {"group": "depth1"}, {"page": "https://example.com/a"}, {"query": "red shoes"}, {"exclude": "2026-11-05"}, {"search_type": "web", "device": "mobile"}, {"compare": "yoy"}]
        whole = self.both(config, report="overview")[1]
        for asked in cases:
            with self.subTest(asked=asked):
                found, ran, said = self.both(config, report="overview", **asked)
                self.assertTrue(found["rows"]); self.assertIn(ran, said); self.assertNotEqual(ran, whole)
                self.assertIn(str(list(asked.values())[-1]), said.splitlines()[0])
        for report, more in (("outlier_drivers", {"day": "2026-10-20"}), ("segment_drill", {"segment": "depth1"}), ("seasonality", {"years": 2}), ("weekly", {"device": "MOBILE"})):
            with self.subTest(report=report):
                _found, ran, said = self.both(config, report=report, **more)
                for query in ran.split("\n;\n"):
                    self.assertIn(query, said)
        self.assertIn("the days or weeks with data on the whole site", said)

    def test_an_option_that_does_not_fit_is_refused_by_both(self):
        config = self.site("a")
        for tool in ("run_report", "get_sql"):
            for asked, said in (({"report": "overview", "day": "2026-11-10"}, "overview doesn't use --day: it's for outlier_drivers"), ({"report": "weekly", "compare": "yoy"}, "weekly doesn't use --compare"),
                                ({"report": "overview", "device": "PHONE"}, "no device 'PHONE'"), ({"report": "overview", "limit": "5"}, "has no argument 'limit'"), ({"report": "overview", "years": [1]}, "years: the value must be plain text"),
                                ({"report": "overview", "start": "3 November"}, "'3 November' is not a YYYY-MM-DD date"), ({"report": "overview", "days": -5}, "--days needs to be 1 or more")):
                with self.subTest(tool=tool, asked=asked), self.assertRaises(self.mcp.ToolError) as error:
                    self.mcp.call(config, tool, {**self.DATES, **asked})
                self.assertIn(said, str(error.exception))
        self.assertTrue(self.both(config, report="overview")[0]["rows"])

    def test_both_tools_take_the_same_arguments_and_all_of_them_reach_the_command(self):
        takes = {tool["name"]: tool["inputSchema"]["properties"] for tool in self.mcp.TOOLS}
        self.assertEqual(takes["run_report"], takes["get_sql"])
        everything = {name: 3 if kind["type"] == "integer" else "x" for name, kind in takes["get_sql"].items()}
        with mock.patch.object(self.mcp, "cli", return_value='{"label": "", "notes": [], "rows": [], "saved": ""}') as sent:
            for tool in ("run_report", "get_sql"):
                self.mcp.call("c", tool, everything)
        run_words, sql_words = (call.args[1:] for call in sent.call_args_list)
        self.assertEqual((run_words[0], sql_words[0], run_words[1:]), ("run", "sql", sql_words[1:])); self.assertEqual(len([word for word in sql_words if word.startswith("--")]), len(everything) - 1)
        self.assertEqual({name.replace("-", "_") for name in (word[2:] for word in sql_words if word.startswith("--"))} | {"file"}, {"start", "end", "compare", "search_type", "exclude", *run.CHOICES})

    def test_all_rows_are_counted_when_200_are_given(self):
        config = self.site("a"); self.sql("a", "".join(f"INSERT INTO searchdata_url_impression VALUES ('2026-11-05','{demo.SITE}','https://example.com/p{n}','q',0,0,'gbr','WEB','DESKTOP',10,1,30.0);" for n in range(250)))
        found = json.loads(self.mcp.call(config, "run_report", {"report": "page_list", **self.DATES}))
        self.assertEqual((len(found["rows"]), found["rows_total"]), (200, 253))


if __name__ == "__main__":
    unittest.main()
