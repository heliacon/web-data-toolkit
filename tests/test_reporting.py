"""The monthly report, several sites on one page, picking the pages of a test, and the alerts that aren't about a page group."""
import contextlib
import csv
import datetime as dt
import io
import json
import os
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "site"))

from toolkit import demo, newtest, pages, run, sites, watching  # noqa: E402
from toolkit.charts import tiles  # noqa: E402
from toolkit.config import load_config  # noqa: E402
import showcase  # noqa: E402

SECRET = "https://hooks.example.com/T00/very-secret"


class Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.made = pathlib.Path(cls.tmp.name, "made"); cls.made.mkdir()
        for make in (showcase.make_growth, showcase.make_test, showcase.make_files):
            make(cls.made)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.out = pathlib.Path(tempfile.mkdtemp(dir=self.tmp.name))

    def go(self, *words, code=None):
        """What a command prints. code is the exit code it has to end with."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            if code is None:
                run.main([*words, "--out", str(self.out)])
            else:
                with self.assertRaises(SystemExit) as end:
                    run.main([*words, "--out", str(self.out)])
                self.assertEqual(end.exception.code, code, printed.getvalue()[-600:])
        return printed.getvalue()

    def refused(self, *words):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as end:
            run.main([*words, "--out", str(self.out)])
        return str(end.exception)

    def copy(self, site="growth", **changes):
        """A config of its own on the same data, so a test can change it."""
        cfg = json.loads((self.made / f"{site}.json").read_text())
        cfg.update(changes)
        path = self.out / f"{site}-copy.json"; path.write_text(json.dumps(cfg))
        return str(path)


class Monthly(Examples):
    def test_the_figures_are_the_ones_in_the_data(self):
        config = str(self.made / "growth.json")
        said = self.go("ask", "monthly_report", "--month", "2026-10", "--config", config)
        cfg = load_config(config)
        with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
            per_day = lambda first, last, days: db.execute("SELECT SUM(clicks) FROM searchdata_site_impression WHERE data_date BETWEEN ? AND ? AND search_type='WEB'", (first, last)).fetchone()[0] / days
            now, before = per_day("2026-10-01", "2026-10-31", 31), per_day("2026-08-31", "2026-09-30", 31)
        self.assertIn(f"Clicks went from {round(before, 2):,} to {round(now, 2):,} a day", said)
        folder = next(self.out.glob("*_ask-monthly_report"))
        with open(next(folder.glob("*_monthly_numbers")) / "result.csv", newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        site = next(row for row in rows if row["what"] == "site" and "before" in row["against"])
        self.assertEqual(float(site["clicks_per_day_now"]), round(now, 2)); self.assertEqual(site["source"], "overview")
        self.assertEqual(sum(row["what"] == "winner" for row in rows), 3); self.assertEqual(sum(row["what"] == "loser" for row in rows), 3)
        self.assertIn("doesn't show a cause", said)
        self.assertRegex(said.split("## Findings")[0], r"In these dates: .*update.*doesn't show a cause")
        page = (folder / "report.html").read_text()
        self.assertLess(page.index("id='contribution'"), page.index("<details class=behind>")); self.assertLess(page.index("<details class=behind>"), page.index("id='overview'"))
        for report in ("overview", "query_classes", "movers"):                 # each source is a link to the table it came from
            self.assertIn(f"id={report}", page.replace("'", "").replace('"', "")); self.assertIn(f"href=#{report}", page.replace("'", "").replace('"', ""))

    def test_every_number_is_the_one_in_the_report_it_names(self):
        config = str(self.made / "growth.json")
        self.go("ask", "monthly_report", "--month", "2026-10", "--config", config)
        folder = next(self.out.glob("*_ask-monthly_report"))
        with open(next(folder.glob("*_monthly_numbers")) / "result.csv", newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual({row["what"] for row in rows}, {"site", "brand", "page group", "winner", "loser"})
        keys = {"overview": ("source_table", lambda _name: "searchdata_site_impression"), "query_classes": ("query_class", str), "contribution": ("segment", str), "movers": ("key", str)}
        source = {}
        for compare in ("previous", "yoy"):
            for report in keys:
                source[report, compare] = run.run_report(report, load_config(config), "sqlite", "2026-10-01", "2026-10-31", compare, "WEB", [])["rows"]
        for row in rows:
            column, wanted = keys[row["source"]]
            found = next(one for one in source[row["source"], "yoy" if "last year" in row["against"] else "previous"] if one[column] == wanted(row["name"]) and one.get("level") in (None, "page"))
            for name in ("clicks_per_day_now", "clicks_per_day_prev", "clicks_change_per_day", "clicks_change_pct", "impressions_per_day_now", "ctr_now", "position_now", "position_prev"):
                self.assertEqual(row[name], "" if found.get(name) is None else str(found[name]), (row["what"], row["name"], name))
        pages = [one for one in source["movers", "previous"] if one["level"] == "page"]
        best = lambda sign: [one["key"] for one in sorted(pages, key=lambda one: (-sign * one["clicks_change_per_day"], one["key"]))[:3]]
        self.assertEqual([row["name"] for row in rows if row["what"] == "winner"], best(1)); self.assertEqual([row["name"] for row in rows if row["what"] == "loser"], best(-1))
        said = json.loads((folder / "findings.json").read_text())
        other = next(one for one in source["query_classes", "previous"] if one["query_class"] == "non-brand")
        self.assertIn(f"Clicks without your brand went from {other['clicks_per_day_prev']:,} to {other['clicks_per_day_now']:,} a day ({other['clicks_change_pct']:+}%)", (folder / "FINDINGS.md").read_text())
        names = [one["name"] for one in (said["findings"] if isinstance(said, dict) else said)]
        self.assertEqual((names.count("month_total"), names.count("month_non_brand"), names.count("month_winners"), names.count("month_losers"), names.count("page_to_work_on")), (2, 2, 1, 1, 3))
        # the summary has the result of the test beside the change, and not only the finding further down
        total = next(one for one in said["findings"] if one["name"] == "month_total" and one["figures"]["against"] == "previous")
        self.assertRegex(total["figures"]["tested"], "normal day-to-day variation|too few days")
        self.assertIn(total["figures"]["tested"], total["text"]); self.assertTrue(any(line.endswith(f"against the days before. {total['figures']['tested']}") for line in said["summary"]), said["summary"])

    def month_of(self, start, end, daily, breaks=()):
        """The monthly report on a made-up site where each day has daily(day) clicks."""
        from toolkit import demo
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); demo.make_history(t / "d.db")
            cfg = demo.demo_config(t / "d.db"); cfg["known_breaks"] = list(breaks)
            with contextlib.closing(sqlite3.connect(t / "d.db")) as db:
                columns = {table: [row[1] for row in db.execute(f"PRAGMA table_info({table})")] for table in ("searchdata_site_impression", "searchdata_url_impression")}
                for table, names in columns.items():
                    sample = dict(zip(names, db.execute(f"SELECT * FROM {table} WHERE search_type = 'WEB' AND is_anonymized_query = 0 LIMIT 1").fetchone()))
                    db.execute(f"DELETE FROM {table}")
                    for n in range(120):
                        day = dt.date(2026, 6, 1) + dt.timedelta(n)
                        row = {**sample, "data_date": str(day), "clicks": daily(day), "impressions": 10000}
                        db.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(names))})", [row[name] for name in names])
                db.commit()
            (t / "c.json").write_text(json.dumps(cfg))
            with contextlib.redirect_stdout(io.StringIO()):
                run.main(["ask", "monthly_report", "--start", start, "--end", end, "--config", str(t / "c.json"), "--out", str(t / "runs")])
            return json.loads(next((t / "runs").rglob("findings.json")).read_text())

    def test_a_month_with_other_weekdays_is_not_called_a_fall(self):
        # BUG-1321: every weekday is 2% up in August, which has more weekend days than July
        daily = lambda day: round((200 if day.weekday() > 4 else 1000) * (1.02 if day.month == 8 else 1)) + day.day % 3
        said = self.month_of("2026-08-01", "2026-08-31", daily)
        line = said["summary"][0]
        self.assertIn("Clicks fell from", line); self.assertRegex(line, r"With the same weekdays compared, clicks rose by \d+\.\d a day, which is more than normal")
        self.assertNotIn("That's more than normal", line)
        four_weeks = self.month_of("2026-08-03", "2026-08-30", daily)["summary"][0]
        self.assertNotIn("different weekdays", four_weeks)
        broken = self.month_of("2026-08-01", "2026-08-31", daily, [{"date": "2026-08-10", "end": "2026-08-12", "what": "A test", "affects": ["clicks"]}])["summary"][0]
        self.assertIn("Clicks can't be compared", broken); self.assertNotIn("normal day-to-day", broken)
        self.assertIn("can't be tested on these dates", " ".join(self.month_of("2026-08-01", "2026-08-03", daily)["summary"]))

    def test_a_month_is_the_whole_month_and_nothing_else(self):
        config = str(self.made / "growth.json")
        self.assertIn("2026-09-01..2026-09-30", self.go("ask", "visibility", "--month", "2026-09", "--config", config))
        for month in ("2026-13", "2026-9", "October"):
            self.assertIn("month", self.refused("ask", "monthly_report", "--month", month, "--config", config).lower())

    def test_a_number_across_a_known_fault_has_no_change_on_its_tile(self):
        row = {f"{name}_{when}": value for name, values in (("clicks_per_day", (10, 8)), ("impressions_per_day", (100, 50)), ("ctr", (.1, .16)), ("position", (5, 6))) for when, value in zip(("now", "prev"), values)}
        self.assertEqual(tiles([row]).count("against"), 4)
        drawn = tiles([row], {"impressions", "ctr", "position"})
        self.assertEqual((drawn.count("not compared"), drawn.count("against"), "+25.0%" in drawn, "100.0%" in drawn), (3, 1, True, False))

    def test_the_alert_script_in_the_guide(self):
        """Run as cron does, with stand-ins for the pull, the check and the notification."""
        script = re.search(r"```\n(#!/bin/sh.*?)```", (ROOT / "docs" / "search-console-alerts.md").read_text(encoding="utf-8"), re.S)[1]
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            for path, text in (("check-search.sh", script), (".venv/bin/python3", '#!/bin/sh\ncase "$1" in basic*) exit $PULL;; *) echo checked; exit $CHECK;; esac\n'), ("bin/osascript", '#!/bin/sh\necho "$2"\n'), ("GSC-setup/x", "")):
                (folder / path).parent.mkdir(parents=True, exist_ok=True); (folder / path).write_text(text); (folder / path).chmod(0o755)
            for pull, check, title in (("0", "0", ""), ("0", "3", "Search alerts"), ("0", "1", "didn't finish"), ("1", "0", "didn't finish")):
                said = subprocess.run(["/bin/sh", "check-search.sh"], cwd=folder, env={"PATH": f"{folder}/bin:/usr/bin:/bin", "PULL": pull, "CHECK": check}, capture_output=True, text=True)
                self.assertEqual((said.stderr, bool(said.stdout), title in said.stdout), ("", bool(title), True), (pull, check))
                self.assertEqual("checked" in (folder / "runs" / "latest.txt").read_text(), pull == "0")

    def test_what_the_figures_leave_out(self):
        """The level, the days that aren't there yet and a fault in Google's data, so that every number can be defended."""
        config = str(self.made / "growth.json"); cfg = load_config(config)
        said = self.go("ask", "monthly_report", "--month", "2026-11", "--config", config)
        with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
            everything = db.execute("SELECT SUM(clicks) FROM search_totals_daily WHERE data_date BETWEEN '2026-11-01' AND '2026-11-29' AND search_type='WEB'").fetchone()[0] / 29
        self.assertEqual(said.count(f"Search Console itself shows {everything:,.0f} clicks a day"), 2)                # in short and in the findings
        self.assertIn("up to 2026-11-29, so the last day of the month isn't in it", said)
        first = said.split("## In short")[1].strip().splitlines()[0]                             # BUG-1313: before the change it's about
        self.assertEqual(first, "- This is for 1 to 29 November 2026. The last day of the month isn't in it.")
        last_year = next(line for line in said.splitlines() if "against the same weekdays last year" in line and "without" not in line)
        self.assertIn("Impressions can't be compared", last_year); self.assertRegex(said, r"known break in the data \(2025-05-13 to 2026-04-27\)")
        self.assertIn("more than normal day-to-day variation", said); self.assertNotRegex(said, r": about [\d,]+ more clicks a month")
        self.assertNotIn("of the month", self.go("ask", "monthly_report", "--month", "2026-10", "--config", config))

    def without_page_days(self, name, first, last):
        path, db = self.copy(), self.out / f"{name}.db"; shutil.copy(load_config(path)["sqlite_db"], db)
        with contextlib.closing(sqlite3.connect(db)) as open_db, open_db:
            open_db.execute("DELETE FROM searchdata_url_impression WHERE data_date BETWEEN ? AND ?", (first, last))
        return self.copy(sqlite_db=str(db))

    def test_a_month_with_hardly_any_page_data_keeps_the_site_and_names_no_page(self):
        """BUG-1378: the site table and the page table have their own days, and one of them can be there without the other."""
        in_short = lambda config: self.go("ask", "monthly_report", "--month", "2026-11", "--config", config).split("## In short")[1].split("## Findings")[0]
        whole = in_short(str(self.made / "growth.json"))
        site = [line for line in whole.splitlines() if "a day" in line and "more clicks" not in line]
        self.assertEqual(len(site), 4); self.assertEqual(whole.count("more clicks a month"), 3); self.assertNotIn("withheld", whole)
        for name, first, last, there in (("one", "2026-11-02", "2026-11-29", 1), ("none", "2026-11-01", "2026-11-29", 0), ("fourteen", "2026-11-15", "2026-11-29", 14)):
            with self.subTest(name):
                said = in_short(self.without_page_days(name, first, last))
                self.assertEqual([line for line in said.splitlines() if "a day" in line], site)
                self.assertIn(f"Page data for {there} of 29 days. Monthly opportunities withheld.", said)
                self.assertNotIn("more clicks a month", said); self.assertNotIn("no estimate", said)
        said = self.go("ask", "monthly_report", "--month", "2026-11", "--config", self.without_page_days("before", "2026-10-03", "2026-10-30"))
        self.assertIn("Page data for 1 of 29 days in the days before. The pages that gained and lost most are withheld.", said)
        self.assertIn("more clicks a month", said); self.assertNotIn("Pages that gained most", said)
        self.assertIn("what to look at next is without one of its reports: fading_pages couldn't be worked out", said)

    def test_a_day_missing_inside_the_month_is_in_the_summary(self):
        path, db = self.copy(), self.out / "gap.db"; shutil.copy(load_config(path)["sqlite_db"], db)
        with contextlib.closing(sqlite3.connect(db)) as open_db, open_db:
            open_db.execute("DELETE FROM searchdata_site_impression WHERE data_date IN ('2026-10-10', '2026-10-11')")
        cfg = json.loads(pathlib.Path(path).read_text()); cfg["sqlite_db"] = str(db); pathlib.Path(path).write_text(json.dumps(cfg))
        for month, first in (("2026-10", "- This is for 1 to 31 October 2026. There's data on 29 of these 31 days."), ("2026-09", None)):
            said = self.go("ask", "monthly_report", "--month", month, "--config", path).split("## In short")[1].strip().splitlines()[0]
            self.assertEqual(said, first) if first else self.assertNotIn("This is for", said)

    def test_the_line_with_the_days_adds_up(self):
        from toolkit.monthly import long_days
        self.assertEqual([long_days("2026-11-01", end) for end in ("2026-11-01", "2026-11-29")], ["1 November 2026", "1 to 29 November 2026"])
        path, db = self.copy(), self.out / "gap.db"; shutil.copy(load_config(path)["sqlite_db"], db)
        with contextlib.closing(sqlite3.connect(db)) as open_db, open_db:
            open_db.execute("DELETE FROM searchdata_site_impression WHERE data_date IN ('2026-10-10', '2026-09-10')")
        cfg = json.loads(pathlib.Path(path).read_text()); cfg["sqlite_db"] = str(db); pathlib.Path(path).write_text(json.dumps(cfg))
        said = self.go("ask", "monthly_report", "--month", "2026-10", "--exclude", "2026-10-12", "--config", path).split("## In short")[1].strip().splitlines()[0]
        for month, more, text in (("2025-08", (), "- This is for 1 to 31 August 2025. There's data on 28 of these 31 days."),            # the first month has nothing before it
                                  ("2026-08", ("--exclude", "2026-08-12,2026-08-13"), "- This is for 1 to 31 August 2026. You left out 2 days.")):
            self.assertEqual(self.go("ask", "monthly_report", "--month", month, *more, "--config", path).split("## In short")[1].strip().splitlines()[0], text)
        self.assertIn("1 to 31 October 2026. There's data on 29 of these 30 days, not counting the day you left out. The days before that it's compared with have data on", said)

    def test_discover_has_a_total(self):
        path, db = self.copy(), self.out / "d.db"; shutil.copy(load_config(path)["sqlite_db"], db)
        with contextlib.closing(sqlite3.connect(db)) as open_db, open_db:
            open_db.execute("DELETE FROM searchdata_site_impression"); open_db.execute("DELETE FROM searchdata_url_impression WHERE data_date < '2026-09-01'")
            open_db.execute("UPDATE searchdata_url_impression SET search_type = 'DISCOVER', query = '', is_anonymized_query = 0")
            now, prev = (open_db.execute("SELECT SUM(clicks) FROM searchdata_url_impression WHERE data_date BETWEEN ? AND ?", dates).fetchone()[0] / 31 for dates in (("2026-10-01", "2026-10-31"), ("2026-08-31", "2026-09-30")))
        cfg = json.loads(pathlib.Path(path).read_text()); cfg["sqlite_db"] = str(db); pathlib.Path(path).write_text(json.dumps(cfg))
        said = self.go("ask", "monthly_report", "--month", "2026-10", "--search-type", "DISCOVER", "--config", path)
        self.assertRegex(said, rf"Clicks went from [\d,.]+ to {round(now, 2):,} a day")
        self.assertIn("isn't tested for Discover", said); self.assertNotIn("searchdata_site_impression", said)
        with mock.patch.object(run.watching, "LATE", 10 ** 6):
            self.assertIn("pulls: nothing found", self.go("alerts", "--alert-drop", "90", "--also", "pulls", "--search-type", "DISCOVER", "--end", "2026-11-29", "--config", path))
            with contextlib.closing(sqlite3.connect(db)) as open_db, open_db:
                open_db.execute("DELETE FROM searchdata_url_impression WHERE data_date = '2026-11-20'")
            self.assertIn("pulls: 2026-11-20", self.go("alerts", "--alert-drop", "90", "--also", "pulls", "--search-type", "DISCOVER", "--end", "2026-11-29", "--config", path, code=3))
        self.go("dashboard", "--start", "2026-10-01", "--end", "2026-10-28", "--group", "guides", "--search-type", "DISCOVER", "--config", path)
        self.assertIn("no data", self.refused("refresh", "--search-type", "GOOGLE_NEWS", "--config", path))
        for command in (("refresh",), ("dashboard",), ("sites", "--configs", path)):
            self.assertIn("the local copy only has it by page", self.refused(*command, "--search-type", "DISCOVER", *(() if command[0] == "sites" else ("--config", path))))

    def test_an_alert_is_new_once_whatever_the_refresh_between_checked(self):
        path = self.copy(); said = []
        for also in ("pulls", "falls", "pulls"):
            with contextlib.suppress(SystemExit), contextlib.redirect_stdout(io.StringIO()) as out:
                run.main(["refresh", "--also", also, "--config", path, "--out", str(self.out / "again")])
            said.append(out.getvalue())
        self.assertIn("ALERT NEW pulls", said[0]); self.assertIn("ALERT ONGOING pulls", said[2]); self.assertNotIn("ALERT NEW pulls", said[2])

    def test_a_linked_config_and_null_in_notify(self):
        path = pathlib.Path(self.copy(notify={"webhook": None, "name": None})); link = path.with_name("link.json"); link.symlink_to(path)
        self.go("event", "add", "--date", "2026-11-12", "--what", "new menu", "--config", str(link))
        self.assertTrue(link.is_symlink()); self.assertIn("new menu", path.read_text()); self.assertIn('"webhook": null', path.read_text())

    def test_a_test_that_ran_is_in_it(self):
        path = self.copy(tests=[{"name": "short titles", "start": "2026-10-10", "end": "2026-10-20", "groups": {}}, {"name": "older one", "start": "2026-01-10", "end": "2026-02-20", "groups": {}}])
        said = self.go("ask", "monthly_report", "--month", "2026-10", "--config", path)
        self.assertIn("short titles, from 2026-10-10 to 2026-10-20", said); self.assertNotIn("older one", said)


class Sites(Examples):
    def test_each_site_has_its_own_dates_and_a_bad_one_stops_nothing(self):
        missing = str(self.out / "nothing.json")
        said = self.go("sites", "--configs", f"{self.made / 'growth.json'},{self.made / 'titles.json'},{missing}")
        folder = next(self.out.glob("*_sites"))
        page = (folder / "sites.html").read_text()
        self.assertEqual(page.count("<svg"), 2); self.assertEqual(page.count("Not measured"), 1); self.assertIn(str(folder / "sites.html"), said)
        self.assertLess(page.index("Not measured"), page.index("<svg"))         # the worst news comes first
        links = [part.split("'")[0] for part in page.split("<a href='")[1:]]
        self.assertEqual(len(links), 2)
        for link in links:
            self.assertTrue((folder / link).is_file(), link)
        self.assertIn("no site could be measured", self.refused("sites", "--configs", missing))

    def test_a_late_pull_a_gap_and_an_odd_day(self):
        cfg = load_config(str(self.made / "growth.json"))
        new = self.out / "gap.db"; shutil.copy(cfg["sqlite_db"], new); cfg["sqlite_db"] = str(new)
        with contextlib.closing(sqlite3.connect(new)) as db, db:
            for table in ("searchdata_site_impression", "searchdata_url_impression"):
                db.execute(f"DELETE FROM {table} WHERE data_date = '2026-11-11'")
            db.execute("UPDATE searchdata_site_impression SET clicks = clicks * 6 WHERE data_date = '2026-11-18'")
        row, series, odd = sites.one_site(cfg, "sqlite", 28, "WEB", today=dt.date(2026, 12, 9))
        self.assertEqual((row["last_day"], row["days_behind"], row["late"], row["missing_days"], odd), ("2026-11-29", 10, "yes", 1, ["2026-11-18"]))
        self.assertIsNone(dict(series)["2026-11-11"])                            # a gap and never a zero
        self.assertEqual(sites.line(series, odd).count("<polyline"), 2)
        self.assertEqual(sites.one_site(cfg, "sqlite", 28, "WEB", today=dt.date(2026, 12, 2))[0]["late"], "no")

    def test_the_figures_of_a_site_are_the_ones_in_its_data(self):
        cfg = load_config(str(self.made / "growth.json"))
        row, series, _odd = sites.one_site(cfg, "sqlite", 28, "WEB", today=dt.date(2026, 12, 1))
        with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
            clicks = dict(db.execute("SELECT data_date, SUM(clicks) FROM searchdata_site_impression WHERE search_type='WEB' GROUP BY 1"))
        day = lambda ago: str(dt.date(2026, 11, 29) - dt.timedelta(days=ago))
        now, before = (sum(clicks[day(ago)] for ago in span) / 28 for span in (range(28), range(28, 56)))
        self.assertEqual((row["start"], row["end"]), ("2026-11-02", "2026-11-29")); self.assertEqual(series, [(day(ago), clicks[day(ago)]) for ago in range(27, -1, -1)])
        self.assertEqual((row["clicks_per_day_now"], row["clicks_per_day_prev"], row["clicks_change_pct"]), (round(now, 1), round(before, 1), round(100 * (now - before) / before, 1)))

    def test_the_line_goes_from_zero_to_the_most(self):
        drawn = sites.line([("2026-11-01", 0), ("2026-11-02", 5), ("2026-11-03", 10)], ["2026-11-02"])
        self.assertIn("points='4.0,46.0 120.0,26.0 236.0,6.0'", drawn); self.assertIn("cx=120.0 cy=26.0 r=4", drawn)
        self.assertNotIn("cx=4.0", drawn)

    def test_the_worst_site_is_first(self):
        base = {"last_day": "2026-11-29", "days_behind": 2, "late": "no", "missing_days": 0, "clicks_per_day_now": 5.0, "odd_days": 0, "which_odd_days": "", "problem": ""}
        found = [(dict(base, site=name, **more), [("2026-11-29", 5)], [], None) for name, more in
                 (("up", {"clicks_change_pct": 9.0}), ("down", {"clicks_change_pct": -9.0}), ("late", {"clicks_change_pct": 50.0, "late": "yes", "days_behind": 9}), ("new", {"clicks_change_pct": None, "odd_days": None}), ("broken", {"problem": "gone", "clicks_change_pct": None}))]
        page = pathlib.Path(sites.page(found, str(self.out))).read_text()
        self.assertEqual(sorted(("up", "down", "late", "new", "broken"), key=lambda name: page.index(f"<th scope=row>{name}")), ["broken", "late", "down", "new", "up"])
        self.assertIn("(9 days ago)", page); self.assertIn("nothing to compare", page); self.assertIn("too few days to say", page); self.assertIn("▼ -9.0%", page)

    def test_what_to_look_at_and_which_config(self):
        cfg = load_config(str(self.made / "growth.json"))
        new = self.out / "fall.db"; shutil.copy(cfg["sqlite_db"], new); cfg["sqlite_db"] = str(new)
        look = lambda **more: sites.one_site(cfg, "sqlite", 28, "WEB", today=dt.date(2026, 12, 1), **more)[0]
        whole = look()["clicks_per_day_now"]
        self.assertNotEqual(look(exclude=["2026-11-27"])["clicks_per_day_now"], whole)
        with contextlib.closing(sqlite3.connect(new)) as db, db:
            db.execute("UPDATE searchdata_site_impression SET clicks = clicks / 3 WHERE data_date >= '2026-11-02'")
        self.assertEqual(look()["look_at"], "clicks fell more than normal")
        with contextlib.closing(sqlite3.connect(new)) as db, db:
            db.execute("DELETE FROM searchdata_site_impression WHERE data_date < '2026-10-31'")
        self.assertIn("only 2 of the 28 days before have data", look()["look_at"])
        self.go("sites", "--configs", f"{self.made / 'growth.json'},{self.made / 'titles.json'}")
        page = next(self.out.glob("*_sites/sites.html")).read_text()
        self.assertIn("growth.json", page); self.assertIn("titles.json", page)                    # both are for one property

    def test_a_name_is_text_and_never_markup(self):
        row = {"site": "<script>x</script>", "problem": "no <b>data</b>", "late": "", "clicks_change_pct": None}
        page = pathlib.Path(sites.page([(row, [], [], None)], str(self.out))).read_text()
        self.assertNotIn("<script>x", page); self.assertNotIn("<b>data", page)


class NewTest(Examples):
    def pick(self, start="2026-12-07", group=None, most=None, name="t", kind="titles", cfg=None, excluded=()):
        return newtest.pick(cfg or load_config(str(self.made / "growth.json")), "sqlite", kind, start, group, most, name, "WEB", list(excluded))

    def test_the_two_groups_are_alike_and_have_no_page_in_common(self):
        rows, notes, entry, _sql, _windows = self.pick()
        changed, unchanged = (set(entry["groups"][name]) for name in ("changed", "unchanged"))
        self.assertEqual(len(changed), len(unchanged)); self.assertGreaterEqual(len(changed), newtest.LEAST); self.assertFalse(changed & unchanged)
        self.assertEqual([{one for one, _other in entry["pairs"]}, {other for _one, other in entry["pairs"]}], [changed, unchanged]); self.assertEqual(len(entry["pairs"]), len(changed))
        self.assertNotIn("https://www.example.com/", changed | unchanged)
        clicks = {name: [row["clicks_per_day"] for row in rows if row["group"] == name] for name in ("changed", "unchanged")}
        for one, other in zip(sorted(clicks["changed"]), sorted(clicks["unchanged"])):       # the pairs are next to each other in size
            self.assertLess(abs(one - other), 0.5 * max(one, other) + 1)
        self.assertEqual(self.pick()[2], entry)                                             # the same name picks the same pages
        self.assertNotEqual(self.pick(name="another")[2]["groups"], entry["groups"])
        self.assertTrue(any("range of about" in note for note in notes))

    def test_the_dates_the_metric_and_the_wait_are_the_ones_in_the_guide(self):
        guide = (ROOT / "docs" / "page-tests.md").read_text()
        words = {"ctr": "CTR", "position": "Position", "clicks": "Clicks"}
        for kind, (metric, weeks, _advice) in newtest.KINDS.items():
            self.assertIn(f"| `{kind}` | {words[metric]} | {weeks} weeks |", guide)
        rows, notes, entry, _sql, windows = self.pick(kind="links")
        self.assertEqual((entry["main_metric"], entry["weeks"], entry["start"], entry["control"]), ("position", 8, "2026-12-07", "unchanged"))
        self.assertTrue(any("not before 2027-02-01, which is 8 full weeks" in note for note in notes)); self.assertTrue(any("home page is left out" in note for note in notes))
        self.assertEqual({name: tuple(map(str, days)) for name, days in windows.items()}, {"after": ("2026-11-02", "2026-11-29"), "before": ("2026-10-05", "2026-11-01")})
        with contextlib.closing(sqlite3.connect(load_config(str(self.made / "growth.json"))["sqlite_db"])) as db:
            one = rows[0]; clicks = db.execute("SELECT SUM(clicks) FROM searchdata_url_impression WHERE url = ? AND search_type='WEB' AND data_date BETWEEN '2026-11-02' AND '2026-11-29'", (one["url"],)).fetchone()[0]
        self.assertAlmostEqual(one["clicks_per_day"], clicks / 28, delta=.01)

    def test_one_missing_day_does_not_hide_the_noise_range(self):
        cfg, note = load_config(str(self.made / "growth.json")), lambda notes: next(one for one in notes if "noise range" in one or "too little data" in one)
        whole = self.pick(cfg=cfg)
        self.assertNotIn("days that can be compared", note(whole[1]))
        for day in ("2026-10-10", "2026-11-20"):                                             # in either half
            some = self.pick(cfg=cfg, excluded=[day])
            self.assertIn("noise range", note(some[1])); self.assertIn("from the 27 of 28 days", note(some[1]))
        self.assertEqual(self.pick(cfg=cfg, excluded=["2026-10-10"])[2], whole[2])           # and the pages are the same
        self.assertIn("20 of 28 days can be compared", note(self.pick(cfg=cfg, excluded=[f"2026-10-{day:02d}" for day in range(10, 18)])[1]))

    def test_a_test_that_ends_on_the_day_still_holds_its_pages(self):
        cfg = load_config(str(self.made / "growth.json"))
        first = self.pick(most=10, name="first", cfg=cfg)[2]
        for end, left_out in (("2026-12-07", True), ("2026-12-06", False)):
            cfg["tests"] = [dict(first, end=end)]
            self.assertEqual(any("20 pages are left out" in note for note in self.pick(name="second", cfg=cfg)[1]), left_out)

    def test_pages_are_picked_before_the_change_and_never_twice(self):
        with self.assertRaisesRegex(ValueError, "before they're changed"):
            self.pick(start="2026-11-29")
        with self.assertRaisesRegex(ValueError, "no page group"):
            self.pick(group="nothing")
        cfg = load_config(str(self.made / "growth.json"))
        first = self.pick(most=10, name="first", cfg=cfg)[2]
        cfg["tests"] = [first]
        second = self.pick(name="second", cfg=cfg)
        used = lambda entry: {url for group in entry["groups"].values() for url in group}
        self.assertFalse(used(first) & used(second[2])); self.assertTrue(any("20 pages are left out" in note for note in second[1]))
        with self.assertRaisesRegex(ValueError, "already"):
            self.pick(name="first", cfg=cfg)
        cfg["tests"] = [dict(first, end="2026-11-30")]                            # one that's over gives its pages back
        self.assertTrue(used(first) & used(self.pick(name="second", cfg=cfg)[2]))

    def test_only_write_changes_the_config_and_the_result_can_be_read(self):
        path = self.copy()
        before = pathlib.Path(path).read_text()
        words = ("test", "new", "--kind", "refresh", "--start", "2026-12-07", "--group", "shop", "--config", path)
        self.assertIn("nothing was changed", self.go(*words)); self.assertEqual(pathlib.Path(path).read_text(), before)
        saved = json.loads(next(self.out.glob("*test_new*/test.json")).read_text())
        self.go(*words, "--write")
        now, then = json.loads(pathlib.Path(path).read_text()), json.loads(before)
        self.assertEqual(now.pop("tests"), [*then.pop("tests", []), saved]); self.assertEqual(now, then)
        self.assertTrue(all("/shop/" in url for group in saved["groups"].values() for url in group))
        pages.test_config(load_config(path), saved["name"], pages.load_page_data(load_config(path)))
        self.assertIn("--pairs needs to be", self.refused(*words, "--label", "x", "--pairs", "3"))


class Outcomes(Examples):
    def name(self, path):
        return json.loads(pathlib.Path(path).read_text())["tests"][0]["name"]

    def test_the_orders_are_compared_like_the_clicks(self):
        path = str(self.made / "titles.json")
        with_orders = self.go("test", self.name(path), "--config", path)
        self.assertRegex(with_orders, r"conversions"); self.assertRegex(with_orders, r"revenue")
        bare = json.loads(pathlib.Path(path).read_text()); bare.pop("files")
        plain = self.out / "plain.json"; plain.write_text(json.dumps(bare))
        without = self.go("test", self.name(path), "--config", str(plain))
        self.assertNotIn("conversions", without)
        rows = lambda text: [line for line in text.splitlines() if "\tclicks\t" in line or "\tctr\t" in line]
        self.assertEqual(rows(with_orders), rows(without))                       # the file changes nothing about the search figures

    def test_a_file_that_covers_half_of_it_is_left_out_and_says_so(self):
        cfg = json.loads((self.made / "titles.json").read_text())
        source = pathlib.Path(self.made, os.path.basename(cfg["files"]["outcomes"]))
        lines = source.read_text().splitlines()
        half = self.out / "half.csv"; half.write_text("\n".join([lines[0], *(line for line in lines[1:] if "2026-10-05" <= line[:10])]))
        path = self.copy("titles", files={"outcomes": str(half)})
        said = self.go("test", self.name(path), "--config", path)
        sold = [line.split("\t") for line in said.splitlines() if "\tconversions\t" in line]                   # in the table without a figure, so nobody takes it for no sales
        self.assertEqual([(row[4:12], row[13]) for row in sold], [([""] * 8, "not compared")] * 2)
        self.assertIn("CHECK: conversions aren't compared, because the file with them doesn't go from", said)


class Alerts(Examples):
    def rows(self, reports, names=("pulls", "index", "falls"), today=dt.date(2026, 12, 1)):
        def fake(name, start, end):
            if isinstance(reports.get(name), BaseException):
                raise reports[name]
            return {"rows": reports.get(name, reports.get("daily_both", []) if name == "daily_segments" else [])}
        return watching.look(list(names), fake, "2026-11-29", today)

    def days(self, *without):
        return [{"period": "now", "day": str(dt.date(2026, 11, 2) + dt.timedelta(days=n))} for n in range(28) if str(dt.date(2026, 11, 2) + dt.timedelta(days=n)) not in without]

    def test_what_is_an_alert_and_what_is_not(self):
        dropped = {"what": "dropped out", "page": "https://a/x", "checked_before": "2026-11-10", "checked_now": "2026-11-20", "state_now": "Crawled", "clicks": 4}
        fading = {"kind": "fading", "page": "https://a/y", "last_year_clicks_per_day": 5, "biggest_drop": "2026-10-01", "clicks_per_day_peak": 9, "clicks_per_day_now": 2}
        rows, _notes = self.rows({"daily_both": self.days("2026-11-10"), "index_changes": [dropped, dict(dropped, what="came in", page="https://a/z")],
                                  "fading_pages": [fading, dict(fading, page="https://a/1", biggest_drop="2026-03-01"), dict(fading, page="https://a/2", kind="seasonal"), dict(fading, page="https://a/3", last_year_clicks_per_day=None)]})
        self.assertEqual([(row["check"], row["subject"]) for row in rows], [("pulls", "2026-11-10"), ("index", "https://a/x"), ("falls", "https://a/y")])
        self.assertEqual(self.rows({"daily_both": self.days()}, ["pulls"], dt.date(2026, 12, 4))[0], [])
        self.assertEqual(self.rows({"daily_both": self.days()}, ["pulls"], dt.date(2026, 12, 5))[0][0]["subject"], "the last day")

    def test_the_dates_each_check_looks_at(self):
        asked = {}

        def fake(name, start, end):
            asked[name] = (start, end)
            return {"rows": [{"period": "now", "day": f"{day} 00:00:00"} for day in ("2026-11-02", "2026-11-04")] if name.startswith("daily_") else []}
        rows, _notes = watching.look(["pulls", "index", "falls"], fake, "2026-11-29", dt.date(2026, 12, 1), excluded=["2026-11-06"])
        self.assertEqual((asked["daily_both"], asked["index_changes"]), (("2026-11-02", "2026-11-29"),) * 2)
        gone = [row["subject"] for row in rows]
        self.assertEqual((gone[:3], len(gone)), (["2026-11-03", "2026-11-05", "2026-11-07"], 25))

    def test_gaps_at_the_start_and_in_the_pages_alone(self):
        early, whole = [f"2026-11-0{n}" for n in range(2, 9)], self.days()
        subjects = lambda reports: [row["subject"] for row in self.rows(reports, ["pulls"])[0]]
        self.assertEqual(subjects({"daily_both": [{"period": "prev", "day": "2026-10-20"}, *self.days(*early)], "daily_segments": self.days(*early)}), early)
        self.assertEqual(subjects({"daily_both": self.days(*early)}), [])                      # a new site starts somewhere
        self.assertEqual(subjects({"daily_both": whole, "daily_segments": self.days("2026-11-12")}), ["2026-11-12, pages"])

    def test_a_check_that_was_not_made_has_its_own_exit_code(self):
        path = self.copy()
        with mock.patch.object(run.watching, "look", return_value=([], ["CHECK: index wasn't checked: x"])):
            self.go("alerts", "--alert-drop", "90", "--also", "index", "--config", path, code="CHECK: index wasn't checked: x")
        self.assertIn("without --alert-drop no page group is an alert", self.go("alerts", "--config", path))
        self.assertIn("leave out --start and --end", self.refused("refresh", "--end", "2026-11-20", "--config", path))

    def test_the_site_is_not_one_of_its_page_groups(self):
        row = lambda name, alert=True: {"segment": name, "alert": alert}
        self.assertEqual(run.fallen([row("(all)"), row("shop"), row("guides", False)]), (1, True))
        self.assertIn("1 page group below", watching.message({}, 1, [], True)); self.assertIn("the whole site below", watching.message({}, 0, [], True))

    def test_the_address_is_in_no_error(self):
        for address in ("https://h.invalid/SECRET TOKEN", "https://h.invalid:SECRET/x", "https://[SECRET/x", "https://h.invalid/SECRET\u00e9", "https:///SECRET"):
            with self.subTest(address), self.assertRaises(SystemExit) as said:
                watching.notify({"notify": {"webhook": address}}, 1, [])
            self.assertNotIn("SECRET", str(said.exception))
        sent = mock.Mock(); sent.open.side_effect = watching.http.client.InvalidURL(SECRET)
        self.assertNotIn("very-secret", watching.notify(self.CFG, 1, [], sent))
        self.assertIn("notify must be an object", self.refused("alerts", "--config", self.copy(notify="https://x")))

    def test_the_config_keeps_who_can_read_it_and_its_empty_entries(self):
        path = self.copy(watchlist=None, stats={"alpha": None}); os.chmod(path, 0o600)
        self.go("event", "add", "--date", "2026-11-12", "--what", "new templates", "--config", path)
        saved = json.loads(pathlib.Path(path).read_text())
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600); self.assertEqual((saved["watchlist"], saved["stats"], saved["site_events"][-1]["what"]), (None, {"alpha": None}, "new templates"))

    def test_the_second_time_an_alert_is_not_new(self):
        path = self.copy()
        with mock.patch.object(run.watching, "LATE", -10000):
            self.assertIn("ALERT NEW pulls: the last day", self.go("refresh", "--config", path, "--also", "pulls", code=3))
            for _again in range(2):                                    # with no newer data, and in the same second
                self.assertIn("ALERT ONGOING pulls: the last day", self.go("refresh", "--config", path, "--also", "pulls", code=3))
        self.assertEqual(len(list(self.out.glob("refresh-*"))), 3)

    def test_a_check_that_failed_is_never_a_clean_result(self):
        rows, notes = self.rows({"daily_both": self.days(), "index_changes": SystemExit("no index checks yet")}, ["pulls", "index"])
        self.assertEqual(rows, []); self.assertIn("CHECK: index wasn't checked: no index checks yet", notes); self.assertIn("pulls: nothing found", notes)
        self.assertEqual(watching.chosen("all"), list(watching.CHECKS)); self.assertEqual(watching.chosen(""), [])
        with self.assertRaisesRegex(ValueError, "not 'everything'"):
            watching.chosen("pulls,everything")

    ROWS = [{"check": "index", "subject": "https://www.example.com/private-page", "detail": "it had 4,321 clicks"}]
    CFG = {"site_url": "sc-domain:example.com", "notify": {"webhook": SECRET}}

    def test_the_message_has_counts_in_it_and_nothing_else(self):
        text = watching.message(self.CFG, 2, self.ROWS)
        self.assertEqual(text, "Search alerts: 2 page groups below what was expected, 1 page out of the index. The details are on the computer that runs the toolkit.")
        for word in ("example", "private", "4,321"):
            self.assertNotIn(word, text)
        self.assertIn("Search alerts for my shop:", watching.message(dict(self.CFG, notify={"name": "my shop"}), 1, []))

    def test_it_sends_only_to_https_and_only_when_there_is_something(self):
        sent = mock.Mock()
        self.assertIn("nothing was sent", watching.notify(self.CFG, 0, [], sent)); sent.open.assert_not_called()
        for cfg in ({}, {"notify": {"webhook": SECRET.replace("https", "http")}}, {"notify": {"webhook": "file:///etc/hosts"}}):
            with self.assertRaises(SystemExit) as refused:
                watching.notify(cfg, 1, [], sent)
            self.assertNotIn("very-secret", str(refused.exception))
        sent.open.assert_not_called()
        for error in (urllib.error.URLError(f"no route to {SECRET}"), urllib.error.HTTPError(SECRET, 404, "gone", {}, None), TimeoutError(SECRET)):
            sent.open.side_effect = error
            said = watching.notify(self.CFG, 1, self.ROWS, sent)
            self.assertIn("couldn't be sent", said); self.assertNotIn("very-secret", said)

    def test_a_redirect_is_not_followed(self):
        asked = []

        class Moved(BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append(self.path); self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(307); self.send_header("Location", "/elsewhere"); self.send_header("Content-Length", "0"); self.end_headers()
            do_GET = do_POST

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Moved); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        real = watching.urllib.request.build_opener(watching.Stay)
        plain = mock.Mock(open=lambda request, timeout: real.open(watching.urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/hook", request.data), timeout=timeout))
        self.assertIn("(307)", watching.notify(self.CFG, 1, self.ROWS, plain)); self.assertEqual(asked, ["/hook"])

    def test_refresh_says_which_are_new(self):
        path = self.copy()
        words = ("refresh", "--config", path, "--also", "pulls")
        with mock.patch.object(run.watching, "LATE", -10000):                      # so the pull is always late
            first = self.go(*words, code=3)
            again = next(self.out.glob("refresh-*")); again.rename(self.out / again.name.replace("2026-11-29", "2026-11-28"))
            second = self.go(*words, code=3)
        self.assertIn("ALERT NEW pulls: the last day", first); self.assertIn("ALERT ONGOING pulls: the last day", second)

    def test_the_other_checks_are_made_when_the_page_groups_cannot_be(self):
        with mock.patch.object(run.monitor, "alerts", side_effect=ValueError("too few days")), mock.patch.object(run.watching, "LATE", -10000):
            said = self.go("alerts", "--alert-drop", "20", "--also", "pulls", "--config", self.copy(), code=3)
        self.assertIn("page groups: too few days", said); self.assertIn("ALERT pulls: the last day", said)
        with mock.patch.object(run.monitor, "alerts", side_effect=ValueError("too few days")):
            self.go("alerts", "--alert-drop", "20", "--also", "falls", "--config", self.copy(), code="too few days")

    def test_nothing_is_sent_unless_you_ask(self):
        path = self.copy(notify={"webhook": SECRET})
        with mock.patch.object(run.watching, "notify") as send, mock.patch.object(run.watching, "LATE", -10000):
            self.go("alerts", "--alert-drop", "20", "--also", "pulls", "--config", path, code=3); send.assert_not_called()
            send.return_value = "sent"
            self.go("alerts", "--alert-drop", "20", "--also", "pulls", "--notify", "--config", path, code=3); send.assert_called_once()


class SameAnswer(unittest.TestCase):
    """What goes into a command and comes out of it is the same whichever way it's given."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.folder = pathlib.Path(tmp.name); self.path = self.folder / "demo.db"
        demo.make_history(str(self.path)); self.cfg = demo.demo_config(self.path)

    def sql(self, text):
        with contextlib.closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(text)

    def go(self, *words, **changes):
        """(exit code, the JSON)."""
        config = self.folder / "c.json"; config.write_text(json.dumps(dict(self.cfg, **changes))); printed, code = io.StringIO(), 0
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
            try:
                run.main([*words, "--config", str(config), "--out", str(self.folder / "runs"), "--json"])
            except SystemExit as end:
                code = end.code
        return code, json.loads(printed.getvalue()) if printed.getvalue() else None

    def test_a_day_left_out_is_left_out_of_alerts_and_impact_too(self):
        self.sql("UPDATE searchdata_url_impression SET clicks = 90 WHERE data_date = '2026-11-30'")
        event = [{"date": "2026-11-10", "what": "Launch", "kind": "site"}]
        for words, code in ((("alerts", "--end", "2026-11-30", "--alert-drop", "10"), 3), (("impact", "--start", "2026-11-10", "--end", "2026-11-10", "--impact-days", "21"), 0)):
            option, setting = self.go(*words, "--exclude", "2026-11-30", site_events=event), self.go(*words, site_events=event, exclude_days=["2026-11-30"])
            self.assertEqual((option[0], setting[0]), (code, code)); self.assertEqual(option[1]["rows"], setting[1]["rows"])
            self.assertNotEqual(option[1]["rows"], self.go(*words, site_events=event)[1]["rows"])

    def test_the_other_checks_of_alerts_leave_the_day_out_too(self):
        job = run.Job(mock.Mock(also="falls"), None)
        job.cfg, job.engine, job.search_type, job.excluded = self.cfg, "sqlite", "WEB", ["2026-11-29", "2026-11-30"]
        with mock.patch.object(run, "run_report", return_value={"rows": []}) as made:
            run.more_checks(job, "2026-11-30", None)
        self.assertEqual({tuple(call.args[7]) for call in made.call_args_list}, {("2026-11-29", "2026-11-30")})

    def weekends(self, factor, since):
        """Quiet weekends, and every day the same factor higher or lower from a date."""
        self.sql(f"""UPDATE searchdata_site_impression SET impressions = 10000, clicks = CASE WHEN strftime('%w', data_date) IN ('0','6') THEN 200 ELSE 1000 END WHERE query = 'red shoes';
                     UPDATE searchdata_site_impression SET clicks = ROUND(clicks * {factor}) WHERE data_date >= '{since}' AND query = 'red shoes'""")

    def test_a_site_fell_when_the_same_weekdays_fell(self):
        look = lambda end: sites.one_site(self.cfg, "sqlite", 30, "WEB", end, dt.date(2026, 12, 1))[0]
        self.weekends(1.02, "2026-08-01"); up = look("2026-08-30")                  # two more weekend days than the 30 days before
        self.assertLess(up["clicks_change_pct"], 0); self.assertAlmostEqual(up["clicks_change_matched_pct"], 2, delta=.3); self.assertEqual(up["look_at"], "")
        self.weekends(.98, "2026-08-31"); down = look("2026-09-29")
        self.assertGreater(down["clicks_change_pct"], 0); self.assertAlmostEqual(down["clicks_change_matched_pct"], -2, delta=.3); self.assertEqual(down["look_at"], "clicks fell more than normal with the same weekdays compared")
        self.assertEqual([row["site"] for row, *_rest in sorted([(dict(up, site="up"),), (dict(down, site="down"),)], key=sites.worst_first)], ["down", "up"])
        page = pathlib.Path(sites.page([(down, [("2026-09-29", 5)], [], None)], str(self.folder))).read_text()
        self.assertIn(f"▲ +{down['clicks_change_pct']}%", page); self.assertIn(f"▼ {down['clicks_change_matched_pct']}% with the same weekdays", page)

    def test_a_portfolio_forecast_is_as_long_as_the_one_of_a_site(self):
        words = ("forecast", "--days", "7", "--start", "2025-01-01", "--end", "2026-11-30")
        one, many = self.go("run", *words)[1], self.go("portfolio", *words, "--configs", str(self.folder / "c.json"))[1]
        self.assertEqual([row["to"] for row in one["rows"]], [row["to"] for row in many["rows"]]); self.assertEqual(one["rows"][-1]["clicks"], many["rows"][-1]["clicks"])
        self.assertIn("; 7 days ahead", many["label"]); self.assertEqual(json.loads((pathlib.Path(many["saved"]) / "manifest.json").read_text())["options"]["days"], 7)

    def test_a_dropped_page_without_page_data_has_no_clicks_figure(self):
        row = {"what": "dropped out", "page": "/a", "state_now": "Not found (404)", "checked_before": "2026-11-01", "checked_now": "2026-11-29"}
        said = lambda clicks: next(watching.dropped(lambda *_: {"rows": [dict(row, clicks=clicks)]}, "2026-11-30"))[2]
        self.assertIn("its clicks aren't known", said(None)); self.assertNotIn("None", said(None)); self.assertIn("It had 0 clicks", said(0))

    def test_the_json_of_alerts_has_the_other_checks_and_what_wasnt_checked(self):
        found = [{"check": "falls", "subject": "https://example.com/a", "detail": "from 9 to 1"}]
        with mock.patch.object(run.watching, "look", return_value=(found, ["CHECK: index wasn't checked: no data", "falls: 1 found"])):
            code, said = self.go("alerts", "--alert-drop", "90", "--also", "all")
        self.assertEqual((code, said["also"], said["unchecked"]), (3, found, ["index wasn't checked: no data"]))
        code, said = self.go("alerts", "--alert-drop", "90")
        self.assertEqual((code, "also" in said, said["unchecked"]), (0, False, []))
        with mock.patch.object(run.monitor, "alerts", side_effect=ValueError("too few days")), mock.patch.object(run.watching, "look", return_value=([], [])):
            code, said = self.go("alerts", "--alert-drop", "90", "--also", "pulls")
        self.assertEqual((code, said["unchecked"]), ("too few days", ["page groups: too few days"]))
        self.assertNotIn("also", self.go("run", "movers", "--start", "2026-11-03", "--end", "2026-11-30")[1])


if __name__ == "__main__":
    unittest.main()
