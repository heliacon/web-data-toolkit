"""The page table, the join on url_key and the page tests."""
import contextlib
import csv
import io
import json
import pathlib
import random
import re
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toolkit import demo, pages as P, run as R, fetch as F  # noqa: E402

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


class PageReports(unittest.TestCase):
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

    def pair_up(self, **more):
        """The same pages, with every new page in a pair with an old one."""
        new, old = ([url for url in self.urls if part in url] for part in ("/new/", "/old/"))
        self.cfg["tests"] = [{"name": "t", "start": "2026-06-08", "control": "old", "groups": {"new": new, "old": old}, "pairs": [list(pair) for pair in zip(new, old)], **more}]
        return self.cfg["tests"][0]

    def clicks(self, result):
        return next(row for row in result["rows"] if (row["group"], row["metric"]) == ("new", "clicks"))

    def test_the_result_uses_the_pairs_and_says_so(self):
        self.pair_up()
        with mock.patch.object(P, "compare", wraps=P.compare) as compare:
            result = self.run_it("test", "t")
        self.assertTrue(all(call.kwargs.get("paired") for call in compare.call_args_list)); self.assertTrue(compare.call_args_list)
        told = " ".join(result["notes"])
        self.assertIn("in 10 pairs", told); self.assertIn("swapping the pages of a pair", told)
        self.assertEqual(self.clicks(result)["against_control"], 100.0); self.assertTrue(self.clicks(result)["beyond_chance"])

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
        self.assertIn("this test has no pairs", " ".join(self.run_it("test", "t")["notes"]))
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
