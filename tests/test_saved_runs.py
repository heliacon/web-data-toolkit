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


if __name__ == "__main__":
    unittest.main()
