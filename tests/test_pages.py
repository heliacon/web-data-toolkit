"""The page table, the join on url_key and the page tests."""
import contextlib
import csv
import io
import json
import math
import pathlib
import random
import re
import shlex
import shutil
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from toolkit import demo, outside, pages as P, run as R, fetch as F  # noqa: E402

SITE, HOST = "sc-domain:example.com", "www.example.com"


class UrlKey(unittest.TestCase):
    def test_the_same_page_written_in_different_ways(self):
        for text in ("https://www.example.com/Shoes/red", "http://WWW.Example.com/Shoes/red/", "https://www.example.com:443/Shoes/red#top", "/Shoes/red", "www.example.com/Shoes/red", " https://www.example.com/Shoes/red "):
            self.assertEqual(P.url_key(text, HOST), "www.example.com/Shoes/red", text)
        self.assertEqual(P.url_key("https://example.com/caf\u00e9"), P.url_key("https://example.com/caf%c3%a9"))
        self.assertEqual(P.url_key("https://example.com/"), P.url_key("https://example.com"))

    def test_pages_that_can_be_different_stay_apart(self):
        keys = {P.url_key(text) for text in ("https://www.example.com/a", "https://example.com/a", "https://example.com/A", "https://example.com/a?x=1", "https://example.com/a?x=2", "https://example.com/a%2Fb", "https://example.com/a/b")}
        self.assertEqual(len(keys), 7)


class Site(unittest.TestCase):
    """30 pages, 7 days each side of 8 June 2026. Each has 100 impressions a day. The 10 'new' pages go from 10 to 20 clicks a day."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = pathlib.Path(self.tmp.name)
        self.db_file = self.folder / "pages.db"
        self.urls = [f"https://{HOST}/{'new' if n < 10 else 'old' if n < 20 else 'more'}/{n}" for n in range(30)]
        rows = [(f"2026-06-{day:02d}", SITE, url, "q", 0, 0, "gbr", "WEB", "MOBILE", 100, 20 if "/new/" in url and day >= 8 else 10, 300.0)
                for day in range(1, 15) for url in self.urls]
        with closing(sqlite3.connect(self.db_file)) as db, db:
            db.executescript(demo.schema())
            db.executemany("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        self.cfg = dict(demo.demo_config(self.db_file), host=HOST, segments={"order": ["new"], "patterns": {"new": "/new/"}, "other": "other"})
        self.cfg["tests"] = [{"name": "t", "start": "2026-06-08", "control": "old", "groups": {"new": "/new/", "old": "/old/"}}]

    def tearDown(self):
        self.tmp.cleanup()

    def sql(self, text, rows=()):
        with closing(sqlite3.connect(self.db_file)) as db, db:
            db.executemany(text, rows) if rows else db.execute(text)

    def file(self, lines, **entry):
        (self.folder / "crawl.csv").write_text("\n".join(lines) + "\n")
        self.cfg["page_data"] = [{"name": "crawl", "file": str(self.folder / "crawl.csv"), **entry}]

    def run_it(self, *args, code=None):
        path, out = self.folder / "config.json", io.StringIO()
        path.write_text(json.dumps(self.cfg))
        with contextlib.redirect_stdout(out):
            R.main([*args, "--config", str(path), "--out", str(self.folder / "runs"), "--json"])
        return json.loads(out.getvalue())

    def table(self, *more):
        return self.run_it("pages", "--start", "2026-06-08", "--end", "2026-06-14", *more)

    def pair_up(self, **more):
        """The same pages, with every new page in a pair with an old one."""
        new, old = ([url for url in self.urls if part in url] for part in ("/new/", "/old/"))
        self.cfg["tests"] = [{"name": "t", "start": "2026-06-08", "control": "old", "groups": {"new": new, "old": old}, "pairs": [list(pair) for pair in zip(new, old)], **more}]
        return self.cfg["tests"][0]

    def clicks(self, result):
        return next(row for row in result["rows"] if (row["group"], row["metric"]) == ("new", "clicks"))


class PageReports(Site):
    def test_one_row_for_each_page_with_the_joined_columns(self):
        self.file(["url,words,author", f"http://{HOST}/new/0/,120,ann", "/old/10,300,bob", "/not-in-search,1,cat"])
        result = self.table()
        rows = {row["url_key"]: row for row in result["rows"]}
        self.assertEqual((len(result["rows"]), len(rows)), (30, 30))
        first = rows[f"{HOST}/new/0"]
        self.assertEqual([first[k] for k in ("clicks", "clicks_prev", "impressions", "ctr", "position", "segment", "crawl.words", "crawl.author", "test.t")],
                         [140, 70, 700, .2, 4.0, "new", "120", "ann", "new"])
        self.assertEqual((rows[f"{HOST}/more/29"]["crawl.words"], rows[f"{HOST}/more/29"]["test.t"]), ("", ""))
        self.assertIn("crawl: 2 of its 3 pages are in this Search Console data; 28 of 30 Search Console pages have no row in it", result["notes"])

    def test_two_addresses_of_one_page_are_one_row(self):
        self.sql(f"INSERT INTO searchdata_url_impression VALUES ('2026-06-09','{SITE}','http://{HOST}/new/0#x','q',0,0,'gbr','WEB','MOBILE',50,5,0)")
        result = self.table()
        row = next(row for row in result["rows"] if row["url_key"] == f"{HOST}/new/0")
        self.assertEqual((len(result["rows"]), row["url"], row["clicks"], row["impressions"]), (30, f"https://{HOST}/new/0", 145, 750))
        self.assertIn("1 other addresses", "\n".join(result["notes"]))

    def test_a_comparison_without_data_is_not_a_comparison_with_zero(self):
        self.sql(f"UPDATE searchdata_url_impression SET clicks = 0 WHERE url LIKE '%/old/%'")
        usual = self.table()
        self.assertEqual({(row["days_with_data"], row["days_with_data_prev"]) for row in usual["rows"]}, {(7, 7)})
        self.assertEqual({(row["clicks"], row["clicks_prev"]) for row in usual["rows"] if "/old/" in row["url"]}, {(0, 0)})
        self.sql("DELETE FROM searchdata_url_impression WHERE data_date = '2026-06-03'")
        self.assertEqual({(row["days_with_data"], row["days_with_data_prev"]) for row in self.table()["rows"]}, {(7, 6)})
        self.sql("DELETE FROM searchdata_url_impression WHERE data_date < '2026-06-08'")
        for got in (self.table(), self.table("--by", "test.t")):
            self.assertEqual({(row["days_with_data_prev"], *(row[f"{name}_prev"] for name in ("clicks", "impressions", "clicks_per_day", "ctr", "position"))) for row in got["rows"]}, {(0, None, None, None, None, None)})
            self.assertIn("has data on 0 of 7 days; its columns are empty", got["notes"][0])

    def test_group_by_a_column(self):
        rows = {row["test.t"]: row for row in self.table("--by", "test.t")["rows"]}
        self.assertEqual({key: (row["pages"], row["clicks"], row["clicks_prev"]) for key, row in rows.items()}, {"new": (10, 1400, 700), "old": (10, 700, 700), "(no value)": (10, 700, 700)})
        with self.assertRaisesRegex(SystemExit, "columns: segment, test.t"):
            self.table("--by", "nothing")

    def test_a_column_of_numbers_is_put_into_bands(self):
        self.file(["url,words"] + [f"/{'new' if n < 10 else 'old'}/{n},{n}" for n in range(20)])
        rows = self.table("--by", "crawl.words")["rows"]
        self.assertEqual([(row["crawl.words"], row["pages"]) for row in rows], [("under 5", 5), ("5 to under 10", 5), ("10 to under 15", 5), ("15 or more", 5), ("(no value)", 10)])

    def test_a_ga4_export_joins_as_it_is(self):
        self.file(["# ----------------------------------------", "# Landing page", "# Start date: 20260608", "# ----------------------------------------", "", "Landing page,Sessions,Key events", "/new/0,40,3", "(not set),9,0"],
                  url="Landing page", columns=["Key events"])
        row = next(row for row in self.table()["rows"] if row["url_key"] == f"{HOST}/new/0")
        self.assertEqual((row["crawl.Key events"], row["clicks"]), ("3", 140))

    def test_a_hash_below_the_notes_is_only_text(self):
        self.file(["#,url,title", '1,/new/0,"the', "#1 choice\"", "2,/new/1,plain"])
        rows = {row["url_key"][len(HOST):]: row["crawl.title"] for row in self.table()["rows"] if row["crawl.title"]}
        self.assertEqual({key: " ".join(value.split()) for key, value in rows.items()}, {"/new/0": "the #1 choice", "/new/1": "plain"})

    def test_a_join_that_is_not_clear_is_refused(self):
        self.file(["url,words", "/new/0,1", f"http://{HOST}/new/0/,2"])
        with self.assertRaisesRegex(SystemExit, "1 pages have more than one row with different values"):
            self.table()
        self.file(["url,words", "/new/0,1", f"http://{HOST}/new/0/,1"])               # the same values twice are fine
        self.assertEqual(len(self.table()["rows"]), 30)
        self.file(["address,words", "/new/0,1"])
        with self.assertRaisesRegex(SystemExit, "no column 'url'"):
            self.table()

    def test_the_change_is_measured_against_the_control(self):
        result = self.run_it("test", "t")
        rows = {(row["group"], row["metric"]): row for row in result["rows"]}
        clicks = rows["new", "clicks"]
        self.assertEqual([clicks[k] for k in ("pages", "before", "after", "against_control", "unit", "beyond_chance")], [10, 100.0, 200.0, 100.0, "%", True])
        self.assertLess(clicks["p"], .01)
        self.assertEqual([rows["new", "impressions"][k] for k in ("against_control", "p", "beyond_chance")], [0.0, 1.0, False])
        self.assertEqual((rows["old", "clicks"]["role"], rows["old", "clicks"]["against_control"]), ("control", None))
        self.assertNotIn(("new", "ai_impression_share"), rows)
        with open(ROOT / result["saved"] / "pages.csv") as file:
            listing = list(csv.DictReader(file))
        self.assertEqual({row["group"]: 0 for row in listing}, {"new": 0, "old": 0})
        self.assertEqual((len(listing), listing[0]["url_key"], listing[0]["clicks_after"]), (20, f"{HOST}/new/0", "140"))

    def test_a_fall_everywhere_is_not_an_effect(self):
        self.sql("UPDATE searchdata_url_impression SET clicks = 5 WHERE data_date >= '2026-06-08'")
        clicks = next(row for row in self.run_it("test", "t")["rows"] if (row["group"], row["metric"]) == ("new", "clicks"))
        self.assertEqual((clicks["after"], clicks["against_control"], clicks["beyond_chance"]), (50.0, 0.0, False))

    def test_groups_that_were_already_moving_apart_are_flagged(self):
        early = [(f"2026-05-{day:02d}", SITE, url, "q", 0, 0, "gbr", "WEB", "MOBILE", 100, 5 if "/new/" in url else 10, 300.0) for day in range(25, 32) for url in self.urls]
        self.assertIn("not checked if the groups were already moving apart", "\n".join(self.run_it("test", "t")["notes"]))
        self.sql("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", early)
        result = self.run_it("test", "t")
        self.assertIn("CHECK: before the start the groups were already moving apart on new clicks, new ctr", result["notes"][0])
        self.assertEqual(next(row for row in result["rows"] if (row["group"], row["metric"]) == ("new", "clicks"))["earlier_gap"], 100.0)

    def test_groups_from_a_joined_column_and_from_a_list(self):
        self.file(["url,version"] + [f"/{'new' if n < 10 else 'old'}/{n},{'b' if n < 10 else 'a'}" for n in range(20)])
        self.cfg["tests"][0]["groups"] = {"new": {"column": "crawl.version", "equals": "b"}, "old": [f"/old/{n}/" for n in range(10, 20)]}
        rows = self.run_it("test", "t")["rows"]
        self.assertEqual([(row["group"], row["pages"], row["against_control"]) for row in rows if row["metric"] == "clicks"], [("old", 10, None), ("new", 10, 100.0)])

    def test_few_pages_get_no_p_value(self):
        self.cfg["tests"][0]["groups"]["new"] = "/new/[0-4]$"
        result = self.run_it("test", "t")
        clicks = next(row for row in result["rows"] if (row["group"], row["metric"]) == ("new", "clicks"))
        self.assertEqual((clicks["against_control"], clicks["p"], clicks["beyond_chance"]), (100.0, None, ""))
        self.assertIn("no p-value for a group with fewer than 10 pages: new (5)", result["notes"][0])

    def test_wrong_settings_are_refused(self):
        for change, message in (({"groups": {"new": "/new/", "old": "/(old|new)/"}}, "more than one group"), ({"groups": {"new": "/new/"}}, "two groups"), ({"control": "x"}, "not one of its groups"),
                                ({"start": "2026-06-12"}, "full week"), ({"start": "soon"}, "not a YYYY-MM-DD"), ({"groups": {"new": "(", "old": "/old/"}}, "not a valid pattern"),
                                ({"groups": {"new": {"column": "crawl.x", "equals": "1"}, "old": "/old/"}}, "with a column from page_data"), ({"groups": {"new": "/none/", "old": "/old/"}}, "no page with impressions")):
            with self.subTest(message=message):
                saved, self.cfg["tests"] = self.cfg["tests"], [{**self.cfg["tests"][0], **change}]
                with self.assertRaisesRegex(SystemExit, message):
                    self.run_it("test", "t")
                self.cfg["tests"] = saved
        with self.assertRaisesRegex(SystemExit, "no test 'other'"):
            self.run_it("test", "other")

    def test_full_page_figures_are_used_when_they_cover_the_days(self):
        ai = [(f"2026-06-{day:02d}", SITE, "WEB", "page", url, 1, 50 if "/new/" in url and day >= 8 else 20, 30, 200) for day in range(1, 15) for url in self.urls]
        with closing(sqlite3.connect(self.db_file)) as db, db:
            db.executescript(demo.schema("basic_ai_pull.py"))
        self.sql("INSERT INTO ai_search_daily VALUES (?,?,?,?,?,?,?,?,?)", ai)
        result = self.run_it("test", "t")
        rows = {(row["group"], row["metric"]): row for row in result["rows"]}
        self.assertIn("Google's full figures", result["notes"][0])
        self.assertEqual([rows["new", metric][k] for metric in ("clicks", "ai_impression_share") for k in ("before", "after", "against_control")], [300.0, 300.0, 0.0, 10.0, 25.0, 15.0])
        self.assertEqual(rows["new", "position"]["before"], 4.0)
        self.sql("DELETE FROM ai_search_daily WHERE data_date = '2026-06-03'")               # one day short: never mix the two sources
        result = self.run_it("test", "t")
        self.assertIn("queries that Google names, so they can be well below", result["notes"][0])
        self.assertEqual(next(row for row in result["rows"] if (row["group"], row["metric"]) == ("new", "clicks"))["before"], 100.0)

    def test_only_full_weeks_are_compared(self):
        self.cfg["tests"][0]["start"] = "2026-06-05"                      # 10 days with data from the start, so 7 are used
        result = self.run_it("test", "t")
        self.assertIn("after 2026-06-05..2026-06-11, before 2026-05-29..2026-06-04", result["label"])

    def test_a_low_p_with_an_interval_over_zero_is_not_beyond_chance(self):
        found = [(.5, -.1, .9, .01), (.5, .1, .9, .01), (.5, .1, .9, .2), (-.5, -.9, -.1, .01), (None, None, None, None)]     # one for each metric
        with mock.patch.object(P, "compare", return_value=found):
            rows = [row for row in self.run_it("test", "t")["rows"] if row["group"] == "new"]
        self.assertEqual([row["beyond_chance"] for row in rows], [False, True, False, True])

    def test_random_groups_are_rarely_called_different(self):
        """60 splits of uneven pages with no effect: about 1 in 20 can pass by chance, and never many more."""
        rng = random.Random(5)
        page = lambda: (lambda size: [size, size * 20, 0, 0, 0, 0, max(1, round(size * rng.gauss(1, .2))), size * 20, 0, 0, 0, 0])(round(rng.lognormvariate(3, 1.2)) + 1)
        found = sum(P.compare([page() for _ in range(25)], [page() for _ in range(25)], n=200, seed=n)[0][3] < .05 for n in range(60))
        self.assertLessEqual(found, 8)

    def test_the_result_uses_the_pairs_and_says_so(self):
        self.pair_up()
        with mock.patch.object(P, "compare", wraps=P.compare) as compare:
            result = self.run_it("test", "t")
        self.assertTrue(all(call.kwargs.get("paired") for call in compare.call_args_list)); self.assertTrue(compare.call_args_list)
        told = " ".join(result["notes"])
        self.assertIn("in 10 pairs", told); self.assertIn("swapping the pages of a pair", told); self.assertIn("every pair is complete", told)
        self.assertEqual(self.clicks(result)["against_control"], 100.0); self.assertTrue(self.clicks(result)["beyond_chance"])

    def test_a_pair_nobody_saw_is_not_called_complete(self):
        self.pair_up(); self.sql("DELETE FROM searchdata_url_impression WHERE url LIKE '%/old/10' OR url LIKE '%/new/0'")
        told = " ".join(self.run_it("test", "t")["notes"])
        self.assertIn("In 1 of them neither page has impressions", told); self.assertNotIn("complete", told)

    def test_a_page_with_only_one_period_is_not_called_complete(self):
        self.pair_up(); self.sql("DELETE FROM searchdata_url_impression WHERE url LIKE '%/new/0' AND data_date >= '2026-06-08'")
        told = " ".join(self.run_it("test", "t")["notes"])
        self.assertIn("In 1 of them a page has impressions in only one of the periods", told); self.assertNotIn("complete", told)

    def test_a_page_that_left_the_data_keeps_its_partner(self):
        self.pair_up(); self.sql("DELETE FROM searchdata_url_impression WHERE url LIKE '%/old/10'")
        with mock.patch.object(P, "compare", wraps=P.compare) as compare:
            result = self.run_it("test", "t")
        test, control = compare.call_args_list[0].args
        self.assertEqual((len(test), len(control)), (10, 10)); self.assertFalse(any(control[0])); self.assertTrue(any(test[0]))
        self.assertIn("In 1 of them only one page", " ".join(result["notes"]))
        self.assertIsNone(self.clicks(result)["p"])                                         # nine pages with data on one side are too few

    def test_pairs_that_do_not_match_the_groups_are_not_used(self):
        self.pair_up()["pairs"].pop()
        self.assertIn("2 pages are in a group or in a pair and not in both", self.run_it("test", "t")["notes"][0])
        self.pair_up(kind="titles").pop("pairs")
        self.assertIn("no pairs are saved with this test", " ".join(self.run_it("test", "t")["notes"]))
        for wrong, why in (({"pairs": [["/new/0"]]}, "have to look like"), ({"groups": {"new": "/new/", "old": "/old/"}}, "both a list of URLs")):
            self.pair_up(**wrong)
            self.assertIn(why, self.run_it("test", "t")["notes"][0]); self.assertTrue(self.table()["rows"])      # and the page table still works
        twice = self.pair_up(); twice["pairs"][1][0] = twice["pairs"][0][0]
        self.assertIn("a page is in them twice", self.run_it("test", "t")["notes"][0])
        turned = self.pair_up(); turned["pairs"] = [pair[::-1] for pair in turned["pairs"]]                 # the groups say which one was changed
        self.assertIn("in 10 pairs", " ".join(self.run_it("test", "t")["notes"]))
        mixed = self.pair_up()["pairs"]; mixed[0][1], mixed[1][0] = mixed[1][0], mixed[0][1]
        self.assertIn("2 of them have both pages in one group", self.run_it("test", "t")["notes"][0])

    def test_what_a_pair_shares_does_not_hide_an_effect(self):
        """40 made-up tests of 20 pairs, with 10% noise that a pair shares: more are found with the pairs, and few when there's no effect."""
        def found(lift, paired):
            hits = 0
            for seed in range(40):
                rng, sides = random.Random(seed), ([], [])
                for n in range(20):
                    size, shared = 2000 / (n + 1) ** .8, rng.gauss(0, .1)
                    for side, more in zip(sides, (lift, 1)):
                        after = size * 2.718281828 ** (shared + rng.gauss(0, .05)) * more
                        side.append([size, size * 20, 0, 0, 0, 0, after, size * 20, 0, 0, 0, 0])
                hits += P.compare(*sides, n=200, seed=seed, paired=paired)[0][3] < .05
            return hits
        self.assertGreater(found(1.1, True), found(1.1, False) + 8); self.assertLessEqual(found(1, True), 6)


class PageTestRules(Site):
    """What may change a verdict and what may not (the review of v1.4.7)."""
    WEEK_ONE, WEEK_TWO = range(1, 8), range(8, 15)

    def add_full_figures(self, days=range(1, 15)):
        with closing(sqlite3.connect(self.db_file)) as db, db:
            db.executescript(demo.schema("basic_ai_pull.py"))
        self.sql("INSERT INTO ai_search_daily VALUES (?,?,?,?,?,?,?,?,?)", [(f"2026-06-{day:02d}", SITE, "WEB", "page", url, 1, 20, 30, 200) for day in days for url in self.urls])

    def add_earlier(self, clicks=10):
        self.sql("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 [(f"2026-05-{day}", SITE, url, "q", 0, 0, "gbr", "WEB", "MOBILE", 100, clicks, 300.0) for day in range(25, 32) for url in self.urls])

    def orders(self, value=lambda day, n: "1", column="conversions"):
        file = self.folder / "orders.csv"
        file.write_text(f"date,url,{column}\n" + "".join(f"2026-06-{day:02d},{url},{value(day, n)}\n" for day in range(1, 15) for n, url in enumerate(self.urls[:20])))
        self.cfg["files"] = {"outcomes": str(file)}

    def row(self, result, metric="clicks"):
        return next(row for row in result["rows"] if (row["group"], row["metric"]) == ("new", metric))

    def test_data_from_before_the_periods_changes_nothing(self):
        self.pair_up(); self.add_full_figures()
        before = self.clicks(self.run_it("test", "t"))
        self.add_earlier()
        after = self.run_it("test", "t")
        self.assertEqual(self.clicks(after), before); self.assertEqual(before["against_control"], 0.0)
        self.assertIn("the earlier period has no full figures", " ".join(after["notes"]))

    def test_the_two_tables_have_to_cover_the_same_days_and_not_as_many(self):
        self.pair_up(); self.add_full_figures([day for day in range(1, 15) if day != 2])
        self.sql("DELETE FROM searchdata_url_impression WHERE data_date = '2026-06-01'")
        result = self.run_it("test", "t")
        self.assertIn("queries that Google names, so they can be well below", " ".join(result["notes"]))
        self.assertEqual(self.clicks(result)["before"], 100.0)

    def test_a_day_that_is_left_out_goes_from_both_periods(self):
        self.pair_up()
        self.sql("UPDATE searchdata_url_impression SET clicks = CASE WHEN url LIKE '%/new/%' AND data_date IN ('2026-06-01', '2026-06-08') THEN 70 ELSE 10 END")
        self.orders(lambda day, n: "7" if n < 10 and day in (1, 8) else "1")
        whole = self.run_it("test", "t")
        left_out = self.run_it("test", "t", "--exclude", "2026-06-01")
        self.sql("DELETE FROM searchdata_url_impression WHERE data_date = '2026-06-01'")
        missing = self.run_it("test", "t")
        for result in (whole, left_out, missing):
            for metric in ("clicks", "ctr", "conversions"):
                self.assertEqual((self.row(result, metric)["against_control"], self.row(result, metric)["beyond_chance"]), (0.0, False), metric)
        for result in (left_out, missing):
            self.assertEqual((self.clicks(result)["before"], self.clicks(result)["after"], self.clicks(result)["days"]), (100.0, 100.0, 6))
            self.assertIn("2026-06-01 and 2026-06-08", " ".join(result["notes"]))

    def test_too_many_missing_days_give_no_verdict(self):
        self.pair_up()
        self.sql("DELETE FROM searchdata_url_impression WHERE data_date IN ('2026-06-02', '2026-06-04')")
        clicks = self.clicks(self.run_it("test", "t"))
        self.assertEqual((clicks["status"], clicks["against_control"], clicks["beyond_chance"], clicks["days"]), ("incomplete", 100.0, "", 5))

    def test_the_order_of_pairs_and_pages_changes_nothing(self):
        test = self.pair_up()
        self.sql("UPDATE searchdata_url_impression SET clicks = ? WHERE url = ? AND data_date >= '2026-06-08'", [(10 + more, self.urls[n]) for n, more in enumerate((-2, 3, 1, 4, 6, 5, 2, 4, 2, -3))])
        first = self.run_it("test", "t")["rows"]
        self.assertEqual((next(row for row in first if row["group"] == "new")["p"], next(row for row in first if row["group"] == "new")["beyond_chance"]), (0.0566, False))      # 58 of the 1,024 swaps
        for change in (lambda: test["pairs"].reverse(), lambda: test.update(pairs=[pair[::-1] for pair in test["pairs"]]), lambda: test["groups"]["new"].reverse(), lambda: random.Random(1).shuffle(test["pairs"])):
            change()
            self.assertEqual(self.run_it("test", "t")["rows"], first)

    def test_a_p_never_contradicts_the_verdict_next_to_it(self):
        self.assertEqual([P.shown_p(p, .05) for p in (.04995005, .05, .0500001, .0509, .2, None)], [.04995, .05, .0500001, .0509, .2, None])

    def test_the_range_ends_where_the_p_value_does(self):
        """BUG-1328: take an effect just inside the range off the group's pages and p is 0.05 or more. Just outside, it's under."""
        rng, fields = random.Random(5), len(P.METRICS + P.OUTCOMES)
        def page(size, more):
            after = size * more * rng.gauss(1, .1)
            return [size, 20 * size, 80 * size, 20 * size, size, 20 * size, size / 9, size, after, 20 * size * rng.gauss(1, .05), 80 * size * rng.gauss(1, .05), 20 * size, size * rng.gauss(1.1, .1), 20 * size, after / 9, after * rng.gauss(1, .05)]
        def without(side, index, effect):
            out = [list(one) for one in side]
            for one in out:
                if index in (3, 4):                            # position and AI share are parts of their impressions
                    one[8 + (2 if index == 3 else 4)] -= effect * one[8 + 3] / (1 if index == 3 else 100)
                else:
                    one[8 + (0, 1, 0, None, None, 6, 7)[index]] *= math.exp(-effect)
            return out
        for paired, count in ((True, 11), (False, 14)):
            test, control = ([page(3000 / (n + 1) ** .8, more) for n in range(count)] for more in (1.1, 1))
            found = P.compare(test, control, paired=paired, n=400)
            for index in range(fields):
                gap, low, high, p = found[index]
                self.assertTrue(low < gap < high); self.assertEqual(p < .05, not low <= 0 <= high)
                for end, way in ((low, -1), (high, 1)):
                    with self.subTest(paired=paired, metric=index, way=way), mock.patch.object(P, "MORE_DRAWS", 400 if paired else 3000):
                        inside, outside = (P.compare(without(test, index, end + move * way * (high - low)), control, paired=paired, n=400)[index][3] for move in (-.02, .02))
                        self.assertTrue(outside < .05 <= inside if paired else outside < .062 and inside > .038, (inside, outside))

    def test_a_small_noisy_group_against_a_big_steady_one(self):
        """BUG-1359: 10 pages that move by 30% against 40 that move by 10%, some with far more clicks, and no effect. A plain shuffle calls that
        an effect in about a quarter of the tests."""
        def side(rng, count, noise):
            out = []
            for _ in range(count):
                size, move = 2000 / rng.randint(1, 50) ** .8, lambda: math.exp(rng.gauss(-noise * noise / 2, noise))
                out.append([size, 20 * size, 100 * size, 20 * size, 0, 0, size * move(), 20 * size, 100 * size * move(), 20 * size, 0, 0])
            return out
        wrong, held = [0, 0], 0
        for sizes in (((10, .3), (40, .1)), ((40, .1), (10, .3))):
            for seed in range(60):
                rng = random.Random(seed)
                found = P.compare(*(side(rng, *one) for one in sizes), n=200, seed=seed)
                wrong = [count + (found[index][3] < .05) for count, index in zip(wrong, (0, 3))]
                held += found[0][1] <= 0 <= found[0][2]
        self.assertLess(max(wrong), 17, wrong); self.assertGreater(held, 103)                # 6 of 120 is 5%, and the plain shuffle gives 30 or more

    def test_the_spread_is_the_one_of_the_definition(self):
        """The p-value without pairs, worked out again page by page: each gap by the root of the summed squares of what each page adds to it,
        and then as the normal value that is as rare as this one in a t-test."""
        rng, fields = random.Random(8), ((0, None), (1, None), (0, 1), (2, 3), (4, 5), (6, None), (7, None))
        def page(more):
            size, near = rng.uniform(1, 300), lambda: rng.lognormvariate(0, .2)
            return [size, 20 * size, 80 * size * near(), 20 * size, size / 3, 20 * size, 1 + size / 9, size, size * more * near(), 20 * size * near(), 80 * size * near(), 20 * size * near(), size * near(), 20 * size, 1 + size * near() / 9, size * near()]
        def change(rows, index):
            (field, base), whole = fields[index], [sum(column) for column in zip(*rows)]
            if index in (3, 4):
                times, value = 100 if index == 4 else 1, [whole[field + move] / whole[base + move] for move in (0, 8)]
                adds = [times * ((row[field + 8] - value[1] * row[base + 8]) / whole[base + 8] - (row[field] - value[0] * row[base]) / whole[base]) for row in rows]
                gap = times * (value[1] - value[0])
            else:
                over = [(field, 1)] + ([(base, -1)] if base is not None else [])
                gap = sum(sign * math.log(whole[one + 8] / whole[one]) for one, sign in over)
                adds = [sum(sign * (row[one + 8] / whole[one + 8] - row[one] / whole[one]) for one, sign in over) for row in rows]
            weight = base if index in (3, 4) else field
            return gap, len(rows) / (len(rows) - 1) * sum(add * add for add in adds), whole[weight] ** 2 / sum(row[weight] ** 2 for row in rows) - 1
        for sizes in ((10, 14), (15, 10)):
            test, control = [page(1.2) for _ in range(sizes[0])], [page(1) for _ in range(sizes[1])]
            with mock.patch.object(P, "MORE_DRAWS", 300):
                found = P.compare(test, control, n=300, seed=4)
            again, pool = random.Random(4), test + control
            splits = [set(map(id, again.sample(pool, min(sizes)))) for _ in range(300)]
            for index in range(7):
                def size(one, other):
                    both = one[1] + other[1]; free = both ** 2 / (one[1] ** 2 / one[2] + other[1] ** 2 / other[2])
                    return math.sqrt(free * math.log(1 + (one[0] - other[0]) ** 2 / both / free)) * (8 * free + 1) / (8 * free + 3)
                real = size(change(test, index), change(control, index))
                hits = sum(size(*(change([row for row in pool if (id(row) in split) == mine], index) for mine in (True, False))) >= real - 1e-9 for split in splits)
                self.assertAlmostEqual(found[index][3], (hits + 1) / 301, places=9, msg=index)

    def test_the_range_holds_the_effect_as_often_as_it_says(self):
        import simulate_page_tests as made
        held = sum(made.trial((seed, 10, 1.1, True))[1] for seed in range(300))
        self.assertTrue(276 <= held <= 295, held)              # 92% to 98.3%. Resampling the pairs, as v1.4.7 did, holds it 262 times

    def test_a_handful_of_orders_gives_no_range(self):
        page = lambda n, more: [100, 1000, 0, 0, 0, 0, 3 * (n < 5), 0, 100 + n % 3, 1000, 0, 0, 0, 0, (3 + more) * (n < 5), 0]
        gap, low, high, p = P.compare([page(n, 2) for n in range(15)], [page(n, 0) for n in range(15)], paired=True)[5]            # all five pairs go one way in 2 of 32 swaps
        self.assertEqual((low, high), (None, None)); self.assertGreater(p, .05); self.assertIsNotNone(gap)
        self.pair_up(); self.orders(lambda day, n: "" if n % 10 > 4 else "9" if day > 7 and n < 10 else "3")
        result = self.run_it("test", "t"); row = self.row(result, "conversions")
        self.assertEqual((row["interval_95"], row["beyond_chance"]), ("", False)); self.assertIn("conversions has no range for new, because too few pages have enough data to say", " ".join(result["notes"]))
        with mock.patch.object(P, "compare", return_value=[(.5, None, None, .01)] * 7):
            self.assertFalse(self.clicks(self.run_it("test", "t"))["beyond_chance"])

    def test_a_clear_fall_keeps_its_verdict_when_the_range_has_no_lower_limit(self):
        """Most of the changed pages lose all their clicks, so any bigger fall fits too. That isn't the same as not knowing."""
        self.pair_up()
        self.sql("UPDATE searchdata_url_impression SET clicks = ? WHERE data_date >= '2026-06-08' AND url = ?", [(9 + n if n < 3 else 0, url) for n, url in enumerate(self.urls[:10])])
        row = self.clicks(self.run_it("test", "t"))
        self.assertLess(row["p"], .05); self.assertTrue(row["beyond_chance"]); self.assertRegex(row["interval_95"], r"^-100\.0\.\.-\d")
        page = lambda size, after: [size, 100, 0, 0, 0, 0, after, 100, 0, 0, 0, 0]
        rng = random.Random(1)
        for paired in (True, False):
            for turn in (1, -1):
                some, rest = [page(10 + n % 3, (10 + n % 4) * (n < 3)) for n in range(10)], [page(10 + n % 3, 10 + n % 5) for n in range(10)]
                _gap, low, high, p = P.compare(*(some, rest)[::turn], paired=paired)[0]
                self.assertLess(p, .05); self.assertGreater(low * high, 0)
                if paired:
                    self.assertIn(math.inf, (abs(low), abs(high)))
        steady, gone = [page(10 + n % 3, 10 + n % 4) for n in range(10)], [page(10 + n % 3, (10 + n % 5) * (n < 3)) for n in range(10)]
        self.assertTrue(all(abs(end) < 7.1 or math.isinf(end) for end in P.compare(steady, gone)[0][1:3]))                  # never 13421766019.8%
        tiny = [page(rng.random(), rng.random() * 1e-2) for _ in range(20)]
        _gap, low, high, p = P.compare(tiny, [page(rng.random(), rng.random()) for _ in range(20)], paired=True)[0]
        self.assertTrue(-12 < low < high < 0 and p < .05)

    def test_a_close_p_gets_more_draws(self):
        rng = random.Random(3)
        side = lambda more: [[100, 1000, 0, 0, 0, 0, 100 * more * rng.gauss(1, .1), 1000, 0, 0, 0, 0] for _ in range(20)]
        close, clear = (side(1.055), side(1)), (side(1), side(1))
        with mock.patch.object(P, "gaps", wraps=P.gaps) as gaps:
            P.compare(*clear, paired=True); few = gaps.call_count
            gaps.reset_mock(); found = P.compare(*close, paired=True); many = gaps.call_count
        self.assertTrue(.0125 < found[0][3] < .1, found[0][3]); self.assertGreater(many, 5 * few)
        rng, page = random.Random(9), lambda more: [100, 1000, 0, 0, 0, 0, 100 * more * rng.gauss(1, .1), 1000, 0, 0, 0, 0]
        sides = [page(1.1) for _ in range(20)], [page(1) for _ in range(20)]
        one = P.compare(*sides)[0][3]
        self.assertTrue(.05 / 20 < one < .05 / 4, one)                                          # clear for one group and close after times 5
        with mock.patch.object(P, "gaps", wraps=P.gaps) as gaps:
            P.compare(*sides); few = gaps.call_count
            gaps.reset_mock(); P.compare(*sides, groups=5); self.assertGreater(gaps.call_count, 4 * few)

    def test_the_search_type_is_the_one_the_test_was_picked_on(self):
        self.sql("INSERT INTO searchdata_url_impression SELECT data_date, site_url, url, query, 0, 0, country, 'IMAGE', device, 100, 10, 300.0 FROM searchdata_url_impression")
        self.cfg["tests"] = []
        self.run_it("test", "new", "--kind", "titles", "--pairs", "10", "--start", "2026-06-15", "--label", "images", "--search-type", "IMAGE", "--write")
        self.cfg = json.loads((self.folder / "config.json").read_text())
        changed = self.cfg["tests"][0]["groups"]["changed"]
        self.sql("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 [(f"2026-06-{day}", SITE, url, "q", 0, 0, "gbr", kind, "MOBILE", 100, (20 if kind == "IMAGE" else 5) if url in changed else 10, 300.0) for day in range(15, 22) for url in self.urls for kind in ("IMAGE", "WEB")])
        result = self.run_it("test", "images")
        self.assertIn("search type IMAGE", result["label"]); self.assertEqual(next(row for row in result["rows"] if (row["group"], row["metric"]) == ("changed", "clicks"))["after"], 200.0)
        other = self.run_it("test", "images", "--search-type", "WEB")
        self.assertIn("search type WEB", other["label"]); self.assertIn("CHECK: this test was picked on IMAGE", other["notes"][0]); self.assertEqual({row["beyond_chance"] for row in other["rows"]}, {""})

    def test_no_verdict_before_the_planned_weeks(self):
        self.pair_up(weeks=2, main_metric="ctr")
        early = self.run_it("test", "t")
        self.assertEqual({(row["status"], row["beyond_chance"]) for row in early["rows"]}, {("interim", "")})
        self.assertIn("interim", early["label"]); self.assertIn("2026-06-21", early["notes"][0])
        self.assertEqual({row["metric"]: row["read_as"] for row in early["rows"]}["ctr"], "main metric"); self.assertEqual(self.clicks(early)["read_as"], "exploratory")
        self.assertIsNotNone(self.clicks(early)["p"])                                           # it's still a progress check
        late = self.run_it("test", "t", "--end", "2026-07-05")
        self.assertEqual(self.clicks(late)["status"], "interim"); self.assertIn("the data ends on 2026-06-14", " ".join(late["notes"]))
        self.pair_up(weeks=1, main_metric="ctr")
        self.assertEqual((self.clicks(self.run_it("test", "t"))["status"], self.clicks(self.run_it("test", "t"))["beyond_chance"]), ("ready", True))

    def test_the_planned_result_stays_when_more_days_come(self):
        self.pair_up(weeks=1, main_metric="ctr")
        first = self.run_it("test", "t")
        self.sql("INSERT INTO searchdata_url_impression SELECT date(data_date, '+7 days'), site_url, url, query, 0, 0, country, search_type, device, impressions, 1, 300.0 FROM searchdata_url_impression WHERE data_date >= '2026-06-08'")
        self.add_earlier()
        same = [{key: value for key, value in row.items() if not key.startswith("earlier")} for row in first["rows"]]
        self.assertEqual([{key: value for key, value in row.items() if not key.startswith("earlier")} for row in self.run_it("test", "t")["rows"]], same)
        longer = self.run_it("test", "t", "--end", "2026-06-21")
        self.assertEqual((self.clicks(longer)["status"], self.clicks(longer)["beyond_chance"]), ("longer than planned", ""))

    def test_a_plan_that_makes_no_sense_is_refused_only_for_that_test(self):
        for wrong, why in (({"weeks": "four"}, "weeks has to be"), ({"weeks": 0}, "weeks has to be"), ({"main_metric": "sales"}, "main_metric has to be")):
            self.pair_up(**wrong)
            with self.assertRaisesRegex(SystemExit, why):
                self.run_it("test", "t")
            self.assertTrue(self.table()["rows"])

    def test_different_currencies_are_refused(self):
        self.pair_up()
        for one, other in (("$10", "\u00a320"), ("10 USD", "\u20ac10"), ("$10", "20 GBP")):
            self.orders(lambda day, n: other if day > 7 and n < 10 else one, "revenue")
            with self.assertRaisesRegex(SystemExit, r"row 1\d\d.*revenue.*(GBP|EUR)"):
                self.run_it("test", "t")
        self.orders(lambda day, n: "$10" if day > 7 else "10 USD", "revenue")
        self.assertEqual(self.row(self.run_it("test", "t"), "revenue")["before"], 100.0)
        self.orders(lambda day, n: "\u00a34")
        with self.assertRaisesRegex(SystemExit, "conversions.*money"):
            self.run_it("test", "t")

    def test_a_file_with_decimal_commas(self):
        file = self.folder / "orders.csv"; self.cfg["files"] = {"outcomes": str(file)}
        file.write_text(f"date;url;conversions\n2026-06-01;{self.urls[0]};0,5\n2026-06-02;{self.urls[0]};1.234\n")
        self.assertEqual([row[2] for row in P.outcomes(self.cfg)[1]], [.5, 1234])
        file.write_text(f"date,url,conversions\n2026-06-02,{self.urls[0]},1.234\n")
        with self.assertRaisesRegex(ValueError, "can be 1234 or"):
            P.outcomes(self.cfg)

    def withheld(self, result, metric="conversions"):
        """An outcome that isn't compared has an empty row, and the figures from search stay."""
        row = self.row(result, metric)
        self.assertEqual([row[name] for name in ("before", "after", "against_control", "p", "beyond_chance", "status")], [None, None, None, None, "", "not compared"])
        self.assertEqual((self.clicks(result)["before"], self.clicks(result)["after"], self.clicks(result)["beyond_chance"], self.clicks(result)["status"]), (100.0, 200.0, True, "ready"))
        return " ".join(result["notes"])

    def test_a_short_date_is_read_and_a_row_that_cannot_be_read_gives_no_verdict_on_sales(self):
        """BUG-1364: 60 of 280 conversions were left out without a word, and sales that hadn't changed fell by 85.7% with p 0.002."""
        self.pair_up(kind="titles", weeks=1, main_metric="ctr")
        file = self.folder / "orders.csv"; self.cfg["files"] = {"outcomes": str(file)}

        def changed(date=lambda day: f"2026-06-{day:02d}", address=lambda url: url, amount="1", more=""):
            wrong = lambda day, n: n < 10 and 8 <= day <= 13
            file.write_text("date,url,conversions\n" + "".join(f"{date(day) if wrong(day, n) else f'2026-06-{day:02d}'},{address(url) if wrong(day, n) else url},{amount if wrong(day, n) else 1}\n"
                                                               for day in range(1, 15) for n, url in enumerate(self.urls[:20])) + more)
            return self.run_it("test", "t")
        plain = changed()
        for same in (plain, changed(lambda day: f"2026-6-{day:02d}"), changed(lambda day: f"2026-06-{day}"), changed(lambda day: f"2026/6/{day} 09:30:00.123456"), changed(more=",,280,Grand total\n"), changed(more=",,280\n")):
            self.assertEqual(self.row(same, "conversions"), self.row(plain, "conversions"))
            self.assertIn("all 280 rows of your file with a date and an address are used, with 280 conversions", " ".join(same["notes"]))
        self.assertEqual([self.row(plain, "conversions")[name] for name in ("before", "after", "against_control", "p", "beyond_chance")], [10.0, 10.0, 0.0, 1.0, False])
        for written, how in (("row 142 has a date that can't be read ('invalid')", {"date": lambda day: "invalid"}), ("('8/6/2026')", {"date": lambda day: f"{day}/6/2026"}), ("('2026-06-08 to 2026-06-09')", {"date": lambda day: f"2026-06-{day:02d} to 2026-06-{day + 1:02d}"}),
                             ("row 142 has no date", {"date": lambda day: ""}), ("row 142 has no address", {"address": lambda url: ""}), ("an address that can't be read ('(not set)')", {"address": lambda url: "(not set)"})):
            result = changed(**how)
            said = self.withheld(result)
            self.assertIn(written, said); self.assertIn("60 of its 280 rows can't be used. They have 60 conversions, and the whole file has 280 conversions", said)
            self.assertIn("60 of its 280", json.loads((ROOT / result["saved"] / "test.json").read_text())["conversions_not_compared"])
        quiet = changed(address=lambda url: "", amount="0")                                       # nothing was sold in those rows, so nothing is lost
        self.assertEqual(self.row(quiet, "conversions")["status"], "ready"); self.assertIn("Another 60 have no date or no address and no amount", " ".join(quiet["notes"]))

    def test_lines_that_sold_nothing_or_are_outside_the_test_take_nothing_away(self):
        self.pair_up(); self.orders(); file = self.folder / "orders.csv"; rows = file.read_text(); plain = self.row(self.run_it("test", "t"), "conversions")
        for more, says in (("Exported 2026-12-01,,\n", "Another 1 has no date"), ("(other),(other),0\n", "Another 1 has no date"), ("Total,,n.a.\n", "all 280 rows"), ("Totals:,,280\n", "all 280 rows"),
                           ("2025-01-01,(not set),7\n", "Its day is outside the dates of the test"), ("# a note,,\n", "all 280 rows"), ("2026-06-01,Total,20\n2026-06-02,Total,20\n", "all 280 rows"),
                           (f"2025-01-01,{self.urls[0]},soon\n", "1 row can't be used, with 0 conversions and 1 amount that can't be read. Its day is outside"), (",,soon\n", "Another 1 has no date or no address and no amount that can be read")):
            with self.subTest(more=more):
                file.write_text(rows + more); result = self.run_it("test", "t"); said = " ".join(result["notes"])
                self.assertEqual(self.row(result, "conversions"), plain); self.assertIn(says, said); self.assertNotIn("CHECK: the line with the total", said)

    def test_a_row_that_starts_with_a_hash_does_not_end_the_file(self):
        """Half of the orders were left out after a note, and the file said that all its rows were used."""
        self.pair_up(); self.orders(); file = self.folder / "orders.csv"; lines = file.read_text().splitlines()
        plain = self.row(self.run_it("test", "t"), "conversions")
        file.write_text("\n".join(lines[:100] + ["# note,,"] + lines[100:]) + "\n")
        self.assertEqual(self.row(self.run_it("test", "t"), "conversions"), plain)
        file.write_text("number,date,url,conversions\n" + "".join(f"# {n},{line}\n" for n, line in enumerate(lines[1:], 1001)))
        self.assertEqual(self.row(self.run_it("test", "t"), "conversions"), plain)

    def test_an_amount_that_cannot_be_read_only_stops_the_sales(self):
        self.pair_up(weeks=1); self.orders(); file = self.folder / "orders.csv"; rows = file.read_text()
        for more, says in ((f"2026-06-09,{self.urls[0]},soon\n", "row 282 has an amount that can't be read ('soon' for conversions)"), (f"\n\n2026-06-09,{self.urls[0]},1,234\n", "row 284 has more cells than there are headings, so an amount with a comma")):
            file.write_text(rows + more)
            self.assertIn(says, self.withheld(self.run_it("test", "t")))

    def test_sales_next_to_an_amount_that_cannot_be_read_are_never_dropped(self):
        file = self.folder / "orders.csv"; self.cfg["files"] = {"outcomes": str(file)}; page = self.urls[0]
        for more, says in ((",,7,soon", "row 3 has no date and no address and an amount that can't be read ('soon' for revenue)"), (f"2026-06-01,{page},2,12,50", "row 3 has more cells than there are headings"),
                           (f"2026-06-01,{page},1,234,99.50", "row 3 has more cells than there are headings"), (f"2026-06-01,{page},0,0,50", "row 3 has more cells than there are headings"),
                           (f"2026-06-01,{page},1,1,234.50 EUR", "row 3 has more cells than there are headings"), (f"2026-06-01,{page},1,12,50 €", "row 3 has more cells than there are headings")):
            with self.subTest(more=more):
                file.write_text(f"date,url,conversions,revenue\n2026-06-01,{page},3,10\n{more}\n")
                with self.assertRaises(P.Unusable) as said:
                    P.outcomes(self.cfg)
                self.assertIn(says, str(said.exception))

    def test_a_number_without_a_heading_is_always_named(self):
        """It can be the rest of an amount, and then every figure in the row is wrong."""
        file = self.folder / "orders.csv"; self.cfg["files"] = {"outcomes": str(file)}; page = self.urls[0]
        for heads, rows in (("conversions,revenue", ("1,10,1001", "2,20,1002")), ("conversions,revenue", ("1,12,50", "1,8,25")), ("revenue,conversions", ("1,234.50,4", "2,345.50,3")),
                            ("revenue,currency", ("1,234.50,EUR", "12,50,EUR")), ("revenue,note", ("1,234.50,gift", "1,234.50 euro,gift")), ("revenue,", ("1,234.50", "12,50"))):
            file.write_text(f"date,url,{heads}\n" + "".join(f"2026-06-0{n},{page},{row}\n" for n, row in enumerate(rows, 1)))
            with self.assertRaisesRegex(P.Unusable, "2 of its 2 rows can't be used.*needs quotes, or the last column needs a heading"):
                P.outcomes(self.cfg)

    def test_a_note_never_ends_the_orders_while_orders_follow(self):
        file = self.folder / "orders.csv"; self.cfg["files"] = {"outcomes": str(file)}; page = self.urls[0]
        start, more = f"date,url,revenue\n2026-06-01,{page},50\n", f"2026-06-02,{page},500\n"
        for note in ("# Start date of the sale", "# End date moved to Friday", "# Start date: 20260601", "# my note", "#", "# -----"):
            file.write_text(start + note + "\n" + more); _columns, rows, _told = P.outcomes(self.cfg)
            self.assertEqual(sum(row[3] for row in rows), 550, note)
        for odd in ("soon,(other),20 pounds", '"Nov 5, 2026",(other),20 pounds'):
            file.write_text(start + f"# my note\n{odd}\n" + more)
            with self.assertRaisesRegex(P.Unusable, "row 4 has a date that can't be read"):
                P.outcomes(self.cfg)
        file.write_text(start + "# ----\n# Start date: 20260601\nCountry,Users\nUK,5\n"); self.assertEqual([row[3] for row in P.outcomes(self.cfg)[1]], [50])

    def test_the_number_of_a_row_and_the_sum_of_the_file_are_right(self):
        file = self.folder / "orders.csv"; self.cfg["files"] = {"outcomes": str(file)}; page = self.urls[0]
        for before, place in (("", 3), ("\n\n", 5), ("# report\n\n", 5), ('\n2026-06-01,"a\nb",0\n', 5), ('2026-06-01,"a\n\nb",0\n', 4)):
            with self.subTest(before=before):
                file.write_text(f"date,url,conversions\n{before}2026-06-01,{page},3\nsoon,{page},2\n,,5\n" if not before.startswith("#") else f"{before}date,url,conversions\n2026-06-01,{page},3\nsoon,{page},2\n,,5\n")
                with self.assertRaises(P.Unusable) as said:
                    P.outcomes(self.cfg)
                self.assertIn(f"row {place} has a date", str(said.exception)); self.assertIn("They have 2 conversions, and the whole file has 5 conversions", str(said.exception))

    def test_dates_that_can_only_be_one_day_are_read(self):
        for text in ("2026-06-08Z", "2026-06-08+02:00", "20260608123000", "2026060812", "Mon 2026-06-08", "2026-06-08, 10:00", "2026-06-08T10:00:00+02:00"):
            self.assertEqual(str(outside.day_in(text, "f")), "2026-06-08", text)
        for text in ("2026-06-08 to 2026-06-09", "8/6/2026", "week 2026-06-08", "20260608 20260609", "202606081"):
            with self.assertRaises(ValueError, msg=text):
                outside.day_in(text, "f")

    def test_a_day_without_a_sale_is_still_a_day(self):
        self.pair_up(weeks=1); self.orders(lambda day, n: "1")
        file = self.folder / "orders.csv"
        file.write_text("\n".join(line for line in file.read_text().splitlines() if not line.startswith("2026-06-10")) + "\n")
        row = self.row(self.run_it("test", "t"), "conversions")
        self.assertEqual((row["before"], row["after"], row["against_control"], row["status"]), (10.0, 8.57, 0.0, "ready"))

    def test_a_total_that_is_not_the_sum_of_the_rows_is_said(self):
        self.pair_up(); self.orders(); file = self.folder / "orders.csv"; rows = file.read_text()
        for total, said in ((280, False), (900, True)):
            file.write_text(rows + f"Total,,{total}\n")
            self.assertEqual("the line with the total in your file says 900 conversions and its rows add up to 280 conversions" in " ".join(self.run_it("test", "t")["notes"]), said)

    def test_a_main_metric_that_is_not_compared_has_no_result(self):
        self.pair_up(weeks=1, main_metric="conversions"); self.orders()
        self.assertIn("conversions is the metric to read, and", " ".join(self.run_it("test", "t")["notes"]))
        file = self.folder / "orders.csv"; file.write_text(file.read_text() + "soon,/new/0,1\n")
        said = self.withheld(self.run_it("test", "t"))
        self.assertIn("conversions is the metric to read and it couldn't be compared, so this test has no result yet", said); self.assertNotIn("the metric to read, and", said)

    def test_page_data_without_an_address_is_said(self):
        self.file(["url,words", f"{self.urls[0]},120", ",900", ","])
        self.assertIn("CHECK: crawl: 1 row has no address, so it is on no page", self.table()["notes"])
        self.file(["url,words", f"{self.urls[0]},120"])
        self.assertNotIn("has no address", " ".join(self.table()["notes"]))

    def test_a_count_below_zero_is_refused(self):
        self.pair_up(); self.orders(lambda day, n: "-1" if (day, n) == (9, 3) else "1")
        with self.assertRaisesRegex(SystemExit, "row 165: conversions is below zero"):
            self.run_it("test", "t")

    def test_page_data_with_two_columns_of_one_name_is_refused(self):
        file = self.folder / "two.csv"
        file.write_text(f"url,words,words,notes,notes\n{self.urls[0]},100,900,a,b\n")
        self.cfg["page_data"] = [{"name": "more", "file": str(file), "url": "url", "columns": ["words"]}]
        with self.assertRaisesRegex(SystemExit, "more than one column called words"):
            self.table()
        file.write_text(file.read_text().replace("words,words", "words,other"))
        self.assertTrue(self.table()["rows"])                                                    # a column nobody asked for can be there twice

    def test_refunds_do_not_stop_the_other_metrics(self):
        self.pair_up()
        self.orders(lambda day, n: "-20" if day > 7 and n < 10 else "10", "revenue")
        result = self.run_it("test", "t")
        self.assertEqual((self.row(result, "revenue")["after"], self.row(result, "revenue")["against_control"], self.row(result, "revenue")["beyond_chance"]), (-200.0, None, ""))
        self.assertTrue(self.clicks(result)["beyond_chance"]); self.assertIn("revenue isn't compared for new", " ".join(result["notes"]))
        self.orders(lambda day, n: ("-600" if n == 0 else "70") if day > 7 and n < 10 else "10", "revenue")         # above zero in all, and often not in a resample
        sometimes = self.row(self.run_it("test", "t"), "revenue")
        self.assertEqual((sometimes["after"], sometimes["p"], sometimes["beyond_chance"]), (30.0, None, ""))

    def test_orders_count_for_a_page_that_search_does_not_show(self):
        self.pair_up(); self.orders(lambda day, n: "101" if (day, n) == (14, 0) else "1")
        whole = self.row(self.run_it("test", "t"), "conversions")
        self.sql("DELETE FROM searchdata_url_impression WHERE url LIKE '%/new/0'")
        result = self.run_it("test", "t")
        gone = self.row(result, "conversions")
        self.assertEqual([gone[key] for key in ("before", "after", "against_control", "p", "pages")], [whole[key] for key in ("before", "after", "against_control", "p", "pages")]); self.assertEqual(gone["after"], 24.29)
        self.assertEqual(self.clicks(result)["pages"], 9); self.assertIn("19 of its 20 pages have impressions", " ".join(result["notes"]))
        self.cfg["tests"][0].update(groups={"new": "/new/", "old": "/old/"}); self.cfg["tests"][0].pop("pairs")
        self.assertIn("1 page in your file with 114 conversions", " ".join(self.run_it("test", "t")["notes"]))

    def test_unseen_pages_only_count_when_every_group_is_a_list(self):
        more = [f"{HOST}/new/x{n}" for n in range(10)] + [f"{HOST}/old/x{n}" for n in range(10)]
        file = self.folder / "orders.csv"
        file.write_text("date,url,conversions\n" + "".join(f"2026-06-{day:02d},{url},{2 if url in more and day > 7 else 1}\n" for day in range(1, 15) for url in self.urls[:20] + more))
        self.cfg["files"] = {"outcomes": str(file)}
        for old in ("/old/", self.urls[10:20] + more[10:]):
            self.cfg["tests"] = [{"name": "t", "start": "2026-06-08", "control": "old", "groups": {"new": self.urls[:10] + more[:10], "old": old}}]
            self.assertEqual((self.row(self.run_it("test", "t"), "conversions")["against_control"], self.row(self.run_it("test", "t"), "conversions")["beyond_chance"]), (0.0, False))
        self.cfg["tests"][0]["groups"] = {"new": [*self.urls[:10], f"{HOST}/ghost/"], "old": [*self.urls[10:20], f"{HOST}/ghost/"]}
        with self.assertRaisesRegex(SystemExit, "more than one group"):
            self.run_it("test", "t")

    def test_orders_from_before_the_periods_change_no_count(self):
        test = self.pair_up(); self.add_earlier(); ghosts = [f"{HOST}/new/z", f"{HOST}/old/z"]
        test["pairs"].append(ghosts); test["groups"]["new"].append(ghosts[0]); test["groups"]["old"].append(ghosts[1])
        self.orders(); file = self.folder / "orders.csv"
        rest = file.read_text() + f"2026-05-25,{self.urls[0]},1\n"
        file.write_text(rest); without = self.row(self.run_it("test", "t"), "conversions")["pages"]
        file.write_text(rest + f"2026-05-26,{ghosts[0]},1\n")
        self.assertEqual((self.row(self.run_it("test", "t"), "conversions")["pages"], without), (10, 10))

    def test_the_plan_says_when_orders_use_random_swaps(self):
        test = self.pair_up()
        for n in range(4):
            test["pairs"].append([f"{HOST}/new/z{n}", f"{HOST}/old/z{n}"])
            test["groups"]["new"].append(f"{HOST}/new/z{n}"); test["groups"]["old"].append(f"{HOST}/old/z{n}")
        self.orders(); file = self.folder / "orders.csv"
        file.write_text(file.read_text() + "".join(f"2026-06-10,{HOST}/new/z{n},1\n" for n in range(4)))
        result = self.run_it("test", "t")
        plan = json.loads((ROOT / result["saved"] / "test.json").read_text())
        self.assertEqual((plan["p_from"], plan["p_from_sales"]), ("every swap", "random draws")); self.assertIn("random swaps for conversions", " ".join(result["notes"]))

    def test_the_folder_says_what_was_analysed(self):
        self.pair_up(weeks=1, main_metric="ctr")
        self.cfg["notify"] = {"webhook": "https://hooks.example.com/secret"}
        folder = pathlib.Path(ROOT / self.run_it("test", "t")["saved"])
        plan = json.loads((folder / "test.json").read_text())
        self.assertEqual({key: plan[key] for key in ("name", "start", "search_type", "main_metric", "weeks", "planned_end", "status", "alpha", "source", "draws", "seed")},
                         {"name": "t", "start": "2026-06-08", "search_type": "WEB", "main_metric": "ctr", "weeks": 1, "planned_end": "2026-06-14", "status": "ready", "alpha": .05, "source": "named queries", "draws": 1000, "seed": 23})
        self.assertEqual(plan["pairs"][0], [f"{HOST}/new/0", f"{HOST}/old/10"]); self.assertEqual(plan["periods"]["after"], ["2026-06-08", "2026-06-14"])
        self.assertTrue(plan["toolkit_version"]); self.assertNotIn("secret", (folder / "test.json").read_text())
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertRegex(manifest["test_sha256"], "^[0-9a-f]{64}$"); self.assertNotEqual(manifest["test_sha256"], manifest["query_sha256"])
        with open(folder / "pages.csv") as file:
            self.assertEqual({row["pair"] for row in csv.DictReader(file)}, {str(n) for n in range(1, 11)})

    def test_options_that_do_nothing_are_refused(self):
        self.pair_up()
        for words, why in ((("--start", "2026-06-10"), "starts on 2026-06-08"), (("--pairs", "12"), "--pairs"), (("--write",), "--write"), (("--label", "x"), "--label"), (("--kind", "titles"), "--kind"), (("--compare", "yoy"), "--compare")):
            with self.assertRaisesRegex(SystemExit, why):
                self.run_it("test", "t", *words)
        self.assertTrue(self.run_it("test", "t", "--start", "2026-06-08")["rows"])
        for words in (("t", "--file", "orders.csv"), ("t", "--days", "5"), ("t", "--segment", "new"), ("t", "--month", "2026-06"), ("close", "t", "--end", "2026-06-20", "--write"),
                      ("new", "--kind", "titles", "--start", "2026-06-15", "--end", "2026-06-20"), ("--end", "2026-06-20")):
            with self.assertRaisesRegex(SystemExit, "doesn't use --"):
                self.run_it("test", *words)

    def said(self, *words):
        """What a test command prints without --json, and the config it leaves behind."""
        path, out = self.folder / "config.json", io.StringIO()
        path.write_text(json.dumps(self.cfg))
        with contextlib.redirect_stdout(out):
            R.main(["test", *words, "--config", str(path), "--out", str(self.folder / "runs")])
        self.cfg = json.loads(path.read_text())
        return out.getvalue()

    def test_names_that_are_commands(self):
        self.cfg["tests"] = []
        words = ("--kind", "titles", "--start", "2026-06-15", "--pairs", "10", "--write")
        for name in ("new", "close"):
            with self.assertRaisesRegex(SystemExit, "is a command"):
                self.said("new", *words, "--label", name)
        self.assertEqual(json.loads((self.folder / "config.json").read_text())["tests"], [])
        self.assertIn("test 'my titles'", self.said("new", *words, "--label", "my titles"))
        self.pair_up(name="new")
        self.assertIn("clicks", self.said("--name", "new"))
        with self.assertRaisesRegex(SystemExit, "one name"):
            self.said("t", "--name", "new")

    def test_a_closed_test_gives_its_pages_back(self):
        self.cfg["tests"] = []
        words = ("new", "--kind", "titles", "--start", "2026-06-15", "--write")
        self.said(*words, "--pairs", "10", "--label", "first")
        with self.assertRaisesRegex(SystemExit, "20 more are in a test that hasn't ended: first.*test close"):
            self.said(*words, "--label", "second")
        for wrong, why in ((("close", "first"), "--end"), (("close", "nothing", "--end", "2026-06-20"), "no test"), (("close", "--end", "2026-06-20"), "which test"), (("close", "first", "--end", "2026-06-01"), "before it starts")):
            with self.assertRaisesRegex(SystemExit, why):
                self.said(*wrong)
        self.assertIn("first ends on 2026-06-20", self.said("close", "first", "--end", "2026-06-20")); self.assertEqual(self.cfg["tests"][0]["end"], "2026-06-20")
        self.assertIn("second", self.said("new", "--kind", "titles", "--start", "2026-06-21", "--label", "second", "--write"))

    def test_the_list_says_how_each_test_stands(self):
        made = lambda **more: {"start": "2026-06-08", "weeks": 1, "groups": {"a": "/a/", "b": "/b/"}, **more}
        tests = [made(name="over"), made(name="closed", end="2026-06-20"), made(name="later", start="2026-08-01"), made(name="own", weeks=None)]
        self.assertEqual([P.state_of(test, "2026-06-30") for test in tests], ["running, and its 1 week was over on 2026-06-14", "closed on 2026-06-20", "planned", "running"])
        self.cfg["tests"] = tests
        self.assertIn("closed: from 2026-06-08, groups a, b, closed on 2026-06-20", self.said())


class Guide(unittest.TestCase):
    def test_the_quoted_figures_are_real(self):
        text = (ROOT / "docs" / "page-tests.md").read_text()
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "site/showcase.py", f"{folder}/shop"], cwd=ROOT, check=True, capture_output=True)
            out = subprocess.run([sys.executable, "-m", "toolkit.run", "test", "titles", "--json", "--config", f"{folder}/shop/titles.json", "--out", f"{folder}/runs"],
                                 cwd=ROOT, check=True, capture_output=True, text=True).stdout
        rows = {(row["group"], row["metric"]): row for row in json.loads(out)["rows"]}
        for metric, name in (("clicks", "Clicks a day"), ("impressions", "Impressions a day"), ("ctr", "CTR"), ("position", "Position")):
            cells = [cell.strip() for cell in re.search(rf"^\| {name} \|(.*)\|$", text, re.M).group(1).split("|")]
            old, new = rows["old", metric], rows["new", metric]
            self.assertEqual(cells[:2] + cells[3:5], [f"{old['before']} to {old['after']}", f"{new['before']} to {new['after']}", new["interval_95"], str(new["p"])])
            self.assertEqual([float(re.match(r"[-+.\d]+", cells[n]).group()) for n in (2, 5)], [new["against_control"], new["earlier_gap"]])
        low, high = map(float, rows["new", "clicks"]["interval_95"].split(".."))
        self.assertTrue(low <= 25 <= high)                 # the effect that was built in

    def test_the_route_from_the_preview_to_the_result_works(self):
        """ENH-468: the guide's own commands in its order, on data cut off the day before the start, and then the result it shows."""
        text = (ROOT / "docs" / "page-tests.md").read_text()
        route = text[text.index("## Let it pick the pages"):text.index("### What a result looks like")]
        preview, write, read = [shlex.split(block.replace("\\\n", " ")) for block in re.findall(r"```\n(python3 .+?)\n```", route, re.S)]
        self.assertEqual(write, [*preview, "--write"])
        start = preview[preview.index("--start") + 1]
        self.assertEqual(read[-1], f"titles-{start}")
        with tempfile.TemporaryDirectory() as folder:
            shop = pathlib.Path(folder, "shop")
            subprocess.run([sys.executable, "site/showcase.py", str(shop)], cwd=ROOT, check=True, capture_output=True)
            whole = json.loads((shop / "growth.json").read_text())
            shutil.copy(shop / "growth.db", shop / "cut.db")
            with closing(sqlite3.connect(shop / "cut.db")) as db, db:
                for name in ("searchdata_url_impression", "searchdata_site_impression"):
                    db.execute(f"DELETE FROM {name} WHERE data_date > '2026-11-01'")
            early = {key: value for key, value in whole.items() if key != "tests"}
            (shop / "test.json").write_text(json.dumps({**early, "sqlite_db": str(shop / "cut.db")}))
            run = lambda command: subprocess.run([sys.executable, *(part.replace(start, "2026-11-02") for part in command[1:]), "--config", str(shop / "test.json"), "--out", f"{folder}/runs"],
                                                 cwd=ROOT, check=True, capture_output=True, text=True).stdout
            said = run(preview)
            self.assertIn("nothing was changed", said); self.assertIn("can pick other pages", said); self.assertNotIn("tests", json.loads((shop / "test.json").read_text()))
            self.assertIn("the result counts from 2026-11-30", run(write))
            saved = json.loads((shop / "test.json").read_text())["tests"]
            (shop / "test.json").write_text(json.dumps({**early, "tests": saved}))                   # four weeks later, with the new data pulled
            result = json.loads(run([*read, "--json"]))
        rows = {row["metric"]: row for row in result["rows"] if row["group"] == "changed"}
        for metric, name in (("ctr", r"CTR \(main metric\)"), ("clicks", r"Clicks \(exploratory\)")):
            cells = [cell.strip() for cell in re.search(rf"^\| {name} \|(.*)\|$", text, re.M).group(1).split("|")]
            row = rows[metric]
            self.assertEqual(cells, [f"{row['against_control']:+}%", row["interval_95"], str(row["p"]), str(row["beyond_chance"])])
        self.assertEqual((rows["ctr"]["status"], rows["ctr"]["days"], rows["ctr"]["read_as"]), ("ready", 28, "main metric"))
        self.assertIn("the pages are in 13 pairs", " ".join(result["notes"])); self.assertIn("every pair is complete", " ".join(result["notes"]))
        self.assertIn("| Pairs | 13, and every pair is complete.", text)

    def test_the_simulation_makes_the_table_in_the_guide(self):
        """ENH-469: the whole table takes minutes, so this makes a few trials of it and checks the settings the guide gives."""
        import simulate_page_tests as made
        self.assertAlmostEqual(made.correlation(20, 200), made.SHARED ** 2 / (made.SHARED ** 2 + made.OWN ** 2), delta=.03)
        text = (ROOT / "docs" / "page-tests.md").read_text()
        rows = dict(re.findall(r"^\| (\d+) \| ([\d.]+)% \|", text, re.M))
        self.assertEqual(sorted(rows, key=int), ["10", "20", "60"])
        found = sum(made.trial((seed, 20, 1.1, True))[0] for seed in range(40)) / 40
        self.assertLess(abs(100 * found - float(rows["20"])), 12)


class ReleaseReview(unittest.TestCase):
    """BUG-1253."""
    def test_band_labels_keep_every_digit(self):
        band, order = P.bands([str(20260101 + n) for n in range(28)])
        self.assertEqual(len(order), 4)
        self.assertEqual(band("20260101"), "under 20260108")

    def test_the_fill_changes_colour_when_the_lines_meet_and_then_cross(self):
        from toolkit.charts import gap
        draw = lambda now: gap(now, [10] * len(now), lambda day: day, lambda value: value)
        self.assertIn("class=better d='M0.0,12.0 L1.0,10.0 L1.0,10.0 L0.0,10.0 Z'", draw([12, 10, 8, 8]))
        self.assertIn("class=worse d='M1.0,10.0 L2.0,8.0 L3.0,8.0", draw([12, 10, 8, 8]))
        self.assertIn("class=worse d='M0.0,8.0 L1.0,10.0 L1.0", draw([8, 10, 12, 12]))
        self.assertNotIn("class=worse", draw([12, 10, 12]))
        self.assertNotIn("class=better", draw([10, 10, 8]))
        self.assertEqual(draw([10, 10, 10, None, None]), "")          # BUG-1255: this stopped the dashboard
        self.assertIn("class=worse", draw([10, 10, None, 9, 8]))

    def test_pages_and_test_say_when_a_known_break_is_in_the_dates(self):
        breaks = {"known_breaks": [{"date": "2026-10-01", "end": "2026-10-25", "what": "x"}]}
        note = lambda report, now, before: F.break_notes(breaks, {"report": report, "windows": [{"current": now, "comparison": before}]})
        now, before = ("2026-10-26", "2026-11-22"), ("2026-09-28", "2026-10-25")
        for report in ("pages", "test", "overview"):
            self.assertEqual(note(report, now, before), ["CHECK: known break 2026-10-01..2026-10-25: x"])
        for report in ("ai_share", "conversational_share", "ctr_curve"):
            self.assertEqual(note(report, now, before), [], report)          # they don't read the period before
            self.assertEqual(len(note(report, before, before)), 1)
        with tempfile.TemporaryDirectory() as folder:
            demo.make_history(f"{folder}/demo.db")
            config = pathlib.Path(folder) / "config.json"
            config.write_text(json.dumps(dict(demo.demo_config(f"{folder}/demo.db"), **breaks)))
            run = lambda *more: subprocess.run([sys.executable, "-m", "toolkit.run", "pages", *more, "--config", str(config), "--out", folder], cwd=ROOT, capture_output=True, text=True)
            self.assertIn("CHECK: known break 2026-10-01", run("--start", "2026-11-10", "--end", "2026-11-30").stdout)
            for words, args in (("no IMAGE data in the local copy: it has WEB", ("--start", "2026-11-10", "--end", "2026-11-30", "--search-type", "image")),
                                ("one search type per result", ("--start", "2026-11-10", "--end", "2026-11-30", "--search-type", "ALL")),
                                ("end is before start", ("--start", "2026-11-10", "--end", "2025-01-01")),
                                ("'2027-1-1' is not a YYYY-MM-DD date", ("--start", "2027-1-1", "--end", "2027-01-28"))):
                self.assertIn(words, run(*args).stderr)
            config.write_text(json.dumps(dict(json.loads(config.read_text()), site_url="sc-domain:exmple.com")))
            self.assertIn("no data for sc-domain:exmple.com in the local copy: it has sc-domain:example.com", run("--start", "2026-11-10", "--end", "2026-11-30").stderr)

    def test_discover_and_google_news_do_not_blame_queries(self):
        for search_type in ("DISCOVER", "GOOGLE_NEWS"):
            self.assertNotIn("queries", P.source_note(False, "sqlite", search_type))
        self.assertIn("queries", P.source_note(False, "sqlite", "WEB"))

    def test_an_excluded_day_must_be_a_date(self):
        with tempfile.TemporaryDirectory() as folder:
            demo.make_history(f"{folder}/demo.db")
            config = pathlib.Path(folder) / "config.json"
            config.write_text(json.dumps(demo.demo_config(f"{folder}/demo.db")))
            for bad in ("2026-10-7", "x') OR ('1'='1"):
                done = subprocess.run([sys.executable, "-m", "toolkit.run", "pages", "--start", "2026-11-10", "--end", "2026-11-30", "--exclude", bad, "--config", str(config)], cwd=ROOT, capture_output=True, text=True)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("is not a YYYY-MM-DD date", done.stderr)

if __name__ == "__main__":
    unittest.main()
