"""Ranking history: the example with known answers, small cases worked out by hand and the bands counted again without the toolkit's SQL."""
import collections
import datetime as dt
import json
import pathlib
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toolkit import config, demo, fetch as F, rankings as K  # noqa: E402
from toolkit.charts import chart_for  # noqa: E402

MONDAY = dt.date(2026, 10, 5)


def day(n):
    return (MONDAY + dt.timedelta(days=n)).isoformat()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def site(self, rows, **settings):
        """rows: (day number, query, position, impressions, clicks, device, country), the last three optional."""
        path = str(pathlib.Path(self.tmp.name) / "t.db")
        pathlib.Path(path).unlink(missing_ok=True)
        db = sqlite3.connect(path)
        db.executescript(demo.schema())
        for n, query, position, shown, *more in rows:
            clicks, device, country = (*more, *(1, "MOBILE", "gbr")[len(more):])
            db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day(n), demo.SITE, query, int(query == ""), country, "WEB", device, shown, clicks, (position - 1) * shown))
        db.commit()
        db.close()
        return dict(demo.demo_config(path), **settings)

    def report(self, name, cfg, first=0, last=55, compare="previous", excluded=(), **opts):
        return F.run_report(name, cfg, "sqlite", day(first), day(last), compare, "WEB", list(excluded), opts)

    def notes(self, res):
        return " ".join(res["notes"])


class Bands(Case):
    def test_a_position_goes_to_the_nearest_place(self):
        places = {"a": 1.0, "b": 1.49, "c": 1.5, "d": 3.49, "e": 3.5, "f": 10.49, "g": 10.5, "h": 20.5, "i": 50.49, "j": 50.5, "k": 90}
        cfg = self.site([(n, query, place, 100) for n in range(14) for query, place in places.items()])
        for row in self.report("ranking_bands", cfg, 0, 13)["rows"]:
            self.assertEqual([row[f"searches_{band}"] for band, _last in K.BANDS], [2, 2, 2, 1, 2, 2])
            self.assertEqual((row["searches"], row["searches_top_3_pct"], row["searches_top_10_pct"]), (11, 36.4, 54.5))

    def test_new_searches_do_not_move_the_same_ones(self):
        rows = [(n, f"old {k}", 5, 10) for n in range(28) for k in range(4)] + [(n, f"new {k}", 40, 10) for n in range(14, 28) for k in range(4)]
        rows = self.report("ranking_bands", self.site(rows), 0, 27)["rows"]
        self.assertEqual([row["searches_top_10_pct"] for row in rows], [100, 100, 50, 50])
        self.assertEqual([(row["same"], row["same_top_10_pct"]) for row in rows], [(4, 100)] * 4)

    def test_half_weeks_are_left_out_and_short_ones_are_named(self):
        cfg = self.site([(n, "a", 5, 10) for n in range(35) if n != 9])
        res = self.report("ranking_bands", cfg, 2, 32)
        self.assertEqual([row["week_start"] for row in res["rows"]], [day(7), day(14), day(21)])
        self.assertIn(f"not all seven days have data in the weeks of {day(7)},", self.notes(res))
        self.assertIn(f"in the weeks of {day(14)},", self.notes(self.report("ranking_bands", cfg, 14, 34, excluded=[day(15)])))
        row, = self.report("query_ranking", self.site([(n, "a", 5, 10, 1) for n in range(33)]), 0, 32)["rows"]
        self.assertEqual((row["clicks"], row["weeks_seen"], row["last_seen"]), (28, 4, day(21)))
        cfg = self.site([(n, "a", 5, 10) for n in range(33)] + [(n, "not in the half week", 5, 10) for n in range(28)])
        self.assertEqual({row["same"] for row in self.report("ranking_bands", cfg, 0, 32)["rows"]}, {2})
        with self.assertRaisesRegex(SystemExit, "two whole weeks"):
            self.report("ranking_bands", cfg, 1, 14)

    def test_a_short_week_does_not_shrink_the_same_searches(self):
        rows = [(n, "daily", 5, 10) for n in range(28)] + [(n, "mondays", 15, 10) for n in range(0, 28, 7)]
        cfg = self.site([entry for entry in rows if not 7 <= entry[0] < 13])          # the second week only has its Sunday
        rows = self.report("ranking_bands", cfg, 0, 27)["rows"]
        self.assertEqual([(row["same"], row["same_top_10_pct"]) for row in rows], [(2, 50), (None, None), (2, 50), (2, 50)])
        rows = self.report("ranking_bands", self.site([(n, "daily", 5, 10) for n in range(28)]), 0, 27, excluded=[day(n) for n in range(6, 28, 7)])["rows"]
        self.assertEqual([row["same"] for row in rows], [1] * 4)                       # no week has seven days here

    def test_a_week_without_the_chosen_device_is_named(self):
        cfg = self.site([(n, "a", 5, 10) for n in range(28)] + [(n, "a", 5, 10, 1, "TABLET") for n in range(28) if not 7 <= n < 14])
        res = self.report("ranking_bands", cfg, 0, 27, device="TABLET")
        self.assertEqual(len(res["rows"]), 3)
        self.assertIn(f"no named searches for TABLET in the weeks of {day(7)}", self.notes(res))

    def test_random_sites_counted_again_without_the_toolkits_sql(self):
        for seed in range(6):
            rng = random.Random(seed)
            rows = [(n, query, rng.uniform(1, 70), rng.randint(0, 9), 0, rng.choice(("MOBILE", "DESKTOP")), rng.choice(("gbr", "usa")))
                    for query in ["", *(f"q{k}" for k in range(25))] for n in range(28) if rng.random() < .3]
            cfg = self.site(rows)
            for device, country in ((None, None), ("mobile", None), ("DESKTOP", "USA")):
                sums = collections.defaultdict(lambda: [0, 0.0])
                for n, query, place, shown, _clicks, where, land in rows:
                    if query and shown and (not device or where == device.upper()) and (not country or land == country.lower()):
                        sums[n // 7, query][0] += shown
                        sums[n // 7, query][1] += place * shown
                always = {query for _week, query in sums if all((week, query) in sums for week in range(4))}
                with self.subTest(seed=seed, device=device, country=country):
                    for week, row in enumerate(self.report("ranking_bands", cfg, 0, 27, device=device, country=country)["rows"]):
                        places = {query: total / shown for (at, query), (shown, total) in sums.items() if at == week}
                        self.assertEqual((row["searches"], row["same"]), (len(places), len(always)))
                        low = .5
                        for band, last in K.BANDS:
                            high = last + .5 if last else 1e9
                            self.assertEqual(row[f"searches_{band}"], sum(low <= place < high for place in places.values()))
                            self.assertEqual(row[f"same_{band}"], sum(low <= places[query] < high for query in always))
                            low = high


class Changes(Case):
    def two(self, **searches):
        return self.site([(n, query.replace("_", " "), after if n >= 28 else before, shown) for query, (before, after, shown) in searches.items() for n in range(56) if (after if n >= 28 else before)])

    def test_who_entered_and_who_left(self):
        res = self.report("ranking_changes", self.two(up=(12, 2, 50), down=(3, 14, 40), into_3=(6, 2, 30), out_of_10=(9, 15, 20), still=(5, 5, 90), inside=(9, 4, 80)), 28)
        self.assertEqual([(row["query"], row["top_3"], row["top_10"]) for row in res["rows"]],
                         [("up", "entered", "entered"), ("down", "left", "left"), ("into 3", "entered", ""), ("out of 10", "", "left")])
        self.assertIn("of 6 searches with 10 impressions or more in both periods, 2 entered the top 3 and 1 left it, and 1 entered the top 10 and 2 left it", self.notes(res))

    def test_sitting_on_the_line_does_not_count(self):
        rows = self.report("ranking_changes", self.two(wobble=(10.7, 10.3, 50), moved=(10.8, 10.2, 50)), 28)["rows"]
        self.assertEqual([row["query"] for row in rows], ["moved"])

    def test_a_search_that_is_gone_is_not_a_fall(self):
        res = self.report("ranking_changes", self.two(gone=(2, None, 50), came=(None, 2, 50), other=(None, 30, 50), still=(5, 5, 50)), 28)
        self.assertEqual(res["rows"], [])
        self.assertIn("2 were only there in the current period and 1 only in the earlier one", self.notes(res))

    def test_every_search_left_out_is_counted(self):
        rows = [(28, f"new {k}", 5, 5) for k in range(7)] + [(0, f"old {k}", 5, 5) for k in range(4)] + [(0, "crash", 2, 2800), (28, "crash", 60, 9), (0, "nothing", 5, 0)]
        res = self.report("ranking_changes", self.site(rows + [(n, "a", 5, 50) for n in range(56)]), 28)
        self.assertIn("7 were only there in the current period and 4 only in the earlier one. Another 1 had under 10 impressions in one of them", self.notes(res))

    def test_a_few_impressions_are_no_position(self):
        cfg = self.site([(0, "rare", 2, 9), (28, "rare", 30, 500)] + [(n, "a", 5, 50) for n in range(56)])
        res = self.report("ranking_changes", cfg, 28)
        self.assertEqual(res["rows"], [])
        self.assertIn("of 1 searches", self.notes(res))

    def test_a_long_list_is_cut_and_says_so(self):
        names = {f"q{k:03d}": (12, 5, 20) for k in range(103)}
        res = self.report("ranking_changes", self.two(**names), 28)
        self.assertEqual(len(res["rows"]), 100)
        self.assertIn("103 entered the top 10", self.notes(res))
        self.assertIn("the 100 with the most impressions are listed", self.notes(res))

    def test_an_empty_period_is_refused(self):
        with self.assertRaisesRegex(SystemExit, "no days with data"):
            self.report("ranking_changes", self.site([(n, "a", 5, 50) for n in range(28, 56)]), 28)


class Watchlist(Case):
    def test_the_example(self):
        import importlib
        sys.path.insert(0, str(ROOT / "site"))
        importlib.import_module("showcase").make_growth(self.tmp.name)
        cfg = json.loads((pathlib.Path(self.tmp.name) / "growth.json").read_text())
        rows = {row["query"]: row for row in F.run_report("query_ranking", cfg, "sqlite", "2026-06-01", "2026-11-29")["rows"]}
        knots, chair, never = rows["knots for camping"], rows["camping chair"], rows["tent pole repair"]
        self.assertAlmostEqual(knots["position_first_4_weeks"], 3.1, delta=.2)          # built with 3.1, and 9.2 from 6 July
        self.assertAlmostEqual(knots["position_last_4_weeks"], 9.2, delta=.2)
        self.assertLess(knots["best_week"], "2026-07-06")
        self.assertGreater(chair["volatility"], 3 * knots["volatility"])
        self.assertEqual((never["weeks_seen"], never["position_last_4_weeks"], never["best_position"], never["last_seen"]), (0, None, None, None))

    def test_the_numbers_of_one_search(self):
        weekly = [3, 8, None, 5, 4, 4, 6, 6, 7, 7, 9, 9]
        cfg = self.site([(7 * week, "a", place, 20, 2) for week, place in enumerate(weekly) if place] + [(n, "b", 9, 1) for n in range(84)], watchlist=["a"])
        row, = self.report("query_ranking", cfg, 0, 83)["rows"]
        self.assertEqual(row["by_week"], "3.0 8.0 - 5.0 4.0 4.0 6.0 6.0 7.0 7.0 9.0 9.0")
        self.assertEqual((row["position_first_4_weeks"], row["position_4_weeks_before"], row["position_last_4_weeks"], row["places_gained"]), (5.3, 5.0, 8.0, -3.0))
        self.assertEqual((row["best_position"], row["best_week"], row["weeks_seen"], row["last_seen"], row["clicks"], row["impressions"]), (3.0, day(0), 11, day(77), 22, 220))
        self.assertEqual(row["volatility"], round((5 + 1 + 2 + 1 + 2) / 9, 2))                        # the steps next to the gap aren't known

    def test_under_eight_weeks_there_is_no_earlier_month(self):
        for weeks in (7, 8):
            cfg = self.site([(n, "a", 3 if n < 7 else 9, 10) for n in range(7 * weeks)], watchlist=["a"])
            res = self.report("query_ranking", cfg, 0, 7 * weeks - 1)
            row, = res["rows"]
            self.assertEqual((row["position_first_4_weeks"], row["position_4_weeks_before"], row["places_gained"]), (None,) * 3 if weeks == 7 else (7.5, 7.5, -1.5))
            self.assertEqual("fewer than 8 whole weeks" in self.notes(res), weeks == 7)

    def test_a_week_with_too_few_impressions_has_no_position(self):
        cfg = self.site([(0, "a", 5, 20), (7, "a", 1, 9), (14, "a", 6, 20), (21, "a", 1, 0)] + [(n, "b", 9, 1) for n in range(28)], watchlist=["a"])
        row, = self.report("query_ranking", cfg, 0, 27)["rows"]
        self.assertEqual((row["by_week"], row["best_position"], row["weeks_seen"], row["last_seen"]), ("5.0 - 6.0 -", 5.0, 3, day(14)))

    def test_it_is_matched_the_way_search_console_writes_it(self):
        cfg = self.site([(n, "best tents", 4, 20) for n in range(14)], watchlist=["  Best   Tents ", "best tents", "it's here", ""])
        self.assertEqual([(row["query"], row["weeks_seen"]) for row in self.report("query_ranking", cfg, 0, 13)["rows"]], [("best tents", 2), ("it's here", 0)])

    def test_without_one_the_biggest_are_listed(self):
        res = self.report("query_ranking", self.site([(n, f"q{k:02d}", 4, 10 + k) for n in range(14) for k in range(30)]), 0, 13)
        self.assertEqual([row["query"] for row in res["rows"]], [f"q{k:02d}" for k in range(29, 4, -1)])
        self.assertIn("there's no watchlist", self.notes(res))

    def test_the_line_breaks_at_a_gap(self):
        row = {"query": "a<b", "by_week": "4.0 6.0 - 5.0 5.0"}
        chart = chart_for("query_ranking", [row])[0]
        self.assertEqual(chart.split("<path d='")[1].split("'")[0].count("M"), 2)
        self.assertIn("a&lt;b", chart)


class Options(Case):
    def test_one_device_or_country(self):
        cfg = self.site([(n, "a", 2, 20, 1, "MOBILE", "gbr") for n in range(14)] + [(n, "a", 30, 20, 1, "DESKTOP", "usa") for n in range(14)], watchlist=["a"])
        for opts, place in (({}, 16), ({"device": "mobile"}, 2), ({"country": "USA"}, 30), ({"device": "MOBILE", "country": "usa"}, None)):
            with self.subTest(opts=opts):
                res = self.report("query_ranking", cfg, 0, 13, **opts)
                self.assertEqual(res["rows"][0]["position_last_4_weeks"], place)
                for name, value in opts.items():
                    self.assertIn(f"{name} {value}", res["label"])

    def test_what_is_refused(self):
        cfg = self.site([(n, "a", 5, 50) for n in range(56)])
        for name, opts, message in (("overview", {"device": "MOBILE"}, "overview has no --device"), ("ranking_bands", {"device": "phone"}, "MOBILE, DESKTOP or TABLET"),
                                    ("ranking_bands", {"country": "uk"}, "three letter code"), ("ranking_bands", {"country": "x' "}, "three letter code"), ("ranking_bands", {"country": "fra"}, "no named searches for fra")):
            with self.subTest(name=name, opts=opts), self.assertRaisesRegex(SystemExit, message):
                self.report(name, cfg, **opts)
        for name in ("ranking_bands", "ranking_changes", "query_ranking"):
            with self.subTest(name=name), self.assertRaisesRegex(SystemExit, "have no positions"):
                F.run_report(name, cfg, "sqlite", day(0), day(55), "previous", "DISCOVER")

    def test_the_command_line_takes_them_and_a_bad_watchlist_is_named(self):
        cfg = self.site([(n, "a", 5, 50) for n in range(14)], watchlist=["a"])
        path = pathlib.Path(self.tmp.name) / "c.json"
        path.write_text(json.dumps(cfg))
        command = [sys.executable, "-m", "toolkit.run", "run", "query_ranking", "--start", day(0), "--end", day(13), "--config", str(path), "--out", self.tmp.name, "--device", "DESKTOP"]
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        self.assertIn("device DESKTOP", done.stdout, done.stderr)
        for action in ("refresh", "pages", "alerts", "impact", "test", "dashboard"):
            done = subprocess.run([*command[:3], action, "--config", str(path), "--device", "MOBILE"], cwd=ROOT, capture_output=True, text=True)
            self.assertIn(f"{action} has no --device", done.stderr)
        done = subprocess.run([*command[:3], "portfolio", *command[4:-4], "--configs", str(path), "--out", self.tmp.name, "--device", "MOBILE"], cwd=ROOT, capture_output=True, text=True)
        self.assertIn("; device MOBILE", done.stdout, done.stderr)
        for bad in ("a", [1]):
            path.write_text(json.dumps(dict(cfg, watchlist=bad)))
            with self.subTest(bad=bad), self.assertRaisesRegex(SystemExit, "watchlist"):
                config.load_config(str(path))


if __name__ == "__main__":
    unittest.main()
